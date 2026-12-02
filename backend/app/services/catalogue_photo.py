"""A clean catalogue photo of the person's own garment (our fork).

Nano Banana (Gemini's image model) gets the item's photo on white and is asked for the same
garment, pressed and laid out like a shop picture. The result is only a draft until the person
picks it; drafts are files beside the user's photos and are cleared after a day.
"""

import base64
import io
import logging
import os
import time
import uuid
from pathlib import Path

import httpx
from PIL import Image

from app.config import get_settings
from app.services import ai_usage
from app.services.image_service import ImageService
from app.services.product_finder import GEMINI_HOST, GEMINI_NATIVE

logger = logging.getLogger(__name__)

INPUT_PX = 1536
PREVIEW_PX = 720
DRAFT_TTL_SECONDS = 24 * 3600

PROMPT = """Turn this photo of a piece of clothing into a clean catalogue product photo of the \
SAME garment, as an online shop would show it.

Keep exactly: the colour and shade, the fabric and its texture, every print, pattern, border, \
embroidery and embellishment, the buttons, zips and pockets, the neckline, sleeves, length and \
proportions. Do not add, remove or redesign anything.

Change only: smooth out creases and wrinkles, straighten it and lay it out neatly and \
symmetrically (flat lay or invisible mannequin), soft even studio light, plain pure white \
background, the whole garment in view and centred. No person, no hands, no text, no logos, no \
props, no shadows on the background.

Frame it with clear white space on every side: the sleeves, collar, hem, straps and every other \
edge must sit well inside the picture, never touching or cut off by its border."""


class CatalogueError(Exception):
    """The image model gave no usable picture."""


def image_model() -> str:
    return os.environ.get("AI_IMAGE_MODEL", "").strip()


def available() -> bool:
    settings = get_settings()
    return bool(
        settings.ai_api_key and image_model() and GEMINI_HOST in (settings.ai_base_url or "")
    )


def _jpeg(image: Image.Image, max_px: int, quality: int = 90) -> bytes:
    image = image.convert("RGB")
    image.thumbnail((max_px, max_px))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=quality)
    return out.getvalue()


def picture_from_answer(answer: dict) -> bytes:
    for candidate in answer.get("candidates") or []:
        for part in (candidate.get("content") or {}).get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data")
            if isinstance(inline, dict) and inline.get("data"):
                return base64.b64decode(inline["data"])
    raise CatalogueError("no picture in the answer")


# Long garments get a tall frame; tops and everything else a square one, so wide sleeves fit.
_TALL_ROLES = {"bottom", "full_body", "suit"}
_TALL_KINDS = {"coat", "kurta", "kurti", "anarkali", "sherwani", "saree", "lehenga", "half-saree"}


def frame_for(item) -> str:
    from app.utils.garment_vocabulary import ITEM_ROLE

    kind = (item.type or "").strip()
    return "3:4" if kind in _TALL_KINDS or ITEM_ROLE.get(kind) in _TALL_ROLES else "1:1"


def piece_of(item) -> str:
    """Which garment the picture is of, in words: the photo may show a person or more clothes."""
    kind = (item.subtype or item.type or "").replace("_", " ").replace("-", " ").strip()
    words = [w for w in (item.primary_color, kind) if w]
    name = (item.name or "").strip()
    if name and name.lower() not in " ".join(words).lower():
        words.append(f'("{name}")')
    return " ".join(words) or "garment"


def prompt_for(piece: str | None) -> str:
    if not piece:
        return PROMPT
    return (
        PROMPT
        + f"""

The photo may show a person wearing it, or other clothes as well. Make the catalogue photo of ONLY this piece: the {piece}. Leave out the person and every other garment."""
    )


async def generate(photo: Path, piece: str | None = None, frame: str | None = None) -> bytes:
    """The catalogue version of a photo (of the named piece, when given), as JPEG bytes, made
    with the chosen picture model (Saiff chose Lite, 2 Dec) in the given frame ("1:1", "3:4")."""
    picture, _ = await generate_with(photo, piece, model=await chosen_model(), frame=frame)
    return picture


_lite_cache: dict[str, tuple[float, str | None]] = {}
LITE_CACHE_S = 24 * 3600


async def chosen_model() -> str:
    """AI_IMAGE_CHOICE "lite" (default) uses the key's Lite picture model when Google offers one;
    "standard" (or no Lite model) uses AI_IMAGE_MODEL."""
    if os.environ.get("AI_IMAGE_CHOICE", "lite").strip().lower() != "lite":
        return image_model()
    cached = _lite_cache.get("lite")
    if cached is None or time.time() - cached[0] > LITE_CACHE_S:
        cached = (time.time(), await lite_image_model())
        _lite_cache["lite"] = cached
    return cached[1] or image_model()


async def generate_with(
    photo: Path,
    piece: str | None = None,
    *,
    model: str | None = None,
    size: str | None = None,
    frame: str | None = None,
    feature: str = "catalogue_photo",
) -> tuple[bytes, int | None]:
    """(JPEG bytes, cost in millionths of a dollar) with a chosen picture model and size
    ("512" for half size; Google's default is 1K)."""
    model = model or image_model()
    with Image.open(photo) as source:
        payload = base64.b64encode(_jpeg(source, INPUT_PX)).decode("ascii")
    config: dict = {"responseModalities": ["TEXT", "IMAGE"]}
    image_config = {}
    if size:
        image_config["imageSize"] = size
    if frame:
        image_config["aspectRatio"] = frame
    if image_config:
        config["imageConfig"] = image_config
    settings = get_settings()
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
        try:
            response = await client.post(
                f"{GEMINI_NATIVE}/models/{model}:generateContent",
                headers={"x-goog-api-key": settings.ai_api_key or ""},
                json={
                    "contents": [
                        {
                            "role": "user",
                            "parts": [
                                {"inline_data": {"mime_type": "image/jpeg", "data": payload}},
                                {"text": prompt_for(piece)},
                            ],
                        }
                    ],
                    "generationConfig": config,
                },
            )
            response.raise_for_status()
        except httpx.HTTPError as e:
            raise CatalogueError(str(e)) from e
    data = response.json()
    tokens = ai_usage.tokens_from_gemini(data)
    await ai_usage.record(feature, model, tokens)
    cost = ai_usage.cost_micro_usd(model, *tokens) if tokens else None
    raw = picture_from_answer(data)
    try:
        with Image.open(io.BytesIO(raw)) as picture:
            return _jpeg(picture, 2048, 92), cost
    except Exception as e:
        raise CatalogueError("unreadable picture") from e


async def lite_image_model() -> str | None:
    """A cheaper "Lite" picture model this key can use, if Google offers one."""
    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=10.0)) as client:
            response = await client.get(
                f"{GEMINI_NATIVE}/models",
                headers={"x-goog-api-key": settings.ai_api_key or ""},
                params={"pageSize": 1000},
            )
            response.raise_for_status()
    except httpx.HTTPError:
        return None
    names = [
        str(m.get("name", "")).removeprefix("models/")
        for m in response.json().get("models") or []
        if isinstance(m, dict)
    ]
    lite = sorted(n for n in names if "image" in n and "lite" in n and n.startswith("gemini"))
    return lite[-1] if lite else None


# --- drafts --------------------------------------------------------------------------


def _drafts_dir(user_id: uuid.UUID) -> Path:
    path = ImageService().storage_path / str(user_id) / "drafts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def draft_path(user_id: uuid.UUID, item_id: uuid.UUID, draft_id: str) -> Path | None:
    try:
        draft = uuid.UUID(draft_id).hex
    except ValueError:
        return None
    return _drafts_dir(user_id) / f"{item_id.hex}_{draft}.jpg"


def save_draft(user_id: uuid.UUID, item_id: uuid.UUID, picture: bytes) -> tuple[str, str]:
    """(draft id, preview data URL). Old drafts of this user go first."""
    folder = _drafts_dir(user_id)
    now = time.time()
    for old in folder.glob("*.jpg"):
        if now - old.stat().st_mtime > DRAFT_TTL_SECONDS:
            old.unlink(missing_ok=True)
    draft_id = uuid.uuid4().hex
    path = draft_path(user_id, item_id, draft_id)
    path.write_bytes(picture)
    with Image.open(io.BytesIO(picture)) as image:
        preview = _jpeg(image, PREVIEW_PX, 85)
    return draft_id, "data:image/jpeg;base64," + base64.b64encode(preview).decode("ascii")
