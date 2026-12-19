# KuberPay — 3-Minute Live Demo Script

*Target duration: **3:00** (calm, evidence-backed, zero fluff).*

## Pre-Demo Check (10 seconds before judges arrive)
- Confirm `http://localhost:8011/health` returns `"mode": "normal"`.
- Open 3 tabs:
  1. **Grafana Dashboard**: `http://localhost:3000/d/kuberpay-cost-of-noise`
  2. **KuberPay Checkout UI (Samyak's untouched frontend)**: `http://localhost:8080`
  3. **Terminal** in `D:\Grafana`

---

### `0:00 – 0:30` · Problem & Scope Discipline
- *"KuberPay is a 3-service fintech stack (`payment-gateway`, `ledger-service`, `fraud-check`) on Grafana Alloy, Prometheus, Loki, Tempo, and Grafana. We kept Samyak's frontend and all 4 fault injectors 100% untouched — zero shortcuts, zero disabled heartbeats."*
- Show **Row 1 (Executive Overview)** and **Row 2 (Cost Savings)** — highlight green `NORMAL` status and **`0` firing alerts**.

### `0:30 – 1:15` · The Four Measured Fixes
- **Metrics (Row 3)**: *"Unique `tx_id`, `request_id`, `user_id`, and `instance_ip` labels blew up `fintech_*` to **7,706 series** (incl. `*_created`) and broke `rate()` to **`0.0`**. We cleaned labels at source with allowlists and added Alloy series-level guards (avoiding blind counter `labeldrop`). Active series dropped to **70 normal / 135 post-fault**, sample rate down **86%** clean-start, and `rate()` matches the histogram exactly at **3.62 rps**."*
- **Logs & PII (Row 4)**: *"Alloy's `loki.process` drops `DEBUG` heartbeats and `/health` probes — cutting Loki bytes **76.34%** (`2.92 MB → 691 KB`) — and redacts emails, card last-4, and user IDs to **`0` raw PII hits** while keeping `WARN`/`ERROR` and `trace_id` intact."*
- **Traces (Row 5 & 6)**: *"We drop `/health` & `/metrics` spans, run `spanmetrics` **before** sampling (P95 **97.96 ms vs 97.82 ms** app metric!), cast float `amount_inr` to a boolean via OTTL for **100%** high-value INR retention, and sample routine `200`s at **~8%** — cutting Tempo spans/s **90.74%** (`32.37 → 3.00/s`)."*

### `1:15 – 2:15` · Live Fault Replay (Zero Blind Spots!)
- Run in terminal:
  ```bash
  docker compose exec traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15
  ```
- As faults fire, point to **Row 9 (Firing Alerts)** and **Row 8 (Silent Settlement Mismatches)**:
  1. `gateway_503` → `KuberPay Payment 5xx Error Rate > 5%` + `High-Value Payment Failure > INR 5,000` fire.
  2. `slow_settlement` → `KuberPay P95 Payment Latency > 800ms` fires.
  3. **`silent_mismatch` (HTTP 200!)** → `KuberPay Silent Settlement Mismatch` fires immediately, Row 8 shows corridor counts, Loki shows `SILENT_SETTLEMENT_MISMATCH` with clickable `traceid`, and Tempo retains **100%** of mismatch traces!
  4. `fraud_timeout` → `502`/`504` spike, `user_id=[REDACTED_USER]` in Loki, retained in Tempo via `http.status_code >= 500`.

### `2:15 – 2:45` · Live `mcp-grafana` Verification
- Mention/show verified official `mcp/grafana:latest` output (`65` tools, `5/5` live calls OK: dashboard discovery, datasources, alert rules, Prometheus active series, Loki `SILENT_SETTLEMENT_MISMATCH` lookup — zero committed secrets).

### `2:45 – 3:00` · Honest Final Results & Trade-offs
- *"Final whole-stack benchmark (including `574` pre-sampling `spanmetrics` series): combined `fintech_*` + `spanmetrics` is **`659` series (`-91.45%` vs `7,706`)**, live sample rate **`-75.35%`**, Loki bytes **`-76.47%`**, Tempo spans/s **`-89.37%`**, **`0` PII in both stdout and Loki**, **`14/14` tests passing**, and **`4/4` alerts firing** on replay. We also honestly note `BUG-11`: pre-sampling routine `200` exemplars can `404` (`13.3%`/`60%`), mitigated with direct retained-trace Tempo drill-downs in Row 9."*
