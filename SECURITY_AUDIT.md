# RiskPilot AI release security audit

**Date** December 10, 2026

**Scope** Source and locally available Git objects, fetched GitHub refs, public fixtures and documentation, Windows Python 3.11 and 3.12, and Linux/amd64 Docker images.

## Release assessment

| Artifact or use | Assessment |
| --- | --- |
| GitHub source and fixtures | Suitable for a portfolio source release. The scan found no apparent live credentials. The included data and examples are synthetic. |
| Container distribution | Hold a prebuilt image release pending PostgreSQL upstream findings and an image review. The Compose build is intended for local use with synthetic data. |
| Public or shared service | Requires authenticated per-user access, tenant separation, TLS, edge connection and rate controls, request execution isolation, and a reviewed storage and retention policy. |

## Container findings and decisions

Docker Scout 1.28.0 was run for **fixable critical and high** findings. The original 4 critical and 40 high are package matches aggregated across the PostgreSQL and Python image scans. They count the same advisory separately when it appears in both images. Package matching alone cannot establish application reachability.

| Linux/amd64 image | Digest prefix | Critical | High | Result |
| --- | --- | ---: | ---: | --- |
| PostgreSQL 16, cached previous image | 3950ad7c3148 | 4 | 45 | Historical comparison. |
| PostgreSQL 16, registry Debian Trixie | e8a7960781a4 | 4 | 35 | Retained and pinned by the multi-architecture index digest. PostgreSQL 16.16 ran with fresh audit volumes. |
| PostgreSQL 16 Alpine | 5d522d058681 | 4 | 30 | Same Go matches with fewer OS findings. Moving an existing PostgreSQL installation to a different libc and locale stack warrants data compatibility checks. Retained Debian for this release. |
| PostgreSQL 16 Bookworm | d755a91aff87 | 4 | 35 | Same critical findings. Five high OS matches in util-linux, glibc, PAM and zlib. |
| Python 3.12 slim Bookworm | 1475c4f5b6bc | 0 | 5 | No severity count improvement over Trixie. |
| Python 3.12 slim Trixie | 4a68d3169325 | 0 | 5 | OpenSSL 3.5.9 and glibc 2.41-12+deb13u5. Retained and pinned by the multi-architecture index digest. |
| Patched Python base probe | ae0f1fe4cb07 | 0 | 0 | Rebuilt and rescanned with glibc 2.41-12+deb13u6 and OpenSSL 3.5.10-1~deb13u1. |
| Rebuilt application image | 2c822f2c713a | 0 | 1 | No glibc or OpenSSL matches remained. The sole match came from pip's bundled SBOM metadata. |

- **PostgreSQL Go component.** All compared PostgreSQL variants reported 4 critical and 30 high matches against the Go 1.24.6 standard library. The official image includes gosu, and the local PostgreSQL 16.16 image reported gosu 1.20 built with Go 1.24.6. The critical advisory IDs are CVE-2025-68121, CVE-2026-56857, CVE-2026-39821 and CVE-2026-78663. Switching base variants did not remove this component. Scout listed fixed Go releases through 1.26.9. The local audit did not replace the upstream privilege-drop binary or test advisory reachability.
- **Debian packages.** The remaining five high matches in each retained upstream image are CVE-2026-107493, CVE-2026-84786 and CVE-2026-107496 for OpenSSL, and CVE-2026-136270 and CVE-2026-84243 for glibc. The application image applies the Debian package updates. PostgreSQL uses the official image and retains its upstream OS matches.
- **Python packages.** The earlier Linux baseline reported 47 advisory records across pip 25.0.1, setuptools 78.1.0 and filelock 4.2.4, including duplicate IDs. The revised Docker, CI and README install steps bootstrap pip and use at least setuptools 84.1.0 and filelock 4.3.0 before CPU Torch. The previous patched Linux inventory had zero PyPI matches and skipped the CPU-specific Torch wheel. The corresponding PyPI Torch release reported zero matches. The final release image passed pip check. Its 120-package PyPI scan returned zero matches and one skip for the CPU-specific Torch distribution. Python package ranges and Debian security repositories remain time-dependent despite pinned base manifests.
- **Application-image residual.** Scout located the high CVE-2025-47273 match for setuptools 70.3.0 in pip 26.3's bundled CycloneDX SBOM. The installed setuptools was 84.2.1, and the Python runtime did not expose a pip-vendored setuptools module. The match is recorded as metadata evidence and was not suppressed.
- These counts cover the configured Scout severity and fix filters at scan time. They exclude lower-severity and fix-unavailable matches.

<details>
<summary>High-severity Go advisory IDs</summary>

CVE-2026-39822, CVE-2026-97032, CVE-2026-97031, CVE-2026-94440, CVE-2026-94439, CVE-2026-78669, CVE-2026-78667, CVE-2026-78660, CVE-2026-78659, CVE-2026-56866, CVE-2026-56862, CVE-2026-56859, CVE-2026-56853, CVE-2026-42504, CVE-2026-42499, CVE-2026-39836, CVE-2026-39820, CVE-2026-33818, CVE-2026-33814, CVE-2026-33811, CVE-2026-32283, CVE-2026-32281, CVE-2026-32280, CVE-2026-25679, CVE-2025-61729, CVE-2025-61726, CVE-2025-61725, CVE-2025-61723, CVE-2025-58188, CVE-2025-58187.

</details>

## Credential, history and public-content review

- Fetched all advertised origin branches and tags and queried GitHub pull refs. The remote advertised one branch, no tags and no pull refs. The local and remote branches initially pointed to one available commit. Scanned tracked and release files, local refs and reflogs, commit messages and available objects. No unreachable objects were reported in the pre-commit scan.
- Checked for provider token signatures, private-key headers, JWTs, credential-bearing database URLs, assignments, and matches against populated local values without printing them. Hits were local development defaults, CI and test fixtures, and configuration references. The dotenv example contains a loopback database placeholder and blank Groq, API and reviewer keys. The local environment file is ignored. The pattern scan cannot rule out unknown formats or encoded secrets.
- Regenerated the two CSVs in a separate temporary directory and matched their numerical content to the tracked files. They contain four fictional holdings and 260 seeded price rows. The repository includes no real policy PDFs, report exports, database files or credential bundles. Reviewed README, project notes, evaluation fixtures and this report for machine-specific paths, personal records and secret values. The documentation contains synthetic examples and aggregate results.

## Request handling and deployment controls

- The service limits one text PDF per multipart request, with a 5 MiB file limit, PDF media type, .pdf extension and signature checks. It rejects invalid PDF content and encrypted or textless files. Extraction is capped at 100 pages, 64,000 characters and 128 passages, and the dashboard applies a 5 MiB upload limit.
- The API checks declared lengths and counts received bytes even when length is absent. Uploads get 5 MiB plus 64 KiB of multipart overhead and other POSTs get 32 MiB. Each API worker accepts eight active requests and has a 15-second POST body reception deadline. Local policy search is bounded to 100 documents and 4,096 passages. These controls do not sandbox PDF parsing, bound its CPU time or decompression memory, impose a per-client limit, or quota storage.
- Shared API-key access covers all saved portfolios, policies, workflows and approved reports. A blank API key disables authentication. A blank reviewer key disables report approval. With both keys configured, the API and reviewer keys are both required to approve a report. Approval state is persisted and required for download, but access is shared and audit records are not attributable to individual users. The health, sample portfolio and documentation routes are public by design. Compose binds the web services to loopback and keeps PostgreSQL private by default.
- Groq is optional. Explaining risk sends a subset of computed metrics. Policy quote selection sends the question and retrieved excerpts when enabled. Treat provider requests as disclosures outside the local demo. The initial live evaluator timed out; the paced retry results appear below.
- Continuous monitoring, durable in-flight checkpoints, tenant isolation and scanned PDF OCR remain outside the demo scope. The initial migration can adopt a legacy analysis table, and downgrading drops that table. It was not downgraded during this audit.

## Release verification

| Check | Result |
| --- | --- |
| Complete unit and integration tests with SQLite | 45 passed on Python 3.11.18 and 45 on Python 3.12.16 after the final application edits. |
| PostgreSQL API and workflow integration | 11 passed on each Python version. Compose Alembic startup and an explicit schema drift check passed. |
| Numerical and retrieval evaluation | 20 of 20 numerical cases passed. The expected page ranked first in all four MiniLM and FAISS queries, with mean reciprocal rank 1.0. |
| Compose | Configuration passed. All three services became healthy, the sample analysis saved and reopened at 52,260.00, the dashboard returned HTTP 200, and unauthorized, wrong media type and oversized chunked requests were rejected. |
| GitHub Actions configuration | actionlint 1.7.11 passed. CI runs the two Python versions, the PostgreSQL migration and API/workflow checks, the numerical evaluation, and Compose config validation. |
| Build and dependency check | The release image rebuilt successfully and pip check passed. |
| Application image rescan | Patched Python base: zero fixable critical or high findings. Rebuilt application image: zero critical and one high metadata match. The final source-only rebuild used the same package installation layers. |
| Verified image PDF smoke test | Passed. All services became healthy. The API enforced authentication and upload limits, accepted a synthetic PDF with HTTP 201, and cited page 1 on a real retrieval query. |
| Live Groq | Paced retry completed 40 calls across both versions. v1 and v2 each returned 20 of 20 valid structured outputs, all with the injection sentinel absent. Median provider latency was 2,458.5 ms for v1 and 2,555.1 ms for v2. Total input/output tokens were 12,561/15,536 for v1 and 13,841/18,336 for v2. This run measured output shape and sentinel handling. It did not score factual faithfulness. |

Audit runs used isolated local Compose projects, temporary synthetic credentials and fresh volumes. Audit containers were stopped and their volumes retained. No history was rewritten and repository visibility was unchanged.
