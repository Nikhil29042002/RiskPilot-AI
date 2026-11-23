import numpy as np
import pandas as pd
import pytest
from app.schemas.risk import Holding, PortfolioRequest
from app.services.risk_engine import calculate_risk

def test_constant_prices_zero_risk():
    p = PortfolioRequest(name="Flat", holdings=[Holding(ticker="AAA", quantity=2, price=50, sector="Tech")])
    dates = pd.date_range("2025-01-01", periods=60, freq="B")
    prices = pd.DataFrame({"AAA": np.full(60, 100.0)}, index=dates)
    r = calculate_risk(p, prices)
    assert r.total_value == 100
    assert r.allocation == {"AAA": 1.0}
    assert r.volatility_annual == 0
    assert r.var_95_1d == 0
    assert r.max_drawdown == 0

def test_missing_ticker_rejected():
    p = PortfolioRequest(holdings=[Holding(ticker="BAD", quantity=1, price=10, sector="Other")])
    with pytest.raises(ValueError, match="Missing historical prices"):
        calculate_risk(p, pd.DataFrame({"AAA": [100] * 40}))

def test_two_asset_allocation_and_hhi():
    p = PortfolioRequest(holdings=[Holding(ticker="AAA", quantity=1, price=75, sector="A"), Holding(ticker="BBB", quantity=1, price=25, sector="B")])
    prices = pd.DataFrame({"AAA": np.linspace(100, 120, 60), "BBB": np.linspace(100, 95, 60)})
    r = calculate_risk(p, prices)
    assert r.allocation == {"AAA": 0.75, "BBB": 0.25}
    assert r.concentration_hhi == 0.625
    assert r.observations == 59
