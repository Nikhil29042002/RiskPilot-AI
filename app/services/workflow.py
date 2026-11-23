from time import perf_counter
from typing import Callable, TypedDict
from uuid import uuid4

from fastapi import HTTPException
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from app.schemas.risk import RiskMetrics, RiskRequest
from app.services.mcp_tools import call_tool, create_server
from app.services.policy import Passage


class WorkflowState(TypedDict, total=False):
    request: dict
    question: str
    portfolio: dict
    metrics: dict
    evidence: list[dict]
    compliance: dict
    alerts: list[dict]
    report: dict
    timings_ms: dict[str, float]


def build_workflow(
    analyze: Callable[[RiskRequest], RiskMetrics],
    search: Callable[[str], list[Passage]],
):
    server = create_server(analyze, search)

    def portfolio(state: WorkflowState):
        return {"portfolio": call_tool(server, "portfolio_information", {"portfolio": state["request"]})}

    def risk(state: WorkflowState):
        result = call_tool(server, "calculate_risk", {"portfolio": state["request"]})
        if result["validation_error"]:
            raise HTTPException(status_code=422, detail=result["validation_error"])
        return {"metrics": result["metrics"]}

    def research(state: WorkflowState):
        result = call_tool(server, "retrieve_policy", {"query": {"question": state["question"]}})
        return {"evidence": result["result"]}

    def compliance(state: WorkflowState):
        findings = state["metrics"]["breaches"]
        return {"compliance": {"violations": findings, "rules_checked": list(
            RiskRequest.model_validate(state["request"]).thresholds.model_dump(exclude_none=True)
        )}}

    def monitoring(state: WorkflowState):
        result = call_tool(server, "check_alerts", {"metrics": state["metrics"]})
        return {"alerts": result["result"]}

    def reporting(state: WorkflowState):
        count = len(state["alerts"])
        return {"report": {
            "summary": f"Analysis identified {count} configured threshold breach(es).",
            "sources": state.get("evidence", []),
        }}

    def timed(name, node):
        def run(state):
            start = perf_counter()
            updates = node(state)
            updates["timings_ms"] = {
                **state.get("timings_ms", {}),
                name: round((perf_counter() - start) * 1000, 3),
            }
            return updates
        return run

    graph = StateGraph(WorkflowState)
    for node in (portfolio, risk, research, compliance, monitoring, reporting):
        graph.add_node(node.__name__, timed(node.__name__, node))
    graph.add_edge(START, "portfolio")
    graph.add_edge("portfolio", "risk")
    graph.add_conditional_edges("risk", lambda state: bool(state.get("question")), {True: "research", False: "compliance"})
    graph.add_edge("research", "compliance")
    graph.add_edge("compliance", "monitoring")
    graph.add_edge("monitoring", "reporting")
    graph.add_edge("reporting", END)
    return graph.compile(checkpointer=InMemorySaver())


def run_workflow(graph, request: RiskRequest, question: str) -> dict:
    run_id = str(uuid4())
    result = graph.invoke(
        {"request": request.model_dump(mode="json"), "question": question},
        {"configurable": {"thread_id": run_id}, "recursion_limit": 10},
    )
    return {"run_id": run_id, **{key: value for key, value in result.items() if key not in {"request", "question"}}}
