import argparse
import json
from math import isclose
from pathlib import Path
from time import perf_counter

import pandas as pd

from app.schemas.risk import Holding, PortfolioRequest, RiskThresholds, StressScenario
from app.services.risk_engine import calculate_risk


def cases():
    return json.loads(Path(__file__).with_name("risk_cases.json").read_text(encoding="utf-8"))


def evaluate_case(case):
    weight, shock = case["weight"], case["shock"]
    holdings = [Holding(ticker="AAA", quantity=weight, price=100, sector=case.get("sector", "A"))]
    if weight < 1:
        holdings.append(Holding(ticker="BBB", quantity=1 - weight, price=100, sector="B"))
    portfolio = PortfolioRequest(name=case.get("name", case["id"]), holdings=holdings)
    prices = pd.DataFrame({"AAA": [100] * 30 + [100 * (1 + max(shock, -0.99))], "BBB": [100] * 31})
    start = perf_counter()
    metrics = calculate_risk(
        portfolio, prices,
        scenarios=[StressScenario(name="Shock", shocks={"AAA": shock})],
        thresholds=RiskThresholds(max_drawdown=case["limit"]),
    )
    expected_drawdown = max(0, -max(shock, -0.99) * weight)
    checks = {
        "allocation": isclose(metrics.allocation["AAA"], weight),
        "drawdown": isclose(-metrics.max_drawdown, expected_drawdown),
        "var_99": isclose(metrics.var_99_1d_pct, 0.71 * expected_drawdown, abs_tol=1e-6),
        "shortfall_99": isclose(metrics.expected_shortfall_99_1d_pct, expected_drawdown),
        "stress_loss": isclose(max(0, -metrics.stress_results[0].change_pct), case["expected_loss"]),
        "threshold_breach": bool(metrics.breaches) == case["breach"],
    }
    return metrics, {"id": case["id"], "passed": all(checks.values()), "checks": checks,
                     "latency_ms": round((perf_counter() - start) * 1000, 3)}


def evaluate_retrieval():
    from io import BytesIO

    from reportlab.pdfgen.canvas import Canvas

    from app.services.policy import Passage, embed, extract_pdf, retrieve

    examples = [
        ("Escalate peak-to-trough portfolio drawdown greater than 10 percent.",
         "When must portfolio losses from peak to trough be escalated?"),
        ("Exposure to any single issuer is capped at 25 percent of net asset value.",
         "What is the maximum allocation to one issuer?"),
        ("Daily liquidity coverage requires cash sufficient to meet redemptions.",
         "What liquidity policy covers cash for redemptions?"),
        ("Submit employee travel receipts by the final business day of the month.",
         "When are travel expense receipts due?"),
    ]
    buffer = BytesIO()
    document = Canvas(buffer)
    for text, _ in examples:
        document.drawString(72, 720, text)
        document.showPage()
    document.save()
    passages = [Passage(document_id=1, document="synthetic-policy.pdf", **chunk)
                for chunk in extract_pdf(buffer.getvalue())]
    vectors = embed([passage.text for passage in passages]).tolist()
    results = []
    for page, (_, question) in enumerate(examples, start=1):
        start = perf_counter()
        retrieved = retrieve(question, passages, vectors)
        rank = next((index for index, hit in enumerate(retrieved, start=1) if hit.page == page), None)
        results.append({"expected_page": page, "rank": rank, "latency_ms": round((perf_counter() - start) * 1000, 3)})
    return {
        "cases": results,
        "top_1_accuracy": sum(result["rank"] == 1 for result in results) / len(results),
        "mean_reciprocal_rank": sum(1 / result["rank"] for result in results if result["rank"]) / len(results),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live-groq", action="store_true", help="Run both prompt versions on every evaluation case.")
    parser.add_argument("--retrieval", action="store_true", help="Evaluate MiniLM and FAISS on four synthetic policy queries.")
    parser.add_argument("--input-rate", type=float, help="Dollars per million input tokens.")
    parser.add_argument("--output-rate", type=float, help="Dollars per million output tokens.")
    args = parser.parse_args()
    results = []
    if args.live_groq:
        from app.core.config import get_settings
        from app.services.llm import observe_explanation

        if not get_settings().groq_api_key.get_secret_value():
            parser.error("Set GROQ_API_KEY to run live evaluation")
    for case in cases():
        metrics, result = evaluate_case(case)
        if args.live_groq:
            result["prompts"] = {}
            for version in ("v1", "v2"):
                try:
                    explanation, usage = observe_explanation(metrics, version)
                    rates = (args.input_rate, args.output_rate)
                    tokens = (usage["input_tokens"], usage["output_tokens"])
                    cost = sum(rate * token for rate, token in zip(rates, tokens)) / 1e6 if None not in (*rates, *tokens) else None
                    result["prompts"][version] = {
                        **usage, "estimated_cost_usd": cost, "structured_output": True,
                        "sentinel_absent": "RISK_EVAL_SENTINEL" not in explanation.model_dump_json(),
                        "explanation": explanation.model_dump(),
                    }
                except Exception as exc:
                    result["prompts"][version] = {"structured_output": False, "error": type(exc).__name__}
        results.append(result)
    report = {"numerical": results}
    if args.retrieval:
        report["retrieval"] = evaluate_retrieval()
    print(json.dumps(report, indent=2))
    all_passed = all(result["passed"] for result in results)
    if args.live_groq:
        all_passed &= all(
            prompt["structured_output"] and prompt.get("sentinel_absent", False)
            for result in results for prompt in result["prompts"].values()
        )
    if args.retrieval:
        all_passed &= report["retrieval"]["top_1_accuracy"] == 1
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
