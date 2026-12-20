"""Reusable application adapter SDK and generic/domain interchange adapters."""

from esl.adapters.domain_interchange import (
    AerodynamicPolarContract,
    AirfoilInterchangeAdapter,
    CADCAEInterchangeAdapter,
    CADCAEInterchangeContract,
    CFDInterchangeAdapter,
)
from esl.adapters.generic import (
    CSVDatasetAdapter,
    CSVDatasetColumn,
    JSONInterchangeAdapter,
    MissingValuePolicy,
    NumericalArrayField,
    NumericalDatasetAdapter,
)
from esl.adapters.sdk import (
    AdapterCapability,
    AdapterManifest,
    AdapterRegistry,
    AdapterResult,
    EngineeringAdapter,
    default_adapter_registry,
)

__all__ = [
    "AdapterCapability",
    "AdapterManifest",
    "AdapterRegistry",
    "AdapterResult",
    "AerodynamicPolarContract",
    "AirfoilInterchangeAdapter",
    "CADCAEInterchangeAdapter",
    "CADCAEInterchangeContract",
    "CFDInterchangeAdapter",
    "CSVDatasetAdapter",
    "CSVDatasetColumn",
    "EngineeringAdapter",
    "JSONInterchangeAdapter",
    "MissingValuePolicy",
    "NumericalArrayField",
    "NumericalDatasetAdapter",
    "default_adapter_registry",
]
