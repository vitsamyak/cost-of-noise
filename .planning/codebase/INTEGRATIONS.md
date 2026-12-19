# Integrations

*Mapped from `telemetry/grafana/provisioning/datasources/datasources.yaml`, `docker-compose.yml`, and `services/frontend/nginx.conf` on 2026-12-19.*

## Grafana Datasources (Already Provisioned)

| Name | Type | UID | URL | Default | Key Correlation Config |
|------|------|-----|-----|---------|------------------------|
| Prometheus | `prometheus` | `prometheus` | `http://prometheus:9090` | Yes | `httpMethod: POST`, `timeInterval: 15s`, `exemplarTraceIdDestinations: [{name: trace_id, datasourceUid: tempo}]` |
| Loki | `loki` | `loki` | `http://loki:3100` | No | `derivedFields`: `matcherRegex: "trace_?id\"?[:=]\"?([a-f0-9]{32})"`, links to `tempo` |
| Tempo | `tempo` | `tempo` | `http://tempo:3200` | No | `tracesToLogsV2` (`loki`, `±2m`, `{service_name=~".+"} |= "$${__trace.traceId}"`), `tracesToMetrics` (`prometheus`), `serviceMap` (`prometheus`), `nodeGraph.enabled: true` |

## Cross-Signal Correlation Prerequisites
- **Prometheus -> Tempo (exemplars)**: Prometheus already has `--enable-feature=exemplar-storage`. **Missing**: Alloy `otelcol.connector.spanmetrics` must emit metrics with exemplars carrying `trace_id` (matching `exemplarTraceIdDestinations.name: trace_id`). Note: check Prometheus remote-write vs scrape format so exemplars actually land in TSDB!
- **Loki -> Tempo (derivedFields)**: Depends on `trace_id=<32hex>` or `trace_id="<32hex>"` remaining intact after `loki.process` redaction rules.
- **Tempo -> Loki (`tracesToLogsV2`)**: Queries `{service_name=~".+"} |= "<traceId>"`. Must ensure `service_name` label is preserved in Loki and `WARN`/`ERROR`/`SILENT_SETTLEMENT_MISMATCH` logs keep their `trace_id`.
- **Tempo -> Prometheus (`serviceMap` / `tracesToMetrics`)**: Tempo config has NO `metrics_generator` configured; service graph/RED metrics must be generated in Alloy (`otelcol.connector.servicegraph` / `otelcol.connector.spanmetrics`) before sampling!

## Prometheus Scrape Targets
- `telemetry/prometheus/prometheus.yml`: scrapes `localhost:9090` (`prometheus`) and `alloy:12345` (`alloy`) every `15s`
- `telemetry/alloy/config.alloy`: scrapes `payment-gateway:8011`, `ledger-service:8012`, `fraud-check:8013` every `10s`, pushes via remote write to `http://prometheus:9090/api/v1/write`

## Frontend Proxy Boundary (`services/frontend/nginx.conf`, Owner: Samyak)
- `/api/pay` -> `http://payment-gateway:8011/pay`
- `/health/gateway` -> `http://payment-gateway:8011/health`
- `/health/ledger` -> `http://ledger-service:8012/health`
- `/health/fraud` -> `http://fraud-check:8013/health`
- `/health` -> static `200 '{"status":"UP","service":"frontend"}'` (access_log off)
- `/admin/*` and `/metrics` are intentionally NOT exposed through Nginx.

## Planned Integration: `mcp-grafana`
- **Status**: Not yet installed or configured on this host (`mcp-grafana` not on `PATH`).
- **Target URL**: `http://localhost:3000`
- **Auth**: Service account token (recommended for local MCP) or basic auth matching `.env` (`GF_SECURITY_ADMIN_USER` / `GF_SECURITY_ADMIN_PASSWORD`, defaults `admin` / `admin` — never hardcode secrets in committed files).
- **Capabilities required**: Query Prometheus, Loki, Tempo, inspect Grafana dashboards & Unified Alerting state during live `POST /admin/fault` replay.
