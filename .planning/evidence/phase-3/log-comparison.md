# Phase 3 Log Comparison & PII Protection (Before vs. After)

Formula: `Reduction (%) = ((Before - After) / Before) * 100`.

## Measurement Windows
- **Before (Phase 1 Baseline)**: `2026-12-19T08:08:32Z` → `08:13:49Z` (`317.32s`), `TRAFFIC_INTERVAL_S=0.75`, `HEARTBEAT_INTERVAL_S=2.0`, `normal` mode.
- **After (Phase 3 Optimized)**: `2026-12-19T08:42:44Z` → `08:48:06Z` (`322.60s`), identical settings & `normal` mode (entire `5m` Loki lookback strictly post-reload).

## Core Results

| Metric | Before (Phase 1) | After (Phase 3) | Reduction % |
|--------|------------------|-----------------|-------------|
| Loki `bytes_over_time[5m]` | `2,922,635` B (`~2.79 MiB`) | **`691,499` B** (`~675 KiB`) | **`76.34%`** |
| Loki `bytes_rate[5m]` | `9,742.12` B/s | **`2,305.00` B/s** | **`76.34%`** |
| Alloy wire push (`loki_write_sent_bytes_total` delta) | `477,092` B | **`166,533` B** | **`65.09%`** |
| Loki `count_over_time[5m]` | `4,459` lines | **`1,074` lines** (`358` per service) | **`75.91%`** |
| Loki `rate[5m]` | `14.86` lines/s | **`3.58` lines/s** | **`75.91%`** |
| `DEBUG` lines (5m) | `3,373` (75.6%) | **`0`** | **`100.00%`** |
| `DEBUG heartbeat_ok` lines (5m) | `450` | **`0`** (Alloy dropped `486`) | **`100.00%`** |
| `DEBUG health_probe` lines (5m) | `1,113` | **`0`** (Alloy dropped `1,188`) | **`100.00%`** |
| `raw_email` PII lines (5m) | `362` | **`0`** (bare emails also `0`) | **`100.00%`** |
| `raw_card_last4` PII lines (5m) | `362` | **`0`** | **`100.00%`** |
| `raw_user_id` lines (5m) | `1,086` | **`0`** | **`100.00%`** |
| `INFO payment_completed` preserved | `362` | **`358`** (100% of traffic in window) | Retained |

## Fault Audit Log Preservation & Redaction Check (Separate Window)
Executed `2026-12-19T08:48:07Z` → `08:48:38Z` (`gateway_503`, `silent_mismatch`, `fraud_timeout`, restored to `normal`):
- `WARN fault_mode_changed`: **`3`** (preserved)
- `ERROR payment_gateway_rejected` (`gateway_503`): **`8`** (preserved)
- `ERROR SILENT_SETTLEMENT_MISMATCH`: **`10`** (preserved, Tempo trace lookup HTTP **`200`**)
- `WARN ledger_amount_divergence`: **`10`** (preserved)
- `ERROR fraud_model_timeout`: **`4`** (preserved)
  - Raw `user_id=usr_*`: **`0`**
  - Redacted `user_id=[REDACTED_USER]`: **`4 / 4` (100%)**
- Normal `INFO payment_completed` → Tempo trace lookup: HTTP **`200`** (verified).

*No raw PII is stored in any evidence file.*
