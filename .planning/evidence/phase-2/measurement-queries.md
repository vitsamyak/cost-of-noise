# Phase 2 Measurement Queries & Reproducibility

## Setup
- **Live Stack Prometheus**: `http://localhost:9090` (unchanged volumes; retains historical Phase 1 series).
- **Clean-Start Ephemeral Prometheus**: `prom-clean-phase2` (`prom/prometheus:v3.0.1`, `--rm`, port `19090:9090`, same flags `--storage.tsdb.retention.time=6h --web.enable-remote-write-receiver --enable-feature=exemplar-storage`, mirroring exact scrape jobs & `fintech_metrics_guard` relabel rules). Stopped and removed after capture.
- **Window**: `2026-12-19T08:24:33.023295+00:00` → `08:29:58.176950+00:00` (`325.15s`), `TRAFFIC_INTERVAL_S=0.75`, `HEARTBEAT_INTERVAL_S=2.0`, `normal` mode.

## Key PromQL Queries
```promql
# Total TSDB head series
prometheus_tsdb_head_series

# Sample ingestion rate (5m)
rate(prometheus_tsdb_head_samples_appended_total[5m])

# Active bounded fintech series (live :9090 — excludes retained Phase 1 series)
count({__name__=~"fintech_.*", user_id="", tx_id="", request_id="", instance_ip=""}) by (__name__)

# Clean-start fintech series (:19090)
count({__name__=~"fintech_.*"}) by (__name__)

# Forbidden label audit (target 0)
count({__name__=~"fintech_.*", user_id=~".+"})
count({__name__=~"fintech_.*", tx_id=~".+"})
count({__name__=~"fintech_.*", request_id=~".+"})
count({__name__=~"fintech_.*", instance_ip=~".+"})

# Duplicate exported_service & *_created audit (target 0)
count({__name__=~"fintech_.*", exported_service=~".+"})
count({__name__=~"fintech_.*_created"})

# Request rate & histogram reconciliation (fixed!)
sum(rate(fintech_http_requests_total[5m]))
sum(rate(fintech_request_duration_seconds_count[5m]))

# INR payment volume breakdown
sum(fintech_payment_volume_inr_total) by (corridor, merchant_tier, status)
```

## Alloy Remote Storage Checks (`http://localhost:12345/metrics`)
- `prometheus_remote_storage_samples_total`
- `prometheus_remote_storage_samples_failed_total`
- `prometheus_remote_storage_samples_retried_total`
- `prometheus_remote_storage_samples_dropped_total` *(not emitted by Alloy v1.5.1)*
- Container log scan for `duplicate sample`, `out of order`, `rejected`, `level=error`, `failed to send`.

## Direct Service Reconciliation
- `GET http://localhost:8011/metrics` (`payment-gateway`)
- `GET http://localhost:8012/metrics` (`ledger-service`)
- `GET http://localhost:8013/metrics` (`fraud-check`)
