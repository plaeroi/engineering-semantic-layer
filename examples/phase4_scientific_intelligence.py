"""Phase 4 example: Uncertainty propagation, Monte Carlo, Symbolic Analysis, Buckingham Pi, Simulation."""

from __future__ import annotations

from esl import (
    CorrelationMatrix,
    DimensionedSymbol,
    DistributionSpecification,
    DistributionType,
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
    compute_buckingham_pi,
    propagate_first_order,
    propagate_monte_carlo,
    validate_simulation_metadata,
)
from esl.core.dimensions import DENSITY, DIMENSIONLESS, DYNAMIC_VISCOSITY, FORCE, LENGTH, VELOCITY


def main() -> None:
    # 1. Correlated first-order propagation: y = x1 + x2, u1=3, u2=4, rho=0.5
    inputs = {
        "x1": UncertainQuantity.create(Quantity(10.0, "m", kind="length"), 3.0),
        "x2": UncertainQuantity.create(Quantity(20.0, "m", kind="length"), 4.0),
    }
    cov = CorrelationMatrix(
        variable_names=("x1", "x2"), matrix=((1.0, 0.5), (0.5, 1.0))
    ).to_covariance_matrix((3.0, 4.0), ("m", "m"))
    res_corr = propagate_first_order(inputs, lambda m: m["x1"] + m["x2"], covariance=cov)
    print(f"Correlated sum std uncertainty: {res_corr.output.standard_uncertainty.value:.6f} m")

    # 2. Aerospace lift sensitivity
    lift_inputs = {
        "rho": UncertainQuantity.create(Quantity(1.225, "kg/m^3", kind="density"), 0.0),
        "V": UncertainQuantity.create(
            Quantity(50.0, "m/s", kind="flight_velocity"),
            2.0,
            distribution=DistributionSpecification(
                distribution_type=DistributionType.NORMAL, parameters={"mean": 50.0, "std": 2.0}, unit="m/s"
            ),
        ),
        "S": UncertainQuantity.create(Quantity(10.0, "m^2", kind="area"), 0.0),
        "CL": UncertainQuantity.create(Quantity(0.8, "dimensionless", kind="lift_coefficient"), 0.0),
    }
    lift_fo = propagate_first_order(
        lift_inputs,
        lambda m: 0.5 * m["rho"] * (m["V"] ** 2) * m["S"] * m["CL"],
        output_name="Lift",
    )
    print(
        f"Lift nominal={lift_fo.output.nominal.value} N, "
        f"u(Lift)={lift_fo.output.standard_uncertainty.value:.2f} N"
    )

    # 3. Monte Carlo propagation
    mc = propagate_monte_carlo(
        lift_inputs,
        lambda m: 0.5 * m["rho"] * (m["V"] ** 2) * m["S"] * m["CL"],
        num_samples=2000,
        seed=42,
    )
    print(f"Monte Carlo mean={mc.summary.mean:.2f} N, std={mc.summary.sample_std:.2f} N")

    # 4. Symbolic dimensional validation & Buckingham Pi
    analyzer = SymbolicDimensionAnalyzer()
    eq_rep = analyzer.validate_equation(
        "L = 0.5 * rho * V**2 * S * CL",
        {
            "L": DimensionedSymbol.create("L", FORCE),
            "rho": DimensionedSymbol.create("rho", DENSITY),
            "V": DimensionedSymbol.create("V", VELOCITY),
            "S": DimensionedSymbol.create("S", LENGTH ** 2),
            "CL": DimensionedSymbol.create("CL", DIMENSIONLESS),
        },
    )
    print(f"Lift equation dimensionally consistent: {eq_rep.is_dimensionally_consistent}")

    pi_rep = compute_buckingham_pi(
        [
            DimensionedSymbol.create("rho", DENSITY),
            DimensionedSymbol.create("V", VELOCITY),
            DimensionedSymbol.create("L", LENGTH),
            DimensionedSymbol.create("mu", DYNAMIC_VISCOSITY),
        ],
        repeating_variables=("rho", "V", "L"),
    )
    print(f"Buckingham Pi group: {pi_rep.pi_groups[0].expression}")

    # 5. Simulation metadata & ProvenanceGraph
    sim = SimulationMetadata(
        simulation_id="aero-steady-01",
        domain=SimulationDomain.CFD,
        solver=SolverMetadata(solver_name="SteadyFVM", solver_version="2.0", steady_state=True),
        mesh=MeshMetadata(spatial_dimension=3, cell_count=250_000, length_unit="m"),
        numerical_method=NumericalMethodMetadata(discretization_scheme="2nd-order upwind"),
        reference_frame="global",
    )
    print(f"Simulation metadata outcome: {validate_simulation_metadata(sim).outcome.value}")

    pg = ProvenanceGraph()
    pg.add_node(ProvenanceNode(node_id="V", label="Airspeed", source_kind=SourceKind.MEASUREMENT))
    pg.add_node(ProvenanceNode(node_id="L", label="Lift", source_kind=SourceKind.DERIVED))
    pg.add_edge(ProvenanceEdge(parent_id="V", child_id="L", operation="lift_equation"))
    print(f"Lift provenance ancestors: {pg.ancestors('L')}")


if __name__ == "__main__":
    main()
