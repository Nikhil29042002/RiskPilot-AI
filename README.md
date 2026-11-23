# RiskPilot AI

RiskPilot AI analyzes long-only portfolios, checks configurable limits, retrieves policy evidence, and produces approved PDF assessment reports. The demonstration uses synthetic data and can run without a Groq key. Groq adds an optional structured explanation of the computed metrics.

## Architecture

```mermaid
flowchart LR
    UI[Streamlit] --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> SUP[LangGraph supervisor]
    SUP --> PA[Portfolio]
    PA --> RA[Risk]
    RA -->|Policy question| RE[Research]
    RA -->|No question| CO[Compliance]
    RE --> CO
    CO --> MO[Monitoring]
    MO --> RP[Reporting]
    PA & RA & RE & MO --> MCP[MCP tools]
    MCP --> ENG[Pandas and NumPy risk engine]
    MCP --> RAG[Hugging Face embeddings and FAISS]
    API --> RAG
    API --> GROQ[LangChain and Groq]
    RP --> APR[Human approval]
    APR --> PDF[ReportLab PDF]
```

FastAPI and Pydantic validate API requests. SQLAlchemy and Alembic manage the PostgreSQL schema. A workflow stores its metrics, policy evidence, threshold findings, agent timings, and audit events. Approval generates a report and persists the file in the same transaction as the approval record.

## Local setup on Windows

Install Python 3.11 or 3.12 and PostgreSQL. Run these commands from the project directory.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

If using the workspace Python 3.12 environment already created in this checkout, run commands with `.venv312\Scripts\python.exe`.

Run the following SQL as a PostgreSQL administrator. Update `DATABASE_URL` in `.env` to match. URL-encode special characters in the database password.

```sql
CREATE ROLE riskpilot LOGIN PASSWORD 'replace_with_your_password';
CREATE DATABASE riskpilot OWNER riskpilot;
```

Set `GROQ_API_KEY` for optional explanations. The default `GROQ_MODEL` is `openai/gpt-oss-120b`, which supports strict structured output. Set independent `API_KEY` and `APPROVAL_KEY` secrets to enable API authentication and reviewer authorization. The sample portfolio and health endpoints are public. For the dashboard, enter your API key in the sidebar and the approval key when reviewing a report. Keep `.env` local.

```powershell
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal using the same Python environment, start the dashboard.

```powershell
python -m streamlit run dashboard.py --server.address=127.0.0.1
```

Open the dashboard at `http://127.0.0.1:8501` and API documentation at `http://127.0.0.1:8000/docs`. The included CSV files are ready to use. Regenerate them with `python scripts/generate_data.py` when needed.

## Docker Compose

Copy `.env.example` to `.env` if it does not exist. Set distinct API and reviewer secrets. The Compose database URL uses `POSTGRES_PASSWORD` with a localhost-only development default. Use a URL-safe password in Compose. Start Docker Desktop and run the following commands.

```powershell
docker compose config --quiet
docker compose up --build --wait
docker compose ps
```

Compose runs Alembic when the API starts and exposes the API and dashboard on localhost. PostgreSQL and the embedding cache use named volumes. Stop the stack with `docker compose down` to retain those volumes.

## Demonstration

1. Open **Portfolio and risk**, select **Load synthetic portfolio**, then select **Analyze and save**.
2. Inspect asset allocation, return and drawdown series, and 20-day rolling volatility. Open **History** to reopen the saved analysis.
3. Make a short text-based PDF with a sample policy such as “Escalate portfolio drawdown above 10 percent.” Upload it under **Policies** and ask “When is portfolio drawdown escalated?” Review the quoted passage and its citation.
4. Add `"thresholds": {"concentration_hhi": 0.1, "max_drawdown": 0.1}` to the portfolio JSON. Open **Agent workflow**, optionally provide a policy question, and select **Run agents**.
5. Review compliance findings, alerts, and citations. Enter the reviewer key, approve the report, and download the assessment PDF.

### API examples

```powershell
$headers = @{ 'X-API-Key' = '<configured API key>' }
$portfolio = Invoke-RestMethod http://127.0.0.1:8000/api/v1/portfolio/sample
$portfolio | Add-Member NoteProperty thresholds @{ concentration_hhi = 0.1 }
$result = Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/api/v1/risk/analyze-and-save `
  -Headers $headers -ContentType application/json -Body ($portfolio | ConvertTo-Json -Depth 8)
$result.id
$result.metrics.breaches
```

The synthetic portfolio is valued at 52,260.00, with 13.84% annualized volatility, 716.47 in 95% one-day VaR, and a maximum drawdown of −17.13%. Its HHI of 0.264738 exceeds the example limit of 0.1.

The saved response includes an analysis ID and a metrics object with market value, allocations, risk measures, time series, stress results, assumptions, and threshold breaches. For custom prices, include a `history` object with ascending ISO `dates` and a `prices` mapping of ticker to closing-price series. Supply at least 31 complete positive price rows. Optional `scenarios` take objects such as `{"name":"Equity shock","shocks":{"AAA":-0.15}}`, using the ticker from the submitted holdings.

| Method | Path under `/api/v1` | Purpose |
| --- | --- | --- |
| GET | `/health`, `/ready` | Liveness and database connectivity |
| GET | `/portfolio/sample` | Synthetic holdings |
| POST, GET | `/portfolios` | Save and list portfolios |
| GET | `/portfolios/{id}` | Read saved holdings |
| POST | `/risk/analyze`, `/risk/analyze-and-save` | Analyze and optionally persist metrics |
| GET | `/risk/analyses`, `/risk/analyses/{id}` | List and retrieve saved analyses |
| POST | `/risk/explain?prompt_version=v2` | Groq explanation of supplied metrics |
| POST | `/policy/documents` | Upload a multipart `file` |
| POST | `/policy/questions` | Retrieve a policy answer from a JSON `question` |
| POST | `/workflows/risk` | Execute bounded LangGraph workflow and MCP tools |
| GET | `/workflows/{run_id}`, `/workflows/{run_id}/alerts`, `/workflows/{run_id}/audit` | Inspect a run and its audit history |
| POST | `/workflows/{run_id}/approve` | Approve and generate PDF using `X-Approval-Key` |
| GET | `/workflows/{run_id}/report` | Download approved PDF |

The workflow calls the MCP server over an in-process protocol transport. To connect an external local stdio MCP client, configure it to launch `python -m app.services.mcp_tools` with the repository as its working directory. It exposes typed portfolio, risk, policy, and alert tools.

## Methodology and limitations

- The risk engine uses constant weights derived from snapshot market values, daily simple returns, and 252 trading days for annualization. Volatility uses sample standard deviation. Drawdown starts from initial equity and follows compounded returns.
- One-day VaR uses linear interpolation at the 5th and 1st return percentiles. Expected shortfall averages observations at or below each cutoff. Reported loss figures are floored at zero. Short samples make the 99% tail sensitive to very few observations.
- Stress tests apply simultaneous fractional shocks to specified holdings and assume zero shock for other holdings. Thresholds use the reported precision. A value must strictly exceed its limit. The drawdown limit is a positive magnitude.
- PDF ingestion supports unencrypted, text-based PDFs up to 5 MiB and 100 pages. The first ingestion downloads the public MiniLM model. The API stores passages and embeddings in PostgreSQL and builds a small FAISS index per query. Policy answers quote a matched passage with document, page, and chunk. Opt in with `"use_groq": true` to send the question and retrieved text to Groq for quote selection. The API verifies the exact quote and adds citation metadata from storage. Numeric rules come from explicit submitted limits.
- The six workflow roles follow deterministic routing, with optional research and a separate Groq explanation endpoint. In-run checkpoints are in memory. Completed runs, audits, and approvals survive restarts. Alerts are produced when a workflow runs.
- The demo uses shared API and approval keys and a single shared dataset. Production use would require per-user authorization, tenant isolation, an external job scheduler for ongoing monitoring, and larger-corpus indexing.

## Testing and evaluation

```powershell
python -m pytest -q
python -m evaluation
```

The default suite runs offline with SQLite and deterministic retrieval fixtures. It checks risk calculations, invalid input, API persistence, citations, workflow routing, MCP validation, approval controls, and PDF release. The 20-case evaluator checks allocation, drawdown, 99% VaR and expected shortfall, stress results, threshold decisions, and per-case latency. The following commands run the persistence tests against a disposable migrated PostgreSQL database.

```powershell
$env:RISK_TEST_DATABASE_URL = '<disposable PostgreSQL database URL>'
python -m pytest -q tests/test_api.py tests/test_workflow.py
```

Run `python -m evaluation --retrieval` for four real MiniLM and FAISS queries over a synthetic PDF. The evaluator reports top-one accuracy, mean reciprocal rank, and query latency.

Run both Groq prompt versions on the same inputs with `python -m evaluation --live-groq`. Each run records output validity, the injection sentinel check, latency, and token counts when reported. Pass `--input-rate` and `--output-rate` in dollars per million tokens to estimate cost. Review generated explanations for faithfulness against the deterministic metrics. Compare live results only after running both versions.

GitHub Actions tests Python 3.11 and 3.12, checks Alembic migrations against PostgreSQL, runs the test suite and evaluator, and validates the Compose configuration. See [PROJECT_STATUS.md](PROJECT_STATUS.md) for local verification and remaining checks.
