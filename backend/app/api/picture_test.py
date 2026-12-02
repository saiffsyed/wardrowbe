"""Compare picture models (our fork, owner only): one item's catalogue photo made three ways.

Standard (the chosen picture model at Google's default size), half size ("512", cheaper) and a
"Lite" picture model when Google offers one, side by side with what each cost. Each is kept as a
catalogue draft, so "Use" and dropping work exactly as for the catalogue photo.
"""

import asyncio
import os
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.api.ai_usage import is_owner, usd_to_eur
from app.database import DbSession
from app.models.user import User
from app.services import ai_spend, catalogue_photo
from app.services.ai_service import AIDisabledError, require_internal_ai
from app.services.image_service import ImageService
from app.services.item_service import ItemService
from app.utils.auth import get_current_user
from app.utils.rate_limit import rate_limit_by_user

router = APIRouter(prefix="/items", tags=["Items"])

Variant = Literal["standard", "half", "lite"]


class PictureVariant(BaseModel):
    variant: Variant
    model: str
    status: Literal["ready", "failed"]
    draft_id: str | None = None
    preview: str | None = None
    cost_eur: float | None = None


class PictureTestResponse(BaseModel):
    status: Literal["ready", "ai_disabled", "over_limit"]
    variants: list[PictureVariant] = []


@router.post("/{item_id}/picture-test", response_model=PictureTestResponse)
async def picture_test(
    item_id: UUID,
    db: DbSession,
    current_user: Annotated[User, Depends(get_current_user)],
) -> PictureTestResponse:
    if not is_owner(current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner only")
    item = await ItemService(db).get_by_id(item_id, current_user.id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    try:
        require_internal_ai("vision")
    except AIDisabledError:
        return PictureTestResponse(status="ai_disabled")
    if not catalogue_photo.available():
        return PictureTestResponse(status="ai_disabled")
    if not await ai_spend.can_spend(db, 3 * ai_spend.CATALOGUE_PHOTO_CENTS):
        return PictureTestResponse(status="over_limit")
    await rate_limit_by_user(current_user.id, "picture-test", max_requests=3, window_seconds=60)

    photo = ImageService().get_image_path(item.image_path)
    if not photo.exists():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Item has no photo")
    piece = catalogue_photo.piece_of(item)
    frame = catalogue_photo.frame_for(item)
    standard = catalogue_photo.image_model()
    plans: list[tuple[Variant, str, str | None]] = [
        ("standard", standard, None),
        ("half", standard, os.environ.get("AI_IMAGE_HALF_SIZE", "512")),
    ]
    lite = await catalogue_photo.lite_image_model()
    if lite and lite != standard:
        plans.append(("lite", lite, None))

    async def make(variant: Variant, model: str, size: str | None) -> PictureVariant:
        try:
            picture, cost = await catalogue_photo.generate_with(
                photo, piece, model=model, size=size, frame=frame, feature="picture_test"
            )
        except catalogue_photo.CatalogueError:
            return PictureVariant(variant=variant, model=model, status="failed")
        draft_id, preview = catalogue_photo.save_draft(current_user.id, item.id, picture)
        return PictureVariant(
            variant=variant,
            model=model,
            status="ready",
            draft_id=draft_id,
            preview=preview,
            cost_eur=round(cost * usd_to_eur() / 1_000_000, 4) if cost is not None else None,
        )

    variants = await asyncio.gather(*(make(*plan) for plan in plans))
    made = sum(1 for v in variants if v.status == "ready")
    if made:
        await ai_spend.record(db, made * ai_spend.CATALOGUE_PHOTO_CENTS)
        await db.commit()
    return PictureTestResponse(status="ready", variants=list(variants))
