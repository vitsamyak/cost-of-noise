# KuberPay — Judges Technical Viva Q&A (24 Questions)

*All answers are grounded strictly in verified code (`33f78ae` → `cbd1f8a`) and live measurements.*

**1. What was the core problem in the starter kit?**  
Four intentional observability traps: unbounded Prometheus labels (`user_id`, `tx_id`, `request_id`, `instance_ip`), verbose `DEBUG`/`/health` log floods with raw PII (`email`, `card_last4`, `user_id`), 100% unfiltered traces (77% `/health` & `/metrics`), and 4 noisy/duplicate alerts that missed HTTP `200` silent settlement mismatches.

**2. Why couldn't you just use `action = "labeldrop"` in Alloy's `prometheus.relabel` to drop `tx_id`?**  
Because `prometheus.relabel` runs *per sample* inside a single scrape without summing counters. Dropping `tx_id` across 950 distinct counter series in one scrape collapses them onto identical label sets, causing duplicate-sample errors and lost request/INR counts. We cleaned labels at source (`services/common/telemetry.py`) and used series-level `action = "drop"` in Alloy only as a regression guardrail.

**3. How did high cardinality literally break Prometheus `rate()`?**  
Every `tx_id` and `request_id` created a series incremented exactly once. PromQL `rate()` needs ≥2 samples in a series to compute a slope, so `sum(rate(fintech_http_requests_total[1m|5m]))` returned **`0.0`** in baseline. After cleanup, it accurately returns **`3.6207 rps`**, matching `fintech_request_duration_seconds_count`.

**4. Why does live Prometheus `:9090` still show `16,246` head series?**  
Because we did **not** delete Docker volumes. Phase 1's historical unbounded series (`user_id`: `1,431`, `tx_id`: `1,699`, `request_id`: `5,047`) stay in TSDB head blocks until Prometheus's normal compaction/6h retention expires them. Currently *active* forbidden-label series = **`0`**, and an isolated clean-start Prometheus (`:19090`) proved steady state is **`1,460`** head series (`-84.09%` vs `9,176`) before adding `532` `spanmetrics` series.

**5. What were those `3,834` `*_created` series you removed?**  
`prometheus_client==0.21.1` automatically emits `<metric>_created` gauges for every counter/histogram. Calling `disable_created_metrics()` removed `2,878` HTTP `_created` + `953` volume `_created` + `3` histogram `_created` series cleanly (`-100%`).

**6. What happens if a caller sends an arbitrary `corridor` or `merchant_tier` string?**  
Strict allowlist sanitizers (`ALLOWED_CORRIDORS`, `ALLOWED_MERCHANT_TIERS`, etc.) in `services/common/telemetry.py` map unknown values to `"other"`, preventing label-injection cardinality explosions. Tested in `test_arbitrary_user_values_cannot_create_unbounded_labels`.

**7. Why did you keep `record_high_cardinality_metric` as the function name?**  
Minimal-diff compatibility across all 3 services (`payment-gateway`, `ledger-service`, `fraud-check`) so we didn't refactor unrelated call sites. The function accepts and discards `user_id`/`tx_id`/`request_id` for metrics; documented honestly in `REMAINING_ISSUES.md`.

**8. Did you cheat by disabling heartbeats or OTLP export?**  
No. Neither `DISABLE_HEARTBEAT` nor `DISABLE_OTLP_EXPORT` is set in `docker-compose.yml` or runtime containers. All savings come from real Alloy pipeline filtering, PII redaction, trace sampling, and proper metric schema design.

**9. How did you verify Loki logs lost 76.34% of bytes without dropping errors?**  
We compared two identical 5-minute normal windows (`2,922,635` B → `691,499` B, `4,459` → `1,074` lines), then ran a separate fault test proving `WARN fault_mode_changed` (`3`), `ERROR payment_gateway_rejected` (`8`), `ERROR SILENT_SETTLEMENT_MISMATCH` (`10`), `WARN ledger_amount_divergence` (`10`), and `ERROR fraud_model_timeout` (`4`) all survived 100% with valid Tempo `traceid` correlation (`HTTP 200`).

**10. How did you verify zero PII leaks in Loki?**  
Regex LogQL counts over 5m returned **`0`** raw emails (both `email=` and bare regex), **`0`** `card_last4=[0-9]{4}`, and **`0`** `user_id=usr_*` (`362 → 0`, `362 → 0`, `1,086 → 0`). During `fraud_timeout`, all `4/4` `ERROR` lines contained `user_id=[REDACTED_USER]`.

**11. Where does PII still exist?**  
Nowhere in Python logger stdout OR Loki! Phase 8 added `_PiiSanitizeFilter` at source in `services/common/telemetry.py` on both `StreamHandler` and OTel `LoggingHandler`, verified live post-fault-replay (`0` raw emails, `0` `card_last4`, `0` raw `user_id` across all 3 containers' stdout and Loki; `8` `user_id=[REDACTED_USER]` on `fraud-check`). Alloy redaction stays on as defense-in-depth.

**12. Why did you use an OTTL `transform` processor in Phase 4?**  
Live Tempo inspection revealed `fintech.amount_inr` is exported as an OTel `doubleValue` (float). Alloy's `tail_sampling` `numeric_attribute` policy evaluates **integers only**, so it would silently drop high-value INR payments! Our OTTL statement sets boolean `fintech.high_value = true` when `amount_inr >= 5000.0`, guaranteeing **`32/32` (`100%`)** retention.

**13. Why generate `spanmetrics` *before* `tail_sampling`?**  
So RED metrics (request rate, error rate, latency histograms) stay **exact** even when 92% of healthy routine traces are discarded. Verified live on `POST /pay`: `spanmetrics` RPS **`1.2035`** vs app **`1.2069`**, P95 **`97.96 ms`** vs **`97.82 ms`**.

**14. Do ALL exemplars link to retained Tempo traces?**  
**No — disclosed honestly (`BUG-11`).** Because `spanmetrics` runs *before* `tail_sampling`, exemplars on routine `200` payments can point to dropped traces: live check of 30 recent exemplars found **`4/30` (`13.3%`)** on `calls_total` and **`18/30` (`60.0%`)** on `duration_milliseconds_bucket` return HTTP `200` in Tempo. Error, slow, high-value, and mismatch traces are retained `100%`, and Row 9 includes direct retained-trace TraceQL drill-down links.

**15. How did you handle `fraud_timeout` `502` / `503` / `504` span error status?**  
Phase 8 added `mark_span_error(span, status_code, description)` in `services/common/telemetry.py` setting `error=True`, `http.status_code`, `http.response.status_code`, and OTel `StatusCode.ERROR` on `payment-gateway` (`502`/`503`/`504`) and `fraud-check` (`504`). Verified live in Tempo: `8` `502`, `16` `503`, and `8` `504` error traces all had inner span `STATUS_CODE_ERROR`.

**16. How do you detect an HTTP `200` silent settlement mismatch?**  
Three layers: (1) alert `kuberpay_silent_settlement_mismatch` on `sum(increase(fintech_silent_settlement_mismatch_total[2m])) or vector(0)` (`noDataState: OK`, `for: 0s`); (2) `tail_sampling` retaining `fintech.silent_mismatch=true` / `fintech.ledger_mismatch=true` (`42/42 = 100%`); (3) `SILENT_SETTLEMENT_MISMATCH` logs searchable in Loki with `traceid`.

**17. Why does `fintech_payment_volume_inr_total` include failed payments — didn't you fix that?**  
Yes (`BUG-12`)! We kept `fintech_payment_volume_inr_total` as **attempted charged INR** (`status="ok"` vs `status="error"` so our High-Value Failure alert still works), added **`fintech_settled_volume_inr_total{settlement_status="matched|mismatch"}`** incremented strictly on committed HTTP `200` with actual `settled_amount`, and split Row 7 into 3 separate panels (*Successful Charged*, *Actual Settled*, *Failed Attempted*). Verified live: `₹44,455.93 + 10×₹2,282.01 = ₹67,276.03` vs `charged_ok = ₹67,276.00`!

**18. Is the `P95 > 800ms` alert exact now?**  
We added an explicit `0.8` bucket to `fintech_request_duration_seconds` (`BUG-15`) and a Row 7 panel counting exact `> 800ms` requests (`0` normal, `17` during replay). Note honestly: `histogram_quantile(0.95, ...)` is still a bucket-interpolated estimate, not an exact percentile.

**19. Why were the 4 legacy alerts noisy, and how did you verify removal?**  
`noisy_latency_flap_1` (P95 > `20ms`) and `noisy_latency_flap_2_dup` (P90 > `15ms`) fired constantly on normal `~97ms` traffic; `noisy_series_warning` fired continuously above `200` series; `noisy_traffic_present` paged on any traffic `> 0`. We removed all 4 using Grafana `deleteRules` so stale DB rows were purged, verified `0/4` firing in normal mode, and verified `4/4` new actionable rules fired during fault replay.

**20. Why did you change the organizer's `test_payment_flow.py`?**  
`test_happy_payment_and_high_cardinality_metrics` explicitly asserted `'user_id="usr_99991"' in metrics_text` and `"tx_id=" in metrics_text` (testing the intentional *unoptimized trap*). We kept the test, replaced only those 2 obsolete assertions with *stronger* assertions (absence of all 4 forbidden labels + presence of 5 bounded business labels), and added 5 new regression tests (`9/9 passed`).

**21. How did you verify `mcp-grafana` without committing secrets?**  
We ran the official `mcp/grafana:latest` Docker image over `stdio` attached to `grafana_default`, passing credentials via environment variables only. All `5/5` tool calls succeeded (`search_dashboards`, `list_datasources`, `alerting_manage_rules`, `query_prometheus`, `query_loki_logs`), exposing `65` tools.

**22. Why does Row 5 Alloy Memory plot `~321 MiB` against a `256 MiB` limit?**  
Fixed (`BUG-14`): we removed the misleading `(budget: 256 MiB)` label and explicitly titled the panel **`Alloy Process Resident Memory (Go RSS — NOT Docker cgroup)`**. True Docker cgroup memory (`docker stats alloy`) is **`183.2 MiB / 256 MiB` (`71.55%`)** with zero OOM restarts.

**23. Did you modify Samyak's frontend or the fault injector?**  
Zero changes. `git diff --stat 33f78ae..HEAD -- services/frontend/` is completely empty, and all 4 `POST /admin/fault` modes remain intact.

**24. Can you claim exact dollar savings?**  
No. We intentionally avoided fabricating dollar numbers because no vendor pricing tier is configured. All savings are real, measured telemetry reductions (`-84% to -99%` series, `-86%` samples/s, `-76%` Loki bytes, `-91%` Tempo spans/s, `-100%` normal-mode alert noise, `-100%` PII in Loki).
