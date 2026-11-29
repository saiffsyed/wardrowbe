"""Compare picture models: owner only, three drafts with their cost."""

from io import BytesIO
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_spend import AISpend
from app.models.family import Family
from app.models.item import ClothingItem, ItemStatus
from app.models.user import User
from app.services import catalogue_photo
from app.services.image_service import ImageService

ITEMS = "/api/v1/items"


def _jpeg() -> bytes:
    out = BytesIO()
    Image.new("RGB", (200, 300), (80, 80, 90)).save(out, format="JPEG")
    return out.getvalue()


@pytest.fixture(autouse=True)
async def _no_spend_yet(db_session: AsyncSession):
    await db_session.execute(delete(AISpend))
    await db_session.commit()


async def _item(db: AsyncSession, user: User) -> ClothingItem:
    paths = await ImageService().process_and_store(user.id, _jpeg(), "own.jpg")
    item = ClothingItem(
        id=uuid4(),
        user_id=user.id,
        image_path=paths["image_path"],
        type="jeans",
        status=ItemStatus.ready,
        tags={},
    )
    db.add(item)
    await db.commit()
    return item


def _ai_on():
    return (
        patch("app.api.picture_test.require_internal_ai"),
        patch.object(catalogue_photo, "available", return_value=True),
        patch.object(catalogue_photo, "image_model", return_value="gemini-3.1-flash-image-preview"),
    )


async def test_the_owner_gets_each_variant_with_its_cost(
    client: AsyncClient, db_session: AsyncSession, test_user: User, auth_headers, monkeypatch
):
    monkeypatch.setenv("AI_USD_EUR", "1")
    item = await _item(db_session, test_user)
    generate = AsyncMock(return_value=(_jpeg(), 67_000))
    a, b, c = _ai_on()
    with (
        a,
        b,
        c,
        patch.object(catalogue_photo, "generate_with", generate),
        patch.object(
            catalogue_photo, "lite_image_model", AsyncMock(return_value="gemini-x-flash-lite-image")
        ),
    ):
        response = await client.post(f"{ITEMS}/{item.id}/picture-test", headers=auth_headers)
    body = response.json()
    assert body["status"] == "ready"
    assert [v["variant"] for v in body["variants"]] == ["standard", "half", "lite"]
    assert all(v["draft_id"] and v["cost_eur"] == pytest.approx(0.067) for v in body["variants"])
    sizes = [call.kwargs["size"] for call in generate.await_args_list]
    assert sizes == [None, "512", None]


async def test_family_members_cannot_run_it(
    client: AsyncClient, db_session: AsyncSession, test_user: User, auth_headers
):
    item = await _item(db_session, test_user)
    family = Family(id=uuid4(), name="Home", invite_code=uuid4().hex[:10], created_by=test_user.id)
    db_session.add(family)
    await db_session.flush()
    test_user.family_id = family.id
    test_user.role = "member"
    await db_session.commit()
    response = await client.post(f"{ITEMS}/{item.id}/picture-test", headers=auth_headers)
    assert response.status_code == 403
