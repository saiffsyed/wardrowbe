"""An outfit photo becomes one item per piece (our fork).

When a newly added photo shows several garments (a mirror selfie: polo and jeans), the app finds
them with upstream's garment detection and offers to add each one. Every piece becomes its own
item: the crop of that piece as its photo, the whole photo kept beside it as the person's own
("Mine"), its kind and colours from the detection, in the same home. The original item is
archived, as upstream's Split photo does. With `catalogue`, a clean catalogue photo of each piece
is then made in the background and becomes its main photo (the crop is dropped, the whole photo
stays), within the monthly AI limit.
"""

import asyncio
import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

from app.api.split import SPLIT_ARCHIVE_REASON, GarmentBox, _start_tagging
from app.database import DbSession
from app.models.item import ClothingItem, ItemImage, ItemStatus
from app.models.user import User
from app.schemas.item import ItemCreate
from app.services import ai_spend, catalogue_photo
from app.services.image_service import ImageService
from app.services.item_service import ItemService
from app.services.photo_swap import replace_main_photo
from app.utils.auth import get_current_user
from app.utils.garment_vocabulary import normalize_color

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/items", tags=["Items"])

MAX_PIECES = 6
CROP_ROOM = 0.04


class Piece(GarmentBox):
    type: str = Field(max_length=50)
    colors: list[str] = Field(default_factory=list, max_length=6)


class OutfitPiecesRequest(BaseModel):
    pieces: list[Piece] = Field(min_length=1, max_length=MAX_PIECES)
    catalogue: bool = True


class OutfitPiecesResponse(BaseModel):
    source_id: UUID
    item_ids: list[UUID]
    catalogue: bool


def _item_data(piece: Piece) -> ItemCreate:
    colors = [c for c in (normalize_color(c) for c in piece.colors) if c]
    try:
        return ItemCreate(
            type=piece.type, colors=colors, primary_color=colors[0] if colors else None
        )
    except ValidationError:
        return ItemCreate(
            type="unknown", colors=colors, primary_color=colors[0] if colors else None
        )


@router.post(
    "/{item_id}/outfit-pieces",
    response_model=OutfitPiecesResponse,
    status_code=status.HTTP_201_CREATED,
)
async def outfit_pieces(
    item_id: UUID,
    body: OutfitPiecesRequest,
    db: DbSession,
    background: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
) -> OutfitPiecesResponse:
    item_service = ItemService(db)
    source = await item_service.get_by_id(item_id, current_user.id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    if source.is_archived:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Item is archived")

    images = ImageService()
    if not images.get_image_path(source.image_path).exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")
    whole_bytes = images.get_image_path(source.image_path).read_bytes()

    stored: list[dict[str, str]] = []
    created: list[ClothingItem] = []
    try:
        for piece in body.pieces:
            # A little room around the detected box, so sleeves and hems are not cut off.
            left, top = max(0.0, piece.left - CROP_ROOM), max(0.0, piece.top - CROP_ROOM)
            right = min(1.0, piece.left + piece.width + CROP_ROOM)
            bottom = min(1.0, piece.top + piece.height + CROP_ROOM)
            crop = await asyncio.to_thread(
                images.crop_to_jpeg, source.image_path, left, top, right - left, bottom - top
            )
            paths = await images.process_and_store(
                user_id=current_user.id, image_data=crop, original_filename="piece.jpg"
            )
            stored.append(paths)
            item = await item_service.create(
                user_id=current_user.id, item_data=_item_data(piece), image_paths=paths
            )
            item.home_id = source.home_id
            # The whole photo, how it looks worn, kept with every piece (each its own copy).
            whole = await images.process_and_store(
                user_id=current_user.id, image_data=whole_bytes, original_filename="worn.jpg"
            )
            stored.append(whole)
            db.add(
                ItemImage(
                    item_id=item.id,
                    image_path=whole["image_path"],
                    thumbnail_path=whole.get("thumbnail_path"),
                    medium_path=whole.get("medium_path"),
                    position=0,
                )
            )
            created.append(item)
        await item_service.archive(source, SPLIT_ARCHIVE_REASON)
        await db.commit()
    except ValueError as e:
        await db.rollback()
        for paths in stored:
            images.delete_images(paths)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    except Exception:
        await db.rollback()
        for paths in stored:
            images.delete_images(paths)
        raise

    await _start_tagging(db, item_service, images, created)
    ids = [item.id for item in created]
    if body.catalogue and catalogue_photo.available():
        background.add_task(make_catalogue_photos, current_user.id, ids)
    return OutfitPiecesResponse(source_id=source.id, item_ids=ids, catalogue=body.catalogue)


async def make_catalogue_photos(user_id: UUID, item_ids: list[UUID]) -> None:
    """One catalogue photo per piece, made from the whole photo with the piece named."""
    from app.database import async_session_maker

    for item_id in item_ids:
        try:
            async with async_session_maker() as db:
                await _one_catalogue_photo(db, user_id, item_id)
        except Exception as e:  # noqa: BLE001 - one failed piece must not stop the others
            logger.warning(f"Catalogue photo for piece {item_id} failed: {e}")


TAGGING_WAIT_S = 90
TAGGING_POLL_S = 3


async def _one_catalogue_photo(db, user_id: UUID, item_id: UUID) -> None:
    query = select(ClothingItem).where(ClothingItem.id == item_id, ClothingItem.user_id == user_id)
    item = await db.scalar(query)
    # Wait for the AI's tagging, which reads the crop and names the piece the picture is of.
    waited = 0
    while item is not None and item.status == ItemStatus.processing and waited < TAGGING_WAIT_S:
        await asyncio.sleep(TAGGING_POLL_S)
        waited += TAGGING_POLL_S
        db.expire_all()
        item = await db.scalar(query)
    if item is None or item.is_archived or item.status == ItemStatus.processing:
        return
    if not await ai_spend.can_spend(db, ai_spend.CATALOGUE_PHOTO_CENTS):
        return
    whole = await db.scalar(
        select(ItemImage).where(ItemImage.item_id == item.id).order_by(ItemImage.position)
    )
    images = ImageService()
    photo = images.get_image_path(whole.image_path if whole else item.image_path)
    if not photo.exists():
        return
    picture = await catalogue_photo.generate(
        photo, catalogue_photo.piece_of(item), catalogue_photo.frame_for(item)
    )
    await ai_spend.record(db, ai_spend.CATALOGUE_PHOTO_CENTS)
    crop = {
        "image_path": item.image_path,
        "thumbnail_path": item.thumbnail_path,
        "medium_path": item.medium_path,
    }
    await replace_main_photo(db, item, picture, filename="catalogue.jpg", source="catalogue")
    # The crop of the piece served until the catalogue photo came; the whole photo stays.
    moved = await db.scalar(
        select(ItemImage).where(
            ItemImage.item_id == item.id, ItemImage.image_path == crop["image_path"]
        )
    )
    if moved is not None:
        await db.delete(moved)
        images.delete_images(crop)
    await db.commit()
