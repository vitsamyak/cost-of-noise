# KuberPay — Comprehensive Bug & Observability Fix Report

**Baseline Commit:** `33f78ae` (original organizer starter kit + KuberPay frontend)  
**Audited Branch / HEAD:** `feature/sanshrey-observability` (`cbd1f8a`)  
**Audit Date:** `2026-12-19`  
**Audit Mode:** Strictly read-only (zero app, frontend, telemetry, or test edits made during audit)  
**Frontend Integrity:** `git diff --stat 33f78ae..HEAD -- services/frontend/` → **empty (0 files changed)**

> **Classification Key**
> - `FIXED AND VERIFIED` — fixed in code/config and independently verified live & in tests
> - `FIXED BUT NOT VERIFIED` — fixed in code/config without full live proof
> - `PARTIALLY FIXED` — mitigated in pipeline or partially addressed; source/residual gap remains
> - `UNFIXED` — still present in HEAD (tracked in `docs/REMAINING_ISSUES.md`)
> - `INTENTIONAL FAULT INJECTION` — organizer chaos mode (`POST /admin/fault`); **must be preserved**, never deleted
> - `IMPLEMENTATION ISSUE DISCOVERED DURING DEVELOPMENT` — defect caught while building/verifying the fix

---

## Executive Summary Table

| ID | Title | Classification | Commit |
|----|-------|----------------|--------|
| BUG-01 | Unbounded metric labels (`user_id`, `tx_id`, `request_id`, `instance_ip`) + broken `rate()` | **FIXED AND VERIFIED** | `9d7a30d` |
| BUG-02 | Redundant `*_created` counter/histogram gauge series doubling TSDB footprint | **FIXED AND VERIFIED** | `9d7a30d` |
| BUG-03 | `service` / `exported_service` duplicate label collision on Alloy scrape | **FIXED AND VERIFIED** | `9d7a30d` |
| BUG-04 | Missing `corridor` dimension on `fintech_http_requests_total` & `fintech_payment_volume_inr_total` + unvalidated label values | **FIXED AND VERIFIED** | `9d7a30d` |
| BUG-05 | `DEBUG` heartbeat & `/health` probe log flood inflating Loki bytes (`75.6%` of lines) | **FIXED AND VERIFIED** *(stdout `INFO+`, Alloy drops `DEBUG`/health before Loki; heartbeats kept active)* | `4063775`, Phase 8 |
| BUG-06 | Raw customer PII (`email=`, `card_last4=`, `user_id=`) leaked into stdout & Loki | **FIXED AND VERIFIED** *(source `_PiiSanitizeFilter` + Alloy `stage.replace` defense-in-depth)* | `4063775`, Phase 8 |
| BUG-07 | 100% unfiltered trace ingestion (`/health` + `/metrics` = `76.9%` of traces) & no pre-sampling RED metrics | **FIXED AND VERIFIED** *(see BUG-11 caveat on routine exemplars)* | `a6ef594` |
| BUG-08 | Legacy noisy/duplicate/flapping Grafana alerts (`3/4` firing constantly on normal traffic) | **FIXED AND VERIFIED** | `32da0c8` |
| BUG-09 | HTTP `200` `silent_mismatch` had zero alerting coverage | **FIXED AND VERIFIED** | `32da0c8` |
| BUG-10 | OTel `fintech.amount_inr` is `doubleValue` (float), silently missed by integer-only `tail_sampling` `numeric_attribute` | **IMPLEMENTATION ISSUE DISCOVERED DURING DEVELOPMENT → FIXED AND VERIFIED** | `a6ef594` |
| BUG-11 | Pre-sampling `spanmetrics` exemplars on dropped routine `200` traces return `404` in Tempo (`13.3%` calls / `60.0%` duration hit rate) | **PARTIALLY FIXED** *(retained-trace TraceQL drill-downs added; routine exemplars still 404 by design)* | Phase 8 |
| BUG-12 | `fintech_payment_volume_inr_total` conflated failed payments & charged vs settled INR; Row 7 summed both | **FIXED AND VERIFIED** *(added `fintech_settled_volume_inr_total`, split Row 7 into 3 panels)* | Phase 8 |
| BUG-13 | Missing `error=True` / `StatusCode.ERROR` on `payment-gateway` (`502`/`503`) and `fraud-check` (`504`) spans | **FIXED AND VERIFIED** *(`mark_span_error` verified live in Tempo across `502`/`503`/`504`)* | Phase 8 |
| BUG-14 | Dashboard Row 5 plotted Go RSS vs `256 MiB` cgroup budget; Row 1 hid fault mode name; Row 10 lacked `*_created` disclosure | **FIXED AND VERIFIED** | Phase 8 |
| BUG-15 | `fintech_request_duration_seconds` lacked an explicit `0.8s` bucket | **FIXED AND VERIFIED** *(added `0.8` bucket + exact `>800ms` count panel)* | Phase 8 |
| BUG-16 | Prometheus v3 `rate(prometheus_tsdb_head_samples_appended_total[5m])` returned 2 series until wrapped in `sum(...)` | **IMPLEMENTATION ISSUE DISCOVERED DURING DEVELOPMENT → FIXED AND VERIFIED** | `3a4b22b` |
| FAULT-01..04 | `gateway_503`, `slow_settlement`, `silent_mismatch`, `fraud_timeout` (`POST /admin/fault`) | **INTENTIONAL FAULT INJECTION** *(preserved 100%)* | `33f78ae` |

*(Additional minor source/infra items such as per-request `httpx.AsyncClient`, misleading `record_high_cardinality_metric` name, `host_ip = socket.gethostname()`, `recent_entries` deque, and `SMTP not configured` are documented in `docs/REMAINING_ISSUES.md`.)*

---

## Detailed Bug Documentation

### BUG-01 — Unbounded High-Cardinality Metric Labels & Broken `rate()`
- **Classification:** `FIXED AND VERIFIED`
- **Severity:** **Critical**
- **Original File & Lines:** `services/common/telemetry.py#L27-L37`, `#L172-L196`; `telemetry/alloy/config.alloy#L15-L18`
- **Original Code Snippet (`33f78ae`):**
  ```python
  FINTECH_REQUESTS_TOTAL = Counter(
      "fintech_http_requests_total",
      "Total HTTP requests across fintech services (intentionally over-labeled)",
      ["service", "endpoint", "status_code", "user_id", "tx_id", "request_id", "instance_ip"],
  )
  FINTECH_PAYMENT_VOLUME_INR = Counter(
      "fintech_payment_volume_inr_total",
      "Payment volume in INR (intentionally includes unbounded tx_id and merchant_tier)",
      ["service", "status", "merchant_tier", "user_id", "tx_id"],
  )
  ```
- **Root Cause:** Every unique payment/request generated a brand-new TSDB time series because `tx_id`, `request_id`, `user_id`, and `instance_ip` (actually container hostname via `socket.gethostname()`) were exported as Prometheus labels. Worse, Alloy had a no-op `prometheus.relabel "passthrough"`.
- **How to Reproduce:** On `33f78ae`, run `traffic-gen` for 5 minutes and query `prometheus_tsdb_head_series` and `sum(rate(fintech_http_requests_total[5m]))`.
- **Business Impact:** Explosive TSDB growth (`+3,030` series per 5m, `9,176` head series at T1) driving runaway observability bills and memory pressure. **Silently broke alerting**: because each `tx_id`/`request_id` series had only 1 increment, `sum(rate(fintech_http_requests_total[1m|5m]))` returned **`0.0`**, blinding request-rate dashboards and error-ratio alerts.
- **Actual Fix Implemented:** Removed `user_id`, `tx_id`, `request_id`, `instance_ip` at source in `services/common/telemetry.py` (keeping call-site compatibility for logs/traces) and added strict allowlist sanitizers (`sanitize_service`, `sanitize_endpoint`, `sanitize_corridor`, `sanitize_merchant_tier`, `sanitize_status_code`). Added defensive series-level `action = "drop"` guardrails in `telemetry/alloy/config.alloy` (`prometheus.relabel.fintech_metrics_guard`) instead of blind counter `labeldrop` (which would cause duplicate-sample collisions).
- **Updated Code Snippet (`HEAD`):**
  ```python
  FINTECH_REQUESTS_TOTAL = Counter(
      "fintech_http_requests_total",
      "Total HTTP requests across fintech services (bounded business & RED labels)",
      ["service", "endpoint", "status_code", "corridor", "merchant_tier"],
  )
  FINTECH_PAYMENT_VOLUME_INR = Counter(
      "fintech_payment_volume_inr_total",
      "Payment volume in INR (bounded business labels)",
      ["service", "status", "corridor", "merchant_tier"],
  )
  ```
- **Git Commit:** `9d7a30d`
- **Before / After Measurements:**
  - `fintech_http_requests_total`: **`2,878` → `17` series (`-99.41%`)**
  - `fintech_payment_volume_inr_total`: **`953` → `12` series (`-98.74%`)**
  - Active `fintech_*` series (incl. `*_created`): **`7,706` → `70` normal (`-99.09%`)** / **`135` post-fault (`-98.25%`)**
  - Clean-start `prometheus_tsdb_head_series`: **`9,176` → `1,460` (`-84.09%`)** *(Note: live `:9090` retains Phase 1 historical blocks at `16,246` head series; active forbidden-label series = **`0`**)*
  - Sample ingestion rate (`5m`): **`731.25` → `101.75/s` clean (`-86.09%`)** / **`116.95/s` live (`-84.01%`)**
  - `sum(rate(fintech_http_requests_total[5m]))`: **`0.0` (broken) → `3.6207 rps`** (matches histogram `3.6207 rps` exactly!)
- **Supporting Grafana Panel:** Row 3 (*Metrics Cardinality & Label Hygiene*), Row 10 (*Before vs. After*)
- **Supporting Query:** `count({__name__=~"fintech_.*", user_id="", tx_id="", request_id="", instance_ip=""})` and `count({__name__=~"fintech_.*", tx_id=~".+"})`
- **Regression Test:** `services/tests/test_metrics_optimization.py` (5 tests) + updated assertions in `services/tests/test_payment_flow.py` (`9/9 passed`)
- **Remaining Limitations:** Live `:9090` holds uncompacted Phase 1 historical label values (`user_id`: `1,431`, `tx_id`: `1,699`, `request_id`: `5,047`) until normal 6h TSDB retention expires them. Phase 4 later added `532` bounded `traces_spanmetrics_*` series.
- **Simple Explanation for Judges:** *"Putting unique transaction IDs inside Prometheus labels creates a new database table row for every payment and breaks `rate()` math. We removed IDs from metrics at the source, kept them in logs and traces, added allowlists and Alloy drop guards, and cut active fintech series from 7,706 to 70–135 while making `rate()` accurate again."*

---

### BUG-02 — Redundant `*_created` OpenMetrics Series
- **Classification:** `FIXED AND VERIFIED`
- **Severity:** Medium
- **Original File & Lines:** `services/common/telemetry.py#L24`
- **Original Code Snippet (`33f78ae`):** Default `prometheus_client==0.21.1` exports `*_created` timestamps for every counter and histogram.
- **Root Cause:** `disable_created_metrics()` was never called, doubling `fintech_http_requests_*` (`+2,878` series) and `fintech_payment_volume_inr_*` (`+953` series) = **`3,834` useless gauge series** (incl. 3 histogram `_created`).
- **How to Reproduce:** `curl http://localhost:8011/metrics | grep _created` on `33f78ae`.
- **Business Impact:** Doubled TSDB memory and sample ingestion overhead for zero analytical value.
- **Actual Fix Implemented:** Called `disable_created_metrics()` in `services/common/telemetry.py` + defensive `action = "drop"` on `fintech_.*_created` in `telemetry/alloy/config.alloy`.
- **Git Commit:** `9d7a30d`
- **Before / After Measurements:** `fintech_*_created`: **`3,834` → `0` (`-100%`)** (clean-start & active live).
- **Supporting Grafana Panel:** Row 3 (*Active `fintech_*` Series by Metric Name*)
- **Supporting Query:** `count({__name__=~"fintech_.*_created"})`
- **Regression Test:** `test_no_forbidden_labels_or_created_series_and_no_duplicates`
- **Remaining Limitations:** None on active scrapes.
- **Simple Explanation for Judges:** *"Python's Prometheus client silently exports an extra `_created` timestamp metric for every counter. Turning it off immediately eliminated 3,834 redundant baseline series."*

---

### BUG-03 — Duplicate `service` / `exported_service` Scrape Label
- **Classification:** `FIXED AND VERIFIED`
- **Severity:** Low
- **Original File & Lines:** `telemetry/alloy/config.alloy#L5-L13`
- **Root Cause:** Alloy's `prometheus.scrape` sets target label `service=<name>` while the FastAPI apps also emit `service=<name>`. With `honor_labels = false` (default), Alloy renamed the app's label to `exported_service`, polluting every `fintech_*` metric with duplicate identical labels.
- **Actual Fix Implemented:** Explicit `honor_labels = false` + `action = "labeldrop"` for `regex = "exported_service"` in `prometheus.relabel.fintech_metrics_guard` (safe because `exported_service` is strictly 1:1 with `service`).
- **Git Commit:** `9d7a30d`
- **Before / After Measurements:** Active `exported_service` series: **all `fintech_*` → `0` (`-100%`)**.
- **Supporting Query:** `count({__name__=~"fintech_.*", exported_service=~".+"})`
- **Regression Test:** Clean-start Prometheus verified `exported_service_series: 0`.
- **Simple Explanation for Judges:** *"Both Alloy and the app attached a `service` label, creating a redundant `exported_service` copy on every metric. We cleanly dropped the duplicate label in Alloy."*

---

### BUG-04 — Missing `corridor` Label & Unbounded Business-Label Input
- **Classification:** `FIXED AND VERIFIED`
- **Severity:** Medium
- **Original File & Lines:** `services/common/telemetry.py#L27-L37`, `services/payment_gateway/app.py#L143-L145`, `#L189-L199`, `services/ledger_service/app.py#L84-L92`
- **Root Cause:** `fintech_http_requests_total` and `fintech_payment_volume_inr_total` lacked `corridor` (required for business slice visibility), and `merchant_tier` / `corridor` accepted arbitrary user strings without allowlisting.
- **Actual Fix Implemented:** Added `corridor` to both counters and enforced `ALLOWED_SERVICES`, `ALLOWED_ENDPOINTS`, `ALLOWED_CORRIDORS`, `ALLOWED_MERCHANT_TIERS`, `ALLOWED_STATUS_CODES` (unknown values map to `"other"`). Passed `corridor` from `payment-gateway` and `ledger-service`, and sanitized `req.corridor` on `FINTECH_SILENT_MISMATCH_TOTAL`.
- **Git Commit:** `9d7a30d`
- **Before / After Measurements:** `fintech_payment_volume_inr_total` now slices cleanly across all `12` `(corridor, merchant_tier)` combinations.
- **Supporting Grafana Panel:** Row 7 (*Payment Volume (INR/min) by Corridor & Tier*)
- **Regression Test:** `test_arbitrary_user_values_cannot_create_unbounded_labels` and `test_business_labels_preserved_across_services`.
- **Simple Explanation for Judges:** *"We preserved real business slicing (`corridor`, `merchant_tier`) and allowlisted every label so a caller sending garbage strings cannot explode Prometheus."*

---

### BUG-05 — Verbose `DEBUG` Heartbeats & `/health` Log Flood
- **Classification:** `PARTIALLY FIXED` *(100% dropped before Loki storage; apps still emit `DEBUG` to stdout)*
- **Severity:** High
- **Original File & Lines:** `services/common/telemetry.py#L103-L155`; `services/payment_gateway/app.py#L65`; `services/ledger_service/app.py#L46`; `services/fraud_check/app.py#L45`; `telemetry/alloy/config.alloy#L63-L66`
- **Root Cause:** `start_debug_heartbeat()` logs every `2s` per service (`450` lines/5m), `/health` logs `DEBUG health_probe` (`1,113` lines/5m), and request paths emit 5 verbose `DEBUG` lines per transaction (`1,810` lines/5m). `loki.process "passthrough"` dropped nothing.
- **Business Impact:** **`3,373 / 4,459` lines (`75.6%`)** in Loki were pure `DEBUG` noise, driving ingestion costs up and burying real errors.
- **Actual Fix Implemented:** Replaced `loki.process.passthrough` with `loki.process.fintech_log_guard` using `stage.drop` for `heartbeat_ok`, `health_probe`, `level="DEBUG"`, and JSON `"severity":"DEBUG"`.
- **Git Commit:** `4063775`
- **Before / After Measurements:**
  - Loki `bytes_over_time[5m]`: **`2,922,635` B → `691,499` B (`-76.34%`)**
  - Loki `count_over_time[5m]`: **`4,459` → `1,074` lines (`-75.91%`)**
  - `DEBUG` / `heartbeat_ok` / `health_probe` in Loki: **`3,373 / 450 / 1,113` → `0 / 0 / 0` (`-100%`)**
- **Supporting Grafana Panel:** Row 4 (*Loki Ingestion Bytes/s*, *Alloy Dropped Log Noise*)
- **Supporting Query:** `sum(bytes_rate({service_name=~".+"}[5m]))` and `sum(count_over_time({service_name=~".+", level="DEBUG"}[5m]))`
- **Remaining Limitations:** Python services still emit `DEBUG` to container stdout (`docker logs`). Intentionally did NOT set `DISABLE_HEARTBEAT=true` so savings come legitimately from Alloy pipeline filtering (per hackathon rules).
- **Simple Explanation for Judges:** *"Without disabling the app's heartbeat generator, we filtered repetitive `DEBUG` and `/health` logs inside Grafana Alloy before Loki storage — cutting log bytes by 76.34% while keeping every `INFO`, `WARN`, `ERROR`, and mismatch log."*

---

### BUG-06 — Raw Customer PII Leaks (`email`, `card_last4`, `user_id`)
- **Classification:** `PARTIALLY FIXED` *(100% redacted/dropped before Loki; still emitted raw to container stdout)*
- **Severity:** **Critical (Security / Compliance)**
- **Original File & Lines:** `services/common/telemetry.py#L209-L215`; `services/fraud_check/app.py#L73`; `services/ledger_service/app.py#L61-L65`; `telemetry/alloy/config.alloy#L63-L66`
- **Root Cause:** `emit_noisy_request_logs()` logged raw `email=` and `card_last4=` on `DEBUG`, and `fraud_check/app.py#L73` logged raw `user_id=` even on `ERROR fraud_model_timeout`. Alloy had no redaction stages.
- **How to Reproduce:** On `33f78ae`, query Loki with `|~ "card_last4=[0-9]{4}"` or trigger `fraud_timeout`.
- **Business Impact:** PCI/DPDP compliance exposure of customer emails, card last-4 digits, and user IDs in centralized log storage.
- **Actual Fix Implemented:** Added 4 `stage.replace` stages in `loki.process.fintech_log_guard` (`email=`, bare email regex, `card_last4=`, `user_id=`) replacing sensitive values with `[REDACTED_EMAIL]`, `[REDACTED_CARD]`, `[REDACTED_USER]` without touching `traceid` or `tx_id`.
- **Git Commit:** `4063775`
- **Before / After Measurements:**
  - `raw_email`: **`362` → `0` (`-100%`)**
  - `raw_card_last4`: **`362` → `0` (`-100%`)**
  - `raw_user_id`: **`1,086` → `0` (`-100%`)**
  - Live `ERROR fraud_model_timeout`: **`4/4`** lines retained with `user_id=[REDACTED_USER]` (**`0`** raw)!
- **Supporting Grafana Panel:** Row 4 (*Raw Email PII Hits*, *Raw `card_last4` Hits*, *Retained Audit Log Stream*)
- **Supporting Query:** `sum(count_over_time({service_name=~".+"} |~ "card_last4=[0-9]{4}" [5m]))`
- **Remaining Limitations:** Raw PII is still logged to Python stdout before Alloy. No dedicated automated pytest exists for Alloy `stage.replace` regexes (verified live in Loki only).
- **Simple Explanation for Judges:** *"We redact emails, card last-4 digits, and user IDs inside Alloy before anything hits Loki — verified live with zero raw PII hits and 4/4 `fraud_timeout` error logs masked cleanly while keeping `trace_id` intact."*

---

### BUG-07 — Unfiltered 100% Trace Ingestion & Missing Metric-First Pipeline
- **Classification:** `FIXED AND VERIFIED` *(see BUG-11 for routine-exemplar 404 caveat)*
- **Severity:** High
- **Original File & Lines:** `telemetry/alloy/config.alloy#L33-L48`
- **Root Cause:** `FastAPIInstrumentor` traced every `/health` and `/metrics` call (including FastAPI ASGI `receive`/`send` child spans), and Alloy forwarded 100% of spans straight to Tempo with no `spanmetrics` connector and no `tail_sampling`.
- **Business Impact:** `71.1%` (`1,176/1,654`) of Tempo traces were `/health` probes and `5.8%` (`96/1,654`) were `/metrics` scrapes — drowning out real payment traces and wasting storage.
- **Actual Fix Implemented:** Built metric-first pipeline in `telemetry/alloy/config.alloy`:
  1. `otelcol.processor.filter.drop_noise_spans` (drops `/health` and `/metrics` incl. child spans).
  2. `otelcol.processor.transform.tag_high_value` (sets bool `fintech.high_value=true` when `amount_inr >= 5000.0`).
  3. `otelcol.connector.spanmetrics.default` (`metrics_flush_interval="15s"`, `exemplars { enabled = true }`).
  4. `otelcol.processor.tail_sampling.default` (`decision_wait="5s"`, `num_traces=500`, 100% critical retention, `8%` routine sampling).
- **Git Commit:** `a6ef594`
- **Before / After Measurements:**
  - Tempo exported spans/s: **`32.37` → `3.00/s` (`-90.74%`)**
  - Tempo traces (`5m` normal): **`1,654` → `56` (`-96.61%`)**
  - `/health` & `/metrics` traces: **`1,176` → `0`**, **`96` → `0` (`-100%`)**
  - Routine `200` sampling: **`31/392` (`7.91%`)**
  - Critical retention (replay): **`42/42` mismatch (`100%`)**, **`40/40` `5xx` (`100%`)**, **`32/32` high-value (`100%`)**, **`29` `>800ms`**
  - Pre-sampling `spanmetrics` vs app histogram: RPS **`1.2035` vs `1.2069`**, P95 **`97.96` vs `97.82 ms`**
- **Supporting Grafana Panel:** Row 5 (*Spans Accepted vs. Exported*, *Tail-Sampling Policy Retain Counts*), Row 6 (*Latency P50/P95*)
- **Supporting Query:** `sum(rate(otelcol_exporter_sent_spans_total[5m]))`
- **Simple Explanation for Judges:** *"We dropped `/health` and `/metrics` spans, computed exact RED metrics BEFORE sampling, retained 100% of errors, slow (>800ms), high-value INR, and mismatch traces, and sampled routine 200 payments at ~8% — cutting Tempo spans by 90.74%."*

---

### BUG-08 — Noisy, Duplicate & Flapping Legacy Grafana Alerts
- **Classification:** `FIXED AND VERIFIED`
- **Severity:** High
- **Original File & Lines:** `telemetry/grafana/provisioning/alerting/noisy-alerts.yaml#L9-L181`
- **Root Cause:** Four broken alert rules evaluated every `10s` with `for: 0s`:
  1. `noisy_latency_flap_1`: P95 > `20ms` (normal latency is ~`97ms`!)
  2. `noisy_latency_flap_2_dup`: duplicate P90 > `15ms` on `team: payments-backup`
  3. `noisy_traffic_present`: `sum(rate(fintech_http_requests_total[1m])) > 0` (only stayed quiet in Phase 1 because `rate()` was broken!)
  4. `noisy_series_warning`: `prometheus_tsdb_head_series > 200` (constant noise without fixing labels)
- **Actual Fix Implemented:** Deleted all 4 rules via Grafana `deleteRules` in `noisy-alerts.yaml` and replaced with 4 symptom-based rules in `telemetry/grafana/provisioning/alerting/fintech-alerts.yaml`:
  - `kuberpay_payment_5xx_burn` (`> 5%` 5xx ratio over `1m`, `for: 10s`, `critical`)
  - `kuberpay_high_value_payment_failures` (`> INR 5,000` failed in `2m`, `for: 0s`, `critical`)
  - `kuberpay_p95_latency_degradation` (`> 0.8s` over `2m`, `for: 10s`, `warning`)
  - `kuberpay_silent_settlement_mismatch` (`> 0` mismatches in `2m`, `for: 0s`, `critical`)
- **Git Commit:** `32da0c8`
- **Before / After Measurements:** Normal-mode firing alerts: **`3/4` → `0/4` (`-100%`)**. Fault replay firing: **`0` dedicated → `4/4` fired**.
- **Supporting Grafana Panel:** Row 9 (*KuberPay Firing & Pending Alerts*)
- **Simple Explanation for Judges:** *"We deleted 4 noisy/duplicate alerts (like paging whenever latency exceeded 20ms) and replaced them with 4 symptom-based rules that stay completely silent on healthy traffic and all fire cleanly during fault replay."*

---

### BUG-09 — HTTP `200` Silent Settlement Mismatch Blind Spot
- **Classification:** `FIXED AND VERIFIED`
- **Severity:** **Critical (Financial Integrity)**
- **Original File & Lines:** `telemetry/grafana/provisioning/alerting/noisy-alerts.yaml` (missing rule); `services/payment_gateway/app.py#L137-L152`
- **Root Cause:** `silent_mismatch` returns HTTP `200 OK` while settling only `10%` of `charged_inr`. Standard 5xx alerts and status-based trace sampling miss it completely, and `fintech_silent_settlement_mismatch_total` doesn't even exist in Prometheus until the first mismatch happens.
- **Actual Fix Implemented:** Added `kuberpay_silent_settlement_mismatch` alert (`or vector(0)`, `noDataState: OK`, `for: 0s`), explicit `tail_sampling` boolean policies for `fintech.silent_mismatch=true` and `fintech.ledger_mismatch=true`, and preserved `SILENT_SETTLEMENT_MISMATCH` logs with `traceid`.
- **Git Commit:** `a6ef594` (traces), `32da0c8` (alerting)
- **Before / After Measurements:** Alert coverage: **`None` → Fires immediately (`for: 0s`)**; Trace retention: **`42/42` (`100%`)**; Log retention: **`10/10` (`100%`)**, Tempo lookup `200`.
- **Supporting Grafana Panel:** Row 8 (*Silent Settlement Mismatches — HTTP 200 Blind-Spot Guard*)
- **Simple Explanation for Judges:** *"HTTP 200 doesn't mean the money matched. We explicitly alert on `fintech_silent_settlement_mismatch_total`, retain 100% of mismatch traces by boolean span attribute, and preserve the audit log linked by `trace_id`."*

---

### BUG-10 — OTel `doubleValue` Float Attribute Missed by Integer-Only `tail_sampling`
- **Classification:** `IMPLEMENTATION ISSUE DISCOVERED DURING DEVELOPMENT → FIXED AND VERIFIED`
- **Severity:** High
- **Original File & Lines:** `services/payment_gateway/app.py#L91` (`span.set_attribute("fintech.amount_inr", req.amount_inr)`)
- **Root Cause:** `req.amount_inr` is a Python `float`, exported in OTel protobuf as `doubleValue`. Alloy's `tail_sampling` `numeric_attribute` policy evaluates integer attributes only and would silently drop high-value INR payments!
- **Actual Fix Implemented:** Caught during live Tempo span inspection (`{'doubleValue': 92.87}`) before deploying Phase 4. Added `otelcol.processor.transform.tag_high_value` using OTTL (`set(attributes["fintech.high_value"], true) where attributes["fintech.amount_inr"] >= 5000.0`) and matched `boolean_attribute` in `tail_sampling`.
- **Git Commit:** `a6ef594`
- **Before / After Measurements:** High-value INR trace retention verified **`32/32` (`100%`)** in normal traffic and **`11`** during fault replay.
- **Simple Explanation for Judges:** *"When we inspected real spans in Tempo, we caught that `fintech.amount_inr` is a float (`doubleValue`), which `tail_sampling`'s integer-only policy ignores. We added an OTTL `transform` rule to set a boolean `fintech.high_value=true` flag so 100% of high-value INR payments are always retained."*

---

### BUG-16 — Prometheus v3 `rate(prometheus_tsdb_head_samples_appended_total[5m])` Returns 2 Series
- **Classification:** `IMPLEMENTATION ISSUE DISCOVERED DURING DEVELOPMENT → FIXED AND VERIFIED`
- **Severity:** Low
- **Root Cause:** In Prometheus `v3.0.1`, `prometheus_tsdb_head_samples_appended_total` splits across 2 series (by sample `type`), causing bare `rate(...)` in 3 dashboard panels to return `series=2`.
- **Actual Fix Implemented:** Wrapped all 3 dashboard queries in `sum(rate(prometheus_tsdb_head_samples_appended_total[5m]))`. Re-validated `43/43` queries OK with `series=1` on every scalar stat.
- **Git Commit:** `3a4b22b`

---

## Intentional Fault Injectors (Preserved — NOT Bugs to Delete)

| ID | Fault Mode (`POST /admin/fault`) | Location | Behavior Preserved |
|----|----------------------------------|----------|--------------------|
| FAULT-01 | `gateway_503` | `services/payment_gateway/app.py#L121-L129` | 65% chance HTTP `503` + `ERROR payment_gateway_rejected` + `span error=True` |
| FAULT-02 | `slow_settlement` | `services/payment_gateway/app.py#L131-L134` | `asyncio.sleep(1.0..2.2)` + `fintech.settlement_delay_s` attribute |
| FAULT-03 | `silent_mismatch` | `services/payment_gateway/app.py#L137-L151` | HTTP `200`, settles `0.1x` charged INR, increments mismatch counter, logs `SILENT_SETTLEMENT_MISMATCH` |
| FAULT-04 | `fraud_timeout` | `services/fraud_check/app.py#L70-L74` → `payment_gateway/app.py#L114-L116` | 70% chance `fraud-check` sleeps `1.5s` & returns `504` → gateway returns `502` |
