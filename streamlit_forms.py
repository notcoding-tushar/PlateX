"""Streamlit interface to the existing PlateX analysis engines."""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
from hosnt12.constants import BOUNDARY_CONDITIONS, PRESET_LAMINATE_PROPERTIES
from hosnt12.irc import adapters
from hosnt12.schemas import (
    AnalysisConfig,
    IRCFlexibleRequest,
    IRCPlacement,
    IRCRigidRequest,
    LayeredElasticRequest,
)
from hosnt12.solver import _single

from streamlit_charts import layered_graphs, plan, plate_graphs, validation_view


@st.cache_data
def catalogue_options():
    return adapters.catalogue_options().model_dump(mode="json")


def show_notes(result):
    for message in result.modeling_notes:
        st.info(message)
    for message in getattr(result, "solver_warnings", []):
        st.warning(message)
    with st.expander("Full result and sources"):
        st.json(result.model_dump(mode="json"), expanded=False)


def clean_points(frame, depth=True):
    """Ignore untouched rows and identify partially entered locations before solving."""
    rows = []
    for index, row in frame.dropna(how="all").iterrows():
        item = row.dropna().to_dict()
        required = ["x_m", "y_m", "depth_m" if depth else "z_m"]
        if any(key not in item for key in required):
            raise ValueError(
                f"Complete all three coordinates in query row {index + 1}, or clear the row."
            )
        item.setdefault("label", f"Point {index + 1}")
        rows.append(item)
    return rows


def solve_plate(config, notes=(), sources=()):
    result, u, system = _single(config, include_field=True)
    result.modeling_notes.extend(notes)
    result.sources.extend(sources)
    return config, result, u, system.mesh, system.layers


def plate_results(config, result, u, mesh, layers):
    st.subheader("Plate response")
    a, b, c = st.columns(3)
    a.metric("Centre w (mm)", f"{result.w_center_m * 1000:.6g}")
    b.metric("Peak |w| (mm)", f"{result.max_abs_deflection_m * 1000:.6g}")
    c.metric("Bottom max σx (MPa)", f"{result.max_bottom_sigma_x_pa / 1e6:.6g}")
    st.caption(
        f"{result.mesh} mesh · {result.nodes} nodes · {result.free_dofs} free DOFs · "
        f"D = {result.flexural_rigidity_D_Nm:.6g} N m · positive z and w downward"
    )
    plate_graphs(config, result, u, mesh, layers)
    st.markdown("**Sampled stress extrema (MPa)**")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Max σx": result.max_sigma_x_pa / 1e6,
                    "Min σx": result.min_sigma_x_pa / 1e6,
                    "Max |τxy|": result.max_abs_tau_xy_pa / 1e6,
                    "Max |τxz|": result.max_abs_tau_xz_pa / 1e6,
                }
            ]
        ),
        hide_index=True,
    )
    st.caption(
        "Nine points per element on each ply’s faces and midplane. Local peaks may fall between samples."
    )
    if result.point_results:
        st.markdown("**Query results in SI units**")
        st.dataframe(
            pd.DataFrame([p.model_dump() for p in result.point_results]),
            hide_index=True,
        )
    with st.expander("Fixed Zidi samples and matrix diagnostics"):
        st.dataframe(
            pd.DataFrame(
                [
                    dict(
                        component=k,
                        **pos,
                        stress_Pa=getattr(result, k + "_pa"),
                        normalized=getattr(result, k + "_bar"),
                    )
                    for k, pos in result.stress_sample_locations.items()
                ]
            ),
            hide_index=True,
        )
        st.json(result.stiffness_info.model_dump(), expanded=False)
    st.download_button(
        "Download results JSON",
        result.model_dump_json(),
        "platex-results.json",
        "application/json",
    )
    show_notes(result)


def layered_results(result):
    st.subheader("Layered-elastic results")
    a, b, c = st.columns(3)
    a.metric("Layers", len(result.layers))
    b.metric("Wheels", len(result.patches))
    c.metric("Contact pressure (Pa)", f"{result.pressure_Pa:.6g}")
    st.write("Resolved stack (SI units)")
    st.dataframe(pd.DataFrame([x.model_dump() for x in result.layers]), hide_index=True)
    st.write("Critical interface responses")
    st.dataframe(
        pd.DataFrame([x.model_dump() for x in result.critical]), hide_index=True
    )
    if result.points:
        st.write("Custom point responses")
        st.dataframe(
            pd.DataFrame([x.model_dump() for x in result.points]), hide_index=True
        )
    try:
        layered_graphs(result)
    except (ValueError, ArithmeticError, RuntimeError) as exc:
        st.error(str(exc))
    if result.checks:
        st.write("Catalogue checks")
        st.dataframe(
            pd.DataFrame(
                [
                    {"name": x.name, "status": x.status, "message": x.message}
                    for x in result.checks
                ]
            ),
            hide_index=True,
        )
    show_notes(result)


def render_forms():
    try:
        render_analysis()
    except (ValueError, RuntimeError, ArithmeticError, KeyError) as exc:
        st.error(str(exc))


def render_analysis():
    page = st.sidebar.radio(
        "Analysis",
        ["Plate solver", "IRC:37 layered elastic", "IRC loads and slab", "Validation"],
    )
    st.title(page)
    st.sidebar.divider()
    st.sidebar.caption("SI inputs · Positive depth downward · Tension positive")
    if page == "Validation":
        validation_view()
        return
    if page == "IRC loads and slab":
        irc_view()
        return
    if page == "Plate solver":
        st.caption(
            "HOSNT12 · Q8 plane stress · z = −h/2 at the surface and +h/2 at the bottom. "
            "Use layered elasticity for vertical subgrade strain."
        )
        h = st.number_input(
            "Plate thickness h (m)", min_value=1e-6, value=0.1, format="%.6f"
        )
        with st.form("plate"):
            geometry, material, loading, advanced = st.tabs(
                [
                    "Geometry & supports",
                    "Material & layup",
                    "Loads & foundation",
                    "Advanced JSON",
                ]
            )
            with geometry:
                x, y = st.columns(2)
                a = x.number_input("Length a (m)", min_value=1e-9, value=1.0)
                b = y.number_input("Width b (m)", min_value=1e-9, value=1.0)
                x, y = st.columns(2)
                m = x.number_input(
                    "Elements along x", min_value=1, max_value=80, value=4, step=1
                )
                n = y.number_input(
                    "Elements along y", min_value=1, max_value=80, value=4, step=1
                )
                st.caption("Limit of 80 per axis and 1,600 total elements.")
                bc = st.selectbox(
                    "Boundary condition",
                    list(BOUNDARY_CONDITIONS),
                    format_func=lambda k: BOUNDARY_CONDITIONS[k],
                )
            with material:
                mode = st.selectbox("Material mode", ["isotropic", "laminate"])
                x, y = st.columns(2)
                E = x.number_input(
                    "Isotropic E (Pa)",
                    min_value=1e-6,
                    value=None,
                    placeholder="Required for isotropic",
                )
                nu = y.number_input(
                    "Isotropic ν",
                    min_value=0.00001,
                    max_value=0.49989,
                    value=None,
                    placeholder="Required for isotropic",
                    format="%.5f",
                )
                alpha = x.number_input(
                    "Isotropic thermal expansion α (1/K)", value=0.0, format="%.8g"
                )
                beta = y.number_input(
                    "Isotropic moisture expansion β", value=0.0, format="%.8g"
                )
                st.caption(
                    "For laminate mode, edit all ply rows. Use h_bottom for the smaller z and h_top for the larger z. The stack spans −h/2 to +h/2. Changing thickness resets the ply editor. E3, ν23, ν13, α3 and β3 are accepted but inert in this plane-stress formulation."
                )
                example_ply = {
                    "h_bottom": -h / 2,
                    "h_top": h / 2,
                    **PRESET_LAMINATE_PROPERTIES,
                    "theta_rad": 0.0,
                }
                layers = st.data_editor(
                    pd.DataFrame([example_ply]),
                    num_rows="dynamic",
                    key=f"ply_editor_{h}",
                    hide_index=True,
                )
            with loading:
                x, y = st.columns(2)
                load_case = x.selectbox("Distributed load", ["uniform", "sinusoidal"])
                q0 = y.number_input("Pressure q0 (Pa)", min_value=0.0, value=1000.0)
                st.markdown("**Optional contact patch**")
                patch_shape = st.selectbox("Patch", ["none", "circle", "rectangle"])
                x, y, z = st.columns(3)
                px = x.number_input("Patch centre x (m)", value=0.5)
                py = y.number_input("Patch centre y (m)", value=0.5)
                force = z.number_input("Patch force (N)", min_value=1e-6, value=1000.0)
                x, y, z = st.columns(3)
                radius = x.number_input("Circle radius (m)", min_value=1e-6, value=0.1)
                length = y.number_input(
                    "Rectangle length (m)", min_value=1e-6, value=0.2
                )
                width = z.number_input("Rectangle width (m)", min_value=1e-6, value=0.2)
                st.markdown("**Foundation and thermal loading**")
                x, y, z = st.columns(3)
                kw = x.number_input("Winkler Kw (N/m³)", min_value=0.0, value=0.0)
                kp = y.number_input("Pasternak Kp (N/m)", min_value=0.0, value=0.0)
                kpy = z.number_input(
                    "Pasternak Kp_y (N/m, optional)", min_value=0.0, value=None
                )
                thermal = st.checkbox("Apply thermal coefficients")
                t1, t2, t3 = st.columns(3)
                coeffs = [
                    t1.number_input("T coefficient 1", value=0.0),
                    t2.number_input("T coefficient 2", value=0.0),
                    t3.number_input("T coefficient 3", value=0.0),
                ]
                distribution = st.selectbox(
                    "Thermal in-plane distribution", ["sinusoidal", "uniform"]
                )
                st.caption(
                    "X(z) = X1 + (z/h) X2 + sin(πz/h) X3/π. For a linear temperature, T2 = bottom minus top."
                )
                moisture = st.checkbox("Apply moisture coefficients")
                conc = [
                    col.number_input(f"C coefficient {i + 1}", value=0.0)
                    for i, col in enumerate(st.columns(3))
                ]
                moisture_dist = st.selectbox(
                    "Moisture in-plane distribution", ["sinusoidal", "uniform"]
                )
                st.markdown("**Stress queries**")
                queries = st.data_editor(
                    pd.DataFrame(
                        {
                            k: pd.Series(dtype=t)
                            for k, t in [
                                ("label", "str"),
                                ("x_m", "float64"),
                                ("y_m", "float64"),
                                ("z_m", "float64"),
                                ("layer_side", "str"),
                            ]
                        }
                    ),
                    key="plate_queries",
                    hide_index=True,
                    num_rows="dynamic",
                    column_config={
                        "layer_side": st.column_config.SelectboxColumn(
                            "Interface side", options=["auto", "above", "below"]
                        )
                    },
                )
            with advanced:
                override = st.checkbox(
                    "Use Advanced JSON instead of structured plate inputs"
                )
                raw = st.text_area(
                    "Complete AnalysisConfig JSON", value="{}", height=180
                )
                st.caption(
                    "JSON replaces all structured inputs for this solve; use it for nodal loads, multiple patches, query points and other schema options."
                )
            submit = st.form_submit_button("Solve pavement section", type="primary")
        if submit:
            try:
                if override:
                    config = AnalysisConfig.model_validate_json(raw)
                else:
                    data = {
                        "a": a,
                        "b": b,
                        "h": h,
                        "m": m,
                        "n": n,
                        "choicebc": bc,
                        "material_mode": mode,
                        "E": E,
                        "nu": nu,
                        "alpha": alpha,
                        "beta": beta,
                        "load_case": load_case,
                        "q0": q0,
                        "foundation": {"Kw": kw, "Kp": kp, "Kp_y": kpy},
                        "t_coeffs": coeffs if thermal else None,
                        "thermal_distribution": distribution,
                        "c_coeffs": conc if moisture else None,
                        "moisture_distribution": moisture_dist,
                        "query_points": clean_points(queries, False),
                    }
                    if mode == "laminate":
                        data["layers"] = layers.to_dict("records")
                        if not data["layers"]:
                            raise ValueError("Add at least one laminate layer.")
                    if patch_shape != "none":
                        patch = {
                            "shape": patch_shape,
                            "x_m": px,
                            "y_m": py,
                            "force_N": force,
                        }
                        patch.update(
                            {"radius_m": radius}
                            if patch_shape == "circle"
                            else {"length_m": length, "width_m": width}
                        )
                        data["vehicle_load"] = {"patches": [patch]}
                    config = AnalysisConfig.model_validate(data)
                with st.spinner("Solving pavement section…"):
                    st.session_state["plate_result"] = solve_plate(config)
            except (ValueError, ArithmeticError, RuntimeError) as exc:
                st.error(str(exc))
        if "plate_result" in st.session_state:
            st.caption(
                "Showing the last successful plate solve; edit inputs and submit to update it."
            )
            plate_results(*st.session_state["plate_result"])
    else:
        custom = st.toggle("Use a custom bonded stack")
        st.info(
            "Horizontally extended isotropic layers, bonded interfaces, half-space and circular contacts. Results do not establish complete IRC compliance or IITPAVE equivalence."
        )
        options = None if custom else catalogue_options()
        with st.form("layered"):
            catalogue, wheel_tab, points_tab, advanced = st.tabs(
                ["Catalogue", "Wheel loading", "Depth queries", "Advanced JSON"]
            )
            with catalogue:
                if custom:
                    st.caption(
                        "Enter layers from surface down. Leave thickness empty for the final half-space."
                    )
                    stack = st.data_editor(
                        pd.DataFrame(
                            [
                                {
                                    "name": "Surface",
                                    "thickness_m": 0.1,
                                    "E_Pa": 2e9,
                                    "nu": 0.3,
                                },
                                {
                                    "name": "Base",
                                    "thickness_m": 0.3,
                                    "E_Pa": 200e6,
                                    "nu": 0.3,
                                },
                                {
                                    "name": "Subgrade",
                                    "thickness_m": None,
                                    "E_Pa": 75e6,
                                    "nu": 0.3,
                                },
                            ]
                        ),
                        key="bonded_stack",
                        num_rows="dynamic",
                        hide_index=True,
                    )
                else:
                    x, y, z = st.columns(3)
                    category = x.selectbox("Stack category", options["categories"])
                    cbr = y.selectbox(
                        "Subgrade CBR (%)",
                        options["cbr"],
                        index=options["cbr"].index(5.0),
                    )
                    traffic = z.selectbox(
                        "Traffic (MSA)",
                        options["traffic_msa"],
                        index=options["traffic_msa"].index(10.0),
                    )
                    bitumen = st.number_input(
                        "Bituminous modulus (MPa)", min_value=1e-6, value=2000.0
                    )
                    st.caption(
                        "The catalogue resolves layer thicknesses and materials; applicable modulus caps are reported with the results."
                    )
            with wheel_tab:
                wheels = st.selectbox("Wheel arrangement", ["single", "dual"], index=1)
                ctb = st.checkbox("CTB fatigue standard contact")
                st.caption(
                    "Leave optional values blank to use the existing IRC standard contact. Force is per wheel; spacing applies only to dual wheels."
                )
                x, y, z = st.columns(3)
                wheel_force = x.number_input(
                    "Force per wheel (N, optional)", min_value=1e-6, value=None
                )
                pressure = y.number_input(
                    "Contact pressure (Pa, optional)", min_value=1e-6, value=None
                )
                spacing = z.number_input(
                    "Dual spacing (m, optional)",
                    min_value=1e-6,
                    value=None,
                    format="%.4f",
                )
            with points_tab:
                st.caption(
                    "Critical interface responses are always calculated at wheel centre and, for dual wheels, pair midpoint. Add up to 64 custom locations; depth is positive down. Choose interface side explicitly."
                )
                points = st.data_editor(
                    pd.DataFrame(
                        {
                            "label": pd.Series(dtype="str"),
                            "x_m": pd.Series(dtype="float64"),
                            "y_m": pd.Series(dtype="float64"),
                            "depth_m": pd.Series(dtype="float64"),
                            "side": pd.Series(dtype="str"),
                        }
                    ),
                    num_rows="dynamic",
                    key="depth_editor",
                    hide_index=True,
                    column_config={
                        "side": st.column_config.SelectboxColumn(
                            "side", options=["above", "below"], default="below"
                        )
                    },
                )
            with advanced:
                override = st.checkbox(
                    "Use Advanced JSON instead of structured IRC inputs"
                )
                raw = st.text_area(
                    "Complete LayeredElasticRequest JSON", value="{}", height=180
                )
            submit = st.form_submit_button("Solve layered response", type="primary")
        if submit:
            try:
                if override:
                    request = LayeredElasticRequest.model_validate_json(raw)
                else:
                    if custom:
                        section = {
                            "layers": stack.dropna(how="all")
                            .astype(object)
                            .where(pd.notna(stack), None)
                            .to_dict("records")
                        }
                    else:
                        section = {
                            "category": category,
                            "cbr": cbr,
                            "traffic_msa": traffic,
                            "bituminous_E_MPa": bitumen,
                        }
                    request = LayeredElasticRequest.model_validate(
                        {
                            **section,
                            "wheels": wheels,
                            "ctb_fatigue": ctb,
                            "wheel_force_N": wheel_force,
                            "pressure_Pa": pressure,
                            "spacing_m": spacing if wheels == "dual" else None,
                            "points": clean_points(points),
                        }
                    )
                with st.spinner("Solving layered response…"):
                    st.session_state["layered_result"] = (
                        adapters.solve_flexible_layered(request)
                    )
            except (ValueError, ArithmeticError, RuntimeError) as exc:
                st.error(str(exc))
        if "layered_result" in st.session_state:
            st.caption(
                "Showing the last successful layered-elastic solve; edit inputs and submit to update it."
            )
            layered_results(st.session_state["layered_result"])


def irc_view():
    st.caption(
        "Preview contacts and kerb clearances, then solve a finite plate. Example dimensions are editable."
    )
    options = {o.label: o for o in adapters.options()}
    choice = st.selectbox("Vehicle", list(options), index=2)
    mode = options[choice].mode
    a, b = st.columns(2)
    length = a.number_input(
        "Slab length (m)", min_value=0.01, value=30.0 if mode == "bridge" else 5.0
    )
    width = b.number_input(
        "Slab width (m)", min_value=0.01, value=7.5 if mode == "bridge" else 4.0
    )
    x = a.number_input("Reference x (m)", value=1.0 if mode == "bridge" else length / 2)
    y = b.number_input("Reference y (m)", value=width / 2)
    inputs = {"case": options[choice].case, "a": length, "b": width, "x_m": x, "y_m": y}
    if mode == "rigid":
        offsets = a.text_input("Transverse tyre offsets (m)", "-0.9, -0.6, 0.6, 0.9")
        inputs.update(
            group_load_kN=b.number_input("Group load (kN)", min_value=0.01, value=80.0),
            wheel_offsets_m=[float(v) for v in offsets.split(",")],
            spacing_m=a.number_input("Axle spacing (m)", min_value=0.01, value=1.3),
        )
    if inputs["case"] == "AA_WHEELED":
        offsets = a.text_input("Class AA offsets (mm)", "")
        if not offsets:
            st.info("Enter project tyre offsets separated by commas.")
            return
        inputs["aa_wheel_offsets_y_mm"] = [float(v) for v in offsets.split(",")]
    if inputs["case"] == "70R_WHEELED":
        inputs["tyre_pattern"] = a.selectbox("Tyre pattern", ["L", "M", "N"])
    placement = IRCPlacement(**inputs)
    preview = adapters.preview_loads(placement)
    plan(length, width, preview.vehicle_load.patches, preview.kerb_clearance_m)
    for check in adapters.check(placement):
        if check.name in ("Footprint containment", "Lateral kerb clearance"):
            (st.success if check.status == "pass" else st.warning)(check.message)
    with st.form("irc_plate"):
        a, b = st.columns(2)
        m = a.number_input("Elements along x", 1, 80, 10)
        n = b.number_input("Elements along y", 1, 80, 10)
        bc = st.selectbox(
            "Supports", list(BOUNDARY_CONDITIONS), format_func=BOUNDARY_CONDITIONS.get
        )
        if mode == "flexible":
            options37 = catalogue_options()
            cat = a.selectbox("Category", options37["categories"])
            cbr = b.selectbox("CBR (%)", options37["cbr"])
            msa = a.selectbox("Traffic (MSA)", options37["traffic_msa"])
            bit = b.number_input("Bituminous E (MPa)", min_value=0.01, value=2000.0)
            sub = a.number_input("Finite subgrade (m)", min_value=0.01, value=1.0)
        else:
            h = a.number_input("Slab thickness (m)", min_value=0.001, value=0.3)
        if mode == "rigid":
            cbr = b.number_input("CBR (%)", min_value=0.01, value=10.0)
            zones = {z.zone: z.region for z in adapters.climate_options().zones}
            zone = st.selectbox(
                "IRC:58 temperature zone",
                ["None", *zones],
                format_func=lambda z: (
                    z + " · " + zones[z] if z in zones else "No gradient"
                ),
            )
            period = st.radio("Period", ["day", "night"], horizontal=True)
            support = a.selectbox("Foundation", ["raw", "effective"])
            dlc = b.number_input(
                "DLC thickness for effective k (mm)", min_value=1.0, value=150.0
            )
            interpolate = st.checkbox("Interpolate permitted tabular values")
        if mode == "bridge":
            modulus = a.number_input("Deck E (GPa)", min_value=0.001, value=None)
            nu = b.number_input(
                "Deck Poisson ratio",
                min_value=0.00001,
                max_value=0.49989,
                value=None,
                format="%.5f",
            )
        submit = st.form_submit_button("Solve with these contacts", type="primary")
    if submit:
        data = {
            "a": length,
            "b": width,
            "m": m,
            "n": n,
            "choicebc": bc,
            "q0": 0,
            "vehicle_load": preview.vehicle_load,
        }
        notes, sources = list(preview.notes), list(preview.sources)
        if mode == "bridge":
            config = AnalysisConfig(
                **data, h=h, E=None if modulus is None else modulus * 1e9, nu=nu
            )
        else:
            if mode == "rigid":
                base = adapters.rigid_base(h=h, **data)
                prepared = adapters.prepare_rigid(
                    IRCRigidRequest(
                        base_config=base,
                        cbr_percent=cbr,
                        temperature_zone=None if zone == "None" else zone,
                        temperature_period=period,
                        support=support,
                        subbase_thickness_mm=dlc,
                        interpolate=interpolate,
                    )
                )
            else:
                base = AnalysisConfig(**data, material_mode="laminate")
                prepared = adapters.prepare_flexible(
                    IRCFlexibleRequest(
                        base_config=base,
                        category=cat,
                        cbr=cbr,
                        traffic_msa=msa,
                        bituminous_E_MPa=bit,
                        subgrade_thickness_m=sub,
                        x_m=x,
                        y_m=y,
                        ctb_fatigue=placement.case == "dual_ctb",
                    )
                )
            config = prepared.config
            notes.extend(prepared.modeling_notes)
            sources.extend(prepared.sources)
        st.session_state.irc_result = solve_plate(config, notes, sources)
    if "irc_result" in st.session_state:
        st.caption(
            "Last solved slab. Submit again after changing the preview or model."
        )
        plate_results(*st.session_state.irc_result)
