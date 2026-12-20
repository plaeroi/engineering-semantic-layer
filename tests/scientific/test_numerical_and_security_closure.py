"""Security middleware, semaphore concurrency, and numerical stability closure tests."""

from __future__ import annotations

import asyncio
import math
import threading
from typing import Any

import pytest
from fastapi.testclient import TestClient

from esl import Quantity
from esl.studio import app as studio_app_mod
from esl.studio.app import create_studio_app
from esl.uncertainty.covariance import CorrelationMatrix, CovarianceMatrix
from esl.uncertainty.models import DistributionSpecification, DistributionType, UncertainQuantity
from esl.uncertainty.monte_carlo import propagate_monte_carlo
from esl.uncertainty.propagation import propagate_first_order


def test_asgi_duplicate_cl_disconnect_and_no_token_leakage() -> None:
    secret = "super-secret-local-token-xyz"
    app = create_studio_app(session_token=secret)

    async def _run_cases() -> None:
        # 1. Duplicate Content-Length -> 400
        resps: list[dict[str, Any]] = []
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/v1/quantities/convert",
            "query_string": b"",
            "headers": [
                (b"host", b"127.0.0.1:8765"),
                (b"x-esl-session-token", secret.encode()),
                (b"content-length", b"10"),
                (b"content-length", b"10"),
            ],
        }

        async def _empty_recv() -> dict[str, Any]:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def _send(msg: dict[str, Any]) -> None:
            resps.append(msg)

        await app(scope, _empty_recv, _send)
        assert resps[0]["status"] == 400

        # 2. Client disconnect during body ingestion exits cleanly without error
        disc_resps: list[dict[str, Any]] = []

        async def _disc_recv() -> dict[str, Any]:
            return {"type": "http.disconnect"}

        async def _disc_send(msg: dict[str, Any]) -> None:
            disc_resps.append(msg)

        scope_valid_cl = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/v1/quantities/convert",
            "query_string": b"",
            "headers": [
                (b"host", b"127.0.0.1:8765"),
                (b"x-esl-session-token", secret.encode()),
            ],
        }
        await app(scope_valid_cl, _disc_recv, _disc_send)
        assert disc_resps == []

    asyncio.run(_run_cases())

    # 3. Error responses never leak session token
    client = TestClient(app, base_url="http://127.0.0.1")
    r_unauth = client.get("/api/v1/capabilities")
    assert r_unauth.status_code == 401
    assert secret not in r_unauth.text


def test_monte_carlo_semaphore_saturation_cancellation_and_exception_release(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify semaphore holds capacity until worker finishes, even on cancel or exception."""
    gate = threading.Event()
    entered_count = 0
    count_lock = threading.Lock()
    all_8_entered = threading.Event()

    real_mc = studio_app_mod.propagate_monte_carlo

    def _gated_mc(*args: Any, **kwargs: Any) -> Any:
        nonlocal entered_count
        with count_lock:
            entered_count += 1
            if entered_count == 8:
                all_8_entered.set()
        gate.wait(timeout=5.0)
        if kwargs.get("seed") == 999:
            raise ValueError("Injected worker failure")
        return real_mc(*args, **kwargs)

    monkeypatch.setattr(studio_app_mod, "propagate_monte_carlo", _gated_mc)
    app = create_studio_app(session_token=None)

    payload = {
        "model_id": "linear_sum",
        "inputs": {
            "x1": {"value": 10.0, "unit": "m", "kind": "length", "std": 1.0, "distribution_type": "normal", "parameters": {"mean": 10.0, "std": 1.0}},
            "x2": {"value": 20.0, "unit": "m", "kind": "length", "std": 1.0, "distribution_type": "normal", "parameters": {"mean": 20.0, "std": 1.0}},
        },
        "num_samples": 20,
        "seed": 42,
    }

    async def _test_concurrency() -> None:
        import httpx

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as ac:
            tasks = [
                asyncio.create_task(ac.post("/api/v1/uncertainty/monte-carlo", json=payload))
                for _ in range(8)
            ]
            # Wait until all 8 worker threads are inside the gate
            while not all_8_entered.is_set():
                await asyncio.sleep(0.01)

            # 9th concurrent request must get 429
            r_sat = await ac.post("/api/v1/uncertainty/monte-carlo", json=payload)
            assert r_sat.status_code == 429

            # Health endpoint remains responsive while MC is saturated
            r_health = await ac.get("/api/v1/health")
            assert r_health.status_code == 200

            # Cancel one client task while worker is still inside gate; slot must remain occupied!
            tasks[0].cancel()
            await asyncio.sleep(0.05)
            r_still_sat = await ac.post("/api/v1/uncertainty/monte-carlo", json=payload)
            assert r_still_sat.status_code == 429

            # Release gate and wait for remaining tasks
            gate.set()
            results = await asyncio.gather(*tasks, return_exceptions=True)
            ok_results = [r for r in results if isinstance(r, httpx.Response) and r.status_code == 200]
            assert len(ok_results) == 7

            # Worker exception must release capacity cleanly
            bad_payload = {**payload, "seed": 999}
            r_err = await ac.post("/api/v1/uncertainty/monte-carlo", json=bad_payload)
            assert r_err.status_code == 400

            # Capacity still available after exception
            r_after = await ac.post("/api/v1/uncertainty/monte-carlo", json=payload)
            assert r_after.status_code == 200

    asyncio.run(_test_concurrency())


def test_covariance_numerical_stability_across_scales_and_units() -> None:
    # Mixed-scale covariance: 1e-12 m^2 and 1e6 m^2 with correlation 0.5 -> cov = 0.5 * 1e-6 * 1e3 = 5e-4
    mixed = [[1e-12, 5e-4], [5e-4, 1e6]]
    cov = CovarianceMatrix(variable_names=("a", "b"), units=("m", "m"), matrix=mixed)
    rescaled = cov.normalize_to_units(("mm", "km"))
    # a in mm: * 1e6 -> 1e-6; b in km: * 1e-6 -> 1.0; off-diag: * (1e3 * 1e-3) = 1 -> 5e-4
    arr = rescaled.to_numpy()
    assert math.isclose(arr[0, 0], 1e-6, rel_tol=1e-12)
    assert math.isclose(arr[1, 1], 1.0, rel_tol=1e-12)
    assert math.isclose(arr[0, 1], 5e-4, rel_tol=1e-12)

    # Near-singular PSD matrix (rank 1 + 1e-15 jitter)
    near_sing = [[1.0, 1.0 - 1e-15], [1.0 - 1e-15, 1.0]]
    cov_ns = CovarianceMatrix(variable_names=("a", "b"), units=("m", "m"), matrix=near_sing)
    assert cov_ns.to_numpy().shape == (2, 2)

    # Zero-variance variable in covariance is valid, but to_correlation_matrix raises
    cov_zv = CovarianceMatrix(variable_names=("a", "b"), units=("m", "m"), matrix=[[0.0, 0.0], [0.0, 4.0]])
    with pytest.raises(ValueError, match="zero variance"):
        cov_zv.to_correlation_matrix()

    # Extreme finite values (1e150)
    cov_big = CovarianceMatrix(variable_names=("a", "b"), units=("m", "m"), matrix=[[1e150, 0.0], [0.0, 1e150]])
    assert math.isclose(cov_big.standard_uncertainties()[0], 1e75, rel_tol=1e-12)


def test_affine_temperature_uncertainty_celsius_fahrenheit_kelvin() -> None:
    # Input uncertainty conversion: 1.8 delta_degF == 1.0 delta_degC == 1.0 delta_K
    t_c = UncertainQuantity.create(
        Quantity(25.0, "degC", kind="thermodynamic_temperature"),
        Quantity(1.8, "delta_degF", kind="temperature_difference"),
    )
    t_k = UncertainQuantity.create(
        Quantity(298.15, "K", kind="thermodynamic_temperature"),
        Quantity(1.0, "K", kind="temperature_difference"),
    )
    res_c = propagate_first_order({"T": t_c}, lambda m: m["T"])
    res_k = propagate_first_order({"T": t_k}, lambda m: m["T"])
    assert res_c.output.standard_uncertainty.unit == "delta_degC"
    assert math.isclose(res_c.output.standard_uncertainty.value, 1.0, rel_tol=1e-9)
    assert math.isclose(res_k.output.standard_uncertainty.value, 1.0, rel_tol=1e-9)

    # Correlated temperature difference variables in Kelvin
    t1 = UncertainQuantity.create(Quantity(300.0, "K", kind="thermodynamic_temperature"), 3.0)
    t2 = UncertainQuantity.create(Quantity(290.0, "K", kind="thermodynamic_temperature"), 4.0)
    corr = CorrelationMatrix(variable_names=("t1", "t2"), matrix=[[1.0, 0.5], [0.5, 1.0]])
    cov = corr.to_covariance_matrix((3.0, 4.0), ("delta_K", "delta_K"))
    res_diff = propagate_first_order({"t1": t1, "t2": t2}, lambda m: m["t1"] - m["t2"], covariance=cov)
    # u^2 = 9 + 16 - 2*0.5*3*4 = 13
    assert math.isclose(res_diff.output.standard_uncertainty.value, math.sqrt(13.0), rel_tol=1e-9)

    # Monte Carlo affine conversion: Normal(mean=300 K, std=2 K) converted to degC nominal -> mean ~ 26.85 degC
    dist_k = DistributionSpecification(
        distribution_type=DistributionType.NORMAL,
        parameters={"mean": 300.0, "std": 2.0},
        unit="kelvin",
    )
    uq_c = UncertainQuantity.create(
        Quantity(26.85, "degC", kind="thermodynamic_temperature"),
        Quantity(2.0, "delta_degC", kind="temperature_difference"),
        distribution=dist_k,
    )
    mc = propagate_monte_carlo({"T": uq_c}, lambda m: m["T"], num_samples=5_000, seed=7)
    assert mc.output_unit == "degree_Celsius"
    assert math.isclose(mc.summary.mean, 26.85, abs_tol=0.15)
    assert math.isclose(mc.summary.sample_std, 2.0, abs_tol=0.15)
