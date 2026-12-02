"""The AI spend log: prices, token counts and the owner's breakdown by feature."""

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_usage import AIUsage
from app.models.family import Family
from app.models.user import User
from app.services import ai_usage


@pytest.fixture(autouse=True)
async def _empty_log(db_session: AsyncSession):
    await db_session.execute(delete(AIUsage))
    await db_session.commit()


def test_flash_costs_its_introductory_price_until_the_new_year():
    assert ai_usage.cost_micro_usd("gemini-3.8-flash", 1000, 100, date(2026, 12, 1)) == 1125
    assert ai_usage.cost_micro_usd("models/gemini-3.8-flash", 1000, 100, date(2027, 1, 2)) == 2250
    assert ai_usage.cost_micro_usd("some-new-model", 1000, 100) is None


def test_prices_can_be_overridden(monkeypatch):
    monkeypatch.setenv("AI_PRICES", '{"some-new-model": [1, 2]}')
    assert ai_usage.cost_micro_usd("some-new-model", 1000, 100) == 1200


def test_token_counts_include_thinking():
    assert ai_usage.tokens_from_openai(
        {"usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 40}}
    ) == (10, 30)
    assert ai_usage.tokens_from_gemini(
        {
            "usageMetadata": {
                "promptTokenCount": 7,
                "candidatesTokenCount": 3,
                "thoughtsTokenCount": 4,
            }
        }
    ) == (7, 7)
    assert (
        ai_usage.searches_in_gemini(
            {"candidates": [{"groundingMetadata": {"webSearchQueries": ["a", "b"]}}]}
        )
        == 2
    )


def test_upstream_tasks_are_named_by_feature():
    assert ai_usage.feature_for_task("tags") == "tagging"
    assert ai_usage.feature_for_task("description") == "tagging"
    assert ai_usage.feature_for_task("label reading") == "labels"
    assert ai_usage.feature_for_task("something else") == "other"


async def test_the_owner_sees_the_month_by_feature(
    client: AsyncClient, db_session: AsyncSession, test_user: User, auth_headers, monkeypatch
):
    monkeypatch.setenv("AI_USD_EUR", "1")
    month = datetime.now(UTC).strftime("%Y-%m")
    db_session.add_all(
        [
            AIUsage(
                month=month,
                feature="labels",
                model="gemini-3.8-flash",
                calls=4,
                input_tokens=4000,
                output_tokens=400,
                micro_usd=4000,
                unpriced_calls=0,
            ),
            AIUsage(
                month=month,
                feature="catalogue_photo",
                model="gemini-3.1-flash-image-preview",
                calls=2,
                input_tokens=2000,
                output_tokens=2240,
                micro_usd=135_000,
                unpriced_calls=0,
            ),
        ]
    )
    await db_session.commit()
    body = (await client.get("/api/v1/ai/usage", headers=auth_headers)).json()
    assert body["allowed"] is True
    assert body["month"] == month
    assert [f["feature"] for f in body["features"]] == ["catalogue_photo", "labels"]
    assert body["features"][1]["calls"] == 4
    assert body["features"][1]["per_call_eur"] == pytest.approx(0.001)
    assert body["total_eur"] == pytest.approx(0.139)


async def test_other_family_members_do_not_see_it(
    client: AsyncClient, db_session: AsyncSession, test_user: User, auth_headers
):
    family = Family(id=uuid4(), name="Home", invite_code=uuid4().hex[:10], created_by=test_user.id)
    db_session.add(family)
    await db_session.flush()
    test_user.family_id = family.id
    test_user.role = "member"
    await db_session.commit()
    body = (await client.get("/api/v1/ai/usage", headers=auth_headers)).json()
    assert body == {
        "allowed": False,
        "month": None,
        "months": [],
        "limit_eur": None,
        "total_eur": None,
        "features": [],
    }


def test_searches_are_included_up_to_five_thousand_a_month():
    assert ai_usage.search_fee_micro_usd(0, 3) == 0
    assert ai_usage.search_fee_micro_usd(4_999, 2) == 14_000
    assert ai_usage.search_fee_micro_usd(6_000, 1) == 14_000


def test_a_lite_picture_model_is_priced_by_its_name():
    assert ai_usage.price_of("gemini-3.2-flash-lite-image-preview") == (0.25, 30.0)
