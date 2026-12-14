import { request } from "./request";
export interface Patch {
  shape: "rectangle" | "circle";
  x_m: number;
  y_m: number;
  force_N: number;
  radius_m?: number | null;
  length_m?: number | null;
  width_m?: number | null;
  label?: string;
}
export interface Vehicle {
  patches: Patch[];
}
export interface Layer {
  h_bottom: number; h_top: number;
  E1: number; E2: number; E3: number;
  nu12: number; nu23: number; nu13: number;
  G12: number; G13: number; G23: number;
  theta_rad: number;
  alpha1: number; alpha2: number; alpha3: number;
  beta1: number; beta2: number; beta3: number;
}
export interface Query {
  label: string; x_m: number; y_m: number; z_m: number;
  layer_side: "auto" | "above" | "below";
}
export interface Config {
  a: number;
  b: number;
  h: number;
  m: number;
  n: number;
  E: number | null;
  nu: number | null;
  material_mode: "isotropic" | "laminate";
  choicebc: number;
  load_case: "sinusoidal" | "uniform";
  q0: number;
  alpha: number;
  beta: number;
  thermal_distribution: "sinusoidal" | "uniform";
  moisture_distribution?: "sinusoidal" | "uniform" | null;
  t_coeffs: number[] | null;
  c_coeffs: number[] | null;
  foundation: Partial<Record<"K0" | "J0" | "Kw" | "Kp" | "Kp_y", number | null>>;
  vehicle_load: Vehicle;
  layers?: Layer[] | null;
  query_points?: Query[];
}
export const initial: Config = {
  a: 1,
  b: 3,
  h: 0.1,
  m: 10,
  n: 10,
  E: 117e9,
  nu: 1 / 3,
  material_mode: "isotropic",
  choicebc: 1,
  load_case: "sinusoidal",
  q0: 100,
  alpha: 0,
  beta: 0,
  t_coeffs: [0, 0, 0],
  c_coeffs: [0, 0, 0],
  thermal_distribution: "sinusoidal",
  moisture_distribution: "sinusoidal",
  foundation: {},
  vehicle_load: { patches: [] },
};
export const metrics = {
  w_center_m: ["Centre deflection", "m"],
  max_abs_deflection_m: ["Peak |w|", "m"],
  max_sigma_x_pa: ["Sampled max σx", "Pa"],
  min_sigma_x_pa: ["Sampled min σx", "Pa"],
  max_bottom_sigma_x_pa: ["Sampled bottom max σx", "Pa"],
  max_abs_tau_xy_pa: ["Sampled peak |τxy|", "Pa"],
  max_abs_tau_xz_pa: ["Sampled peak |τxz|", "Pa"],
  sigma_x_pa: ["σx at (a/2, b/2, h/2)", "Pa"],
  tau_xy_pa: ["τxy at (0, 0, −h/3)", "Pa"],
  tau_xz_pa: ["τxz at (0, b/2, 0)", "Pa"],
  w_bar: ["Deflection w̄", ""],
  sigma_x_bar: ["Normal stress σ̄x", ""],
  tau_xy_bar: ["In-plane shear τ̄xy", ""],
  tau_xz_bar: ["Transverse shear τ̄xz", ""],
} as const;
export type Metric = keyof typeof metrics;
export interface Field {
  coordinates: [number, number][];
  elements: number[][];
  w_m: number[];
}
export type Result = Record<Metric, number | null> & {
  engine: "hosnt12_plate_q8";
  mesh: string;
  nodes: number;
  elements: number;
  free_dofs: number;
  ndof: number;
  time_s: number;
  field: Field;
  point_results: (Query & { w_m: number; sigma_x_pa: number; sigma_y_pa: number;
    tau_xy_pa: number; tau_xz_pa: number; tau_yz_pa: number; eps_x: number; eps_y: number })[];
  solver_warnings: string[];
  stiffness_info: {
    nnz: number;
    global_shape: [number, number];
    max_asymmetry: number;
    density_pct: number;
    Db_top_left_4x4: number[][];
    Ds_top_left_2x2: number[][];
  };
};
export interface Option {
  case: string;
  label: string;
  mode: "flexible" | "rigid" | "bridge";
}
export interface Placement {
  case: string;
  a: number;
  b: number;
  x_m: number;
  y_m: number;
  group_load_kN: number;
  wheel_offsets_m: number[];
  spacing_m: number;
  tyre_pattern: "L" | "M" | "N";
  aa_wheel_offsets_y_mm?: number[] | null;
  flexural_strength_MPa: number | null;
  water_cm: number | null;
}
export interface Source {
  code: string;
  location: string;
  printed_pages: number[];
  pdf_pages: number[];
  filename: string;
}
export interface Preview {
  vehicle_load: Vehicle;
  sources: Source[];
  notes: string[];
  inside_plate: boolean;
}
export interface ClimateOptions {
  zones: { zone: string; region: string }[];
  source: Source;
  notes: string[];
}
export interface Check {
  name: string;
  status: "pass" | "fail" | "needs_input";
  message: string;
  source: Source;
}
export interface DepthPoint {
  x_m: number;
  y_m: number;
  depth_m: number;
  side: "above" | "below";
  label?: string;
}
export interface ElasticResponse extends DepthPoint {
  layer: string;
  w_m: number;
  sigma_z_Pa: number;
  sigma_r_Pa: number;
  sigma_theta_Pa: number;
  tau_rz_Pa: number;
  tau_theta_z_Pa: number;
  tau_total_z_Pa: number;
  eps_z: number;
  eps_r: number;
  eps_theta: number;
  max_horizontal_strain: number;
  max_horizontal_stress_Pa: number;
}
export interface ElasticRequest {
  category?: string;
  cbr?: number;
  traffic_msa?: number;
  bituminous_E_MPa?: number;
  layers?: ElasticResult["layers"];
  wheels: string;
  ctb_fatigue: boolean;
  wheel_force_N?: number;
  pressure_Pa?: number;
  spacing_m?: number;
  points: DepthPoint[];
}
export interface ElasticResult {
  engine: "layered_elastic_irc37";
  critical: ElasticResponse[];
  points: ElasticResponse[];
  layers: {name: string; thickness_m: number | null; E_Pa: number; nu: number}[];
  patches: Patch[];
  pressure_Pa: number;
  modeling_notes: string[];
  checks: Check[];
  sources: Source[];
}
export interface PaperComparison {
  case: string; table: number; K0: number; J0: number;
  parameter: "w_bar" | "sigma_x_bar" | "tau_xy_bar" | "tau_xz_bar";
  reference: number; computed: number; absolute_error: number; error_pct: number; passed: boolean;
}
export interface PaperReport {
  comparisons: PaperComparison[]; tolerance_pct: number; passed_cases: string[]; failed_cases: string[];
  mean_error_pct: number; worst: PaperComparison;
}
export interface H2Refinement {
  meshes: { mesh: number; w_bar: number; sigma_x_bar: number }[];
  stress_reference: number;
  observed_order: number | null;
  stress_limit_estimate: number | null;
}
export type Benchmark = {
  computed: Record<string, number>;
  reference: Record<string, number>;
};
export const api = {
  h2Refinement: () => request<H2Refinement>("validation/h2-refinement"),
  catalogue: () => request<{categories: string[]; cbr: number[]; traffic_msa: number[]}>("irc/flexible/catalogue-options"),
  elastic: (body: ElasticRequest) => request<ElasticResult>("irc/flexible/layered-elastic", body),
  solve: (c: Config) => request<Result>("solve", c),
  sweep: async (c: Config, loads: Vehicle[]) => {
    const { results, w_m, coordinates, elements } = await request<{
      results: Omit<Result, "field">[]; w_m: number[][]; coordinates: Field["coordinates"]; elements: number[][];
    }>("solve-sweep", { base_config: c, load_cases: loads });
    return results.map((row, i) => ({ ...row, field: { coordinates, elements, w_m: w_m[i] } }));
  },
  options: () => request<Option[]>("irc/options"),
  climateOptions: () => request<ClimateOptions>("irc/climate-options"),
  climateTemperature: (zone: string, thickness_m: number, period: string, interpolate: boolean) =>
    request<{ delta_T_K: number; notes: string[]; source: Source }>("irc/climate-temperature", { zone, thickness_m, period, interpolate }),
  preview: (v: Placement) => request<Preview>("irc/preview-loads", v),
  check: (v: Placement) => request<Check[]>("irc/check", v),
  prepare: (mode: "rigid" | "flexible", body: unknown) =>
    request<{ config: Config; modeling_notes: string[]; sources: Source[]; details: unknown }>("irc/" + mode, body),
  compliance: (kind: string, args: unknown) => request<{ checks: Check[]; options: Record<string, number>[]; sources: Source[] }>("irc/compliance", { kind, arguments: args }),
  benchmarkSuite: (tolerance: number) => request<PaperReport>("validation/suite", { tolerance_pct: tolerance }),
  benchmark: (thermal: boolean) =>
    request<Benchmark>("validation?hygrothermal=" + thermal),
};
export const fmt = (value: number | null | undefined) =>
  value == null
    ? "—"
    : value === 0
      ? "0"
      : Math.abs(value) < 0.001 || Math.abs(value) >= 1e5
        ? value.toExponential(3)
        : Number(value.toPrecision(5)).toString();
