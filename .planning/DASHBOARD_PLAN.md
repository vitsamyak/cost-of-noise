# KuberPay Grafana Dashboard Plan

*Prepared 2026-12-19 — **Target Provisioning Paths** (to be created in Phase 6):*
- `telemetry/grafana/provisioning/dashboards/dashboards.yaml` (auto-loads JSON from `/etc/grafana/provisioning/dashboards`)
- `telemetry/grafana/provisioning/dashboards/kuberpay-observability.json`

*(Note: `docker-compose.yml` already mounts `./telemetry/grafana/provisioning:/etc/grafana/provisioning:ro`, so no compose change is required.)*

## 1. Visual Identity & Color System

### Brand Palette (Series, Structural Accents, Neutral Telemetry)
| Role | Hex | Usage |
|------|-----|-------|
| Primary Series / Focus | `#88A5C3` | Primary time series (current/after metrics, throughput, healthy request rate) |
| Secondary Series | `#AACDDC` | Secondary series, P50/P90 comparisons, auxiliary bars |
| Warm Highlight | `#F0E4D2` | Subtle stat accents, warm callouts, secondary annotation highlights |
| Neutral / Baseline | `#D0C4B6` | Baseline ("Before") reference lines, muted axes/secondary comparisons |
| High-Contrast Text / Clean Surface | `#FFFFFF` | Primary values, crisp labels, contrast text on dark Grafana panels |

### Semantic Incident Colors (Strict Status Encoding)
- **Critical / Error / 5xx / Settlement Mismatch / PII Leak > 0**: Red (`#E02F44` / Grafana `red`)
- **Warning / Latency > 800ms / Approaching Budget**: Amber (`#FF9830` / Grafana `orange`)
- **Healthy / Verified / 0 Leaks / Savings Achieved**: Green (`#56A64B` / Grafana `green`) — used strictly for status thresholds

## 2. Dashboard Architecture (10 Sections, Collapsible Rows)

### Row 1 — Executive Overview
- **Panels**: Stack Status (active fault mode gauge), Total Active Series (`prometheus_tsdb_head_series`), Loki Ingestion (KB/s), Tempo Spans/s, Error Rate (%), Silent Mismatch Count (5m), Active Firing Alerts.
- **Data Sources**: Prometheus + Loki + Alerting.
- **Colors**: `#FFFFFF` hero values, `#88A5C3` sparklines, semantic red/amber/green thresholds on errors/mismatches/alerts.

### Row 2 — Observability Cost Savings
- **Panels**: % Active Series Reduction (live vs. captured baseline), % Loki Bytes/s Reduction, % Spans/s Reduction, Estimated Monthly Ingestion Volume Trend (GB/month derived strictly from real live rates — no fabricated dollar rates).
- **Important**: Baseline reference numbers come from Phase 1 captured JSON via dashboard constant variables (clearly labeled with capture timestamp & git SHA — initialized empty/NA until captured!).

### Row 3 — Metrics Cardinality
- **Panels**: Active Series Over Time (`prometheus_tsdb_head_series`), Sample Ingestion Rate (`samples/s`), Cardinality Breakdown by Metric Name (`count({__name__=~"fintech_.*"}) by (__name__)`), Label Hygiene Check (series count carrying `user_id`, `tx_id`, `request_id`, or `instance_ip` — target `0`).
- **Colors**: `#88A5C3` (after/live), `#D0C4B6` (baseline reference threshold), red if forbidden labels reappear.

### Row 4 — Log Ingestion & PII Protection
- **Panels**: Loki Bytes/sec & Lines/sec over time, Log Volume by Service, Noise Filter Check (`heartbeat_ok` and `health_probe` counts — target `0`), PII Protection Audit (`email=` and `card_last4=` regex match counts — target `0`, red if `>0`), Recent `WARN`/`ERROR` Audit Log Stream with clickable `TraceID` links.
- **Colors**: `#AACDDC` / `#88A5C3` for volume, semantic green/red for PII = 0 vs >0.

### Row 5 — Trace Sampling Efficiency
- **Panels**: Spans Accepted vs. Exported/sec (`otelcol_receiver_accepted_spans_total` vs `otelcol_exporter_sent_spans_total`), Sampling Drop Ratio (%), Dropped `/health` Spans, Alloy Memory Usage vs `256 MiB` limit, Recent Critical Traces (`Traces` table / Tempo link for `>800ms`, `5xx`, `silent_mismatch`).
- **Colors**: `#D0C4B6` (accepted/before sampling), `#88A5C3` (exported/retained), amber/red if Alloy RSS > 200/230 MiB.

### Row 6 — RED Metrics (Pre-Sampling Exactness)
- **Panels**: Request Rate (RPS) by `service` & `endpoint`, Error Rate (%) by `service` & `status`, Latency Percentiles (`P50`, `P95`, `P99`) from both app histogram (`fintech_request_duration_seconds_bucket`) and pre-sampled `spanmetrics` (with exemplars enabled!).
- **Colors**: `#88A5C3` (P50 / OK), `#AACDDC` (P95), `#F0E4D2` (P99), red for 5xx/error rates.

### Row 7 — Payment Reliability & Business KPIs
- **Panels**: Payment Volume (INR/min) by `merchant_tier` & `status`, Transaction Success Rate (%), Failure Breakdown (`502` fraud timeout, `503` gateway outage, `504` downstream timeout), Active Fault Mode Indicator (`fintech_active_fault_mode`).
- **Colors**: `#88A5C3` / `#AACDDC` / `#F0E4D2` by tier, semantic red on 5xx spikes.

### Row 8 — Silent Settlement Mismatches (HTTP 200 Blind-Spot Guard)
- **Panels**: `fintech_silent_settlement_mismatch_total` rate & cumulative count by `corridor`, Live `SILENT_SETTLEMENT_MISMATCH` log stream (`Loki`) with `trace_id` jump link, Ledger Divergence `WARN` stream (`ledger_amount_divergence`).
- **Colors**: Semantic green at `0`, semantic red immediately on `> 0`.

### Row 9 — Active Incidents & Alert Health
- **Panels**: Alert List panel (firing/pending alerts filtered to KuberPay actionable rules), Alert State Timeline (verifies zero flapping in normal mode, immediate firing during fault replay), Quick Links panel (Explore Prometheus/Loki/Tempo, Alloy UI `:12345`, Checkout UI `:8080`).

### Row 10 — Before vs. After Comparison
- **Panels**: Grouped bar/table summary comparing captured Phase 1 baseline vs. live optimized values across:
  - Active TSDB series
  - Sample ingestion rate (samples/s)
  - Loki bytes/sec & lines/sec
  - Tempo spans/sec
  - Raw PII hits (5m)
  - Noisy alerts firing in normal mode
  - Critical fault trace retention
- **Colors**: `#D0C4B6` (Before / Baseline) vs. `#88A5C3` (After / Optimized).
- **Integrity Rule**: Every "Before" value must match `.planning/evidence/baseline/`. No guessed or placeholder demo numbers.

## 3. Usability & Variables
- Template variables: `$service` (`payment-gateway`, `ledger-service`, `fraud-check`), `$corridor` (`upi_collect`, `upi_qr`, `imps`, `card_3ds`), `$merchant_tier` (`retail`, `enterprise`, `smb`), plus constant baseline variables populated strictly after Phase 1.
- Default time range: `now-15m` to `now`, refresh `10s`.
