# Repository Structure & Team Ownership

*Mapped on 2026-12-19 (branch `feature/sanshrey-observability`).*

## Directory Layout

```text
D:\Grafana\
├── .github/workflows/ci.yml              # CI: pytest, frontend build, docker compose config check
├── .env                                  # Local secrets/env (GITIGNORED — do not read or commit)
├── .env.example                          # Default env template (safe to reference)
├── .gitignore                            # Ignores .env, __pycache__, *.pyc, .pytest_cache, .venv, *.db
├── PROBLEM_STATEMENT.md                  # Official Track 2 hackathon challenge specification
├── README.md                             # Starter kit guide, URLs, baseline & replay commands
├── docker-compose.yml                    # Full 10-container stack + 4 named volumes
├── pyproject.toml                        # pytest config (pythonpath=["."], testpaths=["services/tests"])
├── services/
│   ├── Dockerfile                        # python:3.12-slim shared image for backend + traffic-gen
│   ├── requirements.txt                  # Pinned Python dependencies
│   ├── common/telemetry.py               # Shared OTel/Prometheus setup & intentional traps
│   ├── payment_gateway/app.py            # :8011 Payment authorization + /admin/fault chaos toggle
│   ├── ledger_service/app.py             # :8012 Double-entry settlement ledger
│   ├── fraud_check/app.py                # :8013 Fraud scoring service
│   ├── traffic_gen/runner.py             # Continuous load + --replay-faults CLI
│   ├── tests/
│   │   ├── test_payment_flow.py          # Payment happy path, silent mismatch, invalid fault, trap check
│   │   └── test_telemetry_traps.py       # /health and /metrics smoke tests for all 3 services
│   └── frontend/                         # React + Vite + Tailwind + Nginx checkout UI (:8080)
└── telemetry/
    ├── alloy/config.alloy                # Grafana Alloy pipeline (currently passthrough)
    ├── prometheus/prometheus.yml         # Self + Alloy scrape (15s)
    ├── loki/loki.yaml                    # TSDB v13 local filesystem config (6h retention)
    ├── tempo/tempo.yaml                  # Local trace storage config (6h retention)
    └── grafana/provisioning/
        ├── datasources/datasources.yaml  # Prometheus, Loki, Tempo with cross-signal correlation
        └── alerting/noisy-alerts.yaml    # 4 noisy/duplicate legacy alert rules (Fintech-Noise)
```

## Team Ownership Boundaries

| Path / Area | Owner | Access for This Project |
|-------------|-------|------------------------|
| `telemetry/**` (Alloy, Prometheus, Loki, Tempo, Grafana provisioning, dashboards, alerts) | **Sanshrey Sanagar** | Full ownership — optimize, add dashboards/alerts |
| `mcp-grafana` config & observability docs (`.planning/**`) | **Sanshrey Sanagar** | Full ownership |
| `services/common/telemetry.py` | Shared / Backend (coordinate before editing) | **Read-only until post-baseline decision** (source-level fix needed ONLY if Alloy cannot aggregate colliding counters without dropping data — check `test_payment_flow.py`) |
| `services/payment_gateway/`, `ledger_service/`, `fraud_check/`, `traffic_gen/` | Shared / Organizer starter kit | **Do not alter behavior or fault semantics** during observability work |
| `services/frontend/**` | **Samyak** | **STRICTLY READ-ONLY — DO NOT MODIFY** |
| `docker-compose.yml` | Shared | Modify only if strictly needed for observability (e.g., Alloy memory/flags, dashboard mount already exists at `./telemetry/grafana/provisioning`) |
| `.env` | Local-only | **NEVER read, expose, or commit** |

## Current Gaps in Structure
- Missing `telemetry/grafana/provisioning/dashboards/` directory and dashboard JSON provisioning file(s)
- Missing actionable alerting YAML (e.g., `telemetry/grafana/provisioning/alerting/fintech-alerts.yaml`)
- Missing `mcp-grafana` client/workspace configuration file or runbook
- Missing `.planning/evidence/` or baseline snapshot directory (to be created during Phase 1 baseline capture)
