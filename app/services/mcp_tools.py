from collections.abc import Callable

import anyio
from fastapi import HTTPException
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session
from pydantic import BaseModel

from app.schemas.risk import PortfolioRequest, RiskMetrics, RiskRequest, ThresholdBreach
from app.services.policy import Passage, PolicyQuestion


class PortfolioSummary(BaseModel):
    name: str
    holdings: int


class RiskToolResult(BaseModel):
    metrics: RiskMetrics | None = None
    validation_error: str | None = None


def create_server(
    analyze: Callable[[RiskRequest], RiskMetrics],
    search: Callable[[str], list[Passage]],
) -> FastMCP:
    server = FastMCP("RiskPilot")

    @server.tool()
    def portfolio_information(portfolio: PortfolioRequest) -> PortfolioSummary:
        """Summarize submitted holdings."""
        return PortfolioSummary(name=portfolio.name, holdings=len(portfolio.holdings))

    @server.tool()
    def calculate_risk(portfolio: RiskRequest) -> RiskToolResult:
        """Compute risk from submitted holdings and historical prices."""
        try:
            return RiskToolResult(metrics=analyze(portfolio))
        except HTTPException as exc:
            if exc.status_code != 422:
                raise
            return RiskToolResult(validation_error=str(exc.detail))

    @server.tool()
    def retrieve_policy(query: PolicyQuestion) -> list[Passage]:
        """Search uploaded policies and return passages with source metadata."""
        return search(query.question)

    @server.tool()
    def check_alerts(metrics: RiskMetrics) -> list[ThresholdBreach]:
        """Get the configured threshold breaches in an analysis."""
        return metrics.breaches

    return server


def call_tool(server: FastMCP, name: str, arguments: dict) -> dict:
    async def invoke():
        async with create_connected_server_and_client_session(server) as client:
            return await client.call_tool(name, arguments)

    result = anyio.run(invoke)
    if result.isError or result.structuredContent is None:
        raise RuntimeError(f"MCP tool failed: {name}")
    return result.structuredContent


if __name__ == "__main__":
    from app.api.policy import search_policies
    from app.api.routes import run_analysis
    from app.db.session import SessionLocal

    def search(question):
        with SessionLocal() as db:
            return search_policies(question, db)

    create_server(run_analysis, search).run(transport="stdio")
