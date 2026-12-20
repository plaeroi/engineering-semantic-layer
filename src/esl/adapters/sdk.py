"""Core Adapter SDK interfaces, manifests, and registry."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict

from esl.core.diagnostics import ValidationIssue
from esl.provenance.records import ProvenanceRecord


class AdapterCapability(StrEnum):
    """Explicit capabilities an EngineeringAdapter can declare."""

    IMPORT = "import"
    EXPORT = "export"
    VALIDATE = "validate"
    ASSESS_COMPATIBILITY = "assess_compatibility"
    TRANSFORM = "transform"


class AdapterManifest(BaseModel):
    """Self-describing metadata for an EngineeringAdapter."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    adapter_id: str
    application_name: str
    supported_versions: tuple[str, ...]
    supported_contracts: tuple[str, ...]
    import_formats: tuple[str, ...] = ()
    export_formats: tuple[str, ...] = ()
    capabilities: tuple[AdapterCapability, ...]
    assumptions: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    is_live_integration: bool = False


class AdapterResult(BaseModel):
    """Structured result returned by adapter import/export/validate operations."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    success: bool
    data: Any = None
    issues: tuple[ValidationIssue, ...] = ()
    provenance: ProvenanceRecord | None = None


class EngineeringAdapter(Protocol):
    """Protocol for ESL application and data-format adapters."""

    @property
    def manifest(self) -> AdapterManifest: ...

    def validate_data(self, data: Any) -> AdapterResult: ...


class AdapterRegistry:
    """Registry of EngineeringAdapter instances preventing duplicate adapter IDs."""

    def __init__(self) -> None:
        self._adapters: dict[str, EngineeringAdapter] = {}

    def register(self, adapter: EngineeringAdapter) -> None:
        aid = adapter.manifest.adapter_id
        if aid in self._adapters:
            raise ValueError(f"Duplicate adapter_id '{aid}' is already registered.")
        self._adapters[aid] = adapter

    def get(self, adapter_id: str) -> EngineeringAdapter:
        if adapter_id not in self._adapters:
            raise KeyError(f"Unknown adapter_id '{adapter_id}'.")
        return self._adapters[adapter_id]

    def list_adapters(self) -> tuple[AdapterManifest, ...]:
        return tuple(self._adapters[k].manifest for k in sorted(self._adapters))


def default_adapter_registry() -> AdapterRegistry:
    """Return an AdapterRegistry pre-populated with built-in ESL adapters."""
    from esl.adapters.domain_interchange import (
        AirfoilInterchangeAdapter,
        CADCAEInterchangeAdapter,
        CFDInterchangeAdapter,
    )
    from esl.adapters.generic import (
        CSVDatasetAdapter,
        JSONInterchangeAdapter,
        NumericalDatasetAdapter,
    )

    reg = AdapterRegistry()
    for adapter in (
        JSONInterchangeAdapter(),
        CSVDatasetAdapter(),
        NumericalDatasetAdapter(),
        AirfoilInterchangeAdapter(),
        CADCAEInterchangeAdapter(),
        CFDInterchangeAdapter(),
    ):
        reg.register(adapter)
    return reg
