from pathlib import Path
import numpy as np
import pandas as pd

root = Path(__file__).resolve().parents[1]
data = root / "data"
data.mkdir(exist_ok=True)
portfolio = pd.DataFrame([
    {"ticker": "ALPHA", "quantity": 120, "price": 145.0, "sector": "Technology"},
    {"ticker": "BETA", "quantity": 180, "price": 82.0, "sector": "Financials"},
    {"ticker": "GAMMA", "quantity": 100, "price": 105.0, "sector": "Healthcare"},
    {"ticker": "DELTA", "quantity": 150, "price": 64.0, "sector": "Energy"},
])
portfolio.to_csv(data / "sample_portfolio.csv", index=False)
rng = np.random.default_rng(42)
dates = pd.bdate_range("2025-01-01", periods=260)
returns = rng.normal(loc=[0.0003, 0.00015, 0.0002, 0.0001], scale=[0.018, 0.013, 0.011, 0.022], size=(len(dates)-1, 4))
prices = np.vstack([np.full(4, 100.0), 100 * np.cumprod(1 + returns, axis=0)])
frame = pd.DataFrame(prices, columns=portfolio["ticker"].tolist())
frame.insert(0, "date", dates.strftime("%Y-%m-%d"))
frame.to_csv(data / "historical_prices.csv", index=False)
print("Generated synthetic portfolio and 260 days of synthetic price history")
