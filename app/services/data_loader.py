from pathlib import Path
import pandas as pd
from app.schemas.risk import Holding, PortfolioRequest

DATA_DIR = Path(__file__).resolve().parents[2] / "data"

def load_sample_portfolio() -> PortfolioRequest:
    frame = pd.read_csv(DATA_DIR / "sample_portfolio.csv")
    return PortfolioRequest(name="Synthetic Demo Portfolio", holdings=[Holding(**row) for row in frame.to_dict("records")])

def load_sample_prices() -> pd.DataFrame:
    frame = pd.read_csv(DATA_DIR / "historical_prices.csv", parse_dates=["date"])
    frame = frame.set_index("date").sort_index()
    return frame
