"""What each kind of AI request used and cost (our fork).

Every answer from Gemini says how many tokens it used. Each one is written down here by feature
and model, priced from the table below, for the "AI spend" screen and for comparing models.
Writing it down never gets in the way of the request itself: failures are logged and ignored.
"""

import asyncio
import json
import logging
import os
from datetime import UTC, date, datetime

from sqlalchemy.dialects.postgresql import insert

from app.models.ai_usage import AIUsage

logger = logging.getLogger(__name__)

# Dollars per million tokens (input, output). From price-comparison sites in Nov 2026 (Google's own
# page is the authority; AI_PRICES in .env can override, e.g. {"gemini-3.8-flash": [0.75, 3.75]}).
# A row with a start date applies from that day on; the first matching row wins.
_PRICES: dict[str, list[tuple[date | None, float, float]]] = {
    # Introductory price until the end of 2026, then the list price.
    "gemini-3.8-flash": [(date(2027, 1, 1), 1.50, 7.50), (None, 0.75, 3.75)],
    "gemini-3.5-flash-lite": [(None, 0.30, 2.50)],
    "gemini-2.5-flash": [(None, 0.30, 2.50)],
    "gemini-2.5-flash-lite": [(None, 0.10, 0.40)],
    # Nano Banana 2: a picture is about 1,120 output tokens, about $0.067.
    "gemini-3.1-flash-image-preview": [(None, 0.50, 60.0)],
    "gemini-3-pro-image-preview": [(None, 2.00, 120.0)],
}
# Models not in the list above, priced by a part of their name (first match wins).
_PRICE_PATTERNS: list[tuple[str, float, float]] = [
    # "Lite" picture model: about $0.034 a picture (Nov 2026 comparison sites).
    ("flash-lite-image", 0.25, 30.0),
]
# Google Search behind "Find online": on the paid plan the first 5,000 searches a month (shared by
# all Gemini 3 models of the project) are included, then $14 per 1,000.
SEARCH_QUERY_MICRO_USD = 14_000
SEARCH_FREE_PER_MONTH = 5_000
SEARCH_MODEL = "google-search"

# Which feature an upstream AI call belongs to, by the name it is made under.
_TASK_FEATURES = {
    "tags": "tagging",
    "description": "tagging",
    "label reading": "labels",
    "garment detection": "split",
}
FEATURES = (
    "tagging",
    "labels",
    "find_online",
    "catalogue_photo",
    "picture_test",
    "suggestions",
    "split",
    "other",
)


def _overrides() -> dict[str, tuple[float, float]]:
    raw = os.environ.get("AI_PRICES")
    if not raw:
        return {}
    try:
        return {str(k): (float(v[0]), float(v[1])) for k, v in json.loads(raw).items()}
    except (ValueError, TypeError, IndexError, AttributeError):
        logger.warning("AI_PRICES is not valid JSON of model -> [input, output]; ignored")
        return {}


def _plain(model: str) -> str:
    return model.removeprefix("models/").strip()


def price_of(model: str, on: date | None = None) -> tuple[float, float] | None:
    name = _plain(model)
    override = _overrides().get(name)
    if override:
        return override
    on = on or datetime.now(UTC).date()
    for start, per_in, per_out in _PRICES.get(name, []):
        if start is None or on >= start:
            return per_in, per_out
    for part, per_in, per_out in _PRICE_PATTERNS:
        if part in name:
            return per_in, per_out
    return None


def search_fee_micro_usd(before: int, searches: int) -> int:
    """What `searches` more searches cost when `before` were already run this month."""
    over_after = max(0, before + searches - SEARCH_FREE_PER_MONTH)
    over_before = max(0, before - SEARCH_FREE_PER_MONTH)
    return (over_after - over_before) * SEARCH_QUERY_MICRO_USD


def cost_micro_usd(
    model: str, input_tokens: int, output_tokens: int, on: date | None = None
) -> int | None:
    price = price_of(model, on)
    if price is None:
        return None
    return round(input_tokens * price[0] + output_tokens * price[1])


def feature_for_task(task_name: str) -> str:
    return _TASK_FEATURES.get(task_name, "other")


def tokens_from_openai(data: dict) -> tuple[int, int] | None:
    usage = data.get("usage") if isinstance(data, dict) else None
    if not isinstance(usage, dict):
        return None
    prompt = int(usage.get("prompt_tokens") or 0)
    total = int(usage.get("total_tokens") or 0)
    completion = int(usage.get("completion_tokens") or 0)
    # Thinking is billed as output; some answers count it only in the total.
    return prompt, max(completion, total - prompt)


def tokens_from_gemini(data: dict) -> tuple[int, int] | None:
    usage = data.get("usageMetadata") if isinstance(data, dict) else None
    if not isinstance(usage, dict):
        return None
    prompt = int(usage.get("promptTokenCount") or 0)
    output = int(usage.get("candidatesTokenCount") or 0) + int(usage.get("thoughtsTokenCount") or 0)
    return prompt, output


def searches_in_gemini(data: dict) -> int:
    count = 0
    for candidate in (data.get("candidates") or []) if isinstance(data, dict) else []:
        meta = candidate.get("groundingMetadata") if isinstance(candidate, dict) else None
        if isinstance(meta, dict):
            count += len(meta.get("webSearchQueries") or [])
    return count


async def record(
    feature: str,
    model: str,
    tokens: tuple[int, int] | None,
    *,
    searches: int = 0,
) -> None:
    if os.environ.get("AI_USAGE_LOG", "true").lower() in ("0", "false", "no"):
        return
    try:
        await asyncio.wait_for(_write(feature, model, tokens, searches), timeout=5)
    except Exception as e:  # noqa: BLE001 - writing this down must never break the request
        logger.warning(f"Could not record AI usage for {feature}: {e}")


def _upsert(values: dict):
    statement = insert(AIUsage).values(**values)
    return statement.on_conflict_do_update(
        index_elements=[AIUsage.month, AIUsage.feature, AIUsage.model],
        set_={
            key: getattr(AIUsage, key) + statement.excluded[key]
            for key in ("calls", "input_tokens", "output_tokens", "micro_usd", "unpriced_calls")
        },
    )


async def _write(feature: str, model: str, tokens: tuple[int, int] | None, searches: int) -> None:
    from sqlalchemy import func, select

    from app.database import async_session_maker

    month = datetime.now(UTC).strftime("%Y-%m")
    feature = feature if feature in FEATURES else "other"
    input_tokens, output_tokens = tokens or (0, 0)
    cost = cost_micro_usd(model, input_tokens, output_tokens)
    async with async_session_maker() as session:
        await session.execute(
            _upsert(
                {
                    "month": month,
                    "feature": feature,
                    "model": _plain(model)[:100] or "unknown",
                    "calls": 1,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "micro_usd": cost or 0,
                    "unpriced_calls": 0 if cost is not None else 1,
                }
            )
        )
        if searches:
            # The searches are their own line, counted for the month across every feature.
            before = await session.scalar(
                select(func.coalesce(func.sum(AIUsage.calls), 0)).where(
                    AIUsage.month == month, AIUsage.model == SEARCH_MODEL
                )
            )
            await session.execute(
                _upsert(
                    {
                        "month": month,
                        "feature": feature,
                        "model": SEARCH_MODEL,
                        "calls": searches,
                        "input_tokens": 0,
                        "output_tokens": 0,
                        "micro_usd": search_fee_micro_usd(int(before or 0), searches),
                        "unpriced_calls": 0,
                    }
                )
            )
        await session.commit()
