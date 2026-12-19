# Baseline Collection Strategy

*Captured 2026-12-19 — **Status: COMPLETE** (see `.planning/evidence/baseline/baseline-summary.md`).*
*Rule: Capture and archive this baseline BEFORE editing any Alloy, Prometheus, Loki, Tempo, alerting, or telemetry configuration.*

## 1. Environment & Snapshot Parameters

Record these exact values into `.planning/evidence/baseline/metadata.json` (or `.md`):

| Field | Value to Record |
|-------|-----------------|
| Timestamp (Start / End, ISO-8601 UTC & IST) | *(pending capture)* |
| Git Branch | `feature/sanshrey-observability` |
| Git Commit SHA | *(run `git rev-parse HEAD` at capture time)* |
| `TRAFFIC_INTERVAL_S` | Default `0.75` (record actual runtime value from container env, do NOT read/print `.env` secrets) |
| `HEARTBEAT_INTERVAL_S` | Default `2.0` (record actual runtime value from container env) |
| `INITIAL_FAULT_MODE` | Default `normal` |
| Original Config Snapshot | SHA-256 hashes + copy of `telemetry/alloy/config.alloy`, `telemetry/prometheus/prometheus.yml`, `telemetry/loki/loki.yaml`, `telemetry/tempo/tempo.yaml`, `telemetry/grafana/provisioning/alerting/noisy-alerts.yaml` |
| Docker Stack Health | Output of `docker compose ps` and `docker stats --no-stream` |

## 2. Reproducible Window Protocol

1. **Startup**: `docker compose up --build -d` (do NOT delete volumes; if volumes hold prior test runs, record that fact explicitly).
2. **Warm-up Window**: `5 minutes` in `normal` mode so Prometheus TSDB, Loki chunks, Tempo ingester, and 1m/5m rate windows stabilize.
3. **Measurement Window (Normal Load)**: `5 minutes` in `normal` mode — execute all queries below at T+0 (end of warm-up) and T+5m, saving raw JSON responses to `.planning/evidence/baseline/`.
4. **Measurement Window (Alert Noise Audit)**: Capture all Grafana alert instances (`Fintech-Noise` folder) firing during normal traffic.
5. **Measurement Window (Baseline Fault Replay)**: Run `docker compose exec traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15` and record baseline detection behavior before restoring `normal`.
6. **Container Unit Tests**: Record `docker compose exec payment-gateway pytest -q` output.

> **Fairness Rule**: Post-optimization ("After") measurements MUST use the exact same `TRAFFIC_INTERVAL_S`, `HEARTBEAT_INTERVAL_S`, warm-up duration, measurement duration, and queries.

## 3. Exact Baseline Queries

### A. Prometheus (Metrics & Cardinality) — `http://localhost:9090`
```promql
# Active head series
prometheus_tsdb_head_series

# Sample ingestion rate (samples/sec)
rate(prometheus_tsdb_head_samples_appended_total[5m])

# Cardinality per fintech metric
count({__name__=~"fintech_.*"}) by (__name__)

# Top series count on request counter
count(fintech_http_requests_total) by (service, endpoint)

# Total request rate (reconciliation baseline)
sum(rate(fintech_http_requests_total[5m])) by (service, endpoint)

# Total INR payment volume rate (reconciliation baseline)
sum(rate(fintech_payment_volume_inr_total[5m])) by (service, status, merchant_tier)

# P95 latency
histogram_quantile(0.95, sum by (le, service, endpoint) (rate(fintech_request_duration_seconds_bucket[5m])))

# Silent settlement mismatch rate (expect 0 in normal mode)
sum(rate(fintech_silent_settlement_mismatch_total[5m])) by (service, corridor)
```

### B. Loki (Logs & PII Exposure) — `http://localhost:3100`
```logql
# Ingested bytes/sec (1m and 5m)
sum(bytes_rate({service_name=~".+"}[5m]))

# Ingested bytes total over 5m window
sum(bytes_over_time({service_name=~".+"}[5m]))

# Ingested lines/sec
sum(rate({service_name=~".+"}[5m]))

# Breakdown: heartbeat DEBUG noise
sum(rate({service_name=~".+"} |= "heartbeat_ok" [5m]))

# Breakdown: /health probe noise
sum(rate({service_name=~".+"} |= "health_probe" [5m]))

# PII audit: raw customer emails
sum(count_over_time({service_name=~".+"} |~ "email=[^\\s]+@[^\\s]+" [5m]))

# PII audit: raw card last-4 metadata
sum(count_over_time({service_name=~".+"} |~ "card_last4=[0-9]{4}" [5m]))

# Audit signal check: WARN/ERROR/SILENT_SETTLEMENT_MISMATCH
sum(count_over_time({service_name=~".+"} |~ "(WARN|ERROR|SILENT_SETTLEMENT_MISMATCH)" [5m]))
```

### C. Tempo / Alloy (Traces & Spans/sec) — `http://localhost:9090` (scraping `alloy:12345`) & `http://localhost:3200`
```promql
# Spans accepted vs exported by Alloy (check actual metric names exposed on alloy:12345/metrics!)
rate(otelcol_receiver_accepted_spans_total[5m])
rate(otelcol_exporter_sent_spans_total[5m])

# Memory usage check on Alloy / LGTM containers (also capture docker stats --no-stream)
process_resident_memory_bytes{job="alloy"}
```
Also verify Tempo `/api/search` endpoint count for:
- total recent traces in 5m window
- traces containing `http.target="/health"` or `url.path="/health"`
- traces with `fintech.silent_mismatch=true` (during replay)
- traces with `duration > 800ms` (during replay)

### D. Grafana Alerting — `http://localhost:3000`
- Capture `GET /api/prometheus/grafana/api/v1/alerts` (authenticated) and `GET /api/v1/provisioning/alert-rules` to document exact firing state of all 4 `Fintech-Noise` rules.

## 4. Before vs. After Comparison Template (NO FABRICATED VALUES)

| Metric | Query / Source | Before (Baseline) | After (Optimized) | Delta / % Change | Timestamp |
|--------|----------------|-------------------|-------------------|------------------|-----------|
| Active TSDB Series | `prometheus_tsdb_head_series` | `6,146` → **`9,176`** (+3,030 / 317s) | **`1,460`** clean (`+2`/5m live) | **`-84.09%`** head / **`-97.95%`** growth | `2026-12-19T08:29:58Z` |
| Sample Ingestion Rate (samples/s) | `sum(rate(prometheus_tsdb_head_samples_appended_total[5m]))` | **`731.25`** (delta avg: `711.45`) | **`101.75`** clean / **`116.95`** live | **`-86.09%`** clean / **`-84.01%`** live | `2026-12-19T08:29:58Z` |
| `fintech_http_requests_total` Series | `count(fintech_http_requests_total)` | **`2,878`** | **`17`** | **`-99.41%`** | `2026-12-19T08:29:58Z` |
| `fintech_payment_volume_inr_total` Series | `count(fintech_payment_volume_inr_total)` | **`953`** | **`12`** | **`-98.74%`** | `2026-12-19T08:29:58Z` |
| Loki Bytes/sec | `sum(bytes_rate({service_name=~".+"}[5m]))` | **`9,742.12`** B/s | **`2,305.00`** B/s | **`-76.34%`** | `2026-12-19T08:48:06Z` |
| Loki Bytes (5m window) | `sum(bytes_over_time({service_name=~".+"}[5m]))` | **`2,922,635`** B | **`691,499`** B | **`-76.34%`** | `2026-12-19T08:48:06Z` |
| Loki Lines/sec | `sum(rate({service_name=~".+"}[5m]))` | **`14.86`** lines/s | **`3.58`** lines/s | **`-75.91%`** | `2026-12-19T08:48:06Z` |
| Raw Email PII Hits (5m) | LogQL regex audit | **`362`** | **`0`** | **`-100.00%`** | `2026-12-19T08:48:06Z` |
| Raw `card_last4` Hits (5m) | LogQL regex audit | **`362`** | **`0`** | **`-100.00%`** | `2026-12-19T08:48:06Z` |
| Tempo Spans/sec Exported | `rate(otelcol_exporter_sent_spans_total[5m])` | **`32.59`** (delta avg: `32.37`) | **`3.00`** spans/s | **`-90.74%`** | `2026-12-19T08:56:24Z` |
| Noisy Alerts Firing (Normal Mode) | Grafana Alerting API | **`3`** firing / `4` rules | **`0`** firing / `4` actionable rules | **`-100.00%`** | `2026-12-19T08:59:50Z` |
| Critical Fault Traces Retained (%) | Fault replay audit | Baseline: 28/28 `503`, 44/44 mismatch, 13/14 `fraud_timeout` | **`42/42` mismatch, `40/40` `5xx`, `32/32` high-value** | **`100.00%`** | `2026-12-19T08:57:30Z` |
| Alloy Memory (MiB cgroup / RSS) | `docker stats` / `process_resident_memory_bytes` | **`168.2`** MiB cgroup (`305.28` MiB RSS) | **`175.2`** MiB cgroup | Within `256 MiB` | `2026-12-19T08:56:24Z` |
