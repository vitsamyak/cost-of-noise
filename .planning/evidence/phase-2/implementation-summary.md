# Phase 2 Implementation Summary

## Scope Check
- **Branch**: `feature/sanshrey-observability` (unchanged)
- **Modified files**:
  - `services/common/telemetry.py` — disabled `*_created` metrics, added bounded label allowlist sanitizers (`service`, `endpoint`, `corridor`, `merchant_tier`, `status_code`), removed `user_id`, `tx_id`, `request_id`, `instance_ip` from `fintech_http_requests_total` and `fintech_payment_volume_inr_total`, added `corridor` dimension to both counters while preserving metric names and call-site compatibility.
  - `services/payment_gateway/app.py` — 3 minimal telemetry lines: sanitize `req.corridor` on `FINTECH_SILENT_MISMATCH_TOTAL` and pass `corridor=req.corridor` to `record_high_cardinality_metric`. Zero business/fault logic changed.
  - `services/ledger_service/app.py` — 1 minimal telemetry line: pass `corridor=entry.corridor` to `record_high_cardinality_metric`. Zero business logic changed.
  - `telemetry/alloy/config.alloy` — replaced `prometheus.relabel.passthrough` with `prometheus.relabel.fintech_metrics_guard` (drops duplicate `exported_service` label, defensively drops any *series* carrying forbidden labels instead of blind counter `labeldrop`, defensively drops `fintech_.*_created`). Untouched: `otelcol.*` (Phase 4) and `loki.process.*` (Phase 3).
  - `services/tests/test_payment_flow.py` — replaced obsolete assertions expecting `user_id`/`tx_id` on `/metrics` with bounded business-label assertions.
  - `services/tests/test_metrics_optimization.py` — new 5-test regression suite.
- **Strictly untouched**: `services/frontend/**`, `.env`, payment/fault business logic, log pipeline, trace pipeline, alerts, dashboards, Docker volumes, Phase 1 baseline evidence.

## Remaining Risks (Carry Forward)
1. **Historical Phase 1 series in live Prometheus (`:9090`)**: Total `head_series` reads `15,289` until normal TSDB compaction / `6h` retention expires them (no new high-cardinality series are arriving: `+2` over 5m).
2. **`Traffic Active Noise Ping` alert may now start firing!** Because `sum(rate(fintech_http_requests_total[1m]))` is now accurately `3.6 req/s` instead of `0.0`, the legacy starter alert in `noisy-alerts.yaml` (`> 0 req/s`) will now correctly reflect its broken noisy design until Phase 5 removes it!
3. **`fintech_silent_settlement_mismatch_total` still absent until first mismatch** (`prometheus_client` exports labeled counters lazily on first `.labels()`). Handled in Phase 5 alerting (`noDataState: OK`).
4. **Log noise/PII & unfiltered traces still active** — intentionally deferred to Phases 3 & 4.
5. **Alloy memory at `153.0 / 256 MiB` (59.8%)** — stabilized, still needs careful tuning in Phase 4 when adding `tail_sampling`.

## Phase 3 Readiness
Ready for **Phase 3: Log Optimization & PII Protection** (`loki.process` stages in `telemetry/alloy/config.alloy` — drop `DEBUG heartbeat_ok` and `health_probe`, redact `email=`, `card_last4=`, and evaluate `user_id=` masking while preserving `WARN`, `ERROR`, `SILENT_SETTLEMENT_MISMATCH`, and `traceid` correlation).
