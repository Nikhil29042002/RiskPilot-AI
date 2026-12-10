# RiskPilot AI project status

This page records the implementation milestones. See [SECURITY_AUDIT.md](SECURITY_AUDIT.md) for the portfolio release verification and current security findings.

## Implementation checklist

- [x] Day 1 · Python 3.11 and 3.12 environments, synthetic data, deterministic risk calculations, price-history input, FastAPI, and Groq configuration.
- [x] Day 2 · PDF extraction, chunking, MiniLM embeddings, FAISS retrieval, source citations, and an optional Groq quote selector.
- [x] Day 3 · Bounded LangGraph supervisor with six specialized roles and in-run checkpointing.
- [x] Day 4 · MCP client and server, two versioned Groq prompts, prompt injection checks, API-key authorization, and report approval.
- [x] Day 5 · Streamlit dashboard, Alembic migrations, and persisted portfolios, analyses, policy passages, reports, workflow alerts, and audit records.
- [x] Day 6 · Twenty numerical evaluation cases, four real retrieval queries, per-agent latency, and Groq token and configurable cost reporting.
- [x] Day 7 · Dockerfile, Compose health checks and volumes, GitHub Actions workflow, README, and demonstration instructions.

## Verification

- The suite passed 41 tests on both Python 3.11.18 and 3.12.16.
- The numerical evaluator passed all 20 cases. MiniLM and FAISS ranked the expected page first on all four synthetic queries, with mean reciprocal rank 1.0.
- Streamlit loaded the synthetic portfolio and saved and displayed an analysis against the running Compose API.
- Alembic upgraded a fresh SQLite database and detected no pending schema changes. A separate migration of the original Day 1 schema preserved its existing analysis.
- Docker Compose built and started PostgreSQL 16, FastAPI, and Streamlit. All three health checks passed. Alembic detected no PostgreSQL schema drift, and all 11 PostgreSQL API and workflow tests passed, including approval and PDF release.
- The running Compose API saved and reopened the synthetic portfolio analysis. The returned portfolio value was 52,260.00, and the Streamlit health endpoint returned HTTP 200.
- A synthetic PDF uploaded through the running Compose API returned the expected page citation. The live workflow retrieved that evidence, produced a threshold alert, and required approval before releasing the PDF.

## Remaining verification and scope

- Live Groq execution and comparison of the two prompts use `GROQ_API_KEY`. Offline tests cover prompt formatting and rejection of fabricated policy quotes.
- The GitHub Actions workflow runs tests on pushes and pull requests. It does not deploy the application.
- The MVP uses in-memory workflow checkpoints, a shared dataset and API key, manual workflow-triggered monitoring, and text-based PDF extraction. Its limits and configuration are documented in the README.
