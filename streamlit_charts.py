"""Interactive views of solved SI fields. Plot scaling is confined to this module."""

import hashlib
import json
from importlib.util import find_spec

import numpy as np
import pandas as pd
import streamlit as st
from hosnt12.irc.layered_elastic import solve_layered_elastic
from hosnt12.postprocess import PlateGrid, evaluate_point
from hosnt12.schemas import DepthPoint, QueryPoint
from hosnt12.solver import solve_sweep
from scipy.interpolate import RegularGridInterpolator

INK = "#173447"
COLORS = ["#087e83", "#c75629", "#5361a6", "#926515", "#9e4366", "#397760"]
PLANE_NAMES = {
    "sigma_x": "σx",
    "sigma_y": "σy",
    "tau_xy": "τxy",
    "principal_max": "Max in-plane principal",
    "tau_xz": "τxz",
}


def chart(data, xlabel="", ylabel="", **options):
    layout = {
        "height": 420,
        "margin": {"l": 68, "r": 38, "b": 74, "t": 30},
        "colorway": COLORS,
        "font": {"color": INK, "size": 13},
        "paper_bgcolor": "white",
        "plot_bgcolor": "#f6f9fb",
        "xaxis": {"title": {"text": xlabel}, "automargin": True},
        "yaxis": {"title": {"text": ylabel}, "automargin": True},
        "legend": {"orientation": "h", "y": -0.22},
        "hovermode": "closest",
    }
    layout.update(options)
    spec = {"data": data, "layout": layout}
    config = {"displaylogo": False, "responsive": True}
    if find_spec("plotly"):
        st.plotly_chart(spec, theme=None, config=config, use_container_width=True)
    else:
        # Offline installs may have Streamlit's Plotly.js renderer but no Python wrapper.
        from streamlit.elements.lib.layout_utils import LayoutConfig
        from streamlit.proto.PlotlyChart_pb2 import PlotlyChart

        payload = json.dumps(spec, default=lambda a: a.tolist(), allow_nan=False)
        proto = PlotlyChart(
            spec=payload,
            config=json.dumps(config),
            id="platex-" + hashlib.sha256(payload.encode()).hexdigest(),
        )
        st._main._enqueue(
            "plotly_chart",
            proto,
            layout_config=LayoutConfig(width="stretch", height=layout["height"]),
        )


def line(x, y, name, **kwargs):
    return dict(type="scatter", x=x, y=y, name=name, mode="lines+markers", **kwargs)


def footprint(p):
    if p.shape == "circle":
        t = np.linspace(0, 2 * np.pi, 81)
        return p.x_m + p.radius_m * np.cos(t), p.y_m + p.radius_m * np.sin(t)
    return (
        p.x_m + p.length_m * np.array([-0.5, 0.5, 0.5, -0.5, -0.5]),
        p.y_m + p.width_m * np.array([-0.5, -0.5, 0.5, 0.5, -0.5]),
    )


def plan(a, b, patches, clearance=None):
    traces = [
        {
            "type": "scatter",
            "x": [0, a, a, 0, 0],
            "y": [0, 0, b, b, 0],
            "mode": "lines",
            "line": {"color": INK},
            "name": "Slab",
            "fill": "toself",
            "fillcolor": "#dce9ef",
        }
    ]
    if clearance is not None:
        for i, y in enumerate([clearance, b - clearance]):
            traces.append(
                {
                    "type": "scatter",
                    "x": [0, a],
                    "y": [y, y],
                    "mode": "lines",
                    "showlegend": i == 0,
                    "line": {"color": "#bd452d", "dash": "dash"},
                    "name": f"Kerb limit {clearance:g} m",
                }
            )
    for i, p in enumerate(patches):
        x, y = footprint(p)
        traces.append(
            {
                "type": "scatter",
                "x": x,
                "y": y,
                "mode": "lines",
                "fill": "toself",
                "line": {"color": COLORS[0]},
                "name": f"{p.force_N / 1000:.2f} kN",
                "showlegend": False,
            }
        )
    chart(
        traces,
        "x (m)",
        yaxis={"title": {"text": "y (m)"}, "scaleanchor": "x", "scaleratio": 1},
    )
    edges = np.array([footprint(p)[1] for p in patches], dtype=object)
    st.caption(
        f"Clearance to y = 0 is {min(min(y) for y in edges):.3f} m. "
        f"Clearance to y = b is {b - max(max(y) for y in edges):.3f} m. Negative gaps indicate overhang."
    )


def field_chart(grid, values, label, surface, queries, patches, diverging=False):
    scale = "RdBu" if diverging else "Viridis"
    traces = [
        dict(
            type="surface" if surface else "contour",
            x=grid.x,
            y=grid.y,
            z=values,
            colorscale=scale,
            colorbar={"title": {"text": label}, "thickness": 12},
            **({"cmid" if surface else "zmid": 0} if diverging else {}),
            **(
                {}
                if surface
                else {"contours": {"coloring": "heatmap"}, "ncontours": 22}
            ),
        )
    ]
    interp = RegularGridInterpolator(
        (grid.y, grid.x), values, bounds_error=False, fill_value=None
    )

    def overlay(x, y, name, show, markers=False):
        z = interp((y, x))
        if surface:
            z = [
                float(v) if 0 <= xx <= grid.x[-1] and 0 <= yy <= grid.y[-1] else None
                for xx, yy, v in zip(x, y, z)
            ]
        traces.append(
            dict(
                type="scatter3d" if surface else "scatter",
                x=x,
                y=y,
                **({"z": z} if surface else {}),
                name=name,
                showlegend=show,
                mode="markers" if markers else "lines",
                marker={"size": 7, "color": "#f43f5e"},
                line={"color": "#f97316", "width": 5 if surface else 3},
            )
        )

    for i, p in enumerate(patches):
        overlay(*footprint(p), "Contact", i == 0)
    for point in queries:
        overlay([point.x_m], [point.y_m], point.label, True, True)
    if surface:
        chart(
            traces,
            height=515,
            scene={
                "xaxis": {"title": {"text": "x (m)"}},
                "yaxis": {"title": {"text": "y (m)"}},
                "zaxis": {"title": {"text": label}, "autorange": "reversed"},
                "aspectmode": "manual",
                "aspectratio": {"x": 1.2, "y": 1, "z": 0.48},
            },
        )
    else:
        chart(
            traces,
            height=480,
            xaxis={"title": {"text": "x (m)"}, "range": [0, grid.x[-1]]},
            yaxis={
                "title": {"text": "y (m)"},
                "range": [0, grid.y[-1]],
                "scaleanchor": "x",
            },
        )


def thickness_plot(c, mesh, layers, u):
    xcol, ycol = st.columns(2)
    x = xcol.number_input("Profile x (m)", 0.0, c.a, c.a / 2, format="%.6f")
    y = ycol.number_input("Profile y (m)", 0.0, c.b, c.b / 2, format="%.6f")
    kind = st.radio(
        "Through-thickness response",
        ["Stress (MPa)", "Total strain (µε)"],
        horizontal=True,
    )
    if kind.startswith("Stress"):
        keys = ["sigma_x_pa", "sigma_y_pa", "tau_xy_pa", "tau_xz_pa", "tau_yz_pa"]
        names, scale = ["σx", "σy", "τxy", "τxz", "τyz"], 1e-6
    else:
        keys = ["eps_x", "eps_y", "gamma_xy", "gamma_xz", "gamma_yz"]
        names, scale = ["εx", "εy", "γxy", "γxz", "γyz"], 1e6
    rows, bands = [], []
    for ply in sorted(layers, key=lambda p: p.h_bottom) or [None]:
        lo, hi = (ply.h_bottom, ply.h_top) if ply else (-c.h / 2, c.h / 2)
        bands.append(hi)
        for z in np.linspace(lo, hi, max(7, 41 // max(1, len(layers)))):
            q = QueryPoint(
                x_m=x, y_m=y, z_m=z, layer_side="above" if z == hi else "below"
            )
            rows.append(evaluate_point(c, mesh, layers, u, q))
    chart(
        [
            line([getattr(r, k) * scale for r in rows], [r.z_m for r in rows], name)
            for k, name in zip(keys, names)
        ],
        kind,
        yaxis={"title": {"text": "z (m)"}, "autorange": "reversed"},
        shapes=interfaces(bands[:-1]),
    )
    st.caption(
        "Both sides of each interface are evaluated. Total strain includes free expansion."
    )


def plate_graphs(c, result, u, mesh, layers):
    grid = PlateGrid(c, mesh, layers, u)
    w = grid.average(grid.w) * 1000
    patches = c.vehicle_load.patches if c.vehicle_load else []
    view = st.radio(
        "Response view",
        ["Surface", "Contour", "Stress map", "Thickness", "Centrelines"],
        horizontal=True,
    )
    if view in ["Surface", "Contour"]:
        field_chart(grid, w, "w (mm)", view == "Surface", result.point_results, patches)
        st.caption(
            "Positive w points down. Surface height is exaggerated. Contact outlines show the load positions."
        )
    elif view == "Stress map":
        left, right = st.columns(2)
        key = left.selectbox(
            "Stress (MPa)", list(PLANE_NAMES), format_func=PLANE_NAMES.get
        )
        face = right.selectbox("Plane", ["Bottom", "Top", "Midplane", "Custom"])
        z = {"Bottom": c.h / 2, "Top": -c.h / 2, "Midplane": 0.0}.get(face)
        if z is None:
            z = st.number_input("z (m)", -c.h / 2, c.h / 2, 0.0, format="%.8f")
        side = st.selectbox("Interface limit", ["above", "below"]) if layers else "auto"
        field_chart(
            grid,
            grid.plane(z, side)[key] * 1e-6,
            "MPa",
            False,
            result.point_results,
            patches,
            True,
        )
        st.caption(
            "Shared element samples are averaged for the map. Extremum values retain separate element limits."
        )
    elif view == "Thickness":
        thickness_plot(c, mesh, layers, u)
    else:
        chart(
            [
                line(grid.x, w[c.n, :], "Along x at b/2"),
                line(grid.y, w[:, c.m], "Along y at a/2"),
            ],
            "Distance from edge (m)",
            "w (mm)",
        )
    if patches:
        with st.expander("Moving load envelope"):
            envelope(c)


@st.cache_data(max_entries=5, show_spinner="Solving the sweep with one factorization…")
def envelope_rows(c_json, steps, travel):
    from hosnt12.schemas import AnalysisConfig

    c = AnalysisConfig.model_validate_json(c_json)
    vehicles = []
    for dx in np.linspace(0.0, travel, steps):
        shifted = [
            p.model_copy(update={"x_m": p.x_m + dx}) for p in c.vehicle_load.patches
        ]
        vehicles.append(c.vehicle_load.model_copy(update={"patches": shifted}))
    return [
        (
            v.patches[0].x_m,
            r.max_abs_deflection_m * 1000,
            r.w_center_m * 1000,
            max(0.0, r.max_bottom_sigma_x_pa) * 1e-6,
        )
        for v, r in zip(vehicles, solve_sweep(c, vehicles))
    ]


def envelope(c):
    a, b = st.columns(2)
    count = a.number_input("Positions", 2, 50, 7)
    travel = b.number_input("Travel along x (m)", value=c.a / 4)
    signature = (c.model_dump_json(), count, travel)
    if st.button("Calculate envelope"):
        st.session_state.sweep = (signature, envelope_rows(*signature))
    if st.session_state.get("sweep", (None,))[0] == signature:
        x, peak, centre, tension = np.asarray(st.session_state.sweep[1]).T
        chart(
            [line(x, peak, "Peak |w|"), line(x, centre, "Centre w")],
            "First contact x (m)",
            "w (mm)",
        )
        chart(
            [line(x, tension, "Bottom tension")],
            "First contact x (m)",
            "Sampled tensile σx (MPa)",
        )
        st.caption(
            "All contacts move together. Overhanging pressure is clipped without rescaling."
        )


def interfaces(depths):
    return [
        {
            "type": "line",
            "xref": "paper",
            "x0": 0,
            "x1": 1,
            "y0": z,
            "y1": z,
            "line": {"color": "#61798a", "width": 1, "dash": "dot"},
        }
        for z in depths
    ]


@st.cache_data(max_entries=12, show_spinner="Computing bonded-layer profiles…")
def sampled_layers(layers, patches, points):
    return solve_layered_elastic(layers, patches, points)


def layer_bands(layers, limit):
    shapes, labels = [], []
    top = 0.0
    for i, layer in enumerate(layers):
        bottom = min(limit, top + layer.thickness_m) if layer.thickness_m else limit
        if bottom <= top:
            break
        shapes.append(
            {
                "type": "rect",
                "xref": "paper",
                "x0": 0,
                "x1": 1,
                "y0": top,
                "y1": bottom,
                "layer": "below",
                "fillcolor": COLORS[i % len(COLORS)],
                "opacity": 0.15,
                "line": {"width": 0},
            }
        )
        thickness = (
            f"{layer.thickness_m * 1000:g} mm" if layer.thickness_m else "Half-space"
        )
        labels.append(
            {
                "x": 0.5,
                "xref": "paper",
                "y": (top + bottom) / 2,
                "showarrow": False,
                "text": f"{i + 1}. {layer.name} · {thickness} · E {layer.E_Pa / 1e6:g} MPa · ν {layer.nu:g}",
            }
        )
        top = bottom
    return shapes + interfaces([s["y1"] for s in shapes[:-1]]), labels


def depth_points(layers, y, limit):
    points = []
    top = 0.0
    for layer in layers:
        bottom = min(limit, top + layer.thickness_m) if layer.thickness_m else limit
        if top >= limit:
            break
        for depth in np.linspace(
            top, bottom, max(4, round((bottom - top) / limit * 36) + 1)
        ):
            points.append(
                DepthPoint(
                    x_m=0,
                    y_m=y,
                    depth_m=depth,
                    side="above" if depth == bottom else "below",
                )
            )
        top = bottom
    return points


def layered_graphs(result):
    view = st.radio(
        "Pavement view",
        ["Section", "Depth profile", "Transverse profile"],
        horizontal=True,
    )
    layers, patches = result.layers, result.patches
    surface_y = patches[-1].y_m
    if view == "Section":
        limit = max(0.2, sum(l.thickness_m or 0 for l in layers) * 1.25)
        shapes, labels = layer_bands(layers, limit)
        chart(
            [
                {
                    "type": "scatter",
                    "x": [0, 1],
                    "y": [0, limit],
                    "mode": "none",
                    "hoverinfo": "skip",
                }
            ],
            xaxis={"visible": False},
            yaxis={"range": [limit, 0], "title": {"text": "Depth (m)"}},
            shapes=shapes,
            annotations=labels,
            height=max(350, 65 * len(layers)),
        )
        st.caption(
            "The displayed half-space continues below the drawing. See the layer table for exact properties."
        )
        return
    if view == "Depth profile":
        a, b = st.columns(2)
        limit = a.slider("Profile depth (m)", 1.5, 2.0, 2.0, 0.1)
        y = b.number_input("Offset y at x = 0 (m)", value=surface_y, format="%.5f")
        points = depth_points(layers, y, limit)
        rows = sampled_layers(layers, patches, points)
        shapes, _ = layer_bands(layers, limit)
        for col, (k, label, scale) in zip(
            st.columns(2) * 2,
            [
                ("sigma_z_Pa", "σz (kPa)", 0.001),
                ("eps_z", "εz (µε)", 1e6),
                ("eps_r", "εr (µε)", 1e6),
                ("w_m", "w (mm)", 1000),
            ],
        ):
            with col:
                chart(
                    [
                        line(
                            [getattr(p, k) * scale for p in rows],
                            [p.depth_m for p in rows],
                            label,
                        )
                    ],
                    label,
                    yaxis={"title": {"text": "Depth (m)"}, "range": [limit, 0]},
                    shapes=shapes,
                )
    else:
        locations = list(
            dict.fromkeys((r.layer, r.depth_m, r.side) for r in result.critical)
        )
        _, z, side = st.selectbox(
            "Critical depth",
            locations,
            format_func=lambda r: f"{r[0]} · {r[1] * 1000:g} mm · {r[2]}",
        )
        radius = patches[0].radius_m
        span = surface_y + 2 * radius
        ys = np.unique(np.r_[np.linspace(-span, span, 33), -surface_y, 0.0, surface_y])
        points = [DepthPoint(x_m=0, y_m=y, depth_m=z, side=side) for y in ys]
        rows = sampled_layers(layers, patches, points)
        bands = [
            {
                "type": "rect",
                "x0": p.y_m - radius,
                "x1": p.y_m + radius,
                "yref": "paper",
                "y0": 0,
                "y1": 1,
                "fillcolor": "#5b7594",
                "opacity": 0.18,
                "line": {"width": 0},
            }
            for p in patches
        ]
        for k, label, scale in [
            ("eps_z", "Vertical strain (µε)", 1e6),
            ("max_horizontal_strain", "Max horizontal strain (µε)", 1e6),
            ("max_horizontal_stress_Pa", "Max horizontal stress (kPa)", 0.001),
        ]:
            values = np.array([getattr(p, k) * scale for p in rows])
            chart(
                [line(ys, values, label)],
                "Transverse offset y (m)",
                label,
                shapes=bands,
            )
            i = np.argmin(values) if k == "eps_z" else np.argmax(values)
            st.caption(
                f"Sampled {'minimum' if k == 'eps_z' else 'maximum'} {values[i]:.5g} at y = {ys[i]:.4g} m. Shading marks tyre contact."
            )
    st.download_button(
        "Download profile CSV",
        pd.DataFrame([p.model_dump() for p in rows]).to_csv(index=False),
        "platex-profile.csv",
        "text/csv",
    )


def validation_view():
    from hosnt12.schemas import PaperValidationRequest
    from hosnt12.validation import (
        convergence_samples,
        h2_stress_refinement,
        paper_validation_report,
        richardson,
    )

    st.subheader("Zidi Tables 2 and 3")
    st.caption(
        "10 × 10 mesh. Table 3 assumes q₀ = 100 kPa. The paper’s pressure units are ambiguous."
    )
    tol = st.number_input("Tolerance (%)", min_value=0.0, value=2.0)
    if st.button("Compare eight cases", type="primary"):
        st.session_state.paper = paper_validation_report(
            PaperValidationRequest(tolerance_pct=tol)
        )
    if "paper" in st.session_state:
        r = st.session_state.paper
        st.write(
            f"{len(r.passed_cases)} of 8 cases pass at {r.tolerance_pct:g}%. "
            f"Largest error {r.worst.error_pct:.3f}% in {r.worst.case}, {r.worst.parameter}."
        )
        traces = []
        for k in ["w_bar", "sigma_x_bar", "tau_xy_bar", "tau_xz_bar"]:
            rows = [v for v in r.comparisons if v.parameter == k]
            traces.append(
                {
                    "type": "bar",
                    "name": k,
                    "x": [v.case for v in rows],
                    "y": [v.error_pct for v in rows],
                }
            )
        chart(
            traces,
            "Mechanical (M) and hygrothermal (H) cases",
            "Absolute error (%)",
            barmode="group",
            shapes=[
                {
                    "type": "line",
                    "xref": "paper",
                    "x0": 0,
                    "x1": 1,
                    "y0": r.tolerance_pct,
                    "y1": r.tolerance_pct,
                    "line": {"color": "#b91c1c", "dash": "dash"},
                }
            ],
        )
        st.dataframe(
            pd.DataFrame([v.model_dump() for v in r.comparisons]), hide_index=True
        )
    st.subheader("Mesh convergence")
    case = st.selectbox("Study", ["M1", "H1", "H2", "H2 stress refinement"])
    if st.button("Run refinement"):
        if case == "H2 stress refinement":
            report = h2_stress_refinement()
            series = [(r.mesh, {"sigma_x_bar": r.sigma_x_bar}) for r in report.meshes]
        else:
            series = list(
                convergence_samples(100 if case == "H2" else 0, 0, case != "M1")
            )
        st.session_state.study = (case, series)
    if st.session_state.get("study", (None,))[0] == case:
        series = st.session_state.study[1]
        k = st.selectbox("Quantity", list(series[0][1]))
        vals = [(n, row[k]) for n, row in series]
        limit = richardson(vals)
        traces = [line([n for n, _ in vals], [v for _, v in vals], k)]
        if limit is not None:
            traces.append(
                {
                    "type": "scatter",
                    "mode": "lines",
                    "x": [vals[0][0], vals[-1][0]],
                    "y": [limit, limit],
                    "line": {"dash": "dash"},
                    "name": "Richardson limit",
                }
            )
            st.caption(f"Estimated limit {limit:.9g} from the three finest meshes.")
        else:
            st.caption(
                "The three finest samples do not support a reliable extrapolation."
            )
        chart(traces, "Elements per side", k)
        st.dataframe(
            pd.DataFrame([{"N": n, **row} for n, row in series]), hide_index=True
        )
