# Phase 4 Trace Optimization Comparison (Before vs. After)

Formula: `Reduction (%) = ((Before - After) / Before) * 100`.

## Measurement Windows
- **Before (Phase 1 Baseline)**: `2026-12-19T08:08:32Z` → `08:13:49Z` (`317.32s`), `TRAFFIC_INTERVAL_S=0.75`, `normal` mode.
- **After (Phase 4 Optimized)**: `2026-12-19T08:51:00Z` → `08:56:24Z` (`323.15s`), identical settings & `normal` mode.

## Core Trace Reduction Results

| Metric | Before (Phase 1) | After (Phase 4) | Reduction % |
|--------|------------------|-----------------|-------------|
| Spans accepted/s (input rate) | `32.87` spans/s | `32.59` spans/s | — (equivalent load) |
| **Spans exported/s to Tempo** | **`32.37` spans/s** | **`3.00` spans/s** | **`90.74%`** |
| Exported / Accepted ratio | `98.48%` (~100%) | **`9.20%`** | — |
| **Tempo root traces (5m window)** | **`1,654` traces** | **`56` traces** (all `POST /pay`) | **`96.61%`** |
| `/health` traces in Tempo (5m) | `1,176` | **`0`** | **`100.00%`** |
| `/metrics` traces in Tempo (5m) | `96` | **`0`** | **`100.00%`** |
| Routine `200` payment sampling | `100%` | **`31 / 392` (`7.91%`)** | Target `5–10%` ✓ |
| High-value INR (`>= 5000`) retained | `100%` | **`32 / 32` (`100%`)** | Zero drops ✓ |
| Policy eval errors / Dropped too early | — | **`0 / 0`** | Clean ✓ |
| Alloy memory usage | `168.2 MiB / 256 MiB` | **`175.2 MiB / 256 MiB` (68.44%)** | Bounded ✓ |

## Pre-Sampling `spanmetrics` Accuracy & Exemplars
- **`traces_spanmetrics_calls_total`**: **`1,714` exemplars** (`trace_id` + `span_id` stored in Prometheus)
- **`traces_spanmetrics_duration_milliseconds_bucket`**: **`7,688` exemplars**
- **`POST /pay` RPS (5m)**: `spanmetrics` = **`1.2035`** vs app metric = **`1.2069`** (`99.72%` exact agreement!)
- **`POST /pay` P95 latency (5m)**: `spanmetrics` = **`97.96 ms`** vs app metric = **`97.82 ms`** (`0.14 ms` difference!)

## Critical Fault Trace Retention (Separate Replay Window)
`2026-12-19T08:56:28Z` → `08:57:30Z` (`--replay-faults --duration 15`, restored to `normal`):
- **`silent_mismatch` traces**: **`42 / 42` (`100.00%` retained!)**
- **`5xx` error traces (`502` + `503`)**: **`40 / 40` (`100.00%` retained!)** *(includes all 13 `fraud_timeout` `502` traces lacking explicit `error=true`)*
- **`span.error=true` (`gateway_503`)**: **`27`** retained
- **Slow (`> 800ms`) traces**: **`29`** retained
- **High-value INR traces during replay**: **`11`** retained
- **`/health` traces during replay**: **`0`**
