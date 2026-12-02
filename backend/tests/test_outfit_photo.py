"""An outfit photo becomes one item per piece, each with the whole photo kept beside it."""

from io import BytesIO
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import outfit_photo
from app.models.ai_spend import AISpend
from app.models.item import ClothingItem, ItemImage, ItemStatus
from app.models.user import User
from app.services import catalogue_photo
from app.services.image_service import ImageService

ITEMS = "/api/v1/items"


def _jpeg(colour=(120, 40, 50)) -> bytes:
    out = BytesIO()
    Image.new("RGB", (300, 600), colour).save(out, format="JPEG")
    return out.getvalue()


@pytest.fixture(autouse=True)
async def _no_spend_yet(db_session: AsyncSession):
    await db_session.execute(delete(AISpend))
    await db_session.commit()


async def _selfie(db: AsyncSession, user: User) -> ClothingItem:
    paths = await ImageService().process_and_store(user.id, _jpeg(), "selfie.jpg")
    item = ClothingItem(
        id=uuid4(),
        user_id=user.id,
        image_path=paths["image_path"],
        thumbnail_path=paths["thumbnail_path"],
        medium_path=paths["medium_path"],
        type="polo",
        name="Polo",
        status=ItemStatus.ready,
        tags={},
    )
    db.add(item)
    await db.commit()
    return item


PIECES = [
    {"left": 0.1, "top": 0.1, "width": 0.8, "height": 0.35, "type": "polo", "colors": ["maroon"]},
    {"left": 0.1, "top": 0.45, "width": 0.8, "height": 0.5, "type": "jeans", "colors": ["Grey"]},
]


async def test_each_piece_becomes_an_item_with_the_whole_photo_kept(
    client: AsyncClient, db_session: AsyncSession, test_user: User, auth_headers
):
    source = await _selfie(db_session, test_user)
    make = AsyncMock()
    with patch.object(outfit_photo, "make_catalogue_photos", make):
        response = await client.post(
            f"{ITEMS}/{source.id}/outfit-pieces",
            headers=auth_headers,
            json={"pieces": PIECES, "catalogue": False},
        )
    assert response.status_code == 201, response.text
    ids = response.json()["item_ids"]
    assert len(ids) == 2
    make.assert_not_called()

    items = (
        (await db_session.execute(select(ClothingItem).where(ClothingItem.id.in_(ids))))
        .scalars()
        .all()
    )
    assert sorted(i.type for i in items) == ["jeans", "polo"]
    assert {i.primary_color for i in items} == {"burgundy", "gray"}
    for item in items:
        extras = (
            (await db_session.execute(select(ItemImage).where(ItemImage.item_id == item.id)))
            .scalars()
            .all()
        )
        assert len(extras) == 1
        assert ImageService().get_image_path(extras[0].image_path).exists()
    await db_session.refresh(source)
    assert source.is_archived


async def test_catalogue_photos_replace_the_crops(db_session: AsyncSession, test_user: User):
    source = await _selfie(db_session, test_user)
    paths = await ImageService().process_and_store(test_user.id, _jpeg((10, 10, 10)), "crop.jpg")
    whole = await ImageService().process_and_store(test_user.id, _jpeg(), "worn.jpg")
    piece = ClothingItem(
        id=uuid4(),
        user_id=test_user.id,
        image_path=paths["image_path"],
        thumbnail_path=paths["thumbnail_path"],
        medium_path=paths["medium_path"],
        type="jeans",
        status=ItemStatus.ready,
        tags={},
    )
    db_session.add(piece)
    await db_session.flush()
    db_session.add(ItemImage(item_id=piece.id, image_path=whole["image_path"], position=0))
    await db_session.commit()
    generate = AsyncMock(return_value=_jpeg((200, 200, 200)))
    with patch.object(catalogue_photo, "generate", generate):
        await outfit_photo._one_catalogue_photo(db_session, test_user.id, piece.id)
    # Made from the whole photo, with the piece named.
    assert (
        generate.await_args.args[0].name == ImageService().get_image_path(whole["image_path"]).name
    )
    assert "jeans" in generate.await_args.args[1]
    await db_session.refresh(piece)
    assert piece.image_path != paths["image_path"]
    assert piece.tags["photo_sources"] == {piece.image_path: "catalogue"}
    kept = (
        (
            await db_session.execute(
                select(ItemImage.image_path).where(ItemImage.item_id == piece.id)
            )
        )
        .scalars()
        .all()
    )
    assert kept == [whole["image_path"]]
    assert not ImageService().get_image_path(paths["image_path"]).exists()
    assert source.id  # the selfie item is untouched by this step
