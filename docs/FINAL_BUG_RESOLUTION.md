# KuberPay — Final Bug Resolution & Whole-Stack Verification

**Baseline Commit:** `33f78ae`  
**Branch:** `feature/sanshrey-observability`  
**Verification Date:** `2026-12-19`  
**Evidence:** `.planning/evidence/phase-8-remediation/final-validation.json`  
**OpenAI Integration:** Paused (`0` API calls)  
**Frontend Modified:** `0` files (`services/frontend/**` untouched)  
**Intentional Fault Modes Preserved:** `gateway_503`, `slow_settlement`, `silent_mismatch`, `fraud_timeout`

---

## 1. Whole-Stack Combined Benchmark (Includes `spanmetrics` + `settled_volume`!)

Normal window: **`2026-12-19T09:21:14Z` → `09:26:35Z` (`321.19s`)**, `TRAFFIC_INTERVAL_S=0.75`, `HEARTBEAT_INTERVAL_S=2.0`.

| Signal | Metric | Phase 1 Baseline | Final Combined Stack | Reduction / Status |
|--------|--------|------------------|----------------------|--------------------|
| **Metrics** | Active `fintech_*` series | `7,706` (incl. `*_created`) | **`85`** normal (`153` post-fault) | **`-98.90%`** normal |
| **Metrics** | `traces_spanmetrics_*` added | `0` | **`574`** (pre-sampling RED + exemplars) | Expected cost of metric-first |
| **Metrics** | **Combined `fintech_*` + `spanmetrics`** | `7,706` | **`659`** | **`-91.45%`** |
| **Metrics** | Live sample rate (`5m`, incl. `spanmetrics`) | `731.25/s` | **`180.26/s`** (`176.8/s` delta avg) | **`-75.35%`** |
| **Metrics** | Forbidden active labels | `877`/`966`/`2,878`/`3` | **`0 / 0 / 0 / 0`** | **`-100.00%`** |
| **Logs** | Loki `bytes_over_time[5m]` | `2,922,635` B (`9,742.12`/s) | **`687,645` B** (`2,292.15`/s) | **`-76.47%`** |
| **Logs** | Loki `count_over_time[5m]` | `4,459` (`14.86`/s) | **`1,068`** (`3.56`/s) | **`-76.05%`** |
| **Logs** | Loki noise & PII (`5m`) | `3,373` DEBUG / `362` email / `362` card / `1,086` uid | **`0 / 0 / 0 / 0`** (Alloy dropped `480` hb, `1,163` health, `1,930` debug) | **`-100.00%`** |
| **Logs** | Docker stdout (3 rebuilt containers, post-replay) | Raw DEBUG & PII | **`0` DEBUG, `0` raw email, `0` raw card, `0` raw `user_id`** (`8` `[REDACTED_USER]` on `fraud-check`) | **`-100.00%`** |
| **Traces** | Tempo spans exported/s | `32.37/s` | **`3.44/s`** | **`-89.37%`** |
| **Traces** | Tempo traces (`5m` normal) | `1,654` (`1,176` `/health`, `96` `/metrics`) | **`60`** (`0` `/health`, `0` `/metrics`) | **`-96.37%`** |
| **Alerting** | Firing in `normal` mode | `3 / 4` | **`0 / 4`** | **`-100.00%`** |
| **Alerting** | Firing in 4-mode replay | `0` dedicated | **`4 / 4`** (restored `mode: "normal"`) | Zero blind spots |
| **Dashboard** | Auto-provisioned Grafana | None | **`48` panels**, **`45/45` live queries OK (`0` errors)** | Verified |
| **MCP** | Official `mcp/grafana:latest` | Not configured | **`65` tools**, **`5/5` live calls OK** | Verified |

---

## 2. Targeted Remediation Details (Priorities 1–7)

### BUG-12 — Payment Volume Correctness (`FIXED AND VERIFIED`)
- **Files & Lines:** `services/common/telemetry.py` (`FINTECH_SETTLED_VOLUME_INR`, `record_settled_volume_inr`), `services/payment_gateway/app.py` (called strictly after `ledger_resp.status_code < 500`), `telemetry/grafana/provisioning/dashboards/kuberpay-observability.json` (Row 7).
- **Original Code:** `FINTECH_PAYMENT_VOLUME_INR` incremented `req.amount_inr` inside `finally:` for all HTTP statuses; Row 7 summed all statuses without filtering `status="ok"`.
- **Root Cause:** Attempted failed INR (`502`/`503`/`504`) and charged-vs-settled divergence (`silent_mismatch`) were conflated in a single counter and panel.
- **Fixed Code:** Preserved `fintech_payment_volume_inr_total{service, status, corridor, merchant_tier}` (charged/attempted, keeping Phase 5's `status="error"` alert working), added `fintech_settled_volume_inr_total{service, corridor, merchant_tier, settlement_status}` incremented strictly on committed HTTP `200` with actual `settled_amount` (`matched` vs `mismatch`), and split Row 7 into **3 distinct panels** (*Successful Charged `status=ok`*, *Actual Ledger-Settled `matched` vs `mismatch`*, *Failed Attempted `status=error`*).
- **Verification Evidence (4-mode live replay deltas):**
  - `charged_ok_delta_inr`: **`₹67,276.00`**
  - `settled_matched_delta_inr`: **`₹44,455.93`**
  - `settled_mismatch_delta_inr`: **`₹2,282.01`** (`0.1 × ₹22,820.10`; `44,455.93 + 22,820.10 = ₹67,276.03`, exact to `₹0.03` rounding!)
  - `charged_error_delta_inr`: **`₹25,637.97`** (never counted as revenue!)
  - Regression test: `test_payment_volume_separates_ok_error_and_actual_settled_inr` (PASSED).
- **Simple Explanation for Judges:** *"Failed payments never count as revenue, and HTTP 200 doesn't guarantee settlement. We now track charged (`status=ok`), failed (`status=error`), and actual ledger-settled (`matched` vs `mismatch`) INR separately — verified live to the paisa."*
- **Remaining Limitation:** `FINTECH_SILENT_MISMATCH_TOTAL` still increments before `ledger_resp` succeeds (`REM-04`).

### BUG-06 — Source-Level PII Protection (`FIXED AND VERIFIED`)
- **Files & Lines:** `services/common/telemetry.py` (`sanitize_pii`, `_PiiSanitizeFilter` attached to **both** `StreamHandler` and OTel `LoggingHandler`).
- **Original Code:** Raw `email=`, `card_last4=`, and `user_id=` were logged straight to Python stdout and OTLP; only Alloy redacted them before Loki.
- **Root Cause:** Missing source-level log sanitization filter.
- **Fixed Code:** `_PiiSanitizeFilter` redacts `email=`, bare emails, `card_last4=`, and `user_id=` **before** stdout or OTLP export, while preserving `tx_id`, `trace_id`, `span_id`, `WARN`, `ERROR`, and `SILENT_SETTLEMENT_MISMATCH`. Alloy redaction remains active as defense-in-depth.
- **Verification Evidence:** Post-fault-replay `docker logs` across all 3 containers: **`0` raw email, `0` raw `card_last4`, `0` raw `user_id`** (`fraud-check` logged **`8` `user_id=[REDACTED_USER]`**). Loki 5m: **`0` raw PII**. Test: `test_source_pii_sanitization_preserves_audit_and_trace_fields` (PASSED).
- **Remaining Limitation:** None for emails, `card_last4`, or `user_id` on Python logger handlers.

### BUG-13 — Error Span Correctness on `502` / `503` / `504` (`FIXED AND VERIFIED`)
- **Files & Lines:** `services/common/telemetry.py` (`mark_span_error`), `services/payment_gateway/app.py` (`502`, `503`, `504` paths), `services/fraud_check/app.py` (`504` path).
- **Original Code:** `payment-gateway` omitted `error=True` on `502` (fraud timeout) and `503` (ledger failure); `fraud-check` omitted `error=True` on `504`; none set OTel `StatusCode.ERROR`.
- **Fixed Code:** `mark_span_error(span, status_code, description)` sets `error=True`, `http.status_code`, `http.response.status_code`, and `Status(StatusCode.ERROR, description)` on inner spans (`payment.authorize`, `fraud.evaluate`).
- **Verification Evidence (live Tempo trace inspection):**
  - `http_502`: **`8`** error traces, **`inner_span_status_error_verified: true`**
  - `http_503`: **`16`** error traces, **`inner_span_status_error_verified: true`**
  - `http_504`: **`8`** error traces, **`inner_span_status_error_verified: true`**
  - Test: `test_mark_span_error_sets_status_code_and_semantic_attrs` (PASSED).

### BUG-14 — Dashboard Accuracy (`FIXED AND VERIFIED`)
- **Files:** `telemetry/grafana/provisioning/dashboards/kuberpay-observability.json`
- **Root Cause & Fix:**
  - **Row 5**: Removed misleading `(budget: 256 MiB)` comparison on `process_resident_memory_bytes`; renamed to **`Alloy Process Resident Memory (Go RSS — NOT Docker cgroup)`** with description noting Docker cgroup (`docker stats alloy`) = `183.2 MiB / 256 MiB` (`71.55%`).
  - **Row 1**: Replaced binary `0`/`1` fault stat with **`Chaos Injector Mode`** showing the actual `{{mode}}` label (`normal`, `gateway_503`, `slow_settlement`, `silent_mismatch`, `fraud_timeout`) — explicitly labeled for chaos verification only, not incident diagnosis.
  - **Row 10**: Explicitly labeled baseline reference as `[incl. *_created]`.
- **Verification Evidence:** `45/45` dashboard queries return `OK` with `0` errors.

### BUG-15 — Explicit `0.8s` Latency Histogram Bucket (`FIXED AND VERIFIED`)
- **Files:** `services/common/telemetry.py` (`FINTECH_REQUEST_DURATION_SECONDS`), dashboard Row 7 (`Requests > 800ms (exact le=0.8)`).
- **Original Code:** `buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)` — no `0.8s` boundary.
- **Fixed Code:** Added explicit `0.8` bucket while preserving all existing boundaries. Added Row 7 exact `> 800ms` counter panel (`count - bucket{le="0.8"}`).
- **Verification Evidence:** `explicit_0_8s_bucket_series = 3` (all 3 services); normal 5m **`0.0`**; 4-mode fault replay exact delta **`17.0`**. Test: `test_histogram_contains_explicit_0_8s_bucket_and_preserves_existing` (PASSED).
- **Note:** `histogram_quantile(0.95, ...)` remains a bucket-interpolated estimate (explicitly labeled `(ms, est.)` on Row 6).

### BUG-11 — Exemplar Linkability vs Tail Sampling (`PARTIALLY FIXED` — Honest Architectural Limit)
- **Measurement (`30` recent exemplars each):**
  - `traces_spanmetrics_calls_total`: **`4/30` (`13.3%`)** HTTP `200` in Tempo (`26` return `404` because `tail_sampling` drops `92%` of routine `200` payments).
  - `traces_spanmetrics_duration_milliseconds_bucket`: **`18/30` (`60.0%`)** HTTP `200` in Tempo.
- **Mitigation Applied:** Kept primary `spanmetrics` **before** `tail_sampling` (mandatory exact RED metrics!) and kept `tail_sampling` active (`-89.37%` spans/s). Added direct **Retained-Trace Tempo TraceQL drill-down links** in dashboard Row 9 (Errors/5xx, Slow `>800ms`, Silent Mismatches — all retained `100%`) with zero extra Prometheus series.
- **Remaining Limitation:** Routine `200` exemplars still 404 when the underlying trace is sampled out; moving RED metrics after sampling or dropping `tail_sampling` was intentionally rejected.

### BUG-05 — Source-Level Log Noise (`FIXED AND VERIFIED` — Stdout + Alloy Dual Layer)
- **Files:** `services/common/telemetry.py` (`stdout_level = INFO` on `StreamHandler`, keeping `otel_handler` at `DEBUG` so Alloy still actively filters `heartbeat_ok` & `health_probe`).
- **Verification Evidence:** Docker stdout `DEBUG` lines across all 3 containers = **`0`** (post-replay!); Loki `DEBUG` / `heartbeat_ok` / `health_probe` = **`0`**; Alloy `loki.process` actively dropped `480` heartbeats + `1,163` health probes + `1,930` debug lines in 5m (**`-76.47%`** Loki bytes). Test: `test_stdout_handler_is_info_while_otlp_handler_keeps_debug_for_alloy` (PASSED).
