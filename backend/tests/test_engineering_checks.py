"""Physics checks independent of the archived plate solver."""

import math

import numpy as np
import pytest

from hosnt12.irc import adapters
from hosnt12.materials import environmental_profile, layer_at_z
from hosnt12.postprocess import PlateGrid, evaluate_point
from hosnt12.schemas import (
    AnalysisConfig,
    ContactPatch,
    IRCFlexibleRequest,
    IRCRigidRequest,
    QueryPoint,
    VehicleLoad,
)
from hosnt12.solver import _single, solve_hosnt12, solve_sweep


def test_irc_day_night_and_mechanical_faces():
    base = AnalysisConfig(
        a=4, b=4, h=0.3, m=8, n=8, E=30e9, nu=0.15, q0=0, query_points=[QueryPoint(x_m=2, y_m=2, z_m=-0.15)]
    )

    def rigid(period):
        return adapters.prepare_rigid(
            IRCRigidRequest(
                base_config=base, cbr_percent=10, temperature_zone="IV", temperature_period=period
            )
        ).config

    day, night = rigid("day"), rigid("night")
    assert environmental_profile(-0.15, 0.3, day.t_coeffs) == 10.5
    assert environmental_profile(0.15, 0.3, day.t_coeffs) == -10.5
    wheel = VehicleLoad(patches=[ContactPatch(x_m=2, y_m=2, force_N=40000, shape="circle", radius_m=0.15)])
    mechanical = day.model_copy(update={"vehicle_load": wheel, "t_coeffs": None})
    hot, cold, loaded, combined = solve_sweep(day, [day, night, mechanical, wheel])
    assert hot.w_center_m < 0 < cold.w_center_m
    assert cold.sigma_x_pa == pytest.approx(-0.5 * hot.sigma_x_pa)
    for r in [hot, loaded]:
        assert r.point_results[0].sigma_x_pa < 0 < r.sigma_x_pa
    assert loaded.w_center_m > 0
    assert combined.sigma_x_pa == pytest.approx(hot.sigma_x_pa + loaded.sigma_x_pa)


def test_pure_thermal_navier_limit():
    # Simply supported square with constant isotropic thermal moment, no pressure.
    # Sine expansion of the constant free curvature gives the thin-plate centre w.
    c = AnalysisConfig(
        a=4,
        b=4,
        h=0.1,
        E=30e9,
        nu=0.15,
        alpha=1e-5,
        q0=0,
        t_coeffs=(0, -15, 0),
        thermal_distribution="uniform",
    )
    m = np.arange(1, 402, 2)[:, None]
    n = m.T
    series = np.sum((-1.0) ** ((m + n - 2) / 2) / (m * n * ((m / c.a) ** 2 + (n / c.b) ** 2)))
    ref = -16 * (1 + c.nu) * c.alpha * 15 * series / (np.pi**4 * c.h)
    assert solve_hosnt12(c).w_center_m == pytest.approx(ref, rel=0.001)


def test_westergaard_interior_and_free_edge_comparison():
    # IIT Bombay NPTEL, Rigid pavement design, equations 1-4.
    # https://www.civil.iitb.ac.in/tvm/1100_LnTse/411_lnTse/plain/plain.html
    # Finite SFSF slab and a full disk tangent to y=0. This is a comparison
    # with empirical thin-plate expressions, not a design acceptance criterion.
    h, nu, e, force, radius = 0.1, 0.15, 30e9, 40000, 0.2
    k = e * h**3 / (12 * (1 - nu**2))
    ell = (e * h**3 / (12 * (1 - nu**2) * k)) ** 0.25
    b = math.sqrt(1.6 * radius**2 + h**2) - 0.675 * h if radius < 1.724 * h else radius
    term = 4 * math.log10(ell / b)
    interior = 0.316 * force / h**2 * (term + 1.069)
    # Revised Westergaard circular edge load (FHWA-RD-98-094, p. 30).
    # https://www.fhwa.dot.gov/publications/research/infrastructure/pavements/ltpp/98094/98094.pdf
    edge = (
        3
        * (1 + nu)
        * force
        / (math.pi * (3 + nu) * h * h)
        * (
            math.log(e * h**3 / (100 * k * radius**4))
            + 1.84
            - 4 * nu / 3
            + (1 - nu) / 2
            + 1.18 * (1 + 2 * nu) * radius / ell
        )
    )
    config = AnalysisConfig(
        a=7,
        b=5,
        h=h,
        m=20,
        n=15,
        choicebc=3,
        E=e,
        nu=nu,
        q0=0,
        foundation={"Kw": k},
        query_points=[QueryPoint(x_m=3.5, y_m=0, z_m=h / 2)],
    )
    centre, tangent = solve_sweep(
        config,
        [
            VehicleLoad(
                patches=[ContactPatch(x_m=3.5, y_m=y, force_N=force, radius_m=radius, shape="circle")]
            )
            for y in (2.5, radius)
        ],
    )
    assert centre.sigma_x_pa == pytest.approx(interior, rel=0.05)
    stress = tangent.point_results[0].sigma_x_pa
    assert stress > centre.sigma_x_pa
    assert stress == pytest.approx(edge, rel=0.05)


def test_pavement_order_and_sides():
    prepared = adapters.prepare_flexible(
        IRCFlexibleRequest(
            base_config=AnalysisConfig(a=4, b=4, E=30e9, nu=0.15),
            category="a",
            cbr=5,
            traffic_msa=10,
            bituminous_E_MPa=2000,
            subgrade_thickness_m=1,
            x_m=2,
            y_m=2,
        )
    )
    c = prepared.config
    assert c.layers[0].E1 == 2e9
    assert c.layers[-1].h_top == pytest.approx(c.h / 2)
    for point, ply in zip(c.query_points, (c.layers[0], c.layers[-1]), strict=True):
        assert layer_at_z(c.layers, point.z_m, point.layer_side) == ply


def test_independent_loads_grid_and_face_tolerance():
    c = AnalysisConfig(
        a=2,
        b=3,
        h=0.2,
        m=3,
        n=3,
        E=30e9,
        nu=0.2,
        alpha=1e-5,
        beta=2e-6,
        q0=0,
        t_coeffs=(4, 10, 0),
        c_coeffs=(12, 7, 0),
        moisture_distribution="uniform",
    )
    r, u, system = _single(c)
    rt, rc = solve_sweep(
        c, [c.model_copy(update={"c_coeffs": None}), c.model_copy(update={"t_coeffs": None})]
    )
    assert r.w_center_m == pytest.approx(rt.w_center_m + rc.w_center_m)
    grid = PlateGrid(c, system.mesh, system.layers, u)
    plane = grid.plane(0.1)
    for iy, ix in [(0, 0), (3, 3), (2, 4), (5, 4)]:
        p = evaluate_point(
            c, system.mesh, system.layers, u, QueryPoint(x_m=grid.x[ix], y_m=grid.y[iy], z_m=0.1 + 1e-16)
        )
        assert p.z_m == 0.1
        for name in ("sigma_x", "tau_xy", "tau_xz"):
            assert plane[name][iy, ix] == pytest.approx(getattr(p, name + "_pa"), abs=1e-6)
    assert r.max_bottom_sigma_x_pa >= plane["sigma_x"].max() - 1e-6
    with pytest.raises(ValueError, match="outside"):
        evaluate_point(c, system.mesh, system.layers, u, QueryPoint(x_m=1, y_m=1, z_m=0.101))
