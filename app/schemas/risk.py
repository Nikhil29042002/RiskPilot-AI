from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

class Holding(BaseModel):
    ticker: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9._-]+$")
    quantity: FiniteFloat = Field(gt=0)
    price: FiniteFloat = Field(gt=0)
    sector: str = Field(min_length=1, max_length=80)

class PortfolioRequest(BaseModel):
    name: str = Field(default="Demo Portfolio", min_length=1, max_length=120)
    holdings: list[Holding] = Field(min_length=1, max_length=100)

class PriceHistory(BaseModel):
    dates: list[date] = Field(min_length=31, max_length=10000)
    prices: dict[str, list[FiniteFloat]] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_lengths(self):
        if any(len(series) != len(self.dates) for series in self.prices.values()):
            raise ValueError("Each price series must match the number of dates")
        return self

class StressScenario(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    shocks: dict[str, FiniteFloat] = Field(min_length=1, max_length=100)

class RiskThresholds(BaseModel):
    volatility_annual: FiniteFloat | None = Field(default=None, ge=0)
    var_95_1d_pct: FiniteFloat | None = Field(default=None, ge=0)
    var_99_1d_pct: FiniteFloat | None = Field(default=None, ge=0)
    max_drawdown: FiniteFloat | None = Field(default=None, ge=0, le=1)
    concentration_hhi: FiniteFloat | None = Field(default=None, ge=0, le=1)

class RiskRequest(PortfolioRequest):
    history: PriceHistory | None = None
    scenarios: list[StressScenario] = Field(default_factory=list, max_length=20)
    thresholds: RiskThresholds = Field(default_factory=RiskThresholds)

class StressResult(BaseModel):
    name: str
    change_pct: float
    change_value: float

class ThresholdBreach(BaseModel):
    metric: Literal["volatility_annual", "var_95_1d_pct", "var_99_1d_pct", "max_drawdown", "concentration_hhi"]
    observed: float
    limit: float

class RiskMetrics(BaseModel):
    portfolio_name: str
    total_value: float
    allocation: dict[str, float]
    sector_exposure: dict[str, float]
    concentration_hhi: float
    volatility_annual: float
    var_95_1d: float
    var_95_1d_pct: float
    max_drawdown: float
    observations: int
    assumptions: list[str]
    var_99_1d: float | None = None
    var_99_1d_pct: float | None = None
    expected_shortfall_95_1d: float | None = None
    expected_shortfall_95_1d_pct: float | None = None
    expected_shortfall_99_1d: float | None = None
    expected_shortfall_99_1d_pct: float | None = None
    daily_returns: list[float] = Field(default_factory=list)
    rolling_volatility: list[float | None] = Field(default_factory=list)
    drawdowns: list[float] = Field(default_factory=list)
    dates: list[str] = Field(default_factory=list)
    stress_results: list[StressResult] = Field(default_factory=list)
    breaches: list[ThresholdBreach] = Field(default_factory=list)

class AnalysisSaved(BaseModel):
    id: int
    metrics: RiskMetrics

class Explanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(description="Plain-language explanation of provided metrics")
    risk_factors: list[str] = Field(description="Risks supported by the provided data")
    limitations: list[str] = Field(description="Methodology limitations and data gaps")
