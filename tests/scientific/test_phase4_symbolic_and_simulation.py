"""Phase 4 scientific tests: Cases G-I (Symbolic, Buckingham Pi, Simulation, ProvenanceGraph)."""

from __future__ import annotations

import pytest

from esl import (
    BoundaryCondition,
    BoundaryConditionCategory,
    CompatibilityEngine,
    CompatibilityStatus,
    ConvergenceMetadata,
    DimensionedSymbol,
    MeshMetadata,
    NumericalMethodMetadata,
    ProvenanceEdge,
    ProvenanceGraph,
    ProvenanceNode,
    Quantity,
    SimulationDomain,
    SimulationMetadata,
    SolverMetadata,
    SourceKind,
    SymbolicDimensionAnalyzer,
    UncertainQuantity,
    ValidationOutcome,
    compute_buckingham_pi,
    validate_simulation_metadata,
)
from esl.core.dimensions import (
    DENSITY,
    DIMENSIONLESS,
    DYNAMIC_VISCOSITY,
    FORCE,
    LENGTH,
    PRESSURE,
    VELOCITY,
)
from esl.schema.contracts import EngineeringQuantitySchema


def test_case_g_symbolic_dimensional_validation() -> None:
    """Case G: Lift, Reynolds, dynamic pressure, mismatch rejection, and unsafe AST rejection."""
    symbols = {
        "L": DimensionedSymbol.create("L", FORCE),
        "rho": DimensionedSymbol.create("rho", DENSITY),
        "V": DimensionedSymbol.create("V", VELOCITY),
        "S": DimensionedSymbol.create("S", LENGTH ** 2),
        "CL": DimensionedSymbol.create("CL", DIMENSIONLESS),
        "D": DimensionedSymbol.create("D", LENGTH),
        "mu": DimensionedSymbol.create("mu", DYNAMIC_VISCOSITY),
        "P": DimensionedSymbol.create("P", PRESSURE),
    }
    analyzer = SymbolicDimensionAnalyzer()

    rep_lift = analyzer.validate_equation("L = 0.5 * rho * V**2 * S * CL", symbols)
    assert rep_lift.is_dimensionally_consistent is True

    re_dim = analyzer.evaluate_dimension("rho * V * D / mu", symbols)
    assert re_dim.is_dimensionless is True

    q_dim = analyzer.evaluate_dimension("0.5 * rho * V**2", symbols)
    assert q_dim == PRESSURE

    rep_bad = analyzer.validate_equation("P + V", symbols)
    assert rep_bad.is_dimensionally_consistent is False

    rep_exp = analyzer.validate_equation("exp(D)", symbols)
    assert rep_exp.is_dimensionally_consistent is False

    # Unsafe AST / code execution rejected
    with pytest.raises(ValueError):
        analyzer.evaluate_dimension("__import__('os').system('echo hi')", symbols)


def test_case_h_buckingham_pi_theorem() -> None:
    """Case H: Exact rational dimensional rank, null-space dimension, and Pi dimensionlessness."""
    vars_re = [
        DimensionedSymbol.create("rho", DENSITY),
        DimensionedSymbol.create("V", VELOCITY),
        DimensionedSymbol.create("L", LENGTH),
        DimensionedSymbol.create("mu", DYNAMIC_VISCOSITY),
    ]
    report = compute_buckingham_pi(vars_re, repeating_variables=("rho", "V", "L"))
    assert report.dimensional_matrix_rank == 3
    assert report.null_space_dimension == 1
    assert len(report.pi_groups) == 1
    assert report.pi_groups[0].is_dimensionless is True
    # mu / (rho * V * L) or inverse -> all exponents magnitude 1
    exps = report.pi_groups[0].exponents
    assert abs(int(exps["rho"])) == 1
    assert abs(int(exps["V"])) == 1
    assert abs(int(exps["L"])) == 1
    assert abs(int(exps["mu"])) == 1

    # Invalid dependent repeating variables rejected
    with pytest.raises(ValueError):
        compute_buckingham_pi(
            [
                DimensionedSymbol.create("L1", LENGTH),
                DimensionedSymbol.create("L2", LENGTH),
                DimensionedSymbol.create("V", VELOCITY),
            ],
            repeating_variables=("L1", "L2"),
        )


def test_case_i_simulation_metadata_and_provenance_graph() -> None:
    """Case I: Simulation metadata validation, ProvenanceGraph acyclicity, and Compatibility."""
    sim_missing_dt = SimulationMetadata(
        simulation_id="cfd-transient-01",
        domain=SimulationDomain.CFD,
        solver=SolverMetadata(solver_name="OpenFOAM-like", solver_version="1.0", steady_state=False),
        mesh=MeshMetadata(spatial_dimension=3, cell_count=100_000, length_unit="m"),
        numerical_method=NumericalMethodMetadata(discretization_scheme="FVM 2nd-order"),
        boundary_conditions=(
            BoundaryCondition(
                bc_id="outlet",
                category=BoundaryConditionCategory.STATIC_PRESSURE,
                domain="fluid_mechanics",
                region_id="outlet",
                quantity=EngineeringQuantitySchema.from_quantity(
                    Quantity(101325.0, "Pa", kind="static_pressure")
                ),
            ),
        ),
        convergence=ConvergenceMetadata(
            residual_tolerance=1e-6, reported_converged=True, max_iterations=1000
        ),
    )
    rep = validate_simulation_metadata(sim_missing_dt)
    assert rep.is_consistent is False
    assert rep.outcome == ValidationOutcome.FAIL
    assert any(i.code == "simulation.convergence_claim_disclaimer" for i in rep.issues)

    # ProvenanceGraph DAG acyclicity
    pg = ProvenanceGraph()
    pg.add_node(ProvenanceNode(node_id="rho", label="Density", source_kind=SourceKind.MEASUREMENT))
    pg.add_node(ProvenanceNode(node_id="V", label="Velocity", source_kind=SourceKind.MEASUREMENT))
    pg.add_node(ProvenanceNode(node_id="q", label="Dynamic Pressure", source_kind=SourceKind.DERIVED))
    pg.add_edge(ProvenanceEdge(parent_id="rho", child_id="q", operation="dynamic_pressure"))
    pg.add_edge(ProvenanceEdge(parent_id="V", child_id="q", operation="dynamic_pressure"))
    assert set(pg.ancestors("q")) == {"rho", "V"}

    with pytest.raises(ValueError):
        pg.add_edge(ProvenanceEdge(parent_id="q", child_id="rho", operation="cycle"))

    # CompatibilityEngine.compare_uncertain_quantities
    u1 = UncertainQuantity.create(Quantity(10.0, "m", kind="length"), 0.1)
    u2 = UncertainQuantity.create(Quantity(10000.0, "mm", kind="length"), 100.0)
    compat = CompatibilityEngine().compare_uncertain_quantities(u1, u2)
    assert compat.status == CompatibilityStatus.CONVERSION_REQUIRED
