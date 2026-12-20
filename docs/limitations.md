# Explicit Scope & Limitations (`v0.2.0`)

> **Important:** ESL is a scientific data-intelligence and validation library, **not** a certified engineering verification or safety-critical sign-off system.

## Implemented in `v0.6.0`
- All `v0.1.0`–`v0.5.0` capabilities.
- Optional local-first Engineering Studio (`esl-studio`) with loopback FastAPI backend and React/Three.js/KaTeX frontend (`studio/`).
- PEP 562 lazy loading in `esl.__init__` (`~29.8 ms` cold `import esl`).

## Explicitly Deferred / Scope Boundaries
- **Studio deployment:** Single-user local loopback workbench only; not a multi-tenant production web service.
- **Application integrations:** Generic interchange contracts only; no live Airfoil Studio, SolidWorks, FreeCAD, OpenFOAM, or ANSYS connectors are claimed.
- **Simulation solvers:** ESL validates metadata and computes analytical/Monte Carlo uncertainty for trusted predefined models; it does not run CFD/FEA solvers.
