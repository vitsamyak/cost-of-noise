# Baseline Fault Replay Evidence (Before Optimization)

*Executed **separately** after completing the 5-minute normal baseline window (`2026-12-19T08:08:32Z` → `08:13:49Z`).*

## Execution Metadata
- **Command**: `docker compose exec -T traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15`
- **Replay Start (UTC)**: `2026-12-19T08:14:25.012272+00:00`
- **Replay End (UTC)**: `2026-12-19T08:15:28.341844+00:00`
- **Post-Flush Query Check (UTC)**: `2026-12-19T08:15:40.364134+00:00`
- **Exit Code**: `0`
- **Post-Replay Gateway State**: `{"status": "ok", "service": "payment-gateway", "mode": "normal"}`
- **Replay Sequence**: `gateway_503` (15s) → `slow_settlement` (15s) → `silent_mismatch` (15s) → `fraud_timeout` (15s) → restored `normal`

## Fault Visibility Matrix (Unoptimized Baseline)

| Fault Mode | Metrics (Prometheus) | Logs (Loki, counts only) | Traces (Tempo TraceQL) | Alerts (Grafana) |
|------------|---------------------|--------------------------|------------------------|------------------|
| `gateway_503` | `payment-gateway status_code="503"`: **28** | `payment_gateway_rejected` (`ERROR`): **28** | `span.error=true`: **28** | **NO dedicated alert** (only 3 legacy noise alerts firing) |
| `slow_settlement` | `payment-gateway` P95 (2m): **2.0795s** (vs `0.0973s` normal) | `INFO payment_completed` (normal log line) | `duration > 800ms`: **27** *(combined with `fraud_timeout`)*; note `{ span.fintech.settlement_delay_s > 0 }` returned `0` (verify TraceQL float literal syntax in Phase 4/7) | Only broken 20ms/15ms noise alerts (already firing during normal traffic!) |
| `silent_mismatch` | `fintech_silent_settlement_mismatch_total`: **44** total (`upi_collect`: 13, `imps`: 12, `card_3ds`: 11, `upi_qr`: 8). *Absent in Prometheus until first mismatch.* | `SILENT_SETTLEMENT_MISMATCH` (`ERROR`): **44**; `ledger_amount_divergence` (`WARN`): **44** | `span.fintech.silent_mismatch=true \|\| span.fintech.ledger_mismatch=true`: **44** | **NO dedicated alert** (HTTP 200 blind spot!) |
| `fraud_timeout` | `fraud-check status_code="504"`: **14**; `payment-gateway status_code="502"`: **14** | `fraud_model_timeout` (`ERROR`): **14**; `downstream_http_error`: **0** | `fraud-check && duration > 1s`: **13** *(1 trace may still have been flushing at T+12s; combined `http_5xx_status_traces`: **41** vs 42 total HTTP errors)* | **NO dedicated alert** |

## Cross-Signal Reconciliation
- **HTTP Errors**: `28` (`503`) + `14` (`502`) = **`42`** — matches `fintech_request_duration_seconds_count{service="payment-gateway", status="error"} = 42`.
- **Total `ERROR` Log Lines**: `28` (`gateway_503`) + `44` (`SILENT_SETTLEMENT_MISMATCH`) + `14` (`fraud_model_timeout`) = **`86`** — exact match with Loki `level="ERROR"` count (`86`).
- **Total `WARN` Log Lines**: `44` (`ledger_amount_divergence`) + `5` (`fault_mode_changed` across 4 modes + restore) = **`49`** — exact match with Loki `level="WARN"` count (`49`).
- **Alert State Unchanged**: Identical before and after replay (`3` legacy noise alerts firing continuously, `Traffic Active Noise Ping` stuck in `Normal` due to `rate()==0` bug).

## Baseline Unit Tests
Executed prior to fault replay:
```text
docker compose exec -T payment-gateway pytest -q
4 passed, 1 warning in 0.71s
```
