"""Shared telemetry helpers with intentional Track 2 over-instrumentation traps."""

from __future__ import annotations

import logging
import os
import re
import socket
import threading
import time
from typing import Any

from fastapi import FastAPI, Response
from opentelemetry import trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    disable_created_metrics,
    generate_latest,
)

# Disable redundant *_created gauge series auto-exported for Counters/Histograms.
disable_created_metrics()

# Strict allowlists prevent arbitrary paths, user input, or IDs from becoming metric labels.
ALLOWED_SERVICES = frozenset({"payment-gateway", "ledger-service", "fraud-check"})
ALLOWED_ENDPOINTS = frozenset({"/pay", "/ledger/record", "/fraud/score", "/health", "/admin/fault"})
ALLOWED_CORRIDORS = frozenset({"upi_collect", "upi_qr", "imps", "card_3ds", "none"})
ALLOWED_MERCHANT_TIERS = frozenset({"retail", "enterprise", "smb", "standard", "none"})
ALLOWED_STATUS_CODES = frozenset({"200", "201", "204", "400", "401", "403", "404", "422", "429", "500", "502", "503", "504"})
ALLOWED_SETTLEMENT_STATUSES = frozenset({"matched", "mismatch"})

# Source-level PII redaction patterns (BUG-06). Applied before stdout AND OTLP export.
_RE_EMAIL_KV = re.compile(r"email=[^\s\"\\]+")
_RE_EMAIL_BARE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_RE_CARD_LAST4 = re.compile(r"card_last4=\d{4}")
_RE_USER_ID = re.compile(r"user_id=[^\s\"\\]+")


def sanitize_pii(message: str) -> str:
    """Redact emails, card last-4 metadata, and user_ids while preserving trace_id/tx_id."""
    msg = _RE_EMAIL_KV.sub("email=[REDACTED_EMAIL]", message)
    msg = _RE_EMAIL_BARE.sub("[REDACTED_EMAIL]", msg)
    msg = _RE_CARD_LAST4.sub("card_last4=[REDACTED_CARD]", msg)
    msg = _RE_USER_ID.sub("user_id=[REDACTED_USER]", msg)
    return msg


def mark_span_error(span: trace.Span, status_code: int, description: str) -> None:
    """Record semantic HTTP status and OTel StatusCode.ERROR on a failing span (BUG-13)."""
    span.set_attribute("error", True)
    span.set_attribute("http.status_code", int(status_code))
    span.set_attribute("http.response.status_code", int(status_code))
    span.set_status(Status(StatusCode.ERROR, description))


def _bound_label(value: str | None, allowed: frozenset[str], default: str = "other") -> str:
    if not value:
        return default
    cleaned = str(value).strip().lower()
    return cleaned if cleaned in allowed else "other"


def sanitize_service(service: str | None) -> str:
    return _bound_label(service, ALLOWED_SERVICES)


def sanitize_endpoint(endpoint: str | None) -> str:
    return _bound_label(endpoint, ALLOWED_ENDPOINTS)


def sanitize_corridor(corridor: str | None) -> str:
    return _bound_label(corridor, ALLOWED_CORRIDORS, default="none")


def sanitize_merchant_tier(merchant_tier: str | None) -> str:
    return _bound_label(merchant_tier, ALLOWED_MERCHANT_TIERS, default="none")


def sanitize_status_code(status_code: int) -> str:
    code = str(int(status_code))
    return code if code in ALLOWED_STATUS_CODES else "other"


def sanitize_settlement_status(settlement_status: str | None) -> str:
    return _bound_label(settlement_status, ALLOWED_SETTLEMENT_STATUSES, default="matched")


# Optimized bounded-cardinality metrics (Phase 2: removed user_id, tx_id, request_id, instance_ip).
FINTECH_REQUESTS_TOTAL = Counter(
    "fintech_http_requests_total",
    "Total HTTP requests across fintech services (bounded business & RED labels)",
    ["service", "endpoint", "status_code", "corridor", "merchant_tier"],
)

FINTECH_PAYMENT_VOLUME_INR = Counter(
    "fintech_payment_volume_inr_total",
    "Attempted charged payment volume in INR by status (bounded business labels; ok vs error)",
    ["service", "status", "corridor", "merchant_tier"],
)

FINTECH_SETTLED_VOLUME_INR = Counter(
    "fintech_settled_volume_inr_total",
    "Actual ledger-settled payment volume in INR for completed HTTP 200 payments only",
    ["service", "corridor", "merchant_tier", "settlement_status"],
)

FINTECH_REQUEST_DURATION_SECONDS = Histogram(
    "fintech_request_duration_seconds",
    "Request duration in seconds (explicit 0.8s bucket for >800ms SLA tracking)",
    ["service", "endpoint", "status"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 0.8, 1.0, 2.5, 5.0),
)

FINTECH_SILENT_MISMATCH_TOTAL = Counter(
    "fintech_silent_settlement_mismatch_total",
    "Silent HTTP 200 settlement mismatches between charged amount and ledger amount",
    ["service", "corridor"],
)

FINTECH_ACTIVE_FAULT_GAUGE = Gauge(
    "fintech_active_fault_mode",
    "Current chaos fault mode flag (1 when active)",
    ["service", "mode"],
)

_HTTPX_INSTRUMENTED = False


class _TraceJsonFilter(logging.Filter):
    """Attach trace_id and span_id to every Python log record."""

    def __init__(self, service_name: str) -> None:
        super().__init__()
        self._service_name = service_name

    def filter(self, record: logging.LogRecord) -> bool:
        span = trace.get_current_span()
        ctx = span.get_span_context() if span else None
        if ctx and ctx.is_valid:
            record.trace_id = f"{ctx.trace_id:032x}"
            record.span_id = f"{ctx.span_id:016x}"
        else:
            record.trace_id = "0" * 32
            record.span_id = "0" * 16
        record.service_name = self._service_name
        return True


class _PiiSanitizeFilter(logging.Filter):
    """Sanitize PII at source before logs reach stdout or OTLP exporters (BUG-06)."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            record.msg = sanitize_pii(rendered)
            record.args = ()
        except Exception:
            # Never break logging if a third-party record has unusual formatting.
            pass
        return True


def setup_telemetry(app: FastAPI, service_name: str) -> logging.Logger:
    """Configure OTel tracing, OTLP logs, and Prometheus /metrics for a service."""
    global _HTTPX_INSTRUMENTED

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://alloy:4317")
    resource = Resource.create({"service.name": service_name, "deployment.environment": "fintech-prod"})

    tracer_provider = TracerProvider(resource=resource)
    if os.getenv("DISABLE_OTLP_EXPORT", "false").lower() != "true":
        tracer_provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
        )
    trace.set_tracer_provider(tracer_provider)

    logger_provider = LoggerProvider(resource=resource)
    if os.getenv("DISABLE_OTLP_EXPORT", "false").lower() != "true":
        logger_provider.add_log_record_processor(
            BatchLogRecordProcessor(OTLPLogExporter(endpoint=endpoint, insecure=True))
        )
    set_logger_provider(logger_provider)

    logger = logging.getLogger(service_name)
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    # Keep container stdout focused on INFO+ (reduces repetitive DEBUG stdout noise — BUG-05)
    # while OTLP handler still ships DEBUG so Alloy's loki.process actively filters it (no cheating).
    stdout_level = getattr(logging, os.getenv("STDOUT_LOG_LEVEL", "INFO").upper(), logging.INFO)
    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(stdout_level)
    stream_handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s service=%(service_name)s "
            "trace_id=%(trace_id)s span_id=%(span_id)s %(message)s"
        )
    )
    stream_handler.addFilter(_TraceJsonFilter(service_name))
    stream_handler.addFilter(_PiiSanitizeFilter())
    logger.addHandler(stream_handler)

    otel_handler = LoggingHandler(level=logging.DEBUG, logger_provider=logger_provider)
    otel_handler.addFilter(_TraceJsonFilter(service_name))
    otel_handler.addFilter(_PiiSanitizeFilter())
    logger.addHandler(otel_handler)
    logger.propagate = False

    FastAPIInstrumentor.instrument_app(app)
    if not _HTTPX_INSTRUMENTED:
        HTTPXClientInstrumentor().instrument()
        _HTTPX_INSTRUMENTED = True

    @app.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return logger


def start_debug_heartbeat(logger: logging.Logger, service_name: str, interval_s: float = 2.0) -> None:
    """Trap 2: Emit noisy repetitive DEBUG heartbeats that inflate log ingestion volume."""
    if os.getenv("DISABLE_HEARTBEAT", "false").lower() == "true":
        return

    host_ip = socket.gethostbyname(socket.gethostname())

    def _loop() -> None:
        tick = 0
        while True:
            tick += 1
            logger.debug(
                "heartbeat_ok service=%s pod_ip=%s tick=%d pool_idle=12 pool_busy=1 "
                "gc_gen0=14 verbose_payload=routine_keepalive_check_passed",
                service_name,
                host_ip,
                tick,
            )
            time.sleep(interval_s)

    thread = threading.Thread(target=_loop, daemon=True, name=f"{service_name}-heartbeat")
    thread.start()


def record_high_cardinality_metric(
    *,
    service: str,
    endpoint: str,
    status_code: int,
    user_id: str,
    tx_id: str,
    request_id: str,
    duration_s: float,
    amount_inr: float = 0.0,
    merchant_tier: str = "none",
    corridor: str = "none",
) -> None:
    """Record bounded-cardinality RED and business metrics.

    user_id, tx_id, and request_id are accepted for call-site compatibility only
    and are intentionally excluded from Prometheus metric labels to prevent
    unbounded TSDB cardinality. Correlation stays in logs and traces.
    """
    del user_id, tx_id, request_id
    safe_service = sanitize_service(service)
    safe_endpoint = sanitize_endpoint(endpoint)
    safe_status_code = sanitize_status_code(status_code)
    safe_corridor = sanitize_corridor(corridor)
    safe_tier = sanitize_merchant_tier(merchant_tier)

    FINTECH_REQUESTS_TOTAL.labels(
        service=safe_service,
        endpoint=safe_endpoint,
        status_code=safe_status_code,
        corridor=safe_corridor,
        merchant_tier=safe_tier,
    ).inc()

    status_bucket = "error" if status_code >= 500 else ("client_err" if status_code >= 400 else "ok")
    FINTECH_REQUEST_DURATION_SECONDS.labels(
        service=safe_service,
        endpoint=safe_endpoint,
        status=status_bucket,
    ).observe(duration_s)

    if amount_inr > 0:
        FINTECH_PAYMENT_VOLUME_INR.labels(
            service=safe_service,
            status=status_bucket,
            corridor=safe_corridor,
            merchant_tier=safe_tier,
        ).inc(amount_inr)


def record_settled_volume_inr(
    *,
    service: str,
    corridor: str,
    merchant_tier: str,
    settled_amount_inr: float,
    mismatch: bool = False,
) -> None:
    """Record actual ledger-settled INR volume for completed HTTP 200 payments (BUG-12)."""
    if settled_amount_inr <= 0:
        return
    FINTECH_SETTLED_VOLUME_INR.labels(
        service=sanitize_service(service),
        corridor=sanitize_corridor(corridor),
        merchant_tier=sanitize_merchant_tier(merchant_tier),
        settlement_status=sanitize_settlement_status("mismatch" if mismatch else "matched"),
    ).inc(settled_amount_inr)


def emit_noisy_request_logs(
    logger: logging.Logger,
    *,
    tx_id: str,
    user_id: str,
    customer_email: str,
    card_last4: str,
    payload: dict[str, Any],
) -> None:
    """Trap 2: Log verbose debug traces and sensitive fields unnecessarily on healthy paths."""
    logger.debug(
        "request_headers_parsed tx_id=%s user_id=%s email=%s card_last4=%s step=validate_schema",
        tx_id,
        user_id,
        customer_email,
        card_last4,
    )
    logger.debug(
        "payload_serialization_complete tx_id=%s raw_keys=%s status=continue",
        tx_id,
        sorted(payload.keys()),
    )
