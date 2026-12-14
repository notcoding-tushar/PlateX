# PlateX

### Pavement analysis, wherever engineering happens.

**PlateX is a browser-based pavement analysis workbench for civil engineers, researchers and students.** It brings higher-order plate finite-element analysis, layered-elastic pavement modelling and IRC-oriented load preparation into one interactive workflow.

**[Launch the live app](https://aka-pavex.streamlit.app/)** | [How it works](#how-it-works) | [Run locally](#run-locally-from-the-development-workspace) | [Validation](#validation-and-engineering-scope)

![PlateX concept: pavement analysis from the office to the field](docs/images/platex-field-v2.svg)

*Concept illustration; not an application screenshot.*

## From the office to the construction site

An engineer on site can open PlateX in a phone browser, explore an idealised pavement section, adjust the available load and material inputs, and inspect the resulting response without carrying a laptop. This makes it easier to discuss scenarios alongside the work itself, then continue the engineering assessment in the office. The hosted app requires an internet connection; usability and performance depend on the device, connection and deployed version.

PlateX focuses on making sophisticated pavement modelling more accessible. It does not model an entire construction project or replace site investigation, code checks or professional judgement.

## What you can explore

| Capability | Purpose |
| --- | --- |
| **HOSNT12 finite plate** | Model a finite rectangular plate or bonded layered section using higher-order shear deformation theory and Q8 elements. |
| **Flexible pavement response** | Use a separate layered-elastic model for bonded isotropic layers over a semi-infinite subgrade. |
| **Loads and supports** | Explore pressure, rectangular and circular contact patches, moving load positions, boundary conditions and elastic foundations. |
| **Environmental effects** | Include specified thermal and moisture effects in the finite-plate model. |
| **IRC-oriented workflows** | Prepare selected pavement and bridge load cases and inspect supporting source notes. |
| **Results and validation** | Inspect displacement plots, stress and strain at supported query points, and benchmark comparisons; export response data and plots. |

The finite plate and layered-elastic engines represent different physical problems. Select the model appropriate to the question and review its assumptions.

## How it works

![PlateX analysis workflow](docs/images/analysis-workflow-v2.svg)

1. **Define the section:** enter geometry, material properties, layers and supports.
2. **Choose the analysis:** use a finite plate or the separate IRC:37 layered-elastic workflow.
3. **Apply loading:** define pressure or contact loads and, where relevant, environmental inputs.
4. **Inspect the response:** explore displacement and point results, check convergence and compare suitable benchmarks.

### Under the hood

- The finite-plate solver uses 8-node Q8 elements, 12 degrees of freedom per node and selective reduced integration. The implemented formulation is plane stress, with transverse normal deformation constrained.
- The layered-elastic engine treats a bonded stack above a semi-infinite half-space and evaluates responses under circular contacts. It is not the same model as the finite plate.
- The workbench uses Python, NumPy and SciPy for computation; FastAPI and React/TypeScript support the local web interface. A Streamlit entry point hosts the web workbench.

## Validation and engineering scope

### Comparison with IITPAVE

PlateX's layered-elastic engine produced results closely matching IITPAVE in a documented three-layer, single-wheel comparison. IITPAVE is a pavement analysis program included with [IRC:37-2018](https://law.resource.org/pub/in/bis/irc/irc.gov.in.037.2019.pdf) for analysing linear-elastic layered pavements.

For the same documented inputs, five selected stress, displacement and strain results differed from the printed IITPAVE values by approximately **0.105-0.156%**. This comparison applies to that case and those outputs; it does not establish identical results for every pavement or validate the separate HOSNT12 finite-plate model against IITPAVE. The development workspace contains the detailed benchmark and comparison reports.

PlateX also includes comparisons against published plate benchmark cases and tests for the numerical implementation.

Some cases remain outside selected tolerances, and independent thermal-only and rigid-slab benchmarks remain outstanding. Check units, inputs, mesh convergence and applicability to the problem; independently verify results before use in design or construction. The software is a research and engineering exploration tool and does not certify code compliance or replace a qualified engineer's review.

## Run locally from the development workspace

The source files described below are present in the development workspace but have not been published to this repository's default branch. These instructions apply once you have a copy of that workspace.

For the interactive Streamlit interface, use Python 3.10 or newer. Run these commands from the repository root on Windows.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Use **Plate solver** for interactive fields, stress planes, through-thickness response and moving contact sweeps. Use **IRC:37 layered elastic** for depth and transverse profiles, **IRC loads and slab** for contact and kerb checks, and **Validation** for Zidi comparisons and mesh refinement. Positive z and displacement point down. The surface is at −h/2. Stress extrema are sampled.

For the separate React development server, use Node.js 20.19+ or 22.12+ alongside Python.

From the repository root on Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "./backend[api]"
npm ci --prefix frontend
npm start
```

Open the URL printed by Vite, normally `http://127.0.0.1:5173`. The API documentation is normally at `http://127.0.0.1:8000/docs`. Press Ctrl+C to stop both servers. On macOS or Linux, create the environment with `python3 -m venv .venv` and use `.venv/bin/python` for the installation.

For more workspace details and platform-specific options, see `frontend/README.md` and `ARCHITECTURE.md` in the development workspace.

## Development workspace structure

| Path | Contents |
| --- | --- |
| `backend/hosnt12/` | FEA solver, materials, loads, post-processing and IRC adapters |
| `backend/api/` | FastAPI routes |
| `backend/tests/` | Solver, material, API and regression tests |
| `frontend/` | React and TypeScript workbench |
| `app.py`, `streamlit_workbench/` | Streamlit entry point and compiled workbench |
| `archive/` | Archived solver and reference material |

## Related browser-based tools

Web-based FEA is an active field. [Vibe-FEM](https://vibe-fem.com/) offers browser-based structural FEA, [EduBeam](https://www.edubeam.app/guide/introduction) focuses on beams, frames and trusses, and [WebCAE](https://www.webcae.com/en) describes browser-based structural and multiphysics simulation. [OpenBrIM](https://openbrim.org/www/brim/assets/pdf/OpenBrIM%20Brochure%20Prestressed%20I%20Girder%20Bridge%202025-12.pdf) also describes mobile access to its FEA platform. PlateX's focus is its combination of higher-order finite plate analysis, layered-elastic pavement response and IRC-oriented workflows; no claim of being the first browser or mobile FEA tool is implied.

---

**[Open PlateX](https://aka-pavex.streamlit.app/)**
