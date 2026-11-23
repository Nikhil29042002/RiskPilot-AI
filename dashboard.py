import json
import os

import httpx
import pandas as pd
import streamlit as st

st.set_page_config(page_title="RiskPilot AI", layout="wide")
st.title("RiskPilot AI")

api_url = os.getenv("RISK_API_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/v1"
api_key = st.sidebar.text_input("API key", type="password", value=os.getenv("API_KEY", ""))


def api(method, path, **kwargs):
    extra_headers = kwargs.pop("headers", {})
    try:
        response = httpx.request(
            method, api_url + path, headers={"X-API-Key": api_key, **extra_headers}, timeout=180, **kwargs
        )
        if response.is_error:
            detail = response.json().get("detail") if response.headers.get("content-type", "").startswith("application/json") else None
            st.error(detail if isinstance(detail, str) else f"API request failed ({response.status_code}).")
            return None
        return response.content if response.headers.get("content-type") == "application/pdf" else response.json()
    except httpx.RequestError:
        st.error("Could not reach the RiskPilot API.")
        return None


portfolio_tab, policy_tab, workflow_tab, history_tab = st.tabs(
    ["Portfolio and risk", "Policies", "Agent workflow", "History"]
)
with portfolio_tab:
    if st.button("Load synthetic portfolio"):
        sample = api("GET", "/portfolio/sample")
        if sample:
            st.session_state["portfolio_json"] = json.dumps(sample, indent=2)
    portfolio_json = st.text_area("Portfolio and optional price history JSON", key="portfolio_json", height=240)
    payload = None
    if portfolio_json:
        try:
            payload = json.loads(portfolio_json)
            if not isinstance(payload, dict):
                raise ValueError
        except ValueError:
            st.error("Enter a JSON object containing the portfolio.")
    if st.button("Analyze and save", disabled=payload is None):
        saved = api("POST", "/risk/analyze-and-save", json=payload)
        if saved:
            st.session_state["selected_metrics"] = saved["metrics"]
            st.success(f"Saved analysis {saved['id']}")
    metrics = st.session_state.get("selected_metrics")
    if metrics:
        st.subheader(metrics["portfolio_name"])
        columns = st.columns(4)
        columns[0].metric("Portfolio value", f"{metrics['total_value']:,.2f}")
        columns[1].metric("Annualized volatility", f"{metrics['volatility_annual']:.2%}")
        columns[2].metric("95% one-day VaR", f"{metrics['var_95_1d']:,.2f}")
        columns[3].metric("Maximum drawdown", f"{metrics['max_drawdown']:.2%}")
        with st.expander("Additional risk metrics"):
            st.dataframe([
                {"Metric": label, "Value": f"{metrics[key]:,.2f}"}
                for label, key in (
                    ("99% one-day VaR", "var_99_1d"),
                    ("95% expected shortfall", "expected_shortfall_95_1d"),
                    ("99% expected shortfall", "expected_shortfall_99_1d"),
                ) if metrics[key] is not None
            ] + [{"Metric": "Concentration HHI", "Value": f"{metrics['concentration_hhi']:.4f}"}],
                hide_index=True,
            )
            if metrics["stress_results"]:
                st.write("Stress scenarios")
                st.dataframe(metrics["stress_results"], hide_index=True)
            if metrics["breaches"]:
                st.write("Threshold breaches")
                st.dataframe(metrics["breaches"], hide_index=True)
        st.subheader("Asset allocation")
        assets, sectors = st.columns(2)
        assets.bar_chart(pd.Series(metrics["allocation"], name="Asset weight"))
        sectors.bar_chart(pd.Series(metrics["sector_exposure"], name="Sector weight"))
        if metrics["dates"]:
            dates = pd.to_datetime(metrics["dates"])
            st.subheader("Daily portfolio returns and drawdown")
            st.line_chart(pd.DataFrame(
                {"Daily return": metrics["daily_returns"], "Drawdown": metrics["drawdowns"]},
                index=dates,
            ))
            if metrics["rolling_volatility"]:
                st.subheader("20-day rolling annualized volatility")
                st.line_chart(pd.Series(metrics["rolling_volatility"], index=dates, name="Volatility"))
        if st.button("Explain risks with Groq"):
            explanation = api("POST", "/risk/explain", json=metrics)
            if explanation:
                st.write(explanation)

with policy_tab:
    file = st.file_uploader("Upload a policy PDF", type="pdf")
    if st.button("Ingest PDF", disabled=file is None):
        document = api("POST", "/policy/documents", files={"file": (file.name, file.getvalue(), "application/pdf")})
        if document:
            st.success(f"Indexed {document['chunks']} chunks from {document['document']}.")
    question = st.text_input("Ask about an uploaded policy", max_chars=1000)
    use_groq = st.checkbox("Use Groq to select a supporting quote")
    if st.button("Find policy evidence", disabled=not question.strip()):
        result = api("POST", "/policy/questions", json={"question": question, "use_groq": use_groq})
        if result:
            st.write(result["answer"])
            for source in result["sources"]:
                st.write(f"{source['document']} · page {source['page']} · chunk {source['chunk']}")

with workflow_tab:
    research_question = st.text_input("Optional research question", max_chars=1000)
    if st.button("Run agents", disabled=payload is None):
        run = api("POST", "/workflows/risk", json={**payload, "question": research_question})
        if run:
            st.session_state["workflow"] = run
    run = st.session_state.get("workflow")
    if run:
        st.write(run["report"]["summary"])
        st.write("Compliance findings", run["compliance"])
        st.write("Monitoring alerts", run["alerts"])
        st.write("Policy evidence", run["report"]["sources"])
        st.write("Agent latency (ms)", run["timings_ms"])
        if run["approval_status"] == "pending":
            approval_key = st.text_input("Reviewer key", type="password")
            if st.button("Approve report", disabled=not approval_key):
                result = api("POST", f"/workflows/{run['run_id']}/approve", headers={"X-Approval-Key": approval_key})
                if result:
                    run["approval_status"] = result["approval_status"]
                    st.rerun()
        elif st.button("Prepare PDF download"):
            pdf = api("GET", f"/workflows/{run['run_id']}/report")
            if pdf:
                st.download_button("Download assessment PDF", pdf, "riskpilot-assessment.pdf", "application/pdf")

with history_tab:
    if st.button("Load analysis history"):
        st.session_state["analysis_history"] = api("GET", "/risk/analyses")
    if history := st.session_state.get("analysis_history"):
        st.dataframe(history)
        choice = st.selectbox("Analysis ID", [item["id"] for item in history])
        if st.button("Open analysis"):
            selected = api("GET", f"/risk/analyses/{choice}")
            if selected:
                st.session_state["selected_metrics"] = selected
                st.rerun()
