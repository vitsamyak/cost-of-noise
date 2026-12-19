"""Final remediation regression tests covering BUG-05, BUG-06, BUG-12, BUG-13, BUG-15."""

from __future__ import annotations

import logging
import os

os.environ["DISABLE_OTLP_EXPORT"] = "true"
os.environ["DISABLE_HEARTBEAT"] = "true"

from fastapi.testclient import TestClient
from opentelemetry.trace import StatusCode
from prometheus_client.parser import text_string_to_metric_families

from services.common.telemetry import (
    FINTECH_SETTLED_VOLUME_INR,
    _PiiSanitizeFilter,
    mark_span_error,
    sanitize_pii,
)
from services.fraud_check.app import app as fraud_app
from services.ledger_service.app import app as ledger_app
from services.payment_gateway import app as pg_module


class _MockAsyncClient:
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


class _FakeSpan:
    def __init__(self) -> None:
        self.attrs: dict[str, object] = {}
        self.status = None

    def set_attribute(self, key: str, value: object) -> None:
        self.attrs[key] = value

    def set_status(self, status) -> None:
        self.status = status


def _metric_sum(text: str, name: str, **match: str) -> float:
    total = 0.0
    for fam in text_string_to_metric_families(text):
        for s in fam.samples:
            if s.name == name and all(s.labels.get(k) == v for k, v in match.items()):
                total += float(s.value)
    return total


def test_source_pii_sanitization_preserves_audit_and_trace_fields() -> None:
    raw = (
        "SILENT_SETTLEMENT_MISMATCH tx_id=tx_abc123def456 user_id=usr_99999 "
        "email=buyer@example.in card_last4=4242 trace_id=0123456789abcdef0123456789abcdef "
        "note=contact_alt@domain.org"
    )
    cleaned = sanitize_pii(raw)
    assert "buyer@example.in" not in cleaned
    assert "contact_alt@domain.org" not in cleaned
    assert "card_last4=4242" not in cleaned
    assert "usr_99999" not in cleaned
    assert "SILENT_SETTLEMENT_MISMATCH" in cleaned
    assert "tx_id=tx_abc123def456" in cleaned
    assert "trace_id=0123456789abcdef0123456789abcdef" in cleaned
    assert "[REDACTED_EMAIL]" in cleaned
    assert "[REDACTED_CARD]" in cleaned
    assert "[REDACTED_USER]" in cleaned

    rec = logging.LogRecord(
        name="fraud-check",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="fraud_model_timeout tx_id=%s user_id=%s",
        args=("tx_timeout1", "usr_12345"),
        exc_info=None,
    )
    assert _PiiSanitizeFilter().filter(rec) is True
    assert "usr_12345" not in rec.getMessage()
    assert "user_id=[REDACTED_USER]" in rec.getMessage()
    assert "tx_id=tx_timeout1" in rec.getMessage()


def test_payment_volume_separates_ok_error_and_actual_settled_inr(monkeypatch) -> None:
    monkeypatch.setattr(pg_module.httpx, "AsyncClient", _MockAsyncClient)
    client = TestClient(pg_module.app)

    before = client.get("/metrics").text
    b_ok = _metric_sum(before, "fintech_payment_volume_inr_total", status="ok", corridor="upi_qr", merchant_tier="enterprise")
    b_err = _metric_sum(before, "fintech_payment_volume_inr_total", status="error", corridor="upi_qr", merchant_tier="enterprise")
    b_set_ok = _metric_sum(before, "fintech_settled_volume_inr_total", settlement_status="matched", corridor="upi_qr", merchant_tier="enterprise")
    b_set_mm = _metric_sum(before, "fintech_settled_volume_inr_total", settlement_status="mismatch", corridor="upi_qr", merchant_tier="enterprise")

    # 1. Normal successful payment (1000 INR charged == 1000 INR settled)
    client.post("/admin/fault", json={"mode": "normal"})
    r_ok = client.post("/pay", json={"user_id": "usr_v1", "amount_inr": 1000.0, "corridor": "upi_qr", "merchant_tier": "enterprise"})
    assert r_ok.status_code == 200

    # 2. Silent mismatch payment (2000 INR charged, only 200 INR settled!)
    client.post("/admin/fault", json={"mode": "silent_mismatch"})
    r_mm = client.post("/pay", json={"user_id": "usr_v2", "amount_inr": 2000.0, "corridor": "upi_qr", "merchant_tier": "enterprise"})
    assert r_mm.status_code == 200
    assert r_mm.json()["settled_inr"] == 200.0

    # 3. Forced gateway 503 failure (5000 INR attempted, 0 INR settled!)
    client.post("/admin/fault", json={"mode": "gateway_503"})
    monkeypatch.setattr(pg_module.random, "random", lambda: 0.0)
    r_err = client.post("/pay", json={"user_id": "usr_v3", "amount_inr": 5000.0, "corridor": "upi_qr", "merchant_tier": "enterprise"})
    assert r_err.status_code == 503
    client.post("/admin/fault", json={"mode": "normal"})

    after = client.get("/metrics").text
    assert _metric_sum(after, "fintech_payment_volume_inr_total", status="ok", corridor="upi_qr", merchant_tier="enterprise") - b_ok == 3000.0
    assert _metric_sum(after, "fintech_payment_volume_inr_total", status="error", corridor="upi_qr", merchant_tier="enterprise") - b_err == 5000.0
    assert _metric_sum(after, "fintech_settled_volume_inr_total", settlement_status="matched", corridor="upi_qr", merchant_tier="enterprise") - b_set_ok == 1000.0
    assert _metric_sum(after, "fintech_settled_volume_inr_total", settlement_status="mismatch", corridor="upi_qr", merchant_tier="enterprise") - b_set_mm == 200.0
    assert list(FINTECH_SETTLED_VOLUME_INR._labelnames) == ["service", "corridor", "merchant_tier", "settlement_status"]


def test_histogram_contains_explicit_0_8s_bucket_and_preserves_existing() -> None:
    metrics_text = TestClient(pg_module.app).get("/metrics").text
    buckets = set()
    for fam in text_string_to_metric_families(metrics_text):
        for s in fam.samples:
            if s.name == "fintech_request_duration_seconds_bucket":
                buckets.add(s.labels.get("le"))
    for expected in ("0.01", "0.025", "0.05", "0.1", "0.25", "0.5", "0.8", "1.0", "2.5", "5.0", "+Inf"):
        assert expected in buckets, f"Missing histogram bucket le={expected}"


def test_mark_span_error_sets_status_code_and_semantic_attrs() -> None:
    span = _FakeSpan()
    mark_span_error(span, 502, "fraud check unavailable")
    assert span.attrs["error"] is True
    assert span.attrs["http.status_code"] == 502
    assert span.attrs["http.response.status_code"] == 502
    assert span.status.status_code == StatusCode.ERROR
    assert span.status.description == "fraud check unavailable"


def test_stdout_handler_is_info_while_otlp_handler_keeps_debug_for_alloy() -> None:
    pg_logger = logging.getLogger("payment-gateway")
    stream_handlers = [h for h in pg_logger.handlers if type(h) is logging.StreamHandler]
    other_handlers = [h for h in pg_logger.handlers if type(h) is not logging.StreamHandler]
    assert stream_handlers and stream_handlers[0].level == logging.INFO
    assert other_handlers and other_handlers[0].level == logging.DEBUG
