"""Phase 2 regression tests for bounded-cardinality metrics and aggregation accuracy."""

from __future__ import annotations

import os
import re

os.environ["DISABLE_OTLP_EXPORT"] = "true"
os.environ["DISABLE_HEARTBEAT"] = "true"

from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from services.common.telemetry import FINTECH_SILENT_MISMATCH_TOTAL
from services.fraud_check.app import app as fraud_app
from services.ledger_service.app import app as ledger_app
from services.payment_gateway import app as pg_module

FORBIDDEN_LABELS = {"user_id", "tx_id", "request_id", "instance_ip"}


class _MockAsyncClient:
    """Routes payment-gateway httpx calls in-process to fraud-check and ledger-service."""

    def __init__(self, *args, **kwargs) -> None:
        self._fraud = TestClient(fraud_app)
        self._ledger = TestClient(ledger_app)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url: str, json: dict, **kwargs):
        if "/fraud/score" in url:
            return self._fraud.post("/fraud/score", json=json)
        if "/ledger/record" in url:
            return self._ledger.post("/ledger/record", json=json)
        raise AssertionError(f"Unexpected URL: {url}")


def _parse_fintech_samples(metrics_text: str) -> list[tuple[str, dict[str, str], float]]:
    samples: list[tuple[str, dict[str, str], float]] = []
    for family in text_string_to_metric_families(metrics_text):
        for s in family.samples:
            if s.name.startswith("fintech_"):
                samples.append((s.name, dict(s.labels), float(s.value)))
    return samples


def _sum_metric(
    samples: list[tuple[str, dict[str, str], float]],
    name: str,
    **label_match: str,
) -> float:
    total = 0.0
    for s_name, labels, value in samples:
        if s_name != name:
            continue
        if all(labels.get(k) == v for k, v in label_match.items()):
            total += value
    return total


def _count_series(
    samples: list[tuple[str, dict[str, str], float]],
    name: str,
    **label_match: str,
) -> int:
    return sum(
        1
        for s_name, labels, _ in samples
        if s_name == name and all(labels.get(k) == v for k, v in label_match.items())
    )


def test_no_forbidden_labels_or_created_series_and_no_duplicates(monkeypatch) -> None:
    monkeypatch.setattr(pg_module.httpx, "AsyncClient", _MockAsyncClient)
    client = TestClient(pg_module.app)
    client.post("/admin/fault", json={"mode": "normal"})

    for i in range(5):
        resp = client.post(
            "/pay",
            json={
                "user_id": f"usr_reg_{i:05d}",
                "amount_inr": 100.0 + i,
                "corridor": "upi_qr",
                "merchant_tier": "enterprise",
            },
        )
        assert resp.status_code == 200

    metrics_text = client.get("/metrics").text
    samples = _parse_fintech_samples(metrics_text)
    assert samples, "Expected fintech_* samples on /metrics"

    seen_keys: set[tuple[str, tuple[tuple[str, str], ...]]] = set()
    for name, labels, _ in samples:
        assert not name.endswith("_created"), f"Unexpected *_created metric: {name}"
        leaked = FORBIDDEN_LABELS.intersection(labels.keys())
        assert not leaked, f"Forbidden labels {leaked} found on {name}"
        key = (name, tuple(sorted(labels.items())))
        assert key not in seen_keys, f"Duplicate sample detected for {key}"
        seen_keys.add(key)

    # Also verify no raw sample lines repeat the exact metric+label signature
    raw_lines = [
        line.split(" ")[0]
        for line in metrics_text.splitlines()
        if line.startswith("fintech_")
    ]
    assert len(raw_lines) == len(set(raw_lines)), "Duplicate metric lines in Prometheus exposition"


def test_multiple_users_aggregate_accurately_into_bounded_series(monkeypatch) -> None:
    monkeypatch.setattr(pg_module.httpx, "AsyncClient", _MockAsyncClient)
    client = TestClient(pg_module.app)
    client.post("/admin/fault", json={"mode": "normal"})

    before = _parse_fintech_samples(client.get("/metrics").text)
    before_req = _sum_metric(
        before,
        "fintech_http_requests_total",
        service="payment-gateway",
        endpoint="/pay",
        status_code="200",
        corridor="imps",
        merchant_tier="smb",
    )
    before_vol = _sum_metric(
        before,
        "fintech_payment_volume_inr_total",
        service="payment-gateway",
        status="ok",
        corridor="imps",
        merchant_tier="smb",
    )
    before_hist = _sum_metric(
        before,
        "fintech_request_duration_seconds_count",
        service="payment-gateway",
        endpoint="/pay",
        status="ok",
    )

    amounts = [125.50, 250.00, 375.25, 500.00, 1000.75, 2500.00, 99.50, 420.00, 610.00, 880.00]
    for idx, amt in enumerate(amounts):
        resp = client.post(
            "/pay",
            json={
                "user_id": f"usr_unique_{idx}_{amt}",
                "amount_inr": amt,
                "corridor": "imps",
                "merchant_tier": "smb",
                "customer_email": f"buyer{idx}@example.in",
                "card_last4": f"{1000 + idx}",
            },
        )
        assert resp.status_code == 200

    after = _parse_fintech_samples(client.get("/metrics").text)
    after_req = _sum_metric(
        after,
        "fintech_http_requests_total",
        service="payment-gateway",
        endpoint="/pay",
        status_code="200",
        corridor="imps",
        merchant_tier="smb",
    )
    after_vol = _sum_metric(
        after,
        "fintech_payment_volume_inr_total",
        service="payment-gateway",
        status="ok",
        corridor="imps",
        merchant_tier="smb",
    )
    after_hist = _sum_metric(
        after,
        "fintech_request_duration_seconds_count",
        service="payment-gateway",
        endpoint="/pay",
        status="ok",
    )

    assert after_req - before_req == len(amounts)
    assert abs((after_vol - before_vol) - sum(amounts)) < 0.01
    assert after_hist - before_hist == len(amounts)
    assert (
        _count_series(
            after,
            "fintech_http_requests_total",
            service="payment-gateway",
            endpoint="/pay",
            status_code="200",
            corridor="imps",
            merchant_tier="smb",
        )
        == 1
    )
    assert (
        _count_series(
            after,
            "fintech_payment_volume_inr_total",
            service="payment-gateway",
            status="ok",
            corridor="imps",
            merchant_tier="smb",
        )
        == 1
    )


def test_arbitrary_user_values_cannot_create_unbounded_labels(monkeypatch) -> None:
    monkeypatch.setattr(pg_module.httpx, "AsyncClient", _MockAsyncClient)
    client = TestClient(pg_module.app)
    client.post("/admin/fault", json={"mode": "normal"})

    for i in range(4):
        resp = client.post(
            "/pay",
            json={
                "user_id": f"usr_fuzz_{i}",
                "amount_inr": 50.0,
                "corridor": f"custom_corridor_{i}",
                "merchant_tier": f"custom_tier_{i}",
            },
        )
        assert resp.status_code == 200

    metrics_text = client.get("/metrics").text
    assert "custom_corridor_" not in metrics_text
    assert "custom_tier_" not in metrics_text
    assert "usr_fuzz_" not in metrics_text

    samples = _parse_fintech_samples(metrics_text)
    assert _count_series(
        samples,
        "fintech_http_requests_total",
        service="payment-gateway",
        endpoint="/pay",
        corridor="other",
        merchant_tier="other",
    ) == 1


def test_silent_mismatch_metric_bounded_and_functional(monkeypatch) -> None:
    monkeypatch.setattr(pg_module.httpx, "AsyncClient", _MockAsyncClient)
    client = TestClient(pg_module.app)
    client.post("/admin/fault", json={"mode": "silent_mismatch"})

    before = _parse_fintech_samples(client.get("/metrics").text)
    before_mm = _sum_metric(
        before,
        "fintech_silent_settlement_mismatch_total",
        service="payment-gateway",
        corridor="card_3ds",
    )
    before_other = _sum_metric(
        before,
        "fintech_silent_settlement_mismatch_total",
        service="payment-gateway",
        corridor="other",
    )

    r1 = client.post("/pay", json={"user_id": "usr_m1", "amount_inr": 1000.0, "corridor": "card_3ds"})
    r2 = client.post("/pay", json={"user_id": "usr_m2", "amount_inr": 1000.0, "corridor": "bogus_rail_xyz"})
    assert r1.status_code == 200 and r2.status_code == 200

    after_text = client.get("/metrics").text
    assert "bogus_rail_xyz" not in after_text
    after = _parse_fintech_samples(after_text)
    assert _sum_metric(after, "fintech_silent_settlement_mismatch_total", service="payment-gateway", corridor="card_3ds") - before_mm == 1.0
    assert _sum_metric(after, "fintech_silent_settlement_mismatch_total", service="payment-gateway", corridor="other") - before_other == 1.0
    client.post("/admin/fault", json={"mode": "normal"})


def test_business_labels_preserved_across_services() -> None:
    pg_text = TestClient(pg_module.app).get("/metrics").text
    # Ensure metric schema lines expose the expected bounded labels
    req_match = re.search(r"fintech_http_requests_total\{([^}]+)\}", pg_text)
    assert req_match is not None
    req_labels = {part.split("=")[0] for part in req_match.group(1).split(",")}
    assert req_labels == {"service", "endpoint", "status_code", "corridor", "merchant_tier"}

    vol_match = re.search(r"fintech_payment_volume_inr_total\{([^}]+)\}", pg_text)
    assert vol_match is not None
    vol_labels = {part.split("=")[0] for part in vol_match.group(1).split(",")}
    assert vol_labels == {"service", "status", "corridor", "merchant_tier"}

    assert list(FINTECH_SILENT_MISMATCH_TOTAL._labelnames) == ["service", "corridor"]
