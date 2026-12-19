# Requirements: KuberPay — Cost of Noise Observability

**Defined:** 2026-12-19
**Core Value:** Real, verified telemetry cost reductions without any blind spots during live fintech faults.

## v1 Requirements

### Baseline & Environment (BASE)

- [x] **BASE-01**: Docker stack (`alloy`, `prometheus`, `loki`, `tempo`, `grafana`, 3 services, `traffic-gen`, `frontend`) boots cleanly with all volumes preserved
- [x] **BASE-02**: Reproducible pre-optimization baseline captured using documented traffic parameters, warm-up, window, queries, timestamps, git SHA, and original config snapshot (stored under `.planning/evidence/baseline/`)
- [x] **BASE-03**: Baseline active series (`prometheus_tsdb_head_series`), sample ingestion rate, Loki bytes/sec & lines/sec, Tempo spans/sec, and noisy alert firing counts recorded without fabrication

### Deliverable 1: Metrics Optimization (METR)

- [x] **METR-01**: High-cardinality metrics audited (`fintech_http_requests_total`, `fintech_payment_volume_inr_total`) with exact label cardinality measured
- [x] **METR-02**: Unbounded labels (`user_id`, `tx_id`, `request_id`, `instance_ip`) removed from Prometheus TSDB while preserving accurate business & RED labels (`service`, `endpoint`, `status`/`status_code`, `corridor`, `merchant_tier`, `fintech_silent_settlement_mismatch_total`, `fintech_active_fault_mode`)
- [x] **METR-03**: Counter collisions and lost aggregation prevented and mathematically verified (total request counts and INR volume reconcile against traffic rate; no duplicate-sample errors in Alloy/Prometheus logs)
- [x] **METR-04**: Measured Before vs. After active series (`prometheus_tsdb_head_series`) and sample ingestion rate (`rate(prometheus_tsdb_head_samples_appended_total[1m])`) documented

### Deliverable 2: Log Optimization & PII Masking (LOGS)

- [x] **LOGS-01**: `loki.process` stages filter repetitive `DEBUG` heartbeats (`heartbeat_ok`) and `/health` probe logs (`health_probe`) before Loki storage
- [x] **LOGS-02**: Customer emails (`email=...`) and card metadata (`card_last4=...`) masked/redacted before Loki storage (verified zero raw PII via LogQL query)
- [x] **LOGS-03**: All `WARN`, `ERROR`, and `SILENT_SETTLEMENT_MISMATCH` audit logs remain 100% searchable with valid `trace_id` correlation linking to Tempo
- [x] **LOGS-04**: Measured Before vs. After Loki ingested bytes (`sum(bytes_rate(...))` / `bytes_over_time(...)`) and lines/sec documented

### Deliverable 3: Trace Optimization (TRAC)

- [x] **TRAC-01**: `otelcol.connector.spanmetrics` derives RED metrics with `trace_id` exemplars *before* trace sampling so latency & error rates remain exact
- [x] **TRAC-02**: `/health` (and `/metrics`) spans are dropped before Tempo ingestion
- [x] **TRAC-03**: `otelcol.processor.tail_sampling` samples routine healthy `200` payments down to 5–10% while keeping Alloy memory within `256m`
- [x] **TRAC-04**: 100% of critical traces are retained: errors (`5xx` / span ERROR status), slow traces (`>800ms`), high-value `INR` payments, and `silent_mismatch` / `ledger_mismatch` traces
- [x] **TRAC-05**: Measured Before vs. After spans/sec ingested by Tempo documented

### Deliverable 4: Alerting (ALRT)

- [x] **ALRT-01**: All 4 noisy/duplicate/flapping legacy rules in `telemetry/grafana/provisioning/alerting/noisy-alerts.yaml` audited and removed or replaced
- [x] **ALRT-02**: Actionable alert detects high-value / payment `5xx` failure burn (`gateway_503`, `fraud_timeout` -> `502`)
- [x] **ALRT-03**: Actionable alert detects P95 latency degradation (`slow_settlement`, >800ms sustained)
- [x] **ALRT-04**: Actionable alert detects HTTP `200` silent settlement mismatches via `fintech_silent_settlement_mismatch_total`

### Deliverable 5: Grafana Dashboard (DASH)

- [x] **DASH-01**: Provisioned Grafana dashboard (`telemetry/grafana/provisioning/dashboards/`) loads automatically on startup with all 10 required sections (executive overview, cost savings, metrics cardinality, log ingestion & PII protection, trace sampling efficiency, RED metrics, payment reliability, settlement mismatches, active incidents, before vs after comparison)
- [x] **DASH-02**: Brand palette (`#88A5C3`, `#AACDDC`, `#F0E4D2`, `#D0C4B6`, `#FFFFFF`) applied consistently with semantic colors for incidents, and zero fabricated static values (real Prometheus/Loki/Tempo queries + documented baseline reference variables)

### AI Integration Policy & Requirements (AI)

- [ ] **AI-01**: Primary reasoning model configured strictly as `gpt-6-luna` via environment variables only (no other OpenAI chat/reasoning models permitted)
- [ ] **AI-02**: Optional semantic search / historical incident retrieval reserved strictly for `text-embedding-3-small` (`text-embedding-ada-002` listed as available only; no unapproved models)
- [x] **AI-03**: API keys and model config read exclusively from environment variables; never hardcoded, printed, logged, or committed; zero OpenAI API calls executed before the AI integration phase

### Deliverable 6: `mcp-grafana` & Live Verification (MCPV)

- [x] **MCPV-01**: Official `mcp-grafana` installed and configured against `http://localhost:3000` without committing credentials
- [x] **MCPV-02**: Live fault replay (`POST /admin/fault` across `gateway_503`, `slow_settlement`, `silent_mismatch`, `fraud_timeout` and `--replay-faults`) verified with alerts firing, logs/traces/metrics correlated, and zero blind spots
- [x] **MCPV-03**: End-to-end incident diagnosis demonstrated via `mcp-grafana` and recorded in `.planning/evidence/verification/`
- [x] **MCPV-04**: CI-equivalent checks pass (`docker compose config --quiet`, backend `pytest -q`, `git status` confirms `services/frontend/` untouched and `.env` untracked)

## v2 Requirements (Deferred)

- **AUTO-01**: Automated cost-estimation model tied to specific cloud vendor pricing tiers (Grafana Cloud / Datadog / etc.) — optional enhancement for judging pitch
- **SEC-01**: Dedicated read-only Grafana service account + RBAC token for `mcp-grafana` (replacing basic auth if time permits)
- **SVC-01**: Alloy `servicegraph` connector to populate Tempo Node Graph directly from pre-sampled spans

## Out of Scope

| Feature | Reason |
|---------|--------|
| Frontend changes (`services/frontend/**`) | Owned exclusively by Samyak |
| Disabling OTLP export or heartbeats in runtime | Explicitly disqualified by hackathon rules |
| Modifying fintech business logic / fault modes | Must preserve organizer's starter-kit behavior |
| External cloud deployment | Hackathon judging runs against local `localhost:3000` stack |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| BASE-01 | Phase 1 | Complete (2026-12-19) |
| BASE-02 | Phase 1 | Complete (2026-12-19) |
| BASE-03 | Phase 1 | Complete (2026-12-19) |
| METR-01 | Phase 2 | Complete (2026-12-19) |
| METR-02 | Phase 2 | Complete (2026-12-19) |
| METR-03 | Phase 2 | Complete (2026-12-19) |
| METR-04 | Phase 2 | Complete (2026-12-19) |
| LOGS-01 | Phase 3 | Complete (2026-12-19) |
| LOGS-02 | Phase 3 | Complete (2026-12-19) |
| LOGS-03 | Phase 3 | Complete (2026-12-19) |
| LOGS-04 | Phase 3 | Complete (2026-12-19) |
| TRAC-01 | Phase 4 | Complete (2026-12-19) |
| TRAC-02 | Phase 4 | Complete (2026-12-19) |
| TRAC-03 | Phase 4 | Complete (2026-12-19) |
| TRAC-04 | Phase 4 | Complete (2026-12-19) |
| TRAC-05 | Phase 4 | Complete (2026-12-19) |
| ALRT-01 | Phase 5 | Complete (2026-12-19) |
| ALRT-02 | Phase 5 | Complete (2026-12-19) |
| ALRT-03 | Phase 5 | Complete (2026-12-19) |
| ALRT-04 | Phase 5 | Complete (2026-12-19) |
| DASH-01 | Phase 6 | Complete (2026-12-19) |
| DASH-02 | Phase 6 | Complete (2026-12-19) |
| MCPV-01 | Phase 7 | Complete (2026-12-19) |
| MCPV-02 | Phase 7 | Complete (2026-12-19) |
| MCPV-03 | Phase 7 | Complete (2026-12-19) |
| MCPV-04 | Phase 7 | Complete (2026-12-19) |
| AI-01 | Phase 7 | Policy locked (`gpt-6-luna`, no calls made) |
| AI-02 | Phase 7 | Optional policy locked (`text-embedding-3-small`) |
| AI-03 | Phase 7 | Complete (enforced; 0 keys/calls) |

**Coverage:**
- v1 requirements: 29 total
- Mapped to phases: 29
- Unmapped: 0 ✓

---
*Requirements defined: 2026-12-19*
*Last updated: 2026-12-19 after Phase 2 completion & AI model policy update*
