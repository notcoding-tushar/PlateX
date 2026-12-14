"""Native UI smoke checks when the optional Streamlit dependencies are available."""

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def start():
    app_test = pytest.importorskip("streamlit.testing.v1").AppTest
    return app_test.from_file(str(ROOT / "app.py"), default_timeout=45).run()


def control(items, name):
    return next(item for item in items if item.label == name)


def figures(app):
    assert not app.exception and not app.error
    return [json.loads(item.proto.spec) for item in app.get("plotly_chart")]


def test_plate_graphs_and_sweep():
    app = start()
    control(app.checkbox, "Use Advanced JSON instead of structured plate inputs").check()
    config = {
        "m": 3,
        "n": 3,
        "E": 30e9,
        "nu": 0.15,
        "q0": 0,
        "vehicle_load": {
            "patches": [{"x_m": 0.3, "y_m": 1.5, "shape": "circle", "radius_m": 0.1, "force_N": 40000}]
        },
        "query_points": [{"label": "Probe", "x_m": 0.3, "y_m": 1.5, "z_m": 0.05}],
    }
    control(app.text_area, "Complete AnalysisConfig JSON").set_value(json.dumps(config))
    control(app.button, "Solve pavement section").click().run()
    traces = figures(app)[0]["data"]
    assert [t["type"] for t in traces] == ["surface", "scatter3d", "scatter3d"]
    assert traces[-1]["name"] == "Probe"
    for view in ("Contour", "Thickness", "Stress map", "Centrelines"):
        control(app.radio, "Response view").set_value(view).run()
        assert figures(app)[0]["data"]
    control(app.button, "Calculate envelope").click().run()
    assert len(figures(app)) == 3


def test_custom_layer_and_irc_views():
    app = start()
    control(app.radio, "Analysis").set_value("IRC:37 layered elastic").run()
    control(app.toggle, "Use a custom bonded stack").set_value(True).run()
    control(app.button, "Solve layered response").click().run()
    assert figures(app)[0]["layout"]["annotations"]
    for view, count in (("Depth profile", 4), ("Transverse profile", 3)):
        control(app.radio, "Pavement view").set_value(view).run()
        assert len(figures(app)) == count
    control(app.radio, "Analysis").set_value("IRC loads and slab").run()
    control(app.selectbox, "Vehicle").select("Class A train").run()
    assert any("Kerb limit" in row["name"] for row in figures(app)[0]["data"])
    control(app.radio, "Analysis").set_value("Validation").run()
    control(app.button, "Compare eight cases").click().run()
    assert len(figures(app)[0]["data"]) == 4
