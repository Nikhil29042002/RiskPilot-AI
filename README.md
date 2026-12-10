# RiskPilot AI

RiskPilot AI analyzes long-only portfolios, checks configurable limits, retrieves policy evidence, and produces approved PDF assessment reports. The demonstration uses synthetic data and can run without a Groq key. Groq adds an optional structured explanation of the computed metrics.

## Features

- Calculate allocation, volatility, drawdown, historical VaR and expected shortfall on synthetic holdings or submitted price history.
- Check configurable thresholds and stress scenarios. Save portfolios and analyses in PostgreSQL.
- Retrieve cited policy passages from text PDFs using MiniLM and FAISS.
- Run the LangGraph workflow with MCP tools, review threshold alerts, and approve a PDF report with a separate reviewer key.
- Run the complete demo offline after dependencies and the embedding model are cached. Enable Groq separately for optional explanations and policy quote selection.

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

Install Python 3.11 or 3.12 and PostgreSQL 16. Run these commands from the project directory.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip 'setuptools>=84.1.0' 'filelock>=4.3.0'
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Use `py -3.11` in the first command if you installed Python 3.11. If PowerShell blocks activation, invoke `.venv\Scripts\python.exe` directly in place of `python`.

Run the following SQL as a PostgreSQL administrator. Update `DATABASE_URL` in `.env` to match. URL-encode special characters in the database password.

```sql
CREATE ROLE riskpilot LOGIN PASSWORD 'replace_with_your_password';
CREATE DATABASE riskpilot OWNER riskpilot;
```

Set `GROQ_API_KEY` for optional explanations. The default `GROQ_MODEL` is `openai/gpt-oss-120b`, which supports strict structured output. Set independent `API_KEY` and `APPROVAL_KEY` secrets to enable API authentication and reviewer authorization. With `API_KEY` blank, all API routes are accessible without authentication. With `APPROVAL_KEY` blank, report approval is disabled. The sample portfolio and health endpoints are always public. Use the default loopback bindings for the local demo and use distinct secrets before connecting any shared environment. For the dashboard, enter your API key in the sidebar and the approval key when reviewing a report. Keep `.env` local.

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

Copy `.env.example` to `.env` if it does not exist. Set distinct API and reviewer secrets. The Compose database URL uses `POSTGRES_PASSWORD` with a localhost-only development default. Use a URL-safe password in Compose. Start Docker Desktop in Linux container mode and run the following commands. The initial CPU model dependency build can take several minutes.

```powershell
docker compose config --quiet
docker compose up --build --wait --wait-timeout 150
docker compose ps
```

Compose uses digest-pinned Debian-based Python and PostgreSQL images, runs Alembic when the API starts, and exposes the API and dashboard on localhost. Rebuilding still resolves Python dependency ranges and Debian security updates from their upstream repositories. PostgreSQL and the embedding cache use named volumes. Stop the stack with `docker compose down` to retain those volumes.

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

### Verified sample results

The synthetic portfolio is valued at 52,260.00, with 13.84% annualized volatility, 716.47 in 95% one-day VaR, and a maximum drawdown of −17.13%. Its HHI of 0.264738 exceeds the example limit of 0.1. The release evaluator reproduced all 20 numerical cases and ranked the expected page first for all four synthetic retrieval questions, with mean reciprocal rank 1.0. These are fixture results for the included datasets.

The paced Groq evaluation returned valid structured output without the injection sentinel on all 20 cases for each prompt version. Median provider latency was 2.46 seconds for v1 and 2.56 seconds for v2 in that run. Output quality and provider latency can vary.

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

## Security and deployment limits

The Docker demo publishes ports on loopback and keeps PostgreSQL off the host network. When configured, the API key grants broad access to a single shared dataset. The separate reviewer key authorizes report approval, and anyone with API access can download an approved report. With the API key empty, API authentication is disabled. Use both keys for the demo and use synthetic inputs. The demo has no per-user identity, tenant isolation, TLS, per-client rate limiting, or execution sandbox for parsing PDFs. Public deployment requires those controls, upstream image review, and resource limits at the network edge.

The dashboard and API accept PDFs up to 5 MiB. The API accepts one multipart file with a PDF MIME type, a .pdf filename, and PDF signature, then checks that the file is parseable, unencrypted, and text-based. It accepts at most 100 pages, 64,000 extracted characters, and 128 passages per document. A file with invalid bytes or unsupported PDF contents returns HTTP 422, a media-type or filename mismatch returns HTTP 415, and an oversized request returns HTTP 413. The API limits the upload envelope to 5 MiB plus 64 KiB and other POST bodies to 32 MiB. Each worker accepts up to eight active HTTP requests and allows 15 seconds to receive a POST body. The policy search budget is 100 documents and 4,096 passages. These limits cover input size and concurrency. They do not provide a hard cap on PDF parser CPU or memory, database storage, or network connection counts.

The optional Groq features send selected inputs to an external service. Use synthetic data in the local demo. See [SECURITY_AUDIT.md](SECURITY_AUDIT.md) for image scan results and release limitations.

## Methodology and limitations

- The risk engine uses constant weights derived from snapshot market values, daily simple returns, and 252 trading days for annualization. Volatility uses sample standard deviation. Drawdown starts from initial equity and follows compounded returns.
- One-day VaR uses linear interpolation at the 5th and 1st return percentiles. Expected shortfall averages observations at or below each cutoff. Reported loss figures are floored at zero. Short samples make the 99% tail sensitive to very few observations.
- Stress tests apply simultaneous fractional shocks to specified holdings and assume zero shock for other holdings. Thresholds use the reported precision. A value must strictly exceed its limit. The drawdown limit is a positive magnitude.
- PDF ingestion supports unencrypted, text-based PDFs up to 5 MiB and 100 pages. The first ingestion downloads the pinned public MiniLM model unless it is already cached. The API stores passages and embeddings in PostgreSQL and builds a small FAISS index per query. Policy answers quote a matched passage with document, page, and chunk. Opt in with `"use_groq": true` to send the question and retrieved text to Groq for quote selection. The API verifies the exact quote and adds citation metadata from storage. Numeric rules come from explicit submitted limits.
- The six workflow roles follow deterministic routing, with optional research and a separate Groq explanation endpoint. In-run checkpoints are in memory. Completed runs, audits, and approvals survive restarts. Alerts are produced when a workflow runs.

## Testing and evaluation

```powershell
python -m pytest -q
python -m evaluation
```

The default suite runs offline with SQLite and deterministic retrieval fixtures. It checks risk calculations, invalid input, API persistence, citations, workflow routing, MCP validation, approval controls, and PDF release. The 20-case evaluator checks allocation, drawdown, 99% VaR and expected shortfall, stress results, threshold decisions, and per-case latency. To run the persistence tests against PostgreSQL, provision a separate disposable database and run Alembic against it first. The test suite writes records to that database. Use a dedicated database URL for both commands.

```powershell
$env:RISK_TEST_DATABASE_URL = '<disposable PostgreSQL database URL>'
$env:DATABASE_URL = $env:RISK_TEST_DATABASE_URL
python -m alembic upgrade head
python -m pytest -q tests/test_api.py tests/test_workflow.py
```

Run `python -m evaluation --retrieval` for four real MiniLM and FAISS queries over a synthetic PDF. The evaluator reports top-one accuracy, mean reciprocal rank, and query latency.

Run both Groq prompt versions on the same inputs with `python -m evaluation --live-groq`. Each run records output validity, the injection sentinel check, latency, and token counts when reported. Pass `--input-rate` and `--output-rate` in dollars per million tokens to estimate cost. Review generated explanations for faithfulness against the deterministic metrics. Compare live results only after running both versions.

GitHub Actions tests Python 3.11 and 3.12, checks Alembic migrations against PostgreSQL, runs the test suite and evaluator, and validates the Compose configuration. See [PROJECT_STATUS.md](PROJECT_STATUS.md) for local verification and remaining checks.
