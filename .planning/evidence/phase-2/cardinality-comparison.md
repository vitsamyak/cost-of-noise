# Phase 2 Cardinality Comparison (Before vs. After)

Formula used throughout: `Reduction (%) = ((Before - After) / Before) * 100`.  
No monetary savings are claimed because no explicit vendor pricing model is configured.

## Measurement Windows
- **Before (Phase 1 Baseline)**: `2026-12-19T08:08:32.357723+00:00` → `08:13:49.676538+00:00` (`317.32s`), `TRAFFIC_INTERVAL_S=0.75`, `HEARTBEAT_INTERVAL_S=2.0`, `normal` mode.
- **After (Phase 2 Optimized)**: `2026-12-19T08:24:33.023295+00:00` → `08:29:58.176950+00:00` (`325.15s`), identical traffic settings & `normal` mode.
  - Measured simultaneously on **Live Prometheus (`:9090`)** (retains Phase 1 historical head series because volumes were NOT deleted) AND an **Isolated Clean-Start Prometheus (`:19090`, `--rm` ephemeral container)** with identical image (`prom/prometheus:v3.0.1`), flags, and scrape intervals.

## Core Cardinality & Ingestion Table

| Metric | Before (Baseline) | After — Clean-Start (`:19090`) | After — Live Stack (`:9090`) | Reduction % (Clean-Start vs Before) |
|--------|-------------------|--------------------------------|------------------------------|-------------------------------------|
| `prometheus_tsdb_head_series` | `9,176` (`6,146` → `9,176`) | **`1,460`** (`1,398` → `1,460`) | `15,289` *(retained history; `+2` in 5m)* | **`84.09%`** |
| Head series growth / 5m window | **`+3,030`** (~`+9.55`/s) | **`+62`** *(initial runtime series settle)* | **`+2`** *(flat!)* | **`97.95%`** (live: `99.93%`) |
| Total active `fintech_*` series | **`7,706`** (incl. `*_created`) | **`70`** | **`70`** *(active instant query)* | **`99.09%`** |
| `fintech_http_requests_total` | **`2,878`** | **`17`** (`12` pg + `4` ledger + `1` fraud) | **`17`** | **`99.41%`** |
| `fintech_payment_volume_inr_total` | **`953`** | **`12`** (4 corridors × 3 tiers) | **`12`** | **`98.74%`** |
| `fintech_http_requests_created` | `2,878` | **`0`** | **`0`** | **`100.00%`** |
| `fintech_payment_volume_inr_created` | `953` | **`0`** | **`0`** | **`100.00%`** |
| `fintech_request_duration_seconds_*` | `39` (incl. 3 `_created`) | **`36`** (`30` bucket + `3` count + `3` sum) | **`36`** | **`7.69%`** |
| Sample ingestion rate (`5m` PromQL) | **`731.25` samples/s** | **`101.75` samples/s** | **`116.95` samples/s** | **`86.09%`** (live: **`84.01%`**) |
| Forbidden labels (`user_id`/`tx_id`/`request_id`/`instance_ip`) | `877` / `966` / `2,878` / `3` | **`0 / 0 / 0 / 0`** | **`0 / 0 / 0 / 0`** *(active)* | **`100.00%`** |
| Duplicate `exported_service` series | Present on all `fintech_*` | **`0`** | **`0`** *(active)* | **`100.00%`** |
| `sum(rate(fintech_http_requests_total[5m]))` | **`0.0` (BROKEN)** | **`3.6207` req/s** | **`3.6207` req/s** | Fixed! |
| Prometheus container memory | `92.41 MiB / 384 MiB` | **`34.65 MiB`** *(ephemeral)* | `95.64 MiB` *(holds retained history)* | `62.50%` (clean-start) |
| Alloy container memory | `168.2 MiB / 256 MiB` (climbing) | — | **`153.0 MiB / 256 MiB`** (stabilized) | `9.04%` |
| Alloy remote-write failed / retried | `n/a` (wrong metric name) | — | **`0` failed / `0` retried** (`4,290` delta) | — |

## Historical Series Transparency Note
Live Prometheus (`:9090`) retains `15,289` total head series because **no Docker volumes were deleted** and Phase 1's unbounded series remain in TSDB head blocks until Prometheus's normal compaction/6h retention window expires them. However, active scrape/query vectors show **`70` bounded `fintech_*` series**, **`+2` head series growth in 5 minutes**, and **`-84.01%` live sample ingestion rate**. The isolated clean-start Prometheus (`:19090`) confirmed the true steady-state footprint (`1,460` total head series, `101.75` samples/s) and was stopped/removed immediately after capture.
