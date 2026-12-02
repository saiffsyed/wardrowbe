"""What each kind of AI request used and cost (our fork), for the "AI spend" screen."""

from sqlalchemy import BigInteger, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AIUsage(Base):
    """One row per month, feature ("labels", "tagging", ...) and model, for the whole household
    (one Google bill). Cost is kept in millionths of a US dollar, as Google prices it."""

    __tablename__ = "ai_usage"

    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    feature: Mapped[str] = mapped_column(String(32), primary_key=True)
    model: Mapped[str] = mapped_column(String(100), primary_key=True)
    calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    input_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    micro_usd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # Calls whose model has no known price (shown as "price unknown").
    unpriced_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
