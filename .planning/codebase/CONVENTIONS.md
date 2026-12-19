# Conventions

*Observed from existing codebase and project requirements on 2026-12-19.*

## Python Services
- Python `3.12` (Docker & CI) with `from __future__ import annotations`
- FastAPI + Pydantic v2 models
- Key=value structured plain-text logs with `trace_id=<32hex> span_id=<16hex>` injected by `_TraceJsonFilter`
- Metric naming prefix: `fintech_*` (`_total` for counters, `_seconds` for histograms)
- Span naming: `<domain>.<action>` (`payment.authorize`, `ledger.commit`, `fraud.evaluate`)
- Custom span attribute prefix: `fintech.*`

## Telemetry & Provisioning Files
- **Alloy**: River / Alloy HCL syntax (`telemetry/alloy/config.alloy`), hot-reloadable via `POST http://localhost:12345/-/reload`
- **Prometheus**: YAML (`telemetry/prometheus/prometheus.yml`)
- **Loki / Tempo**: YAML (`telemetry/loki/loki.yaml`, `telemetry/tempo/tempo.yaml`)
- **Grafana Provisioning**: `apiVersion: 1` YAML under `telemetry/grafana/provisioning/{datasources,alerting,dashboards}/`
- **Docker Compose**: Always keep `docker compose config --quiet` valid (verified by CI)
- **Git**: Work strictly on `feature/sanshrey-observability`. Do not switch branches, push, or merge automatically. Do not open PRs back to `grafanamumbai/cost-of-noise`.

## Dashboard Design Tokens (Brand Palette)

| Token / Usage | Hex |
|---------------|-----|
| Primary Accent / Series 1 | `#88A5C3` |
| Secondary Accent / Series 2 | `#AACDDC` |
| Warm Highlight / Surface Accent | `#F0E4D2` |
| Muted Neutral / Baseline Reference | `#D0C4B6` |
| Light Text / Clean Surface | `#FFFFFF` |

Semantic incident colors (reserved strictly for status/severity/alerts):
- **Critical / 5xx / Settlement Mismatch**: Grafana red / critical semantic palette
- **Warning / Latency Degradation / Degraded**: Grafana amber / orange semantic palette
- **Healthy / OK / Verified Savings**: Grafana green semantic palette (or `#88A5C3` for neutral brand metrics)
- Always support Grafana panel overrides cleanly without breaking dark/light readability.

## Evidence & Anti-Fabrication Rule
- Every metric comparison must record: timestamp (ISO-8601), git SHA, traffic rate, window length, exact query, and raw response.
- Never fabricate active series, bytes/sec, spans/sec, cost savings, or alert screenshots.
- Never disable telemetry (`DISABLE_OTLP_EXPORT=true` or `DISABLE_HEARTBEAT=true`) in runtime config to fake savings.
