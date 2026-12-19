# Phase 2 Regression Test Results

Executed inside rebuilt `payment-gateway` container (Python `3.12.16`, `pytest 8.3.4`):

```text
docker compose exec -T payment-gateway pytest -v
collected 9 items

services/tests/test_metrics_optimization.py::test_no_forbidden_labels_or_created_series_and_no_duplicates PASSED [ 11%]
services/tests/test_metrics_optimization.py::test_multiple_users_aggregate_accurately_into_bounded_series PASSED [ 22%]
services/tests/test_metrics_optimization.py::test_arbitrary_user_values_cannot_create_unbounded_labels PASSED [ 33%]
services/tests/test_metrics_optimization.py::test_silent_mismatch_metric_bounded_and_functional PASSED [ 44%]
services/tests/test_metrics_optimization.py::test_business_labels_preserved_across_services PASSED [ 55%]
services/tests/test_payment_flow.py::test_happy_payment_and_high_cardinality_metrics PASSED [ 66%]
services/tests/test_payment_flow.py::test_silent_mismatch_fault_mode PASSED [ 77%]
services/tests/test_payment_flow.py::test_invalid_fault_mode_rejected PASSED [ 88%]
services/tests/test_telemetry_traps.py::test_all_services_health_and_metrics PASSED [100%]

9 passed, 1 warning in 1.91s
```

*(The single warning is the pre-existing `starlette.testclient` `anyio.abc.BlockingPortal` DeprecationWarning.)*

## Conflict Resolution in Organizer Test
- **`services/tests/test_payment_flow.py::test_happy_payment_and_high_cardinality_metrics`**:
  - **Obsolete assertions removed**: `assert 'user_id="usr_99991"' in metrics_text` and `assert "tx_id=" in metrics_text` (explicitly required the unsafe baseline cardinality trap).
  - **Stronger replacements added**: Verified absence of `user_id`, `tx_id`, `request_id`, `instance_ip`, and verified presence of bounded business labels `corridor="upi_collect"`, `merchant_tier="retail"`, `status_code="200"`, `service="payment-gateway"`, and `fintech_payment_volume_inr_total{`.
  - Test name and payment flow checks (`200`, `charged_inr == settled_inr`) preserved.

## New Regression Test Coverage (`services/tests/test_metrics_optimization.py`)
1. `test_no_forbidden_labels_or_created_series_and_no_duplicates` — Parses Prometheus exposition; asserts zero forbidden labels, zero `*_created` series, and unique `(metric, labels)` tuples + raw metric lines.
2. `test_multiple_users_aggregate_accurately_into_bounded_series` — Sends 10 unique users/amounts/emails/cards on `(imps, smb)`; verifies exact request count delta (`+10`), exact INR volume delta, exact histogram count delta (`+10`), and series count = `1`.
3. `test_arbitrary_user_values_cannot_create_unbounded_labels` — Fuzzes 4 unique `corridor` and `merchant_tier` strings; asserts raw strings never appear on `/metrics` and collapse into `"other"` (`1` series).
4. `test_silent_mismatch_metric_bounded_and_functional` — Verifies `silent_mismatch` increments `fintech_silent_settlement_mismatch_total` for valid `card_3ds` and maps bogus corridor to `"other"`.
5. `test_business_labels_preserved_across_services` — Verifies exact label sets for `fintech_http_requests_total`, `fintech_payment_volume_inr_total`, and `fintech_silent_settlement_mismatch_total`.
