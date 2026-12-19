# KuberPay — Cost of Noise Observability Engineering

## What This Is

KuberPay is an organizer-provided, intentionally over-instrumented fintech payment & ledger microservices stack (`payment-gateway`, `ledger-service`, `fraud-check`) for **Observability Mumbai — Track 2: The Cost of Noise — Smarter Signals, Lower Bills**. Sanshrey Sanagar owns the complete observability infrastructure (`telemetry/**`, Grafana Alloy, Prometheus, Loki, Tempo, Grafana dashboards/alerts, and `mcp-grafana`), working independently from Samyak (who owns the KuberPay React/Nginx frontend).

## Core Value

Achieve real, verified telemetry cost reductions (active series, Loki ingested bytes, Tempo spans/sec) in the observability pipeline **without creating any blind spots** during live fintech faults (`gateway_503`, `slow_settlement`, `silent_mismatch`, `fraud_timeout`).

## Requirements

### Validated

*(Inferred from existing starter-kit codebase — verified by static inspection on 2026-12-19, runtime verification pending Docker recovery)*

- ✓ Three FastAPI microservices (`payment-gateway:8011`, `ledger-service:8012`, `fraud-check:8013`) with `/health`, `/metrics`, and `POST /admin/fault` chaos modes — existing
- ✓ Continuous traffic & fault replay generator (`services/traffic_gen/runner.py`) — existing
- ✓ LGTM + Grafana Alloy stack orchestrated via `docker-compose.yml` with pinned image versions and named volumes — existing
- ✓ Cross-signal Grafana datasource provisioning (`prometheus`, `loki`, `tempo`) with exemplars, derivedFields, tracesToLogsV2, tracesToMetrics, and serviceMap — existing
- ✓ Baseline unit test suite (`services/tests/`) and GitHub Actions CI (`.github/workflows/ci.yml`) — existing

### Active

- [x] Reproducible pre-optimization baseline captured and archived (no optimizations before baseline) — completed 2026-12-19 under `.planning/evidence/baseline/`
- [x] **Deliverable 1 (Metrics)**: High-cardinality labels (`user_id`, `tx_id`, `request_id`, `instance_ip`) eliminated safely without counter collisions or lost aggregation; business & RED metrics preserved; measured Before vs. After active series & ingestion rate — completed 2026-12-19 under `.planning/evidence/phase-2/`
- [x] **Deliverable 2 (Logs)**: Repetitive `DEBUG` heartbeats and `/health` probes dropped, customer emails & card metadata masked before Loki; `WARN`, `ERROR`, `SILENT_SETTLEMENT_MISMATCH`, and `trace_id` correlation preserved; measured Before vs. After Loki bytes — completed 2026-12-19 under `.planning/evidence/phase-3/`
- [x] **Deliverable 3 (Traces)**: RED metrics generated with exemplars *before* sampling; `/health` spans dropped; routine 200 payments sampled at 5–10%; 100% of 5xx, >800ms, high-value INR, and `silent_mismatch` traces retained; measured Before vs. After spans/sec — completed 2026-12-19 under `.planning/evidence/phase-4/`
- [x] **Deliverable 4 (Alerting)**: Noisy/duplicate/flapping rules removed; actionable symptom-based alerts configured for high-value payment 5xx failures, P95 latency degradation, and HTTP 200 silent settlement mismatches — completed 2026-12-19 under `.planning/evidence/phase-5/`
- [x] **Deliverable 5 (MCP & Live Verification)**: Official `mcp-grafana` configured against `http://localhost:3000`; live `POST /admin/fault` replay verified with zero blind spots via Grafana + `mcp-grafana` — completed 2026-12-19 under `.planning/evidence/verification/`
- [x] **Dashboard**: Provisioned executive + engineering Grafana dashboard with all 10 planned sections using brand palette `#88A5C3`, `#AACDDC`, `#F0E4D2`, `#D0C4B6`, `#FFFFFF` plus semantic incident colors — completed 2026-12-19 under `.planning/evidence/phase-6/`
- [ ] **AI Integration (Optional / Phase 7+)**: Configure AI-assisted incident diagnosis using `gpt-6-luna` (primary reasoning) and optionally `text-embedding-3-small` (semantic search / historical incident retrieval), reading all config/keys strictly from environment variables with zero API calls prior to the AI integration phase

### Out of Scope

- Modifying Samyak's frontend (`services/frontend/**`) — owned exclusively by Samyak
- Switching git branches, auto-pushing, auto-merging, or opening PRs to `grafanamumbai/cost-of-noise` — strict repo & hackathon rules
- Disabling telemetry (`DISABLE_OTLP_EXPORT=true` / `DISABLE_HEARTBEAT=true`) to fake savings — disqualifying rule
- Fabricating baseline measurements, savings percentages, or dashboard screenshots — strict integrity rule
- Deleting Docker volumes (`prometheus_data`, `tempo_data`, `loki_data`, `grafana_data`) — strict data-safety rule
- Modifying payment/ledger/fraud business logic or fault semantics — organizer starter-kit contract

## Context

- **Repository**: `https://github.com/vitsamyak/cost-of-noise`
- **Active Branch**: `feature/sanshrey-observability` (HEAD `33f78ae`)
- **Platform**: Windows (`D:\Grafana`)
- **Team Split**:
  - **Samyak**: Complete website & frontend (`services/frontend/**`)
  - **Sanshrey Sanagar**: Complete observability infrastructure (`telemetry/**`, MCP, dashboards, alerts, verification)
- **Docker Status**: Running cleanly (10/10 containers up, 0 restarts, volumes preserved). Phase 1 baseline captured on 2026-12-19.

## Constraints

- **Scope**: Zero edits to `services/frontend/**` and zero behavioral edits to fintech business logic
- **Order of Operations**: Capture reproducible baseline (Phase 1) **before** applying any optimization (Phases 2–5)
- **Memory**: Laptop portability limits — `alloy: 256m`, `prometheus: 384m`, `tempo: 384m`, `loki: 256m`, `grafana: 256m`
- **Security**: Never read, expose, print, log, or commit `.env`, API keys, or real Grafana tokens
- **AI Model Policy**: Only the approved OpenAI models are permitted — `gpt-6-luna` (primary reasoning), `text-embedding-3-small` (optional semantic search / historical incident retrieval), and `text-embedding-ada-002` (available, not selected). No other OpenAI models may be used. All configuration must be read from environment variables only, and zero API calls may be made until the AI integration phase.
- **Git Workflow (Updated 2026-12-19)**: Stay on `feature/sanshrey-observability`. Commit and push every successfully verified phase to `origin/feature/sanshrey-observability`. Never open PRs back to `grafanamumbai/cost-of-noise`.
- **CI Compatibility**: Keep `docker compose config --quiet` and `pytest -q` passing (note `test_payment_flow.py` asserts `user_id` & `tx_id` on raw `/metrics`)
- **Anti-Blind-Spot Rule**: Every fault mode in `POST /admin/fault` must remain detectable across alerts, metrics, logs, traces, and `mcp-grafana`

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Initialize GSD brownfield docs in `.planning/` | Provides persistent, structured project memory without touching app code or frontend | ✓ Complete |
| Enforce baseline-first gating (no Alloy/alert changes in Phase 1) | Required for honest, reproducible Before vs. After comparisons | ✓ Complete (2026-12-19) |
| Evaluate counter-collision mitigation before choosing `prometheus.relabel` vs source cleanup | Naive `labeldrop` on `user_id`/`tx_id`/`request_id`/`instance_ip` in `prometheus.relabel` causes duplicate samples & lost counts; must verify safe aggregation (or coordinate minimal source/test update) | ✓ Complete — chose source-level cleanup + Alloy series-level guard (2026-12-19) |
| Use OTel `spanmetrics` before `tail_sampling` in Alloy | Guarantees exact RED metrics and exemplars even when 90–95% of healthy traces are dropped | — Pending Phase 4 |
| Preserve `corridor` & `merchant_tier` where actually emitted; document schema gaps honestly | Actual starter-kit `fintech_http_requests_total` lacks `corridor`/`merchant_tier` and uses `status_code`; `fintech_payment_volume_inr_total` lacks `corridor` | ✓ Complete — added bounded `corridor` & `merchant_tier` sanitizers (2026-12-19) |
| Restrict AI integration to `gpt-6-luna` (primary) and `text-embedding-3-small` (optional embeddings) | Only approved OpenAI models; env-var config only, zero API calls before AI integration phase | — Pending Phase 7/AI phase |
| Commit & push each successfully verified phase to `feature/sanshrey-observability` | Explicit user instruction (2026-12-19) to keep verified progress backed up on branch | ✓ Active |
| Use KuberPay brand palette (`#88A5C3`, `#AACDDC`, `#F0E4D2`, `#D0C4B6`, `#FFFFFF`) with semantic incident colors | Ensures polished, consistent visual identity while preserving red/amber/green incident clarity | — Pending Phase 6 |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition:**
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone:**
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-12-19 after Phase 2 verification and AI policy update*
