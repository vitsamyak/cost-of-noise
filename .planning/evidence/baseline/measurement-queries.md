# Measurement Queries & Reproducibility Guide (Baseline)

All baseline evidence in this directory was collected from the unmodified starter-kit stack on branch `feature/sanshrey-observability` at commit `33f78ae63ee3d8b74617bef110e13e16892c9321`.

## Measurement Protocol
- **Startup**: Stack brought up with `docker compose up --build -d` at `2026-12-19T08:00:30-32Z` (all 10 containers running, 0 restarts, zero volumes deleted).
- **Warm-up**: ~8 minutes of continuous `normal` traffic (`TRAFFIC_INTERVAL_S=0.75`, `HEARTBEAT_INTERVAL_S=2.0`, `INITIAL_FAULT_MODE=normal`).
- **Normal Baseline Window**:
  - `T0`: `2026-12-19T08:08:32.357723+00:00`
  - `T1`: `2026-12-19T08:13:49.676538+00:00`
  - Duration: `317.32s` (~5m 17s)
- **Fault Replay Window**: Executed separately *after* T1 using `docker compose exec -T traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15`, then restored to `normal`.
- **PII Policy**: Zero raw customer emails, `card_last4` digits, `user_id` values, or secrets are stored in any evidence file. Only counts and SHA-256 hash prefixes are recorded.

## 1. Prometheus Queries (`http://localhost:9090/api/v1/query`)

| Purpose | Query | Unit |
|---------|-------|------|
| Active head series | `prometheus_tsdb_head_series` | series |
| Sample ingestion rate (5m) | `rate(prometheus_tsdb_head_samples_appended_total[5m])` | samples/sec |
| Series per fintech metric | `count({__name__=~"fintech_.*"}) by (__name__)` | series |
| `fintech_http_requests_total` by svc/endpoint | `count(fintech_http_requests_total) by (service, endpoint)` | series |
| Unique `user_id` on request counter | `count(count by (user_id) (fintech_http_requests_total))` | unique values |
| Unique `tx_id` on request counter | `count(count by (tx_id) (fintech_http_requests_total))` | unique values |
| Unique `request_id` on request counter | `count(count by (request_id) (fintech_http_requests_total))` | unique values |
| Unique `instance_ip` on request counter | `count(count by (instance_ip) (fintech_http_requests_total))` | unique values |
| Global label value counts | `GET /api/v1/label/<label>/values` (length only) | unique values |
| Total requests (T1 sum & T1-T0 delta) | `sum(fintech_http_requests_total)` | requests |
| Histogram request count rate (5m) | `sum(rate(fintech_request_duration_seconds_count[5m]))` | req/sec |
| Total INR volume (T1 sum & T1-T0 delta) | `sum(fintech_payment_volume_inr_total)` | INR |
| Payment volume by tier/status | `sum(fintech_payment_volume_inr_total) by (service, status, merchant_tier)` | INR |
| P95 latency overall (5m) | `histogram_quantile(0.95, sum by (le) (rate(fintech_request_duration_seconds_bucket[5m])))` | seconds |
| P95 latency by service/endpoint (5m) | `histogram_quantile(0.95, sum by (le, service, endpoint) (rate(fintech_request_duration_seconds_bucket[5m])))` | seconds |
| Broken rate() diagnostic (1m/5m) | `sum(rate(fintech_http_requests_total[1m]))` / `[5m]` | req/sec |
| Alloy span rates (5m) | `sum(rate(otelcol_receiver_accepted_spans_total[5m]))` & `sum(rate(otelcol_exporter_sent_spans_total[5m]))` | spans/sec |
| Prometheus RSS | `process_resident_memory_bytes{job="prometheus"}` | bytes |

*Note*: `prometheus_remote_write_*` counters returned `null` because Grafana Alloy `v1.5.1` uses `prometheus_remote_storage_*` naming; marked explicitly as `null` in `metrics-before.json`.

## 2. Loki Queries (`http://localhost:3100/loki/api/v1/query`, `time=<T1_unix>`)

| Purpose | LogQL Query | Unit |
|---------|-------------|------|
| Total ingested bytes (5m) | `sum(bytes_over_time({service_name=~".+"}[5m]))` | bytes |
| Byte ingestion rate (5m) | `sum(bytes_rate({service_name=~".+"}[5m]))` | bytes/sec |
| Bytes by service (5m) | `sum by (service_name) (bytes_over_time({service_name=~".+"}[5m]))` | bytes |
| Total lines (5m) | `sum(count_over_time({service_name=~".+"}[5m]))` | lines |
| Lines/sec (5m) | `sum(rate({service_name=~".+"}[5m]))` | lines/sec |
| Lines by level (5m) | `sum by (level) (count_over_time({service_name=~".+"}[5m]))` | lines |
| DEBUG heartbeat noise (5m) | `sum(count_over_time({service_name=~".+"} \|= "heartbeat_ok" [5m]))` (and `bytes_over_time`) | lines / bytes |
| Health probe noise (5m) | `sum(count_over_time({service_name=~".+"} \|= "health_probe" [5m]))` (and `bytes_over_time`) | lines / bytes |
| Raw email exposure count (5m) | `sum(count_over_time({service_name=~".+"} \|~ "email=[^\\s\"]+@[^\\s\"]+" [5m]))` | lines |
| Raw `card_last4` exposure count (5m) | `sum(count_over_time({service_name=~".+"} \|~ "card_last4=[0-9]{4}" [5m]))` | lines |
| `user_id` field exposure count (5m) | `sum(count_over_time({service_name=~".+"} \|~ "user_id=[^\\s\"]+" [5m]))` | lines |
| `WARN` / `ERROR` counts (5m) | `sum(count_over_time({service_name=~".+", level="WARN"}[5m]))` / `level="ERROR"` | lines |
| Silent mismatch log count (5m) | `sum(count_over_time({service_name=~".+"} \|= "SILENT_SETTLEMENT_MISMATCH" [5m]))` | lines |
| Trace ID correlation check | `GET /loki/api/v1/query_range` with `{service_name=~".+"} \|= "<sample_trace_id>"` | matching streams/lines |

## 3. Alloy Direct Metrics (`http://localhost:12345/metrics`, T1 - T0 Deltas)
- `otelcol_receiver_accepted_spans_total`
- `otelcol_receiver_refused_spans_total`
- `otelcol_exporter_sent_spans_total`
- `otelcol_exporter_send_failed_spans_total`
- `otelcol_receiver_accepted_log_records_total`
- `loki_write_sent_entries_total`
- `loki_write_sent_bytes_total` (wire push payload bytes)
- `loki_write_encoded_bytes_total`
- `loki_write_dropped_entries_total`
- `process_resident_memory_bytes`

## 4. Tempo Queries (`http://localhost:3200/api/search`, `start=<T0>`, `end=<T1>`)
- All traces: `limit=5000` (verify `possibly_truncated: false`)
- Health traces: `{ span.http.target="/health" || span.url.path="/health" || name="GET /health" }`
- Metrics scrape traces: `{ span.http.target="/metrics" || span.url.path="/metrics" || name="GET /metrics" }`
- Payment traces: `{ name="POST /pay" || name="payment.authorize" }`
- Error traces: `{ status=error || span.error=true || span.http.status_code>=500 || span.http.response.status_code>=500 }`
- Slow traces (>800ms): `{ duration > 800ms }`
- Silent mismatch traces: `{ span.fintech.silent_mismatch=true || span.fintech.ledger_mismatch=true }`

## 5. Grafana Alerting API (`http://localhost:3000`)
- Provisioned rules: `GET /api/v1/provisioning/alert-rules`
- Active alert instances: `GET /api/prometheus/grafana/api/v1/alerts`
- Folder lookup: `GET /api/folders`

## 6. Container Resource Stats
- `docker stats --no-stream --format '{{json .}}'` captured at both T0 and T1.

## 7. Original Config SHA-256 Hashes
| File | SHA-256 |
|------|---------|
| `telemetry/alloy/config.alloy` | `218B553C1C207091B8E662B5E5F0B16888CC11AC01A22ED28D9A5F87AD90C7DB` |
| `telemetry/prometheus/prometheus.yml` | `D73BA7EAE93DE504C6B6316E7FFED7431558F7722D81BF13B301E5C1AD5E442C` |
| `telemetry/loki/loki.yaml` | `AC18BC93F34CAE5B9FC87200D4BF5608CF55624BC87F80895CC6ACCB60C71E88` |
| `telemetry/tempo/tempo.yaml` | `FDBC5AD5811D4CE56712DDD09E08BBFEB523439C84B0C029D2D636AB9A3C5E13` |
| `telemetry/grafana/provisioning/datasources/datasources.yaml` | `D02CC3ACE7826ACAF8FBDEC63F83033EE6E8D4083376C6A08126F2EDEB863F68` |
| `telemetry/grafana/provisioning/alerting/noisy-alerts.yaml` | `EA0BDF4D0999A3A083BD68E49772A0EC4966AB83E6431B9726AFE2F7853888FF` |
