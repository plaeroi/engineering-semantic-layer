"""Security regression and bounded fuzz tests for ESL v0.7.0 assurance."""

from __future__ import annotations

import asyncio
import contextlib
import random

import pytest
from fastapi.testclient import TestClient

from esl import Quantity
from esl.adapters.generic import CSVDatasetAdapter, CSVDatasetColumn, MissingValuePolicy
from esl.core.diagnostics import ESLError
from esl.core.dimensions import DimensionVector
from esl.core.units import parse_unit
from esl.interchange.envelope import EngineeringEnvelope
from esl.studio.app import create_studio_app
from esl.symbolic.dimensional_analyzer import DimensionedSymbol, SymbolicDimensionAnalyzer


def test_api_host_origin_auth_and_security_headers() -> None:
    app = create_studio_app(session_token="local-secret-token")
    client = TestClient(app, base_url="http://127.0.0.1")

    # Malformed / non-loopback / test-only Host headers rejected
    for bad_host in ("testserver", "evil.example.com", "127.0.0.1:8000:9000", "localhost@evil.com", ""):
        r = client.get("/api/v1/health", headers={"Host": bad_host})
        assert r.status_code == 403

    # Security headers and Cache-Control: no-store on API responses
    r_ok = client.get("/api/v1/health")
    assert r_ok.status_code == 200
    assert r_ok.headers["x-content-type-options"] == "nosniff"
    assert r_ok.headers["referrer-policy"] == "no-referrer"
    assert r_ok.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in r_ok.headers["content-security-policy"]
    assert r_ok.headers["cache-control"] == "no-store"

    # Malformed or negative Content-Length
    assert (
        client.post(
            "/api/v1/quantities/convert",
            headers={"X-ESL-Session-Token": "local-secret-token", "Content-Length": "abc"},
            content=b"{}",
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/quantities/convert",
            headers={"X-ESL-Session-Token": "local-secret-token", "Content-Length": "-5"},
            content=b"{}",
        ).status_code
        == 400
    )

    # Conflicting header vs cookie session credentials
    client.cookies.set("esl_session", "local-secret-token")
    r_conflict = client.get(
        "/api/v1/capabilities",
        headers={"X-ESL-Session-Token": "different-token"},
    )
    assert r_conflict.status_code == 401


def test_asgi_streaming_body_limit_stops_before_full_accumulation() -> None:
    """Verify incremental ASGI chunked body > 2 MB without Content-Length is rejected early."""
    app = create_studio_app(session_token="tok")
    chunks_sent = 0
    responses: list[dict[str, object]] = []

    async def _run_asgi() -> None:
        nonlocal chunks_sent
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/v1/symbolic/validate",
            "query_string": b"",
            "headers": [
                (b"host", b"127.0.0.1:8765"),
                (b"x-esl-session-token", b"tok"),
                (b"content-type", b"application/json"),
            ],
        }

        async def _receive() -> dict[str, object]:
            nonlocal chunks_sent
            chunks_sent += 1
            # 256 KB per chunk; 9 chunks = 2.25 MB (> 2 MB limit), out of a 100-chunk stream
            return {
                "type": "http.request",
                "body": b"x" * 256_000,
                "more_body": chunks_sent < 100,
            }

        async def _send(message: dict[str, object]) -> None:
            responses.append(message)

        await app(scope, _receive, _send)

    asyncio.run(_run_asgi())
    assert responses[0]["type"] == "http.response.start"
    assert responses[0]["status"] == 413
    # Stopped as soon as total exceeded 2_000_000 (8 chunks = 2,048,000), well before 100 chunks!
    assert chunks_sent == 8


def test_symbolic_security_nested_exponents_overflow_and_depth() -> None:
    analyzer = SymbolicDimensionAnalyzer()
    syms = {"x": DimensionedSymbol.create("x", DimensionVector(L=1))}

    # Nested exponentiation exceeding intermediate bound
    with pytest.raises(ValueError, match="exceeds bounds"):
        analyzer.evaluate_dimension("(x ** 1000) ** 1000", syms)

    # Oversized integer literal (400 digits) must raise ValueError, not OverflowError
    huge_int = "1" + ("0" * 400)
    with pytest.raises(ValueError, match="float64"):
        analyzer.evaluate_dimension(f"x * {huge_int}", syms)

    # Boolean in exponent division must be rejected
    with pytest.raises(ESLError):
        analyzer.evaluate_dimension("x ** (True / 2)", syms)

    # Deeply nested AST (> 64, while AST node count < 200)
    deep_unary = ("-" * 70) + "x"
    with pytest.raises(ValueError, match="depth"):
        analyzer.evaluate_dimension(deep_unary, syms)

    # Unsafe constructs
    for evil in ("__import__('os').system('id')", "x.__class__", "eval('1')"):
        with pytest.raises((ValueError, KeyError, ESLError)):
            analyzer.evaluate_dimension(evil, syms)


def test_bounded_fuzz_parsers_and_contracts() -> None:
    rng = random.Random(20261212)
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789+-*/()=.,_ \t\n\r\"'[]{}!@#$%^&*?\u00e9\u2603\x00"
    analyzer = SymbolicDimensionAnalyzer()
    syms = {"x": DimensionedSymbol.create("x", DimensionVector(L=1))}

    for _ in range(150):
        s = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 60)))
        with contextlib.suppress(ValueError, TypeError, ESLError):
            parse_unit(s)

        rep = analyzer.validate_equation(s, syms)
        assert isinstance(rep.is_dimensionally_consistent, bool)

        csv_res = CSVDatasetAdapter().import_csv(
            s,
            dataset_id_prefix="fuzz",
            columns=[
                CSVDatasetColumn(
                    column_name="a",
                    field_name="a",
                    unit="m",
                    quantity_kind="length",
                )
            ],
            missing_policy=MissingValuePolicy.REJECT,
        )
        assert isinstance(csv_res.success, bool)

    for bad_num in (float("nan"), float("inf"), float("-inf"), True, False, "1.0"):
        with pytest.raises((ValueError, TypeError)):
            Quantity(bad_num, "m")  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        EngineeringEnvelope.model_validate({"unknown": 1})
