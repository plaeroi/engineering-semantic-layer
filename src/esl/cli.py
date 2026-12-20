"""Command-line interface for Engineering Semantic Layer (ESL)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from esl.adapters.sdk import default_adapter_registry
from esl.catalog.operations import get_operation_catalog
from esl.compatibility.engine import CompatibilityEngine
from esl.core.quantity import Quantity
from esl.core.quantity_kinds import list_quantity_kinds
from esl.datasets.contracts import EngineeringDataset
from esl.interchange.registry import default_schema_registry
from esl.materials.models import MaterialPropertySet
from esl.simulation.metadata import SimulationMetadata, validate_simulation_metadata
from esl.symbolic.buckingham_pi import compute_buckingham_pi
from esl.symbolic.dimensional_analyzer import DimensionedSymbol, SymbolicDimensionAnalyzer
from esl.validation.rules import ValidationProfile, validate
from esl.version import ESL_SCHEMA_VERSION, ESL_VERSION


def _print_output(data: Any, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2))
    elif isinstance(data, str):
        print(data)
    else:
        print(json.dumps(data, indent=2))


def _read_json_file(path_str: str) -> Any:
    return json.loads(Path(path_str).read_text(encoding="utf-8"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="esl", description="Engineering Semantic Layer CLI")
    parser.add_argument("--version", action="version", version=f"esl {ESL_VERSION}")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("info", help="Show ESL version and capability summary.")

    # quantities
    q_parser = sub.add_parser("quantities", help="Inspect registered quantity kinds.")
    q_sub = q_parser.add_subparsers(dest="subcommand")
    q_list = q_sub.add_parser("list", help="List quantity kinds.")
    q_list.add_argument("--domain", default=None, help="Filter by engineering domain.")

    # units
    u_parser = sub.add_parser("units", help="Unit conversion utilities.")
    u_sub = u_parser.add_subparsers(dest="subcommand")
    u_conv = u_sub.add_parser("convert", help="Convert a scalar value between units.")
    u_conv.add_argument("value", type=float)
    u_conv.add_argument("from_unit")
    u_conv.add_argument("to_unit")
    u_conv.add_argument("--kind", default=None)

    # validate
    v_parser = sub.add_parser("validate", help="Validate ESL JSON contracts.")
    v_sub = v_parser.add_subparsers(dest="subcommand")
    for target in ("quantity", "dataset", "material", "simulation"):
        vp = v_sub.add_parser(target, help=f"Validate a {target} JSON file.")
        vp.add_argument("file", help="Path to JSON file.")
        if target == "quantity":
            vp.add_argument("--profile", default="general", help="ValidationProfile name.")

    # compare
    c_parser = sub.add_parser("compare", help="Compare two ESL quantity JSON files.")
    c_parser.add_argument("left_file")
    c_parser.add_argument("right_file")

    # schema
    s_parser = sub.add_parser("schema", help="Inspect or export ESL JSON schemas.")
    s_sub = s_parser.add_subparsers(dest="subcommand")
    s_sub.add_parser("list", help="List registered schemas.")
    s_exp = s_sub.add_parser("export", help="Export a JSON schema to an explicit output path.")
    s_exp.add_argument("schema_id")
    s_exp.add_argument("schema_version")
    s_exp.add_argument("--output", required=True, help="Explicit output file path.")
    s_exp.add_argument("--force", action="store_true", help="Allow overwriting an existing file.")

    # adapter
    a_parser = sub.add_parser("adapter", help="Inspect registered adapters.")
    a_sub = a_parser.add_subparsers(dest="subcommand")
    a_sub.add_parser("list", help="List registered adapters.")

    # catalog
    cat_parser = sub.add_parser("catalog", help="Inspect scientific operation catalog.")
    cat_sub = cat_parser.add_subparsers(dest="subcommand")
    cat_sub.add_parser("list", help="List bounded scientific operations.")

    # dimensional
    d_parser = sub.add_parser("dimensional", help="Symbolic dimensional analysis and Buckingham Pi.")
    d_sub = d_parser.add_subparsers(dest="subcommand")
    d_ana = d_sub.add_parser("analyze", help="Validate dimensional balance of an equation.")
    d_ana.add_argument("equation")
    d_ana.add_argument("--symbols-file", required=True, help="JSON mapping of symbols to dimensions.")
    d_pi = d_sub.add_parser("pi", help="Compute Buckingham Pi groups from a symbols JSON file.")
    d_pi.add_argument("--symbols-file", required=True, help="JSON list of DimensionedSymbol dicts.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if not args.command:
        parser.print_help()
        return 0

    try:
        if args.command == "info":
            payload = {
                "package": "engineering-semantic-layer",
                "version": ESL_VERSION,
                "quantity_schema_version": ESL_SCHEMA_VERSION,
                "quantity_kinds_count": len(list_quantity_kinds()),
                "schemas_count": len(default_schema_registry().list_schemas()),
                "adapters_count": len(default_adapter_registry().list_adapters()),
                "catalog_operations_count": len(get_operation_catalog()),
            }
            _print_output(payload, as_json=args.json)
            return 0

        if args.command == "quantities" and args.subcommand == "list":
            kinds = list_quantity_kinds(domain=args.domain)
            _print_output(list(kinds), as_json=args.json)
            return 0

        if args.command == "units" and args.subcommand == "convert":
            q = Quantity(args.value, args.from_unit, kind=args.kind).to(args.to_unit)
            _print_output(q.to_dict(), as_json=args.json)
            return 0

        if args.command == "validate":
            raw = _read_json_file(args.file)
            if args.subcommand == "quantity":
                q = Quantity.from_dict(raw)
                rep = validate(q, profile=ValidationProfile(args.profile))
                _print_output(rep.model_dump(mode="json"), as_json=args.json)
                return 0 if rep.is_valid else 1
            if args.subcommand == "material":
                mat = MaterialPropertySet.model_validate(raw)
                rep = mat.validate_consistency()
                _print_output(rep.model_dump(mode="json"), as_json=args.json)
                return 0 if rep.is_valid else 1
            if args.subcommand == "simulation":
                sim = SimulationMetadata.model_validate(raw)
                srep = validate_simulation_metadata(sim)
                _print_output(srep.model_dump(mode="json"), as_json=args.json)
                return 0 if srep.is_consistent else 1
            if args.subcommand == "dataset":
                ds = EngineeringDataset.model_validate(raw)
                _print_output({"valid": True, "dataset_id": ds.dataset_id}, as_json=args.json)
                return 0

        if args.command == "compare":
            left = Quantity.from_dict(_read_json_file(args.left_file))
            right = Quantity.from_dict(_read_json_file(args.right_file))
            creport = CompatibilityEngine().compare_quantities(left, right)
            _print_output(creport.model_dump(mode="json"), as_json=args.json)
            return 0 if creport.is_compatible else 1

        if args.command == "schema":
            reg = default_schema_registry()
            if args.subcommand == "list":
                _print_output(
                    [{"schema_id": sid, "version": ver} for sid, ver in reg.list_schemas()],
                    as_json=args.json,
                )
                return 0
            if args.subcommand == "export":
                out_path = Path(args.output)
                if out_path.exists() and not args.force:
                    print(
                        f"Refusing to overwrite existing file '{out_path}' without --force.",
                        file=sys.stderr,
                    )
                    return 1
                schema_dict = reg.export_json_schema(args.schema_id, args.schema_version)
                out_path.write_text(json.dumps(schema_dict, indent=2) + "\n", encoding="utf-8")
                _print_output({"exported": str(out_path)}, as_json=args.json)
                return 0

        if args.command == "adapter" and args.subcommand == "list":
            manifests = [m.model_dump(mode="json") for m in default_adapter_registry().list_adapters()]
            _print_output(manifests, as_json=args.json)
            return 0

        if args.command == "catalog" and args.subcommand == "list":
            ops = [op.model_dump(mode="json") for op in get_operation_catalog()]
            _print_output(ops, as_json=args.json)
            return 0

        if args.command == "dimensional":
            raw_syms = _read_json_file(args.symbols_file)
            if args.subcommand == "analyze":
                syms = {k: DimensionedSymbol.model_validate(v) for k, v in raw_syms.items()}
                erep = SymbolicDimensionAnalyzer().validate_equation(args.equation, syms)
                _print_output(erep.model_dump(mode="json"), as_json=args.json)
                return 0 if erep.is_dimensionally_consistent else 1
            if args.subcommand == "pi":
                sym_list = [DimensionedSymbol.model_validate(v) for v in raw_syms]
                prep = compute_buckingham_pi(sym_list)
                _print_output(prep.model_dump(mode="json"), as_json=args.json)
                return 0

    except Exception as exc:
        _print_output({"error": str(exc)}, as_json=args.json)
        return 1

    parser.print_help()
    return 2
