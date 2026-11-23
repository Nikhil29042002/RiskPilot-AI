from io import BytesIO
import sys

import anyio
from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pypdf import PdfReader

from app.api import workflow
from app.main import app
from app.core.config import Settings
from app.services.mcp_tools import call_tool, create_server
from app.services.policy import Passage
import pytest


def test_workflow_routes_research_and_preserves_evidence(monkeypatch):
    passage = Passage(document_id=1, document="policy.pdf", page=4, chunk=1, text="Monitor drawdown.")
    monkeypatch.setattr(workflow, "search_policies", lambda question, db: [passage])
    with TestClient(app) as client:
        portfolio = client.get("/api/v1/portfolio/sample").json()
        response = client.post("/api/v1/workflows/risk", json={
            **portfolio, "question": "What should we monitor?", "thresholds": {"concentration_hhi": 0.01},
        })
        assert response.status_code == 200, response.text
        result = response.json()
        assert len(result["timings_ms"]) == 6
        assert result["report"]["sources"] == [passage.model_dump()]
        assert result["alerts"] == result["metrics"]["breaches"]
        assert len(result["alerts"]) == 1
        skipped = client.post("/api/v1/workflows/risk", json=portfolio).json()
        assert "research" not in skipped["timings_ms"]
        assert skipped["report"]["sources"] == []


def test_mcp_validates_tool_arguments():
    server = create_server(None, None)
    with pytest.raises(RuntimeError, match="portfolio_information"):
        call_tool(server, "portfolio_information", {"portfolio": {"holdings": []}})


def test_mcp_stdio_entry_point():
    async def exchange():
        parameters = StdioServerParameters(command=sys.executable, args=["-m", "app.services.mcp_tools"])
        with anyio.fail_after(30):
            async with stdio_client(parameters) as (incoming, outgoing):
                async with ClientSession(incoming, outgoing) as session:
                    await session.initialize()
                    tools = await session.list_tools()
        return {tool.name for tool in tools.tools}

    assert anyio.run(exchange) == {"portfolio_information", "calculate_risk", "retrieve_policy", "check_alerts"}


def test_approval_requires_two_credentials(monkeypatch):
    from app.api import auth

    settings = Settings(approval_key="demo-review", api_key="demo-api")
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    monkeypatch.setattr(workflow, "get_settings", lambda: settings)
    with TestClient(app) as client:
        portfolio = client.get("/api/v1/portfolio/sample").json()
        endpoint = "/api/v1/workflows/risk"
        assert client.post(endpoint, json=portfolio).status_code == 401
        headers = {"X-API-Key": "demo-api"}
        run = client.post(endpoint, json=portfolio, headers=headers).json()
        assert run["approval_status"] == "pending"
        approve = f"/api/v1/workflows/{run['run_id']}/approve"
        report = f"/api/v1/workflows/{run['run_id']}/report"
        assert client.get(report, headers=headers).status_code == 409
        assert client.post(approve, headers=headers).status_code == 403
        headers["X-Approval-Key"] = "demo-review"
        assert client.post(approve, headers=headers).json()["approval_status"] == "approved"
        assert client.post(approve, headers=headers).status_code == 200
        pdf = client.get(report, headers=headers)
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF-")
        extracted = " ".join(page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages)
        assert "Synthetic Demo Portfolio" in extracted
        assert "Historical 99% one-day VaR" in extracted
        audit = client.get(f"/api/v1/workflows/{run['run_id']}/audit", headers=headers).json()
        assert [event["action"] for event in audit] == ["workflow_completed", "report_approved"]
        persisted = client.get(f"/api/v1/workflows/{run['run_id']}", headers=headers).json()
        assert persisted["approval_status"] == "approved"
        assert persisted["metrics"] == run["metrics"]
