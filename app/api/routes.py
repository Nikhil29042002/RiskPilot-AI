import logging
from typing import Literal
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.api.auth import authorize
from app.db.session import get_db
from app.models.analysis import RiskAnalysis
from app.models.portfolio import Portfolio
from app.schemas.risk import AnalysisSaved, Explanation, PortfolioRequest, RiskMetrics, RiskRequest
from app.services.data_loader import load_sample_portfolio, load_sample_prices
from app.services.risk_engine import calculate_risk

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["RiskPilot"])

@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/ready")
def readiness(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ready"}

@router.get("/portfolio/sample", response_model=PortfolioRequest)
def sample_portfolio():
    return load_sample_portfolio()


@router.post("/portfolios", status_code=201, dependencies=[Depends(authorize)])
def create_portfolio(portfolio: PortfolioRequest, db: Session = Depends(get_db)):
    record = Portfolio(name=portfolio.name, holdings=portfolio.model_dump()["holdings"])
    db.add(record)
    db.flush()
    result = {"id": record.id, **portfolio.model_dump()}
    db.commit()
    return result


@router.get("/portfolios", dependencies=[Depends(authorize)])
def list_portfolios(db: Session = Depends(get_db)):
    records = db.scalars(select(Portfolio).order_by(Portfolio.id.desc()).limit(100))
    return [{"id": record.id, "name": record.name, "holdings": record.holdings} for record in records]


@router.get("/portfolios/{portfolio_id}", dependencies=[Depends(authorize)])
def get_portfolio(portfolio_id: int, db: Session = Depends(get_db)):
    record = db.get(Portfolio, portfolio_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Portfolio not found")
    return {"id": record.id, "name": record.name, "holdings": record.holdings}

def run_analysis(portfolio: RiskRequest) -> RiskMetrics:
    try:
        history = portfolio.history
        if history is None:
            prices = load_sample_prices()
        else:
            dates = pd.to_datetime(history.dates)
            prices = pd.DataFrame(history.prices, index=dates)
            prices.columns = prices.columns.str.upper()
        metrics = calculate_risk(portfolio, prices, scenarios=portfolio.scenarios, thresholds=portfolio.thresholds)
        if history is None:
            metrics.assumptions.insert(0, "Historical prices come from the synthetic demonstration dataset.")
        return metrics
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@router.post("/risk/analyze", response_model=RiskMetrics, dependencies=[Depends(authorize)])
def analyze(portfolio: RiskRequest):
    return run_analysis(portfolio)

@router.post("/risk/analyze-and-save", response_model=AnalysisSaved, dependencies=[Depends(authorize)])
def analyze_and_save(portfolio: RiskRequest, db: Session = Depends(get_db)):
    metrics = run_analysis(portfolio)
    record = RiskAnalysis(
        portfolio_name=metrics.portfolio_name,
        total_value=metrics.total_value,
        volatility_annual=metrics.volatility_annual,
        var_95_1d=metrics.var_95_1d,
        max_drawdown=metrics.max_drawdown,
        details=metrics.model_dump(),
    )
    try:
        db.add(record)
        db.flush()
        analysis_id = record.id
        db.commit()
    except Exception:
        db.rollback()
        logger.error("Database write failed")
        raise HTTPException(status_code=503, detail="Database unavailable")
    return AnalysisSaved(id=analysis_id, metrics=metrics)

@router.get("/risk/analyses/{analysis_id}", response_model=RiskMetrics, dependencies=[Depends(authorize)])
def get_analysis(analysis_id: int, db: Session = Depends(get_db)):
    try:
        record = db.get(RiskAnalysis, analysis_id)
    except Exception:
        logger.error("Database read failed")
        raise HTTPException(status_code=503, detail="Database unavailable")
    if record is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return RiskMetrics.model_validate(record.details)


@router.get("/risk/analyses", dependencies=[Depends(authorize)])
def list_analyses(db: Session = Depends(get_db)):
    records = db.execute(
        select(RiskAnalysis.id, RiskAnalysis.portfolio_name, RiskAnalysis.created_at)
        .order_by(RiskAnalysis.id.desc()).limit(100)
    )
    return [dict(record._mapping) for record in records]

@router.post("/risk/explain", response_model=Explanation, dependencies=[Depends(authorize)])
def explain(metrics: RiskMetrics, prompt_version: Literal["v1", "v2"] = "v2"):
    try:
        from app.services.llm import explain_risk
        return explain_risk(metrics, prompt_version)
    except Exception:
        logger.error("Groq explanation failed")
        raise HTTPException(status_code=502, detail="AI explanation unavailable")
