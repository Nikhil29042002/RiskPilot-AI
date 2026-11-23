from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.main import app

client = TestClient(app)

def test_health():
    assert client.get("/api/v1/health").json() == {"status": "ok"}

def test_sample_portfolio():
    result = client.get("/api/v1/portfolio/sample")
    assert result.status_code == 200
    assert len(result.json()["holdings"]) >= 2

def test_risk_analyze():
    portfolio = client.get("/api/v1/portfolio/sample").json()
    response = client.post("/api/v1/risk/analyze", json=portfolio)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total_value"] > 0
    assert 0 <= payload["concentration_hhi"] <= 1
    assert payload["observations"] >= 30

def test_bad_input():
    response = client.post("/api/v1/risk/analyze", json={"name": "Bad", "holdings": []})
    assert response.status_code == 422


def test_portfolio_management_and_readiness():
    with TestClient(app) as db_client:
        assert db_client.get("/api/v1/ready").json() == {"status": "ready"}
        sample = db_client.get("/api/v1/portfolio/sample").json()
        created = db_client.post("/api/v1/portfolios", json=sample)
        assert created.status_code == 201, created.text
        portfolio = created.json()
        assert db_client.get(f"/api/v1/portfolios/{portfolio['id']}").json() == portfolio
        assert portfolio in db_client.get("/api/v1/portfolios").json()


def test_database_save_rolls_back_and_can_be_retried(monkeypatch):
    def fail_commit(session):
        raise OperationalError("COMMIT", None, RuntimeError("synthetic failure"))

    with TestClient(app) as db_client:
        sample = db_client.get("/api/v1/portfolio/sample").json()
        before = db_client.get("/api/v1/risk/analyses").json()
        with monkeypatch.context() as patch:
            patch.setattr(Session, "commit", fail_commit)
            failed = db_client.post("/api/v1/risk/analyze-and-save", json=sample)
        assert failed.status_code == 503
        assert failed.json() == {"detail": "Database unavailable"}
        assert db_client.get("/api/v1/risk/analyses").json() == before
        retry = db_client.post("/api/v1/risk/analyze-and-save", json=sample)
        assert retry.status_code == 200


def test_custom_history_stress_threshold_and_persistence():
    from datetime import date, timedelta

    start = date(2025, 1, 1)
    payload = {
        "holdings": [{"ticker": "AAA", "quantity": 2, "price": 50, "sector": "Tech"}],
        "history": {
            "dates": [(start + timedelta(days=i)).isoformat() for i in range(31)],
            "prices": {"aaa": [100] * 30 + [80]},
        },
        "scenarios": [{"name": "Single asset shock", "shocks": {"aaa": -0.25}}],
        "thresholds": {"max_drawdown": 0.1},
    }
    with TestClient(app) as db_client:
        response = db_client.post("/api/v1/risk/analyze-and-save", json=payload)
        assert response.status_code == 200, response.text
        saved = response.json()
        metrics = saved["metrics"]
        assert metrics["var_95_1d"] == 0
        assert metrics["var_99_1d"] == 14.2
        assert metrics["expected_shortfall_99_1d"] == 20
        assert metrics["max_drawdown"] == -0.2
        assert metrics["breaches"] == [{"metric": "max_drawdown", "observed": 0.2, "limit": 0.1}]
        assert metrics["stress_results"][0]["change_value"] == -25
        assert len(metrics["daily_returns"]) == 30
        assert db_client.get(f"/api/v1/risk/analyses/{saved['id']}").json() == metrics

        payload["history"]["dates"][1] = payload["history"]["dates"][0]
        assert db_client.post("/api/v1/risk/analyze", json=payload).status_code == 422
