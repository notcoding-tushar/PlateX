"""Validated Pydantic v2 data contracts for HOSNT12 inputs and outputs (SI units)."""

from __future__ import annotations

import math
from itertools import pairwise
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")


class LayerProperty(Contract):
    """Single orthotropic ply definition in SI units (m, Pa, rad, 1/K).

    E1, E2, nu12, G12, G13, G23, alpha1, alpha2, beta1, beta2 enter the plane-stress
    (sigma_z = 0) laminate model. E3, nu23, nu13, alpha3, beta3 are accepted for 3D
    completeness but remain mathematically inert under TSDT plane-stress kinematics.
    """

    # Historical field names denote lower and upper NUMERIC z bounds (+z down).
    h_bottom: float
    h_top: float
    E1: float = Field(gt=0.0)
    E2: float = Field(gt=0.0)
    E3: float = Field(gt=0.0)
    nu12: float
    nu23: float
    nu13: float
    G12: float = Field(gt=0.0)
    G13: float = Field(gt=0.0)
    G23: float = Field(gt=0.0)
    theta_rad: float = 0.0
    alpha1: float = 0.0
    alpha2: float = 0.0
    alpha3: float = 0.0
    beta1: float = 0.0
    beta2: float = 0.0
    beta3: float = 0.0

    @model_validator(mode="after")
    def _validate_layer(self) -> LayerProperty:
        vals = [
            self.h_bottom,
            self.h_top,
            self.E1,
            self.E2,
            self.E3,
            self.nu12,
            self.nu23,
            self.nu13,
            self.G12,
            self.G13,
            self.G23,
            self.theta_rad,
            self.alpha1,
            self.alpha2,
            self.alpha3,
            self.beta1,
            self.beta2,
            self.beta3,
        ]
        if not all(math.isfinite(v) for v in vals):
            raise ValueError("Layer properties must be finite.")
        if self.h_top <= self.h_bottom:
            raise ValueError("Layer h_top must exceed h_bottom.")
        if self.nu12**2 >= self.E1 / self.E2:
            raise ValueError("Layer Poisson ratio nu12 violates nu12 * nu21 < 1.")
        return self


class ContactPatch(Contract):
    """Uniform downward contact patch load in SI units (m, N).

    Supports both rectangular footprints (IRC:6 bridge loads, legacy wheel patches)
    and circular footprints (IRC:37 dual wheels, IRC:58 axle groups).
    """

    x_m: float
    y_m: float
    force_N: float = Field(gt=0.0)
    shape: Literal["rectangle", "circle"] = "rectangle"
    length_m: float | None = Field(default=None, gt=0.0)
    width_m: float | None = Field(default=None, gt=0.0)
    radius_m: float | None = Field(default=None, gt=0.0)
    label: str = ""

    @model_validator(mode="after")
    def _validate_geometry(self) -> ContactPatch:
        if not (math.isfinite(self.x_m) and math.isfinite(self.y_m) and math.isfinite(self.force_N)):
            raise ValueError("Patch coordinates and force must be finite.")
        if self.shape == "rectangle":
            if self.length_m is None or self.width_m is None:
                raise ValueError("Rectangular patch requires length_m and width_m.")
            if self.radius_m is not None:
                raise ValueError("Rectangular patch cannot specify radius_m.")
        else:
            if self.radius_m is None:
                raise ValueError("Circular patch requires radius_m.")
            if self.length_m is not None or self.width_m is not None:
                raise ValueError("Circular patch cannot specify length_m or width_m.")
        return self

    @property
    def area_m2(self) -> float:
        if self.shape == "circle":
            return math.pi * (self.radius_m**2)
        return self.length_m * self.width_m

    @property
    def pressure_Pa(self) -> float:
        return self.force_N / self.area_m2


class VehicleLoad(Contract):
    """Discrete 1-based nodal vertical loads and/or contact patch loads."""

    nodal_loads: list[tuple[int, float]] = Field(default_factory=list, max_length=1024)
    patches: list[ContactPatch] = Field(default_factory=list, max_length=128)

    def validate_nodes(self, count: int):
        for node, _ in self.nodal_loads:
            if not 1 <= node <= count:
                raise ValueError(f"Nodal load ID {node} outside 1..{count}.")


class FoundationConfig(Contract):
    """Elastic foundation parameters: either dimensional (Kw, Kp, Kp_y) or dimensionless (K0, J0)."""

    Kw: float = Field(default=0.0, ge=0.0)
    Kp: float = Field(default=0.0, ge=0.0)
    Kp_y: float | None = Field(default=None, ge=0.0)
    K0: float | None = Field(default=None, ge=0.0)
    J0: float | None = Field(default=None, ge=0.0)


class QueryPoint(Contract):
    """Arbitrary stress/deflection evaluation point in plate coordinates (m)."""

    label: str = Field(default="custom", max_length=160)
    x_m: float
    y_m: float
    z_m: float
    layer_side: Literal["auto", "above", "below"] = "auto"


class AnalysisConfig(Contract):
    """Complete, self-contained input configuration for a single HOSNT12 analysis."""

    a: float = Field(default=1.0, gt=0.0)
    b: float = Field(default=3.0, gt=0.0)
    h: float = Field(default=0.1, gt=0.0)
    m: int = Field(default=10, ge=1, le=80)
    n: int = Field(default=10, ge=1, le=80)

    material_mode: Literal["isotropic", "laminate"] = "isotropic"
    E: float | None = None
    nu: float | None = None
    alpha: float = 0.0
    beta: float = 0.0
    layers: list[LayerProperty] | None = Field(default=None, max_length=20)

    choicebc: int = Field(default=1, ge=1, le=6)
    load_case: Literal["sinusoidal", "uniform"] = "sinusoidal"
    q0: float = Field(default=100.0, ge=0.0)
    nonlocal_parameter: float = Field(default=0.0, ge=0.0)

    t_coeffs: tuple[float, float, float] | None = None
    c_coeffs: tuple[float, float, float] | None = None
    thermal_distribution: Literal["sinusoidal", "uniform"] = "sinusoidal"

    moisture_distribution: Literal["sinusoidal", "uniform"] | None = None

    foundation: FoundationConfig = Field(default_factory=FoundationConfig)
    vehicle_load: VehicleLoad | None = None
    query_points: list[QueryPoint] = Field(default_factory=list, max_length=128)

    @property
    def node_count(self):
        return 3 * self.m * self.n + 2 * (self.m + self.n) + 1

    def contact_work(self):
        """Upper bound on patch/element overlaps using clipped bounding boxes."""
        if not self.vehicle_load:
            return 0

        def cells(centre, half, length, count):
            left = max(0.0, centre - half)
            right = min(length, centre + half)
            if left >= right:
                return 0
            return math.ceil((right / length) * count) - math.floor((left / length) * count)

        work = 0
        for p in self.vehicle_load.patches:
            dx = p.radius_m or p.length_m / 2
            dy = p.radius_m or p.width_m / 2
            work += cells(p.x_m, dx, self.a, self.m) * cells(p.y_m, dy, self.b, self.n)
        return work

    @model_validator(mode="after")
    def _validate_config(self) -> AnalysisConfig:
        if self.m * self.n > 1600:
            raise ValueError("Use at most 1,600 Q8 elements per mesh.")
        if self.vehicle_load:
            self.vehicle_load.validate_nodes(self.node_count)
            if self.contact_work() > 12_000:
                raise ValueError("Contact integration limit exceeded. Reduce mesh or patch count.")
        if self.material_mode == "isotropic":
            if self.E is None or self.nu is None:
                raise ValueError("Isotropic material requires E and nu; no default material is assumed.")
            if not (math.isfinite(self.E) and self.E > 0.0):
                raise ValueError("Young's modulus E must be positive and finite.")
            if not (math.isfinite(self.nu) and -0.99 < self.nu < 0.4999):
                raise ValueError("Poisson ratio must satisfy -0.99 < nu < 0.4999.")
        if self.material_mode == "laminate" and self.layers:
            ordered = sorted(self.layers, key=lambda layer: layer.h_bottom)
            tol = max(1e-12, self.h * 1e-9)
            if abs(ordered[0].h_bottom + self.h / 2) > tol or abs(ordered[-1].h_top - self.h / 2) > tol:
                raise ValueError("Layers must span the full plate thickness from -h/2 to +h/2.")
            if any(abs(a.h_top - b.h_bottom) > tol for a, b in pairwise(ordered)):
                raise ValueError("Layers must be contiguous without gaps or overlaps.")
        for name, coeffs in (("t_coeffs", self.t_coeffs), ("c_coeffs", self.c_coeffs)):
            if coeffs is not None and not all(math.isfinite(v) for v in coeffs):
                raise ValueError(f"{name} must contain three finite numbers.")
        return self


class PointResult(Contract):
    """Evaluated response at a single QueryPoint."""

    label: str
    x_m: float
    y_m: float
    z_m: float
    w_m: float
    sigma_x_pa: float
    sigma_y_pa: float
    tau_xy_pa: float
    tau_xz_pa: float
    tau_yz_pa: float
    eps_x: float
    eps_y: float
    gamma_xy: float
    gamma_xz: float
    gamma_yz: float
    layer_side: Literal["auto", "above", "below"]


class StiffnessDiagnostics(Contract):
    global_shape: tuple[int, int]
    reduced_shape: tuple[int, int]
    nnz: int
    density_pct: float
    diag_min: float
    diag_max: float
    frobenius_norm: float
    max_asymmetry: float
    Db_norm: float
    Ds_norm: float
    Db_top_left_4x4: list[list[float]]
    Ds_top_left_2x2: list[list[float]]


class DeflectionField(Contract):
    coordinates: list[tuple[float, float]]
    elements: list[list[int]]
    w_m: list[float]


class AnalysisResult(Contract):
    """Structured output of a HOSNT12 analysis (JSON-serializable for FastAPI)."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    field: DeflectionField | None = None
    engine: Literal["hosnt12_plate_q8"] = "hosnt12_plate_q8"
    sources: list[Citation] = Field(default_factory=list)
    mesh: str
    m: int
    n: int
    nodes: int
    elements: int
    ndof: int
    free_dofs: int
    fixed_dofs: int

    w_center_m: float
    max_abs_deflection_m: float
    min_deflection_m: float
    max_deflection_m: float
    sigma_x_pa: float
    tau_xy_pa: float
    tau_xz_pa: float

    w_bar: float | None = None
    sigma_x_bar: float | None = None
    tau_xy_bar: float | None = None
    tau_xz_bar: float | None = None

    flexural_rigidity_D_Nm: float
    flexural_rigidity_Dy_Nm: float
    max_sigma_x_pa: float
    min_sigma_x_pa: float
    max_tau_xy_pa: float
    max_tau_xz_pa: float
    max_abs_tau_xy_pa: float
    max_abs_tau_xz_pa: float
    max_bottom_sigma_x_pa: float
    stress_sample_locations: dict[str, dict[str, float]]
    point_results: list[PointResult] = Field(default_factory=list)

    stiffness_info: StiffnessDiagnostics
    time_s: float
    solver_warnings: list[str] = Field(default_factory=list)
    modeling_notes: list[str] = Field(default_factory=list)


class SweepResponse(Contract):
    coordinates: list[tuple[float, float]]
    elements: list[list[int]]
    results: list[AnalysisResult]
    w_m: list[list[float]]


class SweepRequest(Contract):
    base_config: AnalysisConfig
    load_cases: list[AnalysisConfig | VehicleLoad] = Field(min_length=1, max_length=50)


class BenchmarkResult(Contract):
    computed: dict[str, float]
    reference: dict[str, float]


class PaperValidationRequest(Contract):
    tolerance_pct: float = Field(default=2.0, ge=0, allow_inf_nan=False)


class PaperComparison(Contract):
    case: str
    table: int
    K0: int
    J0: int
    parameter: str
    reference: float
    computed: float
    absolute_error: float
    error_pct: float
    passed: bool


class PaperValidationReport(Contract):
    tolerance_pct: float
    comparisons: list[PaperComparison]
    passed_cases: list[str]
    failed_cases: list[str]
    mean_error_pct: float
    worst: PaperComparison


class H2MeshResult(Contract):
    mesh: int
    w_bar: float
    sigma_x_bar: float


class H2Refinement(Contract):
    meshes: list[H2MeshResult]
    stress_reference: float
    observed_order: float | None
    stress_limit_estimate: float | None


class IRCPlacement(Contract):
    case: str
    a: float = Field(gt=0)
    b: float = Field(gt=0)
    x_m: float
    y_m: float
    group_load_kN: float = Field(default=80, gt=0)
    wheel_offsets_m: list[float] = Field(default_factory=list, max_length=32)
    spacing_m: float = Field(default=1.3, gt=0)
    tyre_pattern: Literal["L", "M", "N"] = "L"
    aa_wheel_offsets_y_mm: list[float] | None = Field(default=None, max_length=32)
    prime_mover_contacts: list[ContactPatch] | None = Field(default=None, max_length=64)
    sv_eccentricity_mm: float = 0
    flexural_strength_MPa: float | None = Field(default=None, gt=0)
    water_cm: float | None = Field(default=None, gt=0)


class Citation(Contract):
    code: str
    location: str
    printed_pages: list[int]
    pdf_pages: list[int]
    filename: str


class IRCOption(Contract):
    case: str
    label: str
    mode: Literal["flexible", "rigid", "bridge"]


class IRCPreview(Contract):
    kerb_clearance_m: float | None = None
    vehicle_load: VehicleLoad
    inside_plate: bool
    sources: list[Citation]
    notes: list[str]


class IRCCheck(Contract):
    name: str
    status: Literal["pass", "fail", "needs_input"]
    message: str
    source: Citation


class IRCRigidRequest(Contract):
    base_config: AnalysisConfig
    cbr_percent: float = Field(gt=0)
    cbr_code: Literal["IRC:58-2015", "IRC:15-2017"] = "IRC:58-2015"
    support: Literal["raw", "effective"] = "raw"
    subbase: Literal["DLC", "untreated", "cement_treated"] = "DLC"
    subbase_thickness_mm: float | None = Field(default=None, gt=0)
    explicit_dlc: bool = False
    interpolate: bool = False
    raw: bool = False
    temperature_zone: str | None = None
    temperature_period: Literal["day", "night"] = "day"


class IRCFoundationLookup(Contract):
    cbr_percent: float = Field(gt=0)
    cbr_code: Literal["IRC:58-2015", "IRC:15-2017"] = "IRC:58-2015"
    subbase: Literal["DLC", "untreated", "cement_treated"] = "DLC"
    subbase_thickness_mm: float = Field(gt=0)
    interpolate: bool = False
    raw: bool = False


class IRCFlexibleRequest(Contract):
    base_config: AnalysisConfig
    category: str
    cbr: float = Field(gt=0)
    traffic_msa: float = Field(gt=0)
    bituminous_E_MPa: float = Field(gt=0)
    subgrade_thickness_m: float = Field(gt=0)
    x_m: float
    y_m: float
    ctb_fatigue: bool = False


class ElasticLayer(Contract):
    name: str = Field(min_length=1, max_length=100)
    thickness_m: float | None = Field(gt=0)
    E_Pa: float = Field(gt=0)
    nu: float = Field(gt=-1, lt=0.5)


class DepthPoint(Contract):
    """Depth positive down from the surface. The default interface limit is below."""

    label: str = ""
    x_m: float
    y_m: float
    depth_m: float = Field(ge=0)
    side: Literal["above", "below"] = "below"


class ElasticResponse(DepthPoint):
    layer: str
    w_m: float
    sigma_z_Pa: float
    sigma_r_Pa: float
    sigma_theta_Pa: float
    tau_rz_Pa: float
    tau_theta_z_Pa: float
    tau_total_z_Pa: float
    eps_z: float
    eps_r: float
    eps_theta: float
    max_horizontal_strain: float
    max_horizontal_stress_Pa: float


class CatalogueOptions(Contract):
    categories: list[str]
    cbr: list[float]
    traffic_msa: list[float]


class LayeredElasticRequest(Contract):
    category: Literal["a", "b", "c", "d", "e", "f"] | None = None
    cbr: float | None = Field(default=None, gt=0)
    traffic_msa: float | None = Field(default=None, gt=0)
    bituminous_E_MPa: float | None = Field(default=None, gt=0)
    layers: list[ElasticLayer] | None = Field(default=None, min_length=1, max_length=20)
    wheels: Literal["single", "dual"] = "dual"
    ctb_fatigue: bool = False
    wheel_force_N: float | None = Field(default=None, gt=0)
    pressure_Pa: float | None = Field(default=None, gt=0)
    spacing_m: float | None = Field(default=None, gt=0)
    points: list[DepthPoint] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def require_stack(self):
        if self.layers is None and None in (self.category, self.cbr, self.traffic_msa, self.bituminous_E_MPa):
            raise ValueError("Supply layers or all four catalogue parameters.")
        return self


class LayeredElasticResult(Contract):
    engine: Literal["layered_elastic_irc37"] = "layered_elastic_irc37"
    profile: dict
    layers: list[ElasticLayer]
    patches: list[ContactPatch]
    pressure_Pa: float
    critical: list[ElasticResponse]
    points: list[ElasticResponse]
    checks: list[IRCCheck]
    sources: list[Citation]
    modeling_notes: list[str]


class IRCPrepared(Contract):
    config: AnalysisConfig
    sources: list[Citation]
    modeling_notes: list[str]
    details: dict = Field(default_factory=dict)


class IRCClimateZone(Contract):
    zone: str
    region: str


class IRCClimateOptions(Contract):
    zones: list[IRCClimateZone]
    source: Citation
    notes: list[str]


class IRCClimateRequest(Contract):
    zone: str
    thickness_m: float = Field(gt=0)
    period: Literal["day", "night"] = "day"
    interpolate: bool = False


class IRCClimateResult(Contract):
    delta_T_K: float
    source: Citation
    notes: list[str]


class PQCInputs(Contract):
    flexural_strength_28d_MPa: float
    water_cementitious_ratio: float
    cement_content_kg_m3: float | None = None


class DLCInputs(Contract):
    thickness_mm: float
    cube_strengths_7d_MPa: list[float] = Field(min_length=1, max_length=128)
    major_highway: bool = True
    bonded_to_pqc: bool = False
    cement_type: str | None = None
    aggregate_cement_ratio: float | None = None
    cementitious_kg_m3: float | None = None
    subgrade_density_percent_MDD: float | None = None


class WBMInputs(Contract):
    role: Literal["subbase", "base", "surfacing"]
    grading: Literal[1, 2, 3]
    compacted_lift_mm: float
    la_percent: float | None = None
    aiv_percent: float | None = None
    flakiness_percent: float | None = None
    flakiness_applicable: bool = True
    directly_on_silty_clayey_soil: bool = False


class DowelInputs(Contract):
    slab_thickness_mm: float
    bar_length_mm: float
    bar_depth_from_top_mm: float
    horizontal_rotation_mm: float = 0
    vertical_rotation_mm: float = 0
    longitudinal_shift_mm: float = 0


class GradingInputs(Contract):
    key: str
    measured_percent_passing: dict[float, float] = Field(max_length=128)
    grade: str | int | None = None
    sand: str = "crushed_sand"


class TieInputs(Contract):
    slab_thickness_mm: float = Field(gt=0)
    deformed: bool = True


class IRCComplianceRequest(Contract):
    kind: Literal["pqc", "dlc", "wbm", "dowel", "grading", "tie_bars"]
    arguments: PQCInputs | DLCInputs | WBMInputs | DowelInputs | GradingInputs | TieInputs

    @model_validator(mode="after")
    def check_arguments(self):
        expected = {
            "pqc": PQCInputs,
            "dlc": DLCInputs,
            "wbm": WBMInputs,
            "dowel": DowelInputs,
            "grading": GradingInputs,
            "tie_bars": TieInputs,
        }
        if type(self.arguments) is not expected[self.kind]:
            raise ValueError(f"Invalid arguments for {self.kind}.")
        return self


class IRCComplianceResult(Contract):
    checks: list[IRCCheck] = Field(default_factory=list)
    options: list[dict] = Field(default_factory=list)
    sources: list[Citation] = Field(default_factory=list)


class IRCSweepRequest(Contract):
    base_config: AnalysisConfig
    placements: list[IRCPlacement] = Field(min_length=1, max_length=50)
