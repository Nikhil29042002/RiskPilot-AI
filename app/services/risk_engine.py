from collections.abc import Sequence

import numpy as np
import pandas as pd
from app.schemas.risk import PortfolioRequest, RiskMetrics, RiskThresholds, StressScenario, ThresholdBreach

TRADING_DAYS = 252

def calculate_risk(
    portfolio: PortfolioRequest,
    prices: pd.DataFrame,
    *,
    scenarios: Sequence[StressScenario] = (),
    thresholds: RiskThresholds | None = None,
) -> RiskMetrics:
    """Long-only, constant-weight return model using snapshot values; simple daily returns."""
    holdings = portfolio.holdings
    tickers = [h.ticker.upper() for h in holdings]
    if len(tickers) != len(set(tickers)):
        raise ValueError("Duplicate ticker symbols are not allowed")
    if not set(tickers).issubset(prices.columns):
        missing = sorted(set(tickers) - set(prices.columns))
        raise ValueError(f"Missing historical prices for: {', '.join(missing)}")
    if prices.index.has_duplicates or not prices.index.is_monotonic_increasing:
        raise ValueError("Historical price dates must be unique and in ascending order")
    if prices.columns.has_duplicates:
        raise ValueError("Historical price tickers must be unique")
    selected = prices[tickers].apply(pd.to_numeric, errors="coerce")
    if len(selected) < 31 or selected.isna().any().any():
        raise ValueError("At least 31 complete historical price rows are required")
    if not np.isfinite(selected.to_numpy()).all() or (selected <= 0).any().any():
        raise ValueError("Historical prices must be positive and finite")
    values = np.array([h.quantity * h.price for h in holdings], dtype=float)
    total = float(values.sum())
    if not np.isfinite(total) or total <= 0:
        raise ValueError("Portfolio value must be positive and finite")
    weights = values / total
    daily_asset_returns = selected.pct_change(fill_method=None).iloc[1:]
    daily_portfolio_returns = daily_asset_returns.to_numpy() @ weights
    if len(daily_portfolio_returns) < 30:
        raise ValueError("At least 30 daily returns are required")
    volatility = float(np.std(daily_portfolio_returns, ddof=1) * np.sqrt(TRADING_DAYS))
    rolling = pd.Series(daily_portfolio_returns).rolling(20).std() * np.sqrt(TRADING_DAYS)
    tail_metrics = {}
    for confidence, quantile in ((95, 0.05), (99, 0.01)):
        cutoff = np.quantile(daily_portfolio_returns, quantile)
        tail = daily_portfolio_returns[daily_portfolio_returns <= cutoff]
        for metric, loss in (("var", -cutoff), ("expected_shortfall", -tail.mean())):
            fraction = float(max(0, loss))
            tail_metrics[f"{metric}_{confidence}_1d"] = round(total * fraction, 2)
            tail_metrics[f"{metric}_{confidence}_1d_pct"] = round(fraction, 6)
    equity = np.cumprod(np.r_[1.0, 1.0 + daily_portfolio_returns])
    drawdown = equity / np.maximum.accumulate(equity) - 1.0
    allocations = {ticker: round(float(w), 6) for ticker, w in zip(tickers, weights)}
    sector_exposure: dict[str, float] = {}
    for holding, weight in zip(holdings, weights):
        sector_exposure[holding.sector] = sector_exposure.get(holding.sector, 0.0) + float(weight)
    if not np.isfinite(equity).all() or not np.isfinite(volatility) or not np.isfinite(list(tail_metrics.values())).all():
        raise ValueError("Historical price changes exceed supported numerical range")
    stress_results = []
    for scenario in scenarios:
        shocks = {ticker.upper(): shock for ticker, shock in scenario.shocks.items()}
        if len(shocks) != len(scenario.shocks) or set(shocks) - set(tickers) or any(shock < -1 for shock in shocks.values()):
            raise ValueError("Stress shocks require unique held ticker symbols and returns of at least -1")
        change_pct = sum(float(weight) * shocks.get(ticker, 0) for ticker, weight in zip(tickers, weights))
        change_value = total * change_pct
        if not np.isfinite(change_value):
            raise ValueError("Stress result exceeds supported numerical range")
        stress_results.append(dict(name=scenario.name, change_pct=round(change_pct, 6), change_value=round(change_value, 2)))
    metrics = RiskMetrics(
        portfolio_name=portfolio.name,
        total_value=round(total, 2),
        allocation=allocations,
        sector_exposure={k: round(v, 6) for k, v in sector_exposure.items()},
        concentration_hhi=round(float(np.sum(weights ** 2)), 6),
        volatility_annual=round(volatility, 6),
        max_drawdown=round(float(drawdown.min()), 6),
        observations=len(daily_portfolio_returns),
        assumptions=[
            "Long-only positions; snapshot market values determine constant weights.",
            "Daily simple returns; 252 trading days for annualization.",
            "One-day historical VaR uses linear quantiles. Expected shortfall averages returns at or below each cutoff. Losses are floored at zero.",
            "Maximum drawdown uses the fixed-weight daily return series; no fees or cash flows.",
        ],
        daily_returns=daily_portfolio_returns.tolist(),
        rolling_volatility=[float(value) if np.isfinite(value) else None for value in rolling],
        drawdowns=drawdown[1:].tolist(),
        dates=[str(date.date()) if isinstance(date, pd.Timestamp) else str(date) for date in daily_asset_returns.index],
        stress_results=stress_results,
        **tail_metrics,
    )
    for metric, limit in (thresholds or RiskThresholds()).model_dump(exclude_none=True).items():
        observed = abs(getattr(metrics, metric))
        if observed > limit:
            metrics.breaches.append(ThresholdBreach(metric=metric, observed=observed, limit=limit))
    return metrics
