import time

import pytest
from fastapi.testclient import TestClient

from api import limits, routes_solve
from api.main import create_app
from hosnt12.irc import adapters
from hosnt12.schemas import AnalysisConfig, LayeredElasticRequest, SweepRequest

BASE = {"E": 30e9, "nu": 0.15, "m": 2, "n": 2}


def test_custom_stack_without_catalogue(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Custom stack reached the catalogue")

    monkeypatch.setattr(adapters.irc, "catalogue_profile", unexpected)
    monkeypatch.setattr(adapters.irc, "catalogue_layers", unexpected)
    layers = [
        {"name": "Surface", "thickness_m": 0.1, "E_Pa": 2e9, "nu": 0.3},
        {"name": "Soil", "thickness_m": None, "E_Pa": 80e6, "nu": 0.35},
    ]
    r = adapters.solve_flexible_layered(LayeredElasticRequest(layers=layers))
    assert len(r.critical) == 4 and not r.checks
    assert all(p.layer == "Soil" and p.side == "below" and p.eps_z < 0 for p in r.critical[2:])
    assert len(r.sources) == 2
    with pytest.raises(ValueError, match="Hankel"):
        adapters.solve_flexible_layered(
            LayeredElasticRequest(layers=[dict(layers[0], thickness_m=1e-6), layers[1]])
        )


def test_limits_invalid_nodes_and_unknown_inputs():
    for change in (
        {"m": 500},
        {
            "m": 40,
            "n": 40,
            "vehicle_load": {
                "patches": [{"x_m": 0, "y_m": 0, "force_N": 1000, "shape": "circle", "radius_m": 5}] * 10
            },
        },
        {"n": 81},
        {"m": 80, "n": 80},
        {"typo": 1},
        {"vehicle_load": {"nodal_loads": [(22, 5)]}},
        {"query_points": [{"x_m": 0, "y_m": 0, "z_m": 0}] * 129},
    ):
        with pytest.raises(ValueError):
            AnalysisConfig(**(BASE | change))
    with pytest.raises(ValueError):
        SweepRequest(base_config=BASE, load_cases=[{}] * 51)
    with TestClient(create_app()) as client:
        for kind, args in [
            ("tie_bars", {"bad": 5}),
            ("grading", {"measured_percent_passing": []}),
            ("dlc", {"slab_thickness_mm": 300}),
        ]:
            assert (
                client.post("/api/irc/compliance", json={"kind": kind, "arguments": args}).status_code == 422
            )
        assert client.post("/api/irc/rigid", content='{"cbr_percent":NaN}').status_code == 422
        assert client.post("/api/solve", content="x" * (limits.MAX_BODY + 1)).status_code == 413


def test_share_and_rate(monkeypatch):
    monkeypatch.setenv("PLATEX_SHARE_PASSWORD", "example")
    monkeypatch.setattr(limits, "RATE", 1)
    with TestClient(create_app()) as client:
        assert client.get("/api/health").status_code == 401
        client.auth = ("platex", "example")
        assert client.post("/api/solve", json=BASE).status_code == 200
        assert client.post("/api/solve", json=BASE).status_code == 429


def test_deadline(monkeypatch):
    original = routes_solve.solve_hosnt12

    def slow(*args, **kwargs):
        time.sleep(0.08)
        return original(*args, **kwargs)

    monkeypatch.setattr(routes_solve, "solve_hosnt12", slow)
    monkeypatch.setattr(limits, "TIMEOUT", 0.01)
    with TestClient(create_app()) as client:
        assert client.post("/api/solve", json=BASE).status_code == 504
