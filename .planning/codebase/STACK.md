# Technology Stack

*Mapped from repository files on 2026-12-19 (branch `feature/sanshrey-observability`, HEAD `33f78ae`).*

## Observability Infrastructure (Owner: Sanshrey)

| Component | Image / Version | Container | Ports | Mem Limit | Config Path |
|-----------|----------------|-----------|-------|-----------|-------------|
| Grafana Alloy | `grafana/alloy:v1.5.1` | `alloy` | `4317` (OTLP gRPC), `4318` (OTLP HTTP), `12345` (UI/API/metrics) | `256m` | `telemetry/alloy/config.alloy` |
| Prometheus | `prom/prometheus:v3.0.1` | `prometheus` | `9090` | `384m` | `telemetry/prometheus/prometheus.yml` |
| Grafana Tempo | `grafana/tempo:2.6.1` | `tempo` | `3200` (HTTP), internal `4317` (OTLP gRPC) | `384m` | `telemetry/tempo/tempo.yaml` |
| Grafana Loki | `grafana/loki:3.3.2` | `loki` | `3100` | `256m` | `telemetry/loki/loki.yaml` |
| Grafana | `grafana/grafana:11.4.0` | `grafana` | `3000` | `256m` | `telemetry/grafana/provisioning/` |

### Key Flags & Runtime Settings
- **Prometheus**: `--storage.tsdb.retention.time=6h`, `--web.enable-remote-write-receiver`, `--enable-feature=exemplar-storage`
- **Loki**: `schema: v13` (`tsdb`, `filesystem`, `24h` index period), `allow_structured_metadata: true`, `retention_period: 6h`, `GOMEMLIMIT: 200MiB`, `user: "root"`
- **Tempo**: `stream_over_http_enabled: true`, `trace_idle_period: 10s`, `max_block_bytes: 1048576`, `max_block_duration: 5m`, `block_retention: 6h`, `backend: local` (`/tmp/tempo/blocks`), `GOMEMLIMIT: 320MiB`, `user: "root"`
- **Grafana**: `GF_USERS_ALLOW_SIGN_UP: "false"`, credentials via `${GF_SECURITY_ADMIN_USER:-admin}` / `${GF_SECURITY_ADMIN_PASSWORD:-admin}`
- **Alloy**: `--server.http.listen-addr=0.0.0.0:12345`, `--storage.path=/var/lib/alloy/data`; supports hot reload via `POST http://localhost:12345/-/reload`

### Docker Volumes (Do Not Delete)
- `prometheus_data` -> `/prometheus`
- `tempo_data` -> `/tmp/tempo`
- `loki_data` -> `/tmp/loki`
- `grafana_data` -> `/var/lib/grafana`

## Backend Services & Telemetry SDK (Python 3.12-slim)

Source: `services/Dockerfile` and `services/requirements.txt`

| Package | Pinned Version | Role |
|---------|---------------|------|
| `fastapi` | `0.115.6` | HTTP API framework for all 3 microservices |
| `uvicorn[standard]` | `0.32.1` | ASGI server |
| `httpx` | `0.28.1` | Async/sync HTTP client (service-to-service & traffic-gen) |
| `prometheus-client` | `0.21.1` | `/metrics` exposition |
| `opentelemetry-api` | `1.29.0` | Tracing/logging API |
| `opentelemetry-sdk` | `1.29.0` | `TracerProvider`, `LoggerProvider`, batch processors |
| `opentelemetry-exporter-otlp-proto-grpc` | `1.29.0` | OTLP gRPC exporters to `http://alloy:4317` |
| `opentelemetry-instrumentation-fastapi` | `0.50b0` | Auto server spans for FastAPI |
| `opentelemetry-instrumentation-httpx` | `0.50b0` | Auto client spans for httpx |
| `pydantic` | `2.10.4` | Request validation |
| `pytest` | `8.3.4` | Unit test runner |

## Application Services

| Service | Container | Port | Mem Limit | Command |
|---------|-----------|------|-----------|---------|
| `payment-gateway` | `payment-gateway` | `8011` | `192m` | `uvicorn services.payment_gateway.app:app --host 0.0.0.0 --port 8011` |
| `ledger-service` | `ledger-service` | `8012` | `192m` | `uvicorn services.ledger_service.app:app --host 0.0.0.0 --port 8012` |
| `fraud-check` | `fraud-check` | `8013` | `192m` | `uvicorn services.fraud_check.app:app --host 0.0.0.0 --port 8013` |
| `traffic-gen` | `traffic-gen` | none | `128m` | `python -m services.traffic_gen.runner` |

## Frontend (Owner: Samyak — Read-Only Reference)

Source: `services/frontend/package.json`

- React `^18.3.1`, TypeScript `~5.7.2`, Vite `^6.0.5`, Tailwind CSS `^4.0.0`, `lucide-react` `^0.468.0`
- Served by Nginx on container port `8080` (`fintech-frontend`, `mem_limit: 48m`)

## Host Machine Environment (Checked 2026-12-19)

- **OS**: Windows
- **Python**: `3.14.5` (Note: container & CI use Python `3.12`)
- **Node.js**: `v26.2.0`
- **Docker CLI**: `29.10.2` (API `1.57`, context `desktop-linux`) — **Daemon currently unable to start**
- **`mcp-grafana` / `uvx` / `pytest`**: Not currently found on host `PATH`
- **GSD Core**: `@opengsd/gsd-core` `1.18.0` (verified via `runtime-identity`)
