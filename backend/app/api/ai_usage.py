"""The "AI spend" screen (our fork): what each kind of AI request cost this month.

Only the household's owner sees it: the family admin, or a person not in a family.
"""

import os
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.database import DbSession
from app.models.ai_usage import AIUsage
from app.models.user import User
from app.services import ai_spend, ai_usage
from app.utils.auth import get_current_user

router = APIRouter(prefix="/ai", tags=["AI"])


def usd_to_eur() -> float:
    # Google bills in euros at its own rate; this is close enough to read the spend by.
    try:
        return float(os.environ.get("AI_USD_EUR", "0.86"))
    except ValueError:
        return 0.86


def is_owner(user: User) -> bool:
    return user.family_id is None or user.role == "admin"


class ModelUse(BaseModel):
    model: str
    calls: int
    input_tokens: int
    output_tokens: int
    cost_eur: float


class FeatureUse(BaseModel):
    feature: str
    calls: int
    cost_eur: float
    per_call_eur: float | None
    unpriced_calls: int
    models: list[ModelUse]


class UsageResponse(BaseModel):
    allowed: bool
    month: str | None = None
    months: list[str] = []
    limit_eur: float | None = None
    total_eur: float | None = None
    features: list[FeatureUse] = []


@router.get("/usage", response_model=UsageResponse)
async def usage(
    db: DbSession,
    current_user: Annotated[User, Depends(get_current_user)],
    month: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}$")] = None,
) -> UsageResponse:
    if not is_owner(current_user):
        return UsageResponse(allowed=False)
    months = sorted(
        set((await db.execute(select(AIUsage.month).distinct())).scalars().all()), reverse=True
    )
    current = month or ai_spend._this_month()
    if current not in months:
        months = sorted({*months, current}, reverse=True)
    rows = (await db.execute(select(AIUsage).where(AIUsage.month == current))).scalars().all()
    rate = usd_to_eur() / 1_000_000
    by_feature: dict[str, list[AIUsage]] = {}
    for row in rows:
        by_feature.setdefault(row.feature, []).append(row)
    features = []
    for feature, uses in by_feature.items():
        # A search line counts searches, not uses of the feature.
        calls = sum(u.calls for u in uses if u.model != ai_usage.SEARCH_MODEL)
        cost = sum(u.micro_usd for u in uses) * rate
        priced = calls - sum(u.unpriced_calls for u in uses)
        features.append(
            FeatureUse(
                feature=feature,
                calls=calls,
                cost_eur=round(cost, 4),
                per_call_eur=round(cost / priced, 5) if priced else None,
                unpriced_calls=sum(u.unpriced_calls for u in uses),
                models=[
                    ModelUse(
                        model=u.model,
                        calls=u.calls,
                        input_tokens=u.input_tokens,
                        output_tokens=u.output_tokens,
                        cost_eur=round(u.micro_usd * rate, 4),
                    )
                    for u in sorted(uses, key=lambda u: -u.micro_usd)
                ],
            )
        )
    features.sort(key=lambda f: -f.cost_eur)
    return UsageResponse(
        allowed=True,
        month=current,
        months=months,
        limit_eur=ai_spend.monthly_limit_cents() / 100,
        total_eur=round(sum(f.cost_eur for f in features), 4),
        features=features,
    )
