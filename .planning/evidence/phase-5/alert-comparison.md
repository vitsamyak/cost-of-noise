# Phase 5 Alerting Comparison (Before vs. After)

## Summary

| Metric | Before (Phase 1) | After (Phase 5) | Improvement |
|--------|------------------|-----------------|-------------|
| Provisioned rules | `4` (all noisy/duplicate) | **`4` (all actionable, symptom-based)** | Clean replacement |
| **Firing in `normal` traffic** | **`3 / 4`** (`Legacy Latency 20ms`, `Duplicate Latency 15ms`, `TSDB > 200`) | **`0 / 4`** | **`-100%` alert noise** |
| Duplicate / redundant rules | `2` overlapping latency rules | **`0`** | Removed |
| `gateway_503` / `fraud_timeout` alert | None dedicated | **Fires** (`KuberPay Payment 5xx Error Rate > 5%` + `High-Value Payment Failure > INR 5,000 / 2m`) | Blind spot closed |
| `slow_settlement` alert (>800ms) | Broken `20ms`/`15ms` noise | **Fires** (`KuberPay P95 Payment Latency > 800ms`) | Actionable |
| `silent_mismatch` (HTTP 200) alert | **None (blind spot!)** | **Fires** (`KuberPay Silent Settlement Mismatch (HTTP 200)`) | Blind spot closed |

## Live Verification (`alerts-after.json`)
- **Normal Mode Check (`2026-12-19T08:59:50Z`)**: `0` firing, `0` pending, `4` Normal.
- **Fault Replay (`--replay-faults --duration 20`, restored to `normal`)**: **All `4 / 4` actionable rules fired** in sequence as each fault injected (`gateway_503` → `slow_settlement` → `silent_mismatch` → `fraud_timeout`).
