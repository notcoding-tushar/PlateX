"""Deflection and one-sided ply stress recovery for a solved plate."""

import math

import numpy as np

from .constants import DOF, W
from .elements import b_matrices, element_geometry
from .loads import sinusoidal_field
from .materials import environmental_profile, layer_at_z, material_at_z
from .mesh import MeshData
from .schemas import AnalysisConfig, PointResult, QueryPoint


def find_elements_at(mesh: MeshData, xp: float, yp: float):
    """All elements containing the point (several when it lies on a shared edge or node)."""
    # Structured clockwise Q8 corners 7 and 3 bound each element.
    lo = mesh.coords[mesh.elements[:, 6]]
    hi = mesh.coords[mesh.elements[:, 2]]
    inside = (
        (lo[:, 0] - 1e-9 <= xp) & (xp <= hi[:, 0] + 1e-9) & (lo[:, 1] - 1e-9 <= yp) & (yp <= hi[:, 1] + 1e-9)
    )
    candidates = [(i, mesh.elements[i], mesh.coords[mesh.elements[i]]) for i in np.flatnonzero(inside)]
    if not candidates:
        raise ValueError(f"No element contains point {(xp, yp)}.")
    return candidates


def natural_coordinates(ce: np.ndarray, xp: float, yp: float) -> tuple[float, float]:
    xmin, xmax = ce[:, 0].min(), ce[:, 0].max()
    ymin, ymax = ce[:, 1].min(), ce[:, 1].max()
    xi = 2.0 * (xp - xmin) / (xmax - xmin) - 1.0
    eta = 2.0 * (yp - ymin) / (ymax - ymin) - 1.0
    return float(xi), float(eta)


def element_strains(ce: np.ndarray, ue: np.ndarray, xi: float, eta: float, zp: float):
    """In-plane/normal strains (4) and transverse shear strains (2) at (xi, eta, z) of one element."""
    N, dNx, dNy, _ = element_geometry(ce, xi, eta)
    Bb, Bs = b_matrices(N, dNx, dNy)
    gp = Bb @ ue
    strain4 = np.array(
        [
            gp[0] + zp * gp[4] + (zp**2) * gp[8] + (zp**3) * gp[12],
            gp[1] + zp * gp[5] + (zp**2) * gp[9] + (zp**3) * gp[13],
            gp[2] + zp * gp[6] + (zp**2) * gp[10],
            gp[3] + zp * gp[7] + (zp**2) * gp[11] + (zp**3) * gp[14],
        ],
        dtype=float,
    )
    sh = Bs @ ue
    shear_strain = np.array(
        [
            sh[0] + zp * sh[2] + (zp**2) * sh[4] + (zp**3) * sh[6],
            sh[1] + zp * sh[3] + (zp**2) * sh[5] + (zp**3) * sh[7],
        ],
        dtype=float,
    )
    return N, strain4, shear_strain


gauss_sp = 1.0 / math.sqrt(3.0)


def recovered_shear_strain(ce: np.ndarray, ue: np.ndarray, xi: float, eta: float, zp: float):
    """Transverse shear strain extrapolated (bilinear) from the 2x2 Gauss points, where the
    reduced-integrated shear field of the Q8 element is most accurate."""
    s, t = xi / gauss_sp, eta / gauss_sp
    out = np.zeros(2, dtype=float)
    for sx, sy in ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)):
        wgt = 0.25 * (1.0 + sx * s) * (1.0 + sy * t)
        out += wgt * element_strains(ce, ue, sx * gauss_sp, sy * gauss_sp, zp)[2]
    return out


def evaluate_point(
    config: AnalysisConfig, mesh: MeshData, layers, uf: np.ndarray, point: QueryPoint
) -> PointResult:
    xp, yp, zp = point.x_m, point.y_m, point.z_m
    if not (
        0 <= xp <= config.a and 0 <= yp <= config.b and abs(zp) <= config.h / 2 + max(1e-12, config.h * 1e-9)
    ):
        raise ValueError(f"Query point {point.label!r} lies outside the plate.")
    zp = min(config.h / 2, max(-config.h / 2, zp))
    layer = layer_at_z(layers, zp, point.layer_side) if layers else None
    Cb, Cs, alpha_vec, beta_vec = material_at_z(
        config.material_mode, config.E, config.nu, config.alpha, config.beta, layer
    )
    spatial = (
        1.0 if config.thermal_distribution == "uniform" else sinusoidal_field(xp, yp, config.a, config.b)
    )
    temp_pt = environmental_profile(zp, config.h, config.t_coeffs) * spatial
    moisture = config.moisture_distribution or config.thermal_distribution
    conc_pt = environmental_profile(zp, config.h, config.c_coeffs) * (
        1.0 if moisture == "uniform" else sinusoidal_field(xp, yp, config.a, config.b)
    )
    eps_env = alpha_vec * temp_pt + beta_vec * conc_pt

    cands = find_elements_at(mesh, xp, yp)
    w0_val = 0.0
    stress4 = np.zeros(4, dtype=float)
    shear2 = np.zeros(2, dtype=float)
    total = np.zeros(4)
    shear = np.zeros(2)
    for _, el, ce in cands:
        xi, eta = natural_coordinates(ce, xp, yp)
        ue = uf[(el[:, None] * DOF + np.arange(DOF)).reshape(-1)]
        N, strain4, _ = element_strains(ce, ue, xi, eta, zp)
        stress4 += Cb @ (strain4 - eps_env)
        recovered = recovered_shear_strain(ce, ue, xi, eta, zp)
        shear2 += Cs @ recovered
        total += strain4
        shear += recovered
        w0_val += float(N @ ue[W::DOF])
    nc = float(len(cands))
    return PointResult(
        label=point.label,
        layer_side=point.layer_side,
        eps_x=total[0] / nc,
        eps_y=total[1] / nc,
        gamma_xy=total[3] / nc,
        gamma_xz=shear[0] / nc,
        gamma_yz=shear[1] / nc,
        x_m=xp,
        y_m=yp,
        z_m=zp,
        w_m=w0_val / nc,
        sigma_x_pa=stress4[0] / nc,
        sigma_y_pa=stress4[1] / nc,
        tau_xy_pa=stress4[3] / nc,
        tau_xz_pa=shear2[0] / nc,
        tau_yz_pa=shear2[1] / nc,
    )


class PlateGrid:
    """Q8 corner, midside and centre samples on the uniform rectangular mesh.

    Keep separate element limits for extrema. Average shared samples only for
    display. Shear is always extrapolated from the four reduced Gauss points.
    """

    def __init__(self, config, mesh, layers, uf):
        self.config, self.layers = config, layers
        ce = mesh.coords[mesh.elements[0]]
        ue = uf.reshape(-1, DOF)[mesh.elements].reshape(len(mesh.elements), -1)
        gp = gauss_sp
        corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        shear = np.array([b_matrices(*element_geometry(ce, gp * i, gp * j)[:3])[1] for i, j in corners])
        normals, transverse, shapes = [], [], []
        for y in (-1, 0, 1):
            for x in (-1, 0, 1):
                shape, dx, dy, _ = element_geometry(ce, x, y)
                shapes.append(shape)
                normals.append(b_matrices(shape, dx, dy)[0])
                weights = [0.25 * (1 + i * x / gp) * (1 + j * y / gp) for i, j in corners]
                transverse.append(np.einsum("i,ijk->jk", weights, shear))
        self.b = np.einsum("eij,kj->eki", normals, ue)
        self.s = np.einsum("eij,kj->eki", transverse, ue)
        self.w = np.einsum("ij,kj->ik", shapes, ue[:, W::DOF])
        self.x = np.linspace(0, config.a, 2 * config.m + 1)
        self.y = np.linspace(0, config.b, 2 * config.n + 1)
        ey, ex = np.indices((config.n, config.m)).reshape(2, -1)
        dy, dx = np.indices((3, 3)).reshape(2, -1, 1)
        self.indices = (2 * ey + dy, 2 * ex + dx)
        self.count = np.zeros((len(self.y), len(self.x)))
        np.add.at(self.count, self.indices, 1)
        self.sine = np.sin(np.pi * self.y[self.indices[0]] / config.b) * np.sin(
            np.pi * self.x[self.indices[1]] / config.a
        )

    def average(self, values):
        grid = np.zeros_like(self.count)
        np.add.at(grid, self.indices, values)
        return grid / self.count

    def stresses(self, z, ply):
        c = self.config
        cb, cs, alpha, beta = material_at_z(c.material_mode, c.E, c.nu, c.alpha, c.beta, ply)
        b, s = self.b, self.s
        eps = b[..., :4] + z * b[..., 4:8] + z * z * b[..., 8:12]
        eps[..., [0, 1, 3]] += z**3 * b[..., 12:]
        for coeffs, expansion, dist in (
            (c.t_coeffs, alpha, c.thermal_distribution),
            (c.c_coeffs, beta, c.moisture_distribution or c.thermal_distribution),
        ):
            if coeffs:
                scale = 1 if dist == "uniform" else self.sine[..., None]
                eps -= environmental_profile(z, c.h, coeffs) * expansion * scale
        gamma = s[..., :2] + z * s[..., 2:4] + z * z * s[..., 4:6] + z**3 * s[..., 6:]
        normal = eps @ cb.T
        return normal[..., 0], normal[..., 1], normal[..., 3], (gamma @ cs.T)[..., 0]

    def plane(self, z, side="auto"):
        if abs(z) > self.config.h / 2 + max(1e-12, self.config.h * 1e-9):
            raise ValueError("The stress plane must lie within the section.")
        z = min(self.config.h / 2, max(-self.config.h / 2, z))
        ply = layer_at_z(self.layers, z, side) if self.layers else None
        sx, sy, xy, xz = map(self.average, self.stresses(z, ply))
        return {
            "sigma_x": sx,
            "sigma_y": sy,
            "tau_xy": xy,
            "tau_xz": xz,
            "principal_max": (sx + sy) / 2 + np.hypot((sx - sy) / 2, xy),
        }

    def extrema(self):
        sx_min, sx_max = math.inf, -math.inf
        xy_min = xz_min = math.inf
        xy_max = xz_max = -math.inf
        for ply in sorted(self.layers, key=lambda p: p.h_bottom) or [None]:
            lo, hi = (ply.h_bottom, ply.h_top) if ply else (-self.config.h / 2, self.config.h / 2)
            for z in (lo, (lo + hi) / 2, hi):
                sx, _, xy, xz = self.stresses(z, ply)
                sx_min, sx_max = min(sx_min, sx.min()), max(sx_max, sx.max())
                xy_min, xy_max = min(xy_min, xy.min()), max(xy_max, xy.max())
                xz_min, xz_max = min(xz_min, xz.min()), max(xz_max, xz.max())
        return {
            "min_sigma_x_pa": sx_min,
            "max_sigma_x_pa": sx_max,
            "max_tau_xy_pa": xy_max,
            "max_tau_xz_pa": xz_max,
            "max_abs_tau_xy_pa": max(-xy_min, xy_max),
            "max_abs_tau_xz_pa": max(-xz_min, xz_max),
            "max_bottom_sigma_x_pa": sx.max(),
        }


def sample_response(config, mesh, layers, uf, flexural_rigidity):
    a, b, h, q0 = config.a, config.b, config.h, config.q0
    stress_sample_locations = {
        "sigma_x": {"x_m": a / 2.0, "y_m": b / 2.0, "z_m": h / 2.0},
        "tau_xy": {"x_m": 0.0, "y_m": 0.0, "z_m": -h / 3.0},
        "tau_xz": {"x_m": 0.0, "y_m": b / 2.0, "z_m": 0.0},
    }
    center, corner, edge = [
        evaluate_point(config, mesh, layers, uf, QueryPoint(label=label, **position))
        for label, position in stress_sample_locations.items()
    ]
    w_center, sigma_x_pa = center.w_m, center.sigma_x_pa
    tau_xy_pa, tau_xz_pa = corner.tau_xy_pa, edge.tau_xz_pa
    if q0 > 0.0:
        w_bar = 100.0 * flexural_rigidity * w_center / (q0 * (a**4))
        sigma_x_bar = (h**2 / (q0 * (a**2))) * sigma_x_pa
        tau_xy_bar = (h / (q0 * a)) * tau_xy_pa
        tau_xz_bar = -(h / (q0 * a)) * tau_xz_pa
    else:
        w_bar = sigma_x_bar = tau_xy_bar = tau_xz_bar = None

    return {
        **PlateGrid(config, mesh, layers, uf).extrema(),
        "w_center_m": w_center,
        "max_abs_deflection_m": float(np.max(np.abs(uf[W::DOF]))),
        "min_deflection_m": float(np.min(uf[W::DOF])),
        "max_deflection_m": float(np.max(uf[W::DOF])),
        "sigma_x_pa": sigma_x_pa,
        "tau_xy_pa": tau_xy_pa,
        "tau_xz_pa": tau_xz_pa,
        "w_bar": w_bar,
        "sigma_x_bar": sigma_x_bar,
        "tau_xy_bar": tau_xy_bar,
        "tau_xz_bar": tau_xz_bar,
        "stress_sample_locations": stress_sample_locations,
        "point_results": [evaluate_point(config, mesh, layers, uf, p) for p in config.query_points],
    }
