# Baseline Summary (Phase 1 — Before Optimization)

**Status:** Captured & Verified (unmodified starter-kit stack)  
**Branch / Commit:** `feature/sanshrey-observability` @ `33f78ae63ee3d8b74617bef110e13e16892c9321`  
**Warm-up:** ~8 minutes (`2026-12-19T08:00:30Z` → `08:08:32Z`)  
**Normal Measurement Window:** `2026-12-19T08:08:32.357723+00:00` → `2026-12-19T08:13:49.676538+00:00` (`317.32s`)  
**Traffic Settings:** `TRAFFIC_INTERVAL_S=0.75`, `HEARTBEAT_INTERVAL_S=2.0`, `INITIAL_FAULT_MODE=normal`  
**Volumes:** Preserved intact (no `docker compose down -v`).  
**PII Handling:** Counts only — zero raw emails, card digits, or `user_id` values saved.

## 1. Infrastructure Health
All **10 containers** started cleanly with **0 restarts** (`alloy`, `prometheus`, `tempo`, `loki`, `grafana`, `payment-gateway`, `ledger-service`, `fraud-check`, `traffic-gen`, `fintech-frontend` healthy). Readiness endpoints all returned HTTP `200` at T0 (`loki`, `tempo`, `prometheus`, `alloy`, `grafana`, `frontend`, and all 3 services). Note: `loki:3100/ready` and `tempo:3200/ready` briefly returned HTTP `503` during early startup checks before transitioning to `200 ready`.

Baseline unit tests: `docker compose exec -T payment-gateway pytest -q` → **`4 passed, 1 warning in 0.71s`**.

## 2. Headline Baseline Measurements (Normal Traffic Window, 317.32s)

| Domain | Metric | Measured Baseline Value | Source / Evidence |
|--------|--------|-------------------------|-------------------|
| **Metrics** | `prometheus_tsdb_head_series` | `6,146` (T0) → **`9,176` (T1)** (`+3,030` in `317.32s`, ~`+9.55` series/s) | [metrics-before.json](metrics-before.json) |
| **Metrics** | Sample ingestion rate | **`731.25` samples/s** (PromQL 5m) / **`711.45` samples/s** (`225,758` delta) | [metrics-before.json](metrics-before.json) |
| **Metrics** | `fintech_http_requests_total` series | **`2,878`** (+ `2,878` `_created` series) | [metrics-before.json](metrics-before.json) |
| **Metrics** | `fintech_payment_volume_inr_total` series | **`953`** (+ `953` `_created` series) | [metrics-before.json](metrics-before.json) |
| **Metrics** | Unique unbounded labels | `user_id`: **877**, `tx_id`: **966**, `request_id`: **2,878**, `instance_ip`: **3** | [metrics-before.json](metrics-before.json) |
| **Metrics** | Requests delta (5m) | `1,135` (`3.58` rps) / histogram `1,147` (`3.62` rps) | [metrics-before.json](metrics-before.json) |
| **Metrics** | INR payment volume delta (5m) | **`₹614,753.42`** (`₹116,240.21/min`) | [metrics-before.json](metrics-before.json) |
| **Metrics** | Overall P95 / P90 latency (5m) | `92.7ms` / `84.9ms` (`payment-gateway /pay` P95: `97.3ms`) | [metrics-before.json](metrics-before.json) |
| **Logs** | Loki bytes (`bytes_over_time[5m]`) | **`2,922,635` B** (`~2.79 MiB`, **`9,742.12` B/s**) | [logs-before.json](logs-before.json) |
| **Logs** | Loki lines (`count_over_time[5m]`) | **`4,459` lines** (`14.86` lines/s) — **DEBUG: `3,373` (75.6%)**, INFO: `1,086` (24.4%) | [logs-before.json](logs-before.json) |
| **Logs** | Alloy wire push payload (delta) | `477,092` B (`4,763` entries = `15.01`/s, `0` dropped) | [logs-before.json](logs-before.json) |
| **Logs** | `DEBUG heartbeat_ok` noise (5m) | **`450` lines** / `282,750` B (9.7% of Loki bytes) | [logs-before.json](logs-before.json) |
| **Logs** | `DEBUG health_probe` noise (5m) | **`1,113` lines** / `692,657` B (23.7% of Loki bytes) | [logs-before.json](logs-before.json) |
| **Logs** | PII exposure counts (5m) | `email=`: **`362` lines**, `card_last4=`: **`362` lines**, `user_id=`: **`1,086` lines** | [logs-before.json](logs-before.json) |
| **Logs** | `WARN` / `ERROR` / Mismatch (5m normal) | `0` / `0` / `0` | [logs-before.json](logs-before.json) |
| **Traces** | Spans accepted / exported (delta) | `32.87` / `32.37` spans/s (PromQL 5m: **`32.59` / `32.59` = 100% unfiltered**) | [traces-before.json](traces-before.json) |
| **Traces** | Tempo root traces (5m window) | **`1,654` traces** — **`1,176` `/health` (71.1%)**, **`96` `/metrics` (5.8%)**, `382` `POST /pay` (23.1%) | [traces-before.json](traces-before.json) |
| **Alerts** | Rules / Firing (normal traffic) | **`4` rules / `3` firing** (`Legacy Latency 20ms`, `Duplicate Latency 15ms`, `TSDB > 200`), `1` `Normal` | [alerts-before.json](alerts-before.json) |
| **Resources** | `alloy` cgroup memory / limit | `153.3 MiB` → **`168.2 MiB / 256 MiB` (65.69%)** *(Go RSS: `305.28 MiB`)* | [resource-usage-before.json](resource-usage-before.json) |
| **Resources** | `prometheus` cgroup memory / limit | `68.19 MiB` → **`92.41 MiB / 384 MiB` (24.07%)** *(Go RSS: `141.89 MiB`)* | [resource-usage-before.json](resource-usage-before.json) |
| **Resources** | `tempo` cgroup memory / limit | `213.8 MiB` → **`217.4 MiB / 384 MiB` (56.61%)** | [resource-usage-before.json](resource-usage-before.json) |
| **Resources** | `loki` cgroup memory / limit | `88.12 MiB` → **`90.39 MiB / 256 MiB` (35.31%)** | [resource-usage-before.json](resource-usage-before.json) |
| **Resources** | `grafana` cgroup memory / limit | `83.99 MiB` → **`65.41 MiB / 256 MiB` (25.55%)** | [resource-usage-before.json](resource-usage-before.json) |

## 3. Critical New Discoveries (Beyond Static Audit)
1. **High Cardinality Breaks `rate()` Completely**: `sum(rate(fintech_http_requests_total[1m]))` and `[5m]` both return **`0.0`**, because unique `tx_id`/`request_id` labels ensure each counter series is incremented only once. This is why `Traffic Active Noise Ping` stayed `Normal` instead of firing!
2. **`exported_service` Label Duplication**: Alloy's `prometheus.scrape` sets target label `service=<name>`, causing the app's own `service` label to be renamed to **`exported_service`**.
3. **Structured JSON Log Format in Loki**: OTel logs arrive in Loki as JSON with `"traceid"` (no underscore), `"body"`, `"severity"`, and `"attributes"`. Trace-to-log correlation verified live (`streams=1, lines=1`).
4. **Silent Mismatch Series Absent Until First Error**: `fintech_silent_settlement_mismatch_total` returns **no series** in normal mode until the first mismatch increments it — Phase 5 alerts must handle missing series cleanly (`noDataState: OK`).
5. **Alloy `prometheus_remote_write_*` Metric Naming**: Alloy v1.5.1 exposes `prometheus_remote_storage_*` rather than `prometheus_remote_write_*`; those 3 fields are marked `null` in `metrics-before.json`.
6. **Grafana Default Email Notifier Fails**: Alertmanager logs report `SMTP not configured` on every firing notification cycle (expected on local stack, but noisy in logs).
7. **Grafana Tempo Datasource Health Endpoint**: `GET /api/datasources/uid/tempo/health` returns HTTP `404` in Grafana `11.4.0`, even though `tempo:3200/api/echo`, `/ready`, and `/api/search` work properly.
8. **Alloy Memory Growth**: Alloy cgroup memory grew `+14.9 MiB` in 5 minutes (`65.7%` of `256m` limit) even before adding `tail_sampling` — Phase 4 must bound `decision_wait` / `num_traces` tightly!

## 4. Evidence Files Saved
- [baseline-summary.md](baseline-summary.md)
- [metrics-before.json](metrics-before.json)
- [logs-before.json](logs-before.json)
- [traces-before.json](traces-before.json)
- [alerts-before.json](alerts-before.json)
- [resource-usage-before.json](resource-usage-before.json)
- [fault-replay-before.md](fault-replay-before.md)
- [measurement-queries.md](measurement-queries.md)
