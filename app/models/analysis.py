from datetime import datetime, timezone
from sqlalchemy import DateTime, Float, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class RiskAnalysis(Base):
    __tablename__ = "risk_analyses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    portfolio_name: Mapped[str] = mapped_column(String(120), nullable=False)
    total_value: Mapped[float] = mapped_column(Float, nullable=False)
    volatility_annual: Mapped[float] = mapped_column(Float, nullable=False)
    var_95_1d: Mapped[float] = mapped_column(Float, nullable=False)
    max_drawdown: Mapped[float] = mapped_column(Float, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False)
