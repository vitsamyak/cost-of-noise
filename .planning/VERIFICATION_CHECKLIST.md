# Verification Checklist

*Living checklist updated after every phase completion.*

## Phase 1 — Baseline Capture
- [x] `docker compose ps` shows all 10 containers healthy/running (no volumes deleted) — verified `2026-12-19T08:07Z`, 0 restarts
- [x] Original config snapshot & SHA-256 checksums saved to `.planning/evidence/baseline/` ([measurement-queries.md](evidence/baseline/measurement-queries.md))
- [x] Warm-up (~8m) + measurement window (317.32s) completed in `normal` mode (`08:08:32Z` → `08:13:49Z`)
- [x] Raw Prometheus, Loki, Alloy/Tempo, Alerting, and resource usage outputs saved with timestamps & git SHA
- [x] Baseline `pytest -q` executed inside `payment-gateway` container (`4 passed, 1 warning in 0.71s`)
- [x] Separate baseline fault replay completed (`08:14:25Z` → `08:15:28Z`, restored to `normal`) — [fault-replay-before.md](evidence/baseline/fault-replay-before.md)

## Phase 2 — Metrics Optimization (Deliverable 1)
- [x] `prometheus_tsdb_head_series` reduced significantly vs baseline (`9,176` → `1,460` clean-start, **`-84.09%`**; live `:9090` retains historical series at `15,289`, `+2`/5m)
- [x] Query `{__name__=~"fintech_.*", user_id=~".+"}` returns empty (`0` active & `0` clean-start)
- [x] Query `{__name__=~"fintech_.*", tx_id=~".+"}` returns empty (`0` active & `0` clean-start)
- [x] Query `{__name__=~"fintech_.*", request_id=~".+"}` returns empty (`0` active & `0` clean-start)
- [x] Query `{__name__=~"fintech_.*", instance_ip=~".+"}` returns empty (`0` active & `0` clean-start)
- [x] Business & RED labels preserved (`service`, `endpoint`, `status`/`status_code`, `corridor`, `merchant_tier`; `exported_service` = `0`, `*_created` = `0`)
- [x] Alloy & Prometheus logs show zero duplicate-sample / counter-collision errors (`0` failed, `0` retried)
- [x] Total request rate & INR volume reconcile against traffic generator rate (`1,170 == 1,170`, `3.6207 == 3.6207 rps`)
- [x] Before vs. After active series & sample rate saved to `.planning/evidence/phase-2/`

## Phase 3 — Log Optimization & PII Protection (Deliverable 2)
- [x] `DEBUG heartbeat_ok` count in Loki = `0` over 5m window (Alloy dropped `486`)
- [x] `/health` (`health_probe`) log count in Loki = `0` over 5m window (Alloy dropped `1,188`)
- [x] Raw email regex in Loki = `0` hits over 5m window (bare emails also `0`)
- [x] Raw `card_last4=[0-9]{4}` regex in Loki = `0` hits over 5m window
- [x] `WARN`, `ERROR`, and `SILENT_SETTLEMENT_MISMATCH` logs searchable in Loki (`3` warn mode, `8` `503`, `10` mismatch, `10` divergence, `4` fraud timeout with `user_id=[REDACTED_USER]`)
- [x] `trace_id` preserved in audit logs and links cleanly to Tempo (`HTTP 200` on both normal `payment_completed` and `SILENT_SETTLEMENT_MISMATCH`)
- [x] Before vs. After Loki bytes/sec & lines/sec saved (`-76.34%` bytes, `-75.91%` lines in `.planning/evidence/phase-3/`)

## Phase 4 — Trace Optimization (Deliverable 3)
- [x] `spanmetrics` RED metrics appear in Prometheus with `trace_id` exemplars (`1,714` call + `7,688` bucket exemplars; RPS `1.2035` vs `1.2069`, P95 `97.96` vs `97.82 ms`)
- [x] `/health` (and `/metrics`) spans = `0` in Tempo (`1,176 → 0`, `96 → 0`)
- [x] Routine HTTP `200` `/pay` traces sampled at `5–10%` (`31/392 = 7.91%`)
- [x] `100%` of `5xx` (`502`/`503`/`504`) traces retained during replay (`40/40`)
- [x] `100%` of slow traces (`>800ms`) retained during `slow_settlement` replay (`29` retained)
- [x] `100%` of high-value `INR` payment traces retained (`32/32` normal, `11` replay)
- [x] `100%` of `silent_mismatch` / `ledger_mismatch` traces retained (`42/42`)
- [x] Alloy memory remains `< 256 MiB` (`175.2 MiB / 256 MiB`)
- [x] Before vs. After spans/sec saved (`-90.74%` spans/s, `-96.61%` traces in `.planning/evidence/phase-4/`)

## Phase 5 — Alerting (Deliverable 4)
- [x] Legacy noisy/duplicate rules in `noisy-alerts.yaml` removed/replaced (`deleteRules`)
- [x] `0` alerts firing during sustained `normal` traffic (`0/4`)
- [x] `gateway_503` triggers payment `5xx` burn + high-value INR failure alerts
- [x] `fraud_timeout` triggers payment `5xx` / timeout alert
- [x] `slow_settlement` triggers P95 latency degradation alert (`>800ms`)
- [x] `silent_mismatch` triggers HTTP `200` silent settlement mismatch alert

## Phase 6 — Dashboard (Dashboard Deliverable)
- [x] Dashboard auto-provisioned from `telemetry/grafana/provisioning/dashboards/` (`uid: kuberpay-cost-of-noise`, folder `KuberPay`)
- [x] Zero panel query errors (`43/43` PromQL/LogQL queries returned `OK`, `0` errors)
- [x] All 10 required sections present (`46` panels)
- [x] Brand palette (`#88A5C3`, `#AACDDC`, `#F0E4D2`, `#D0C4B6`, `#FFFFFF`) + semantic incident colors applied
- [x] Before vs. After panels use real captured Phase 1 baseline values

## Phase 7 — `mcp-grafana` & Live Fault Replay (Deliverable 5)
- [x] `mcp-grafana` configured and connected to `http://localhost:3000` (`mcp/grafana:latest`, `65` tools, `5/5` live calls OK)
- [x] No secrets/tokens committed to git (`.env` untouched & untracked)
- [x] Live fault replay executed (`POST /admin/fault` across all 4 fault modes + `--replay-faults`)
- [x] `mcp-grafana` successfully diagnoses incident using metrics + logs + traces + alerts
- [x] `fault_state` restored to `normal` after replay

### Fault Replay Verification Matrix (`POST /admin/fault`)

| Mode | Alert Fires? | Metric Signal | Log Signal (`trace_id` intact) | Trace Retained (100%)? | `mcp-grafana` Diagnosed? |
|------|--------------|---------------|--------------------------------|------------------------|--------------------------|
| `normal` | No (`0/4` firing) | `3.62 rps`, P95 `97ms` | `INFO` only, `0` PII/`DEBUG`/`health` | `7.91%` routine (`31/392`) | Yes (`135` active series) |
| `gateway_503` | Yes (`5xx` burn + High-Value INR) | `503` spike | `ERROR payment_gateway_rejected` | Yes (`40/40` `5xx`) | Yes |
| `slow_settlement` | Yes (P95 `> 800ms`) | P95 `> 2.0s` | `INFO payment_completed` | Yes (`29` `>800ms`) | Yes |
| `silent_mismatch` | Yes (Silent Settlement Mismatch) | `fintech_silent_settlement_mismatch_total` ↑ | `ERROR SILENT_SETTLEMENT_MISMATCH` + `WARN ledger_amount_divergence` | Yes (`42/42`) | Yes (`query_loki_logs` OK) |
| `fraud_timeout` | Yes (`5xx` burn / `502`) | `504` / `502` spike | `ERROR fraud_model_timeout` (`user_id=[REDACTED_USER]`) | Yes (`http.status_code>=500` & `>800ms`) | Yes |

## Safety & Hygiene Gates
- [x] `services/frontend/**` completely unmodified (`git diff --stat 33f78ae..HEAD -- services/frontend/` empty)
- [x] Branch remains `feature/sanshrey-observability` (no branch switch / merge / PR to upstream)
- [x] `docker compose config --quiet` passes
- [x] `pytest -q` passes (`9 passed, 1 warning`)
- [x] No telemetry disabled (`DISABLE_OTLP_EXPORT` / `DISABLE_HEARTBEAT` not set in compose)
- [x] Zero Docker volumes deleted
- [x] Zero fabricated stats in docs or dashboards
