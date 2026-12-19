# Phase 4 Implementation Summary

- **File modified**: `telemetry/alloy/config.alloy` — replaced direct trace passthrough with:
  1. `otelcol.processor.filter.drop_noise_spans`: drops `/health` and `/metrics` spans (including FastAPI ASGI `receive`/`send` child spans).
  2. `otelcol.processor.transform.tag_high_value`: casts `fintech.amount_inr >= 5000.0` (`doubleValue` float!) into boolean `fintech.high_value = true` so `tail_sampling` matches reliably.
  3. `otelcol.connector.spanmetrics.default` (`metrics_flush_interval = "15s"`, `exemplars { enabled = true }`): generates RED metrics **before** sampling and forwards via `otelcol.exporter.prometheus.spanmetrics` → `prometheus.remote_write.local`.
  4. `otelcol.processor.tail_sampling.default` (`decision_wait = "5s"`, `num_traces = 500`, `expected_new_traces_per_sec = 5`): retains 100% of `ERROR`, HTTP `500–599`, `error=true`, `>800ms`, `fintech.high_value=true`, `fintech.silent_mismatch=true`, `fintech.ledger_mismatch=true`; samples routine `200` payments at **`8%`**.
- **Critical bug prevented**: `fintech.amount_inr` is emitted as OTel `doubleValue`, which `tail_sampling`'s integer-only `numeric_attribute` misses. Caught live via Tempo trace inspection and solved cleanly in Alloy via OTTL `transform`.
- **Result**: `-90.74%` spans/sec, `-96.61%` Tempo traces, `0` `/health` & `/metrics` spans, **`100%`** retention of `42/42` silent mismatches and `40/40` `5xx` errors, Alloy within `256m` (`175.2 MiB`).
