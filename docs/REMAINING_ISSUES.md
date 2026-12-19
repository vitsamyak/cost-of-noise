# Remaining Issues & Architectural Trade-Offs (Post-Remediation)

*Updated `2026-12-19` after final Phase 8 remediation (`FINAL_BUG_RESOLUTION.md`).*

## Resolved in Phase 8 Remediation
- **BUG-05** (stdout `DEBUG` noise) → **Fixed & Verified** (`STDOUT_LOG_LEVEL=INFO`, Alloy still filters `DEBUG`/health)
- **BUG-06** (source-level PII) → **Fixed & Verified** (`_PiiSanitizeFilter` on both stdout & OTLP; `0` raw PII in stdout & Loki)
- **BUG-12** (failed vs charged vs settled INR) → **Fixed & Verified** (`fintech_settled_volume_inr_total` + 3-way Row 7 split)
- **BUG-13** (`StatusCode.ERROR` on `502`/`503`/`504`) → **Fixed & Verified** in Tempo inner spans (`8`/`16`/`8` traces)
- **BUG-14** (Row 5 Go RSS vs cgroup, Row 1 fault mode name, Row 10 disclosure) → **Fixed & Verified**
- **BUG-15** (explicit `0.8s` histogram bucket) → **Fixed & Verified** (`le="0.8"` live + exact `>800ms` counter panel)

## Still Partially Fixed (Architectural Trade-Off)
| ID | Issue | Status & Honest Limitation |
|----|-------|----------------------------|
| **BUG-11** | Pre-sampling `spanmetrics` exemplars on dropped routine `200` traces return `404` in Tempo | **`PARTIALLY FIXED`**: Measured `4/30` (`13.3%`) hit rate on `calls_total`, `18/30` (`60.0%`) on `duration_milliseconds_bucket` because `spanmetrics` MUST run before `tail_sampling` drops `92%` of healthy traces. Direct retained-trace TraceQL drill-down links added to Row 9 (errors/5xx, `>800ms`, silent mismatches — all retained `100%`). |

## Remaining Minor / Starter-Kit Items (Non-Blocking)
| ID | Severity | Location | Notes |
|----|----------|----------|-------|
| **REM-02** | Low | `services/common/telemetry.py` | `record_high_cardinality_metric` function name kept for minimal diff compatibility; now records bounded labels only. |
| **REM-03** | Low | `services/payment_gateway/app.py#L104` | Creates a new `httpx.AsyncClient` per request instead of pooling. |
| **REM-04** | Low | `services/payment_gateway/app.py` | `FINTECH_SILENT_MISMATCH_TOTAL` increments before `ledger_resp` succeeds (minor edge case if ledger returns `503` during `silent_mismatch`). |
| **REM-05** | Low | `services/ledger_service/app.py#L23` | In-memory `deque(maxlen=500)` ledger storage (non-persistent starter simplification). |
| **REM-06** | Low | Prometheus `:9090` | Retains Phase 1 historical blocks (`16,304` head series) until 6h TSDB retention expires. Active forbidden-label series = **`0`**. |
| **REM-07** | Low | `docker-compose.yml` / Grafana `11.4.0` | `tempo` memory currently at **`322 MiB / 384 MiB` (`83.85%`)** — monitor during long demos; `alloy` at `183.2 MiB / 256 MiB` (`71.55%`); `tempo`/`loki` run as `user: "root"`; Tempo health API returns `404` in Grafana `11.4.0` (queries work); Alertmanager logs `SMTP not configured`; only `frontend` has a Docker `healthcheck:`. |
| **REM-08** | Low | `services/tests/` | Python regression suite is now **`14/14` passing**; Alloy `loki.process` and `tail_sampling` rules are verified via live integration checks rather than unit tests. |
| **REM-09** | Low | OpenAI Integration | Explicitly paused per hackathon scope (`0` API calls made; policy locked to `gpt-6-luna` / optional `text-embedding-3-small`). |
