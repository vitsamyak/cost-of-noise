# Testing & CI

*Mapped from `pyproject.toml`, `services/tests/`, and `.github/workflows/ci.yml` on 2026-12-19.*

## Test Configuration
- `pyproject.toml`: `pythonpath = ["."]`, `testpaths = ["services/tests"]`
- Tests set `DISABLE_OTLP_EXPORT=true` and `DISABLE_HEARTBEAT=true` internally (for isolated unit testing only — never in Docker runtime).

## Existing Unit Tests

| File | Test | What It Verifies |
|------|------|------------------|
| `services/tests/test_payment_flow.py` | `test_happy_payment_and_high_cardinality_metrics` | Happy `/pay` returns 200 with `charged_inr == settled_inr`; **CRITICAL: asserts `'user_id="usr_99991"' in metrics_text` and `"tx_id=" in metrics_text` on `/metrics`** |
| `services/tests/test_payment_flow.py` | `test_silent_mismatch_fault_mode` | `POST /admin/fault {"mode": "silent_mismatch"}` returns 200 with `settled_inr == 500.0` for `5000.0` charge and increments `fintech_silent_settlement_mismatch_total` |
| `services/tests/test_payment_flow.py` | `test_invalid_fault_mode_rejected` | Invalid mode returns HTTP `400` |
| `services/tests/test_telemetry_traps.py` | `test_all_services_health_and_metrics` | All 3 services expose `/health` (200) and `/metrics` (200 containing `fintech_request_duration_seconds`) |

## CI Pipeline (`.github/workflows/ci.yml`)
Triggered on `push` and `pull_request` to `main`:
1. Python `3.12` -> `pip install -r services/requirements.txt` -> `pytest -q`
2. Node `22` -> `services/frontend` -> `npm ci && npm run build`
3. `docker compose config --quiet`

## Live Fault Replay & Smoke Verification
- Unit tests (in container): `docker compose exec payment-gateway pytest -q`
- Fault replay: `docker compose exec traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15`
- Alloy config hot reload: `curl -X POST http://localhost:12345/-/reload`

## Current Testing Status (2026-12-19)
- Local `pytest` not installed on host `PATH` (Python `3.14.5` installed locally; containers use `3.12`)
- Docker Desktop unable to start, so container-based tests and live replay are currently blocked
- **Important constraint for Phase 2**: Modifying `services/common/telemetry.py` to remove `user_id`/`tx_id` labels directly will break `test_happy_payment_and_high_cardinality_metrics` unless that test is updated intentionally or aggregation is handled strictly in the telemetry pipeline. Document any decision explicitly before changing `telemetry.py` or tests.
