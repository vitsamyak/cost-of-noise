# Concerns, Telemetry Traps & Risks

*Mapped from repository inspection on 2026-12-19.*

## Intentional Track 2 Over-Instrumentation Traps (To Optimize Post-Baseline)

1. **Trap 1 — Unbounded Metric Cardinality (`services/common/telemetry.py` + `telemetry/alloy/config.alloy`)**
   - `fintech_http_requests_total` exports `user_id`, `tx_id`, `request_id`, `instance_ip` (5,000 users × unbounded UUID `tx_id` and `request_id`).
   - `fintech_payment_volume_inr_total` exports `user_id`, `tx_id`.
   - `prometheus.relabel "passthrough"` in `config.alloy` forwards every label untouched.

2. **Trap 2 — Verbose Log Flood & PII Leaks (`services/common/telemetry.py` + `telemetry/alloy/config.alloy`)**
   - `start_debug_heartbeat()` logs `DEBUG heartbeat_ok ...` every `2.0s` per service (3 services = ~1.5 lines/sec baseline just from heartbeats).
   - Every `/health` endpoint logs `DEBUG health_probe` (3 probes per `0.75s` tick = ~4 lines/sec baseline).
   - `emit_noisy_request_logs()` logs 2 `DEBUG` lines per `/pay` including `email=<customer_email>` and `card_last4=<card_last4>`.
   - `fraud-check` logs `user_id=` on `DEBUG fraud_feature_lookup` and `ERROR fraud_model_timeout`.
   - `ledger-service` logs `user_id=` on `DEBUG ledger_precheck`.
   - `loki.process "passthrough"` drops and redacts nothing.

3. **Trap 3 — 100% Unfiltered Trace Ingestion (`telemetry/alloy/config.alloy`)**
   - `FastAPIInstrumentor` traces every `/health` and `/metrics` request in addition to `/pay`, `/fraud/score`, `/ledger/record`.
   - `otelcol.processor.batch.default` forwards 100% of spans directly to Tempo (`otelcol.exporter.otlp.tempo`).
   - No `otelcol.connector.spanmetrics` (RED metrics with exemplars before sampling) exists.
   - No `otelcol.processor.tail_sampling` exists.

4. **Trap 4 — Noisy & Flapping Alerts (`telemetry/grafana/provisioning/alerting/noisy-alerts.yaml`)**
   - `noisy_latency_flap_1`: P95 > `20ms` (`for: 0s`) — constantly fires on normal 30–80ms traffic.
   - `noisy_latency_flap_2_dup`: P90 > `15ms` (`for: 0s`) — redundant duplicate rule on different `team: payments-backup`.
   - `noisy_traffic_present`: `sum(rate(fintech_http_requests_total[1m])) > 0` (`for: 0s`, `severity: info`) — fires whenever any traffic arrives.
   - `noisy_series_warning`: `prometheus_tsdb_head_series > 200` (`for: 0s`) — continuous symptomless noise without fixing labels.
   - **Zero** actionable alerts exist for `5xx` burn, realistic P95 degradation (e.g., >800ms), or HTTP 200 `fintech_silent_settlement_mismatch_total`.

## Subtle Technical Hazards Found During Audit

| Hazard | Location | Impact & Mitigation |
|--------|----------|---------------------|
| **Counter Collision / Lost Aggregation** | `telemetry/alloy/config.alloy` (`prometheus.relabel`) | Naively using `action = "labeldrop"` on `user_id`, `tx_id`, `request_id`, `instance_ip` in `prometheus.relabel` causes multiple distinct counter series in the same scrape to collapse onto the exact same label set, triggering duplicate-sample errors or silent sample drops (undercounting request/volume totals). **Mitigation**: Either aggregate properly (e.g., cumulative/delta aggregation pipeline or coordinated source-level label cleanup + updating `test_payment_flow.py`), AND verify `sum(increase(...))` before vs after matches expected traffic totals! |
| **Test Coupling to High-Cardinality Labels** | `services/tests/test_payment_flow.py#L58-L59` | Asserts `user_id="usr_99991"` and `tx_id=` exist on `/metrics`. Changing `services/common/telemetry.py` without updating the test breaks CI. |
| **Metric Label Schema Mismatch vs Problem Statement** | `services/common/telemetry.py#L27-L37` | `fintech_http_requests_total` uses `status_code` (not `status`) and lacks `corridor` & `merchant_tier`. `fintech_payment_volume_inr_total` has `service`, `status`, `merchant_tier` and lacks `corridor`. Queries/dashboards must match ACTUAL labels (or add `corridor`/`merchant_tier` only if source instrumentation is updated). |
| **Missing `error=True` on Downstream 5xx** | `services/payment_gateway/app.py#L114-L116`, `#L163-L165` | On `fraud_timeout` (`502`) and ledger error (`503`), custom span `payment.authorize` does not set `error=True` explicitly. Tail-sampling MUST match `status_code == ERROR` AND/OR HTTP status >= 500 (not only boolean `error=true`). |
| **HTTP 200 Silent Mismatch Blind Spot** | `services/payment_gateway/app.py#L137-L152` | Returns HTTP `200`, so standard 5xx alerts and status-based tail sampling miss it! Must explicitly retain traces where `fintech.silent_mismatch == true` OR `fintech.ledger_mismatch == true`, preserve `SILENT_SETTLEMENT_MISMATCH` logs, and alert on `fintech_silent_settlement_mismatch_total`. |
| **Low-Memory Container Budgets** | `docker-compose.yml` | `alloy: 256m`, `prometheus: 384m`, `tempo: 384m`, `loki: 256m`, `grafana: 256m`. Keep `tail_sampling` `decision_wait` / `num_traces` bounded for 256MB RAM! |
| **PII Beyond `email=` & `card_last4=`** | `services/fraud_check/app.py#L73` | Even `ERROR fraud_model_timeout` logs `user_id=`. Decide whether `user_id` should be masked in logs while keeping `tx_id` and `trace_id` intact for debugging. |
| **Default Grafana Credentials** | `docker-compose.yml` / `.env.example` | `admin`/`admin` defaults exist for local hackathon use only. Never commit real tokens or `.env`. |
| **Tempo/Loki `user: "root"`** | `docker-compose.yml` | Intentional starter-kit workaround for Docker volume permissions on single-user laptops. Do not remove or delete volumes. |
| **Docker Desktop Blocker** | Host Windows environment | `docker version` returns `Error response from daemon: Docker Desktop is unable to start`. Blocks baseline capture, live Alloy reload, Grafana dashboard testing, `mcp-grafana` live verification, and `--replay-faults`. |
| **Missing `mcp-grafana` / `pytest` on host** | Host Windows environment | Neither `mcp-grafana`, `uvx`, nor `pytest` found on `PATH`. Must install/configure `mcp-grafana` before Phase 7. |
| **Missing Dashboards Directory** | `telemetry/grafana/provisioning/` | No `dashboards/` provisioning folder exists yet. Must add provider YAML + dashboard JSON. |
