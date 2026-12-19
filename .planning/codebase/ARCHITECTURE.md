# Architecture

*Mapped from repository source files on 2026-12-19.*

## System Topology

```text
                        ┌────────────────────────────────────┐
                        │  frontend (:8080, Nginx + React)   │  (Owner: Samyak)
                        │  proxies /api/pay, /health/*       │
                        └─────────────────┬──────────────────┘
                                          │
  traffic-gen ────────────────────────────┼───────────────────────────────────┐
  (every TRAFFIC_INTERVAL_S=0.75s)        ▼                                   │
  • GET /health on 8011, 8012, 8013  ┌─────────────────────────┐              │
  • POST /pay on 8011                │  payment-gateway :8011  │              │
                                     │  POST /pay              │              │
                                     │  POST /admin/fault      │              │
                                     │  GET /health, /metrics  │              │
                                     └───┬─────────────────┬───┘              │
                                         │                 │                  │
                              POST /fraud/score    POST /ledger/record        │
                                         ▼                 ▼                  │
                              ┌───────────────┐  ┌──────────────────┐         │
                              │ fraud-check   │  │ ledger-service   │         │
                              │ :8013         │  │ :8012            │         │
                              │ GET /health   │  │ GET /health      │         │
                              │ GET /metrics  │  │ GET /metrics     │         │
                              └───────┬───────┘  └────────┬─────────┘         │
                                      │                   │                   │
                 OTLP gRPC :4317 (traces + logs) & /metrics scrape (10s)      │
                                      ▼                   ▼                   │
                        ┌─────────────────────────────────────────┐           │
                        │       Grafana Alloy (:4317/4318/12345)  │◄──────────┘
                        │  • prometheus.scrape -> relabel (NOOP)  │
                        │  • otelcol.receiver.otlp -> batch       │
                        │  • traces -> Tempo (100%, unfiltered)   │
                        │  • logs -> loki.process (NOOP) -> Loki  │
                        └───┬─────────────────┬───────────────┬───┘
                            ▼                 ▼               ▼
                  ┌───────────────┐  ┌──────────────┐  ┌─────────────┐
                  │  Prometheus   │  │    Loki      │  │    Tempo    │
                  │    :9090      │  │    :3100     │  │    :3200    │
                  └───────┬───────┘  └──────┬───────┘  └──────┬──────┘
                          └─────────────────┼─────────────────┘
                                            ▼
                                  ┌───────────────────┐
                                  │   Grafana :3000   │  ◄── mcp-grafana (planned)
                                  │ (Datasources +    │
                                  │  noisy-alerts)    │
                                  └───────────────────┘
```

## API Endpoints

### `payment-gateway` (`:8011`) — `services/payment_gateway/app.py`
| Method | Path | Behavior |
|--------|------|----------|
| `GET` | `/health` | Returns `{status, service, mode}`; logs `DEBUG health_probe` |
| `POST` | `/admin/fault` | Sets `fault_state["mode"]` to one of `normal`, `gateway_503`, `slow_settlement`, `silent_mismatch`, `fraud_timeout`; updates `fintech_active_fault_mode` gauge; logs `WARNING fault_mode_changed`; returns `400` on invalid mode |
| `POST` | `/pay` | Accepts `PayRequest` (`user_id`, `amount_inr > 0`, `corridor="upi_collect"`, `merchant_tier="retail"`, `customer_email="user@example.in"`, `card_last4="4242"`). Calls `fraud-check`, applies active fault logic, calls `ledger-service`, returns `{status, tx_id, charged_inr, settled_inr, corridor}`. |
| `GET` | `/metrics` | Exposes Prometheus text format (`generate_latest()`) |

### `ledger-service` (`:8012`) — `services/ledger_service/app.py`
| Method | Path | Behavior |
|--------|------|----------|
| `GET` | `/health` | Returns `{status, service, entries}`; logs `DEBUG health_probe` |
| `POST` | `/ledger/record` | Stores double-entry record in in-memory `deque(maxlen=500)`. Detects `abs(charged_inr - settled_inr) > 0.01`; logs `WARNING ledger_amount_divergence` on mismatch or `INFO ledger_committed`. |
| `GET` | `/metrics` | Exposes Prometheus text format |

### `fraud-check` (`:8013`) — `services/fraud_check/app.py`
| Method | Path | Behavior |
|--------|------|----------|
| `GET` | `/health` | Returns `{status, service}`; logs `DEBUG health_probe` |
| `POST` | `/fraud/score` | Sleeps 15–60ms and returns risk score (`0.02–0.35`, `ALLOW`). When `simulate_timeout=True`, 70% probability of `sleep(1.5)`, `ERROR fraud_model_timeout` (with `user_id`), HTTP `504`. |
| `GET` | `/metrics` | Exposes Prometheus text format |

## Fault Modes (`POST /admin/fault`)

| Mode | Triggered Behavior | HTTP Status | Log Signal | Metric / Span Signal |
|------|--------------------|-------------|------------|----------------------|
| `normal` | Standard flow (~30–80ms) | `200` | `INFO payment_completed` | Standard RED & volume |
| `gateway_503` | 65% chance bank rejection | `503` | `ERROR payment_gateway_rejected` | `span error=True`, `status_code=503` |
| `slow_settlement` | `asyncio.sleep(1.0..2.2)` | `200` | `INFO payment_completed` | `fintech.settlement_delay_s` on span, latency > 800ms |
| `silent_mismatch` | Sets `settled_inr = round(amount_inr * 0.1, 2)` | **`200`** | `ERROR SILENT_SETTLEMENT_MISMATCH` + `WARNING ledger_amount_divergence` | `fintech_silent_settlement_mismatch_total{service,corridor}`, `fintech.silent_mismatch=True`, `fintech.ledger_mismatch=True` |
| `fraud_timeout` | 70% chance `fraud-check` sleeps 1.5s & returns 504 -> gateway raises 502 | `502` (`504` on fraud-check) | `ERROR fraud_model_timeout` | `http.status_code=504/502` (NOTE: gateway does NOT explicitly set `error=True` on line 114-116) |

## Existing Telemetry Definitions (`services/common/telemetry.py`)

### Prometheus Metrics
| Metric | Type | Current Labels | Cardinality | Notes |
|--------|------|----------------|-------------|-------|
| `fintech_http_requests_total` | Counter | `service`, `endpoint`, `status_code`, `user_id`, `tx_id`, `request_id`, `instance_ip` | **Unbounded (TRAP)** | Uses `status_code` (not `status`); lacks `corridor`/`merchant_tier` |
| `fintech_payment_volume_inr_total` | Counter | `service`, `status`, `merchant_tier`, `user_id`, `tx_id` | **Unbounded (TRAP)** | `status` is `ok`/`client_err`/`error`; lacks `corridor`; only recorded when `amount_inr > 0` (payment-gateway) |
| `fintech_request_duration_seconds` | Histogram | `service`, `endpoint`, `status` | Bounded | Buckets: `0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0` |
| `fintech_silent_settlement_mismatch_total` | Counter | `service`, `corridor` | Bounded | Incremented only in `payment-gateway` on `silent_mismatch` |
| `fintech_active_fault_mode` | Gauge | `service`, `mode` | Bounded | 1 for active mode, 0 otherwise (`payment-gateway` only) |

### OTel Traces (Spans & Key Attributes)
- Resource attributes: `service.name`, `deployment.environment="fintech-prod"`
- Auto-instrumented: `FastAPIInstrumentor` (includes `/health` and `/metrics`!) + `HTTPXClientInstrumentor`
- Custom spans:
  - `payment.authorize` (`payment-gateway`): `fintech.tx_id`, `fintech.corridor`, `fintech.amount_inr`, `fintech.fault_mode`, `fintech.risk_score`, `fintech.settlement_delay_s`, `fintech.silent_mismatch`, `fintech.charged_inr`, `fintech.settled_inr`, `error`
  - `ledger.commit` (`ledger-service`): `fintech.tx_id`, `fintech.ledger_mismatch`, `fintech.corridor`
  - `fraud.evaluate` (`fraud-check`): `fintech.tx_id`, `fintech.amount_inr`, `fintech.risk_score`

### OTel Logs
- Resource attributes: `service.name`, `deployment.environment="fintech-prod"`
- Logger level: `DEBUG` (both `StreamHandler` and OTel `LoggingHandler`)
- `_TraceJsonFilter` attaches `trace_id` (32 hex) and `span_id` (16 hex) to every record
- `start_debug_heartbeat` emits `DEBUG heartbeat_ok ...` every `HEARTBEAT_INTERVAL_S` (default `2.0s`) per service
- `emit_noisy_request_logs` emits 2 `DEBUG` lines per `/pay` containing `email=` and `card_last4=` PII
- Every `/health` endpoint emits a `DEBUG health_probe` line

## Traffic Generator (`services/traffic_gen/runner.py`)
- Default interval: `TRAFFIC_INTERVAL_S=0.75`
- Per tick: 3 `GET /health` probes (one per service) + 1 `POST /pay`
- `user_id`: `usr_00001`..`usr_05000` (5,000 unique users)
- High-value payments: 8% probability (`5500.0–24000.0` INR); routine: 92% (`45.0–850.0` INR)
- `corridor`: random choice of `upi_collect`, `upi_qr`, `imps`, `card_3ds`
- `merchant_tier`: random choice of `retail`, `enterprise`, `smb`
- Replay mode: `--replay-faults --duration 15` cycles `gateway_503`, `slow_settlement`, `silent_mismatch`, `fraud_timeout`, then restores `normal`
