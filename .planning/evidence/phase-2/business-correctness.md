# Phase 2 Business Correctness Verification

## 1. Live Service `/metrics` vs. Histogram Reconciliation
Captured simultaneously at Phase 2 T1 (`2026-12-19T08:29:58Z`):

| Service | `fintech_http_requests_total` Sum | `fintech_request_duration_seconds_count` | Match? | `fintech_payment_volume_inr_total` |
|---------|-----------------------------------|------------------------------------------|--------|------------------------------------|
| `payment-gateway` (`:8011`) | `475.0` | `475.0` | **EXACT** | `₹814,402.46` |
| `ledger-service` (`:8012`) | `475.0` | `475.0` | **EXACT** | `0.0` (by design) |
| `fraud-check` (`:8013`) | `475.0` | `475.0` | **EXACT** | `0.0` (by design) |

*Note*: All 3 services recorded the exact same `475` transactions since restart, proving zero lost increments and zero counter collisions.

## 2. Prometheus Window Reconciliation (`325.15s`, Clean-Start `:19090`)
- **`fintech_http_requests_total` delta**: **`1,170.0`** requests (`3.5983 rps` average)
- **`fintech_request_duration_seconds_count` delta**: **`1,170.0`** requests (**`0.0` difference!**)
- **PromQL `sum(rate(fintech_http_requests_total[5m]))`**: **`3.6207 req/s`**
- **PromQL `sum(rate(fintech_request_duration_seconds_count[5m]))`**: **`3.6207 req/s`** (**exact match to 4 decimals!**)
- **INR Volume delta (5m)**: **`₹648,534.67`** (`₹119,672.90/min`, PromQL `1,936.69 INR/s`)
- **All 12 `(corridor, merchant_tier)` combinations populated**:
  - `upi_collect`: `enterprise` (`₹121,432.71`), `retail` (`₹108,181.32`), `smb` (`₹85,370.44`)
  - `imps`: `retail` (`₹105,839.62`), `enterprise` (`₹61,060.95`), `smb` (`₹54,289.54`)
  - `card_3ds`: `retail` (`₹68,590.98`), `enterprise` (`₹68,445.86`), `smb` (`₹26,606.60`)
  - `upi_qr`: `retail` (`₹54,313.99`), `enterprise` (`₹36,281.51`), `smb` (`₹23,162.30`)
  - Total across 12 series at scrape time: **`₹813,575.82`** (within 1 single payment tick of `:8011`'s `₹814,402.46` queried ~2s later).

## 3. Baseline `rate()` Bug Fixed
- **Before (Phase 1)**: `sum(rate(fintech_http_requests_total[1m|5m]))` = **`0.0`** (every `tx_id`/`request_id` series had only 1 sample).
- **After (Phase 2)**:
  - Live `:9090`: `1m` = **`3.6000 req/s`**, `5m` = **`3.6207 req/s`**
  - Clean `:19090`: `1m` = **`3.6000 req/s`**, `5m` = **`3.6207 req/s`**

## 4. Label Schema Verification (Clean-Start Prometheus)
- **`fintech_http_requests_total`**: `['__name__', 'corridor', 'endpoint', 'instance', 'job', 'merchant_tier', 'service', 'status_code']`
- **`fintech_payment_volume_inr_total`**: `['__name__', 'corridor', 'instance', 'job', 'merchant_tier', 'service', 'status']`
- **Zero** `user_id`, `tx_id`, `request_id`, `instance_ip`, `exported_service`, or `*_created` series!

## 5. Alloy Remote-Write & Collision Check
- `prometheus_remote_storage_samples_total` delta: **`4,290`**
- `prometheus_remote_storage_samples_failed_total` delta: **`0`**
- `prometheus_remote_storage_samples_retried_total` delta: **`0`**
- Alloy error/duplicate/rejected log lines (last 10m): **`0`**
- Prometheus error/duplicate/rejected log lines (last 10m): **`0`**
