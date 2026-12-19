# Roadmap: KuberPay — Cost of Noise Observability

## Overview

A seven-phase observability engineering roadmap that takes the starter-kit KuberPay stack from an unoptimized, noisy baseline to a verified, cost-efficient, incident-safe LGTM + Grafana Alloy stack — with zero blind spots and zero modifications to Samyak's frontend. Phase 1 strictly precedes all optimizations to ensure honest, reproducible Before vs. After measurements.

## Phases

- [x] **Phase 1: Environment Recovery & Baseline Capture** — Bring up Docker stack, verify health, capture reproducible pre-optimization metrics/logs/traces/alerts baseline (completed 2026-12-19)
- [x] **Phase 2: Metrics Optimization & Cardinality Control** — Eliminate unbounded labels safely without counter collisions or lost aggregation; measure series & sample savings (completed 2026-12-19)
- [x] **Phase 3: Log Optimization & PII Protection** — Drop DEBUG heartbeats and `/health` probes, redact emails and card metadata, preserve audit logs & `trace_id`; measure byte savings (completed 2026-12-19)
- [x] **Phase 4: Metric-First Trace Pipeline & Tail Sampling** — Add `spanmetrics` with exemplars before sampling, drop `/health` spans, sample routine 200s at 5–10%, retain 100% critical traces (completed 2026-12-19)
- [x] **Phase 5: Incident-Safe Alerting** — Replace 4 noisy/duplicate rules with actionable symptom-based alerts (`5xx` burn, P95 latency degradation, silent settlement mismatches) (completed 2026-12-19)
- [x] **Phase 6: Provisioned Grafana Dashboard** — Build and provision KuberPay executive + engineering dashboard (10 sections, brand palette + semantic incident colors) (completed 2026-12-19)
- [x] **Phase 7: `mcp-grafana` & Live Fault Replay Verification** — Configure `mcp-grafana` against `localhost:3000`, replay all fault modes, prove zero blind spots, finalize evidence & CI checks (completed 2026-12-19)

## Phase Details

### Phase 1: Environment Recovery & Baseline Capture
**Goal**: Recover Docker Desktop, launch the unmodified starter stack, and record a reproducible, immutable pre-optimization baseline.
**Depends on**: Nothing (first phase — **hard gate before Phases 2–5**)
**Requirements**: BASE-01, BASE-02, BASE-03
**Target Files**: Read-only snapshot of `telemetry/**`; write evidence to `.planning/evidence/baseline/`
**Success Criteria**:
  1. All 10 containers are running without deleting any existing Docker volumes
  2. Baseline warm-up and measurement window complete with recorded `TRAFFIC_INTERVAL_S`, `HEARTBEAT_INTERVAL_S`, timestamps, and git SHA
  3. Exact raw outputs recorded for active series, sample rate, Loki bytes/sec & lines/sec, Tempo spans/sec, and active firing noisy alerts
  4. Unit tests (`pytest -q`) run in container as baseline check
**Plans**: TBD (plan after Docker Desktop is healthy)

### Phase 2: Metrics Optimization & Cardinality Control
**Goal**: Remove `user_id`, `tx_id`, `request_id`, and `instance_ip` from Prometheus TSDB while preventing counter collisions/lost aggregation and preserving business & RED metrics.
**Depends on**: Phase 1
**Requirements**: METR-01, METR-02, METR-03, METR-04
**Target Files**: `telemetry/alloy/config.alloy`, `telemetry/prometheus/prometheus.yml` (if needed), conditionally `services/common/telemetry.py` + `services/tests/test_payment_flow.py` ONLY if source-level aggregation is chosen after collision analysis
**Success Criteria**:
  1. Zero `user_id`, `tx_id`, `request_id`, or `instance_ip` labels present on `fintech_*` series in Prometheus
  2. Zero duplicate-sample or out-of-order ingestion errors in Alloy/Prometheus logs
  3. Reconciled request rates and INR volume match traffic generator output
  4. Measured Before vs. After active series and sample ingestion rate recorded
**Plans**: TBD

### Phase 3: Log Optimization & PII Protection
**Goal**: Cut log ingestion noise (`DEBUG` heartbeats, `/health` probes) and redact PII (`email`, `card_last4`) before Loki while keeping `WARN`, `ERROR`, `SILENT_SETTLEMENT_MISMATCH`, and `trace_id` correlation 100% intact.
**Depends on**: Phase 1 (can run in parallel with Phase 2/4 carefully on `config.alloy`)
**Requirements**: LOGS-01, LOGS-02, LOGS-03, LOGS-04
**Target Files**: `telemetry/alloy/config.alloy`, `telemetry/loki/loki.yaml` (if tuning needed)
**Success Criteria**:
  1. `DEBUG heartbeat_ok` and `/health` probe logs are absent from Loki
  2. Raw email addresses and `card_last4` values return zero hits in Loki queries
  3. `WARN`, `ERROR`, and `SILENT_SETTLEMENT_MISMATCH` logs are present and clickable via `trace_id` to Tempo
  4. Measured Before vs. After Loki bytes/sec and lines/sec recorded
**Plans**: TBD

### Phase 4: Metric-First Trace Pipeline & Tail Sampling
**Goal**: Generate accurate RED metrics with exemplars before sampling, drop `/health` spans, sample routine 200 payments at 5–10%, and retain 100% of critical fintech traces.
**Depends on**: Phase 1, Phase 2 (for Prometheus write path alignment)
**Requirements**: TRAC-01, TRAC-02, TRAC-03, TRAC-04, TRAC-05
**Target Files**: `telemetry/alloy/config.alloy`, `telemetry/tempo/tempo.yaml` (if needed), `telemetry/prometheus/prometheus.yml` (if scraping spanmetrics)
**Success Criteria**:
  1. `spanmetrics` RED counters/histograms with `trace_id` exemplars land in Prometheus and link to Tempo
  2. `/health` (and `/metrics`) spans do not appear in Tempo
  3. Routine 200 `/pay` traces sample down to 5–10%
  4. 100% of `5xx` (including `502`/`503`/`504`), slow (`>800ms`), high-value INR, and `silent_mismatch`/`ledger_mismatch` traces are retained
  5. Alloy stays well within its `256m` memory limit; Before vs. After spans/sec recorded
**Plans**: TBD

### Phase 5: Incident-Safe Alerting
**Goal**: Eliminate noisy, duplicate, and flapping alerts and provision actionable symptom-based fintech alerts.
**Depends on**: Phase 2, Phase 4 (metric names stabilized)
**Requirements**: ALRT-01, ALRT-02, ALRT-03, ALRT-04
**Target Files**: `telemetry/grafana/provisioning/alerting/noisy-alerts.yaml`, new `telemetry/grafana/provisioning/alerting/fintech-alerts.yaml`
**Success Criteria**:
  1. Normal traffic produces zero firing noise alerts
  2. `gateway_503` / `fraud_timeout` triggers payment `5xx` burn alert
  3. `slow_settlement` triggers P95 latency degradation alert (>800ms)
  4. `silent_mismatch` triggers HTTP `200` silent settlement mismatch alert
**Plans**: TBD

### Phase 6: Provisioned Grafana Dashboard
**Goal**: Provision a cohesive KuberPay observability & cost-savings dashboard using the brand palette and semantic incident colors, backed strictly by live queries and documented baseline snapshots.
**Depends on**: Phases 2–5
**Requirements**: DASH-01, DASH-02
**Target Files**: `telemetry/grafana/provisioning/dashboards/dashboards.yaml`, `telemetry/grafana/provisioning/dashboards/kuberpay-observability.json`
**Success Criteria**:
  1. Dashboard auto-loads in Grafana on `http://localhost:3000` with zero panel errors
  2. All 10 required sections present (see `.planning/DASHBOARD_PLAN.md`)
  3. Brand palette (`#88A5C3`, `#AACDDC`, `#F0E4D2`, `#D0C4B6`, `#FFFFFF`) and semantic incident colors applied consistently
  4. Zero fabricated statistics; Before vs. After displays real captured baseline references
**Plans**: TBD

### Phase 7: `mcp-grafana` & Live Fault Replay Verification
**Goal**: Wire official `mcp-grafana` to `localhost:3000`, replay every production fault mode on the optimized stack, verify zero blind spots, and finalize hackathon evidence. (AI integration, when invoked here, must use `gpt-6-luna` for reasoning and optionally `text-embedding-3-small` for semantic retrieval — env vars only, no other models.)
**Depends on**: Phases 2–6
**Requirements**: MCPV-01, MCPV-02, MCPV-03, MCPV-04, AI-01, AI-02, AI-03
**Target Files**: `.planning/evidence/verification/`, MCP configuration docs/runbook (no committed secrets)
**Success Criteria**:
  1. `mcp-grafana` connects to `http://localhost:3000` and queries Prometheus, Loki, Tempo, and alerts live
  2. All 4 fault modes replayed (`POST /admin/fault` + `--replay-faults`) show expected alerts firing, error/slow/mismatch traces retained, and audit logs searchable
  3. `docker compose config --quiet` and `pytest -q` pass; `services/frontend/` untouched; `.env` untracked
**Plans**: TBD

## Progress

**Execution Order:**
`1 → 2 → 3 → 4 → 5 → 6 → 7` (Phases 2 and 3 can be planned sequentially or merged carefully since both edit `telemetry/alloy/config.alloy`)

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Environment Recovery & Baseline Capture | 1/1 | Complete | 2026-12-19 |
| 2. Metrics Optimization & Cardinality Control | 1/1 | Complete | 2026-12-19 |
| 3. Log Optimization & PII Protection | 1/1 | Complete | 2026-12-19 |
| 4. Metric-First Trace Pipeline & Tail Sampling | 1/1 | Complete | 2026-12-19 |
| 5. Incident-Safe Alerting | 1/1 | Complete | 2026-12-19 |
| 6. Provisioned Grafana Dashboard | 1/1 | Complete | 2026-12-19 |
| 7. `mcp-grafana` & Live Fault Replay Verification | 1/1 | Complete | 2026-12-19 |
