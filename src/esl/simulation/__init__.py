"""Simulation metadata contracts and consistency validation."""

from esl.simulation.metadata import (
    ConvergenceMetadata,
    InitialConditionMetadata,
    MeshMetadata,
    NumericalMethodMetadata,
    SimulationDomain,
    SimulationMetadata,
    SimulationValidationReport,
    SolverMetadata,
    validate_simulation_metadata,
)

__all__ = [
    "ConvergenceMetadata",
    "InitialConditionMetadata",
    "MeshMetadata",
    "NumericalMethodMetadata",
    "SimulationDomain",
    "SimulationMetadata",
    "SimulationValidationReport",
    "SolverMetadata",
    "validate_simulation_metadata",
]
