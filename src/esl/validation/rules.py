"""Configurable validation profiles and rule-based physical constraint engine."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Any, Protocol

from esl.core.diagnostics import (
    PhysicalConstraintError,
    Severity,
    ValidationIssue,
    ValidationOutcome,
    ValidationReport,
)
from esl.core.quantity import Quantity


class ValidationProfile(StrEnum):
    """Supported physical validation profiles."""

    GENERAL = "general"
    AEROSPACE = "aerospace"
    FLUID_MECHANICS = "fluid_mechanics"
    THERMODYNAMICS = "thermodynamics"
    LINEAR_ISOTROPIC_ELASTICITY = "linear_isotropic_elasticity"
    EXPERIMENTAL_MEASUREMENTS = "experimental_measurements"


class PhysicalConstraint(Protocol):
    """Protocol for domain-scoped physical validation rules."""

    @property
    def rule_id(self) -> str: ...

    @property
    def assumptions(self) -> tuple[str, ...]: ...

    @property
    def limitations(self) -> tuple[str, ...]: ...

    def applies_to(self, quantity: Quantity) -> bool:
        """Return True if this rule applies to `quantity`."""
        ...

    def check(self, quantity: Quantity) -> ValidationIssue | None:
        """Return a ValidationIssue if violated, or None if satisfied."""
        ...


class ContextualConstraint(Protocol):
    """Extended protocol for profile- and context-aware physical validation rules."""

    @property
    def rule_id(self) -> str: ...

    @property
    def profiles(self) -> tuple[ValidationProfile, ...]: ...

    @property
    def applicable_kinds(self) -> tuple[str, ...]: ...

    @property
    def required_context(self) -> tuple[str, ...]: ...

    @property
    def assumptions(self) -> tuple[str, ...]: ...

    @property
    def limitations(self) -> tuple[str, ...]: ...

    def evaluate(
        self,
        quantity: Quantity,
        *,
        profile: ValidationProfile,
        context: Mapping[str, Any],
    ) -> tuple[ValidationOutcome, ValidationIssue | None]:
        """Evaluate rule and return (ValidationOutcome, optional ValidationIssue)."""
        ...


_DEFAULT_RULES: list[PhysicalConstraint] = []
_PROFILE_RULES: list[ContextualConstraint] = []


def register_rule(rule: PhysicalConstraint) -> None:
    """Register a physical constraint rule in the default validator registry."""
    if any(existing.rule_id == rule.rule_id for existing in _DEFAULT_RULES):
        return
    _DEFAULT_RULES.append(rule)


def register_profile_rule(rule: ContextualConstraint) -> None:
    """Register a profile- and context-aware physical constraint rule."""
    if any(existing.rule_id == rule.rule_id for existing in _PROFILE_RULES):
        return
    _PROFILE_RULES.append(rule)


def get_default_rules() -> tuple[PhysicalConstraint, ...]:
    """Return all registered default physical constraint rules."""
    import esl.validation.builtin_rules  # noqa: F401  Ensure built-ins are registered

    return tuple(_DEFAULT_RULES)


def get_profile_rules(profile: ValidationProfile) -> tuple[ContextualConstraint, ...]:
    """Return all contextual rules active for `profile`."""
    import esl.validation.builtin_rules  # noqa: F401

    return tuple(rule for rule in _PROFILE_RULES if profile in rule.profiles)


def validate(
    quantity: Quantity,
    *,
    rules: Sequence[PhysicalConstraint] | None = None,
    profile: ValidationProfile = ValidationProfile.GENERAL,
    context: Mapping[str, Any] | None = None,
    raise_on_error: bool = False,
) -> ValidationReport:
    """Validate `quantity` against applicable physical constraint rules and profile."""
    if rules is not None:
        issues: list[ValidationIssue] = []
        for rule in rules:
            if rule.applies_to(quantity):
                issue = rule.check(quantity)
                if issue is not None:
                    issues.append(issue)
        has_error = any(issue.severity == Severity.ERROR for issue in issues)
        outcome = ValidationOutcome.FAIL if has_error else ValidationOutcome.PASS
        report = ValidationReport(
            is_valid=not has_error,
            outcome=outcome,
            profile=profile.value,
            issues=tuple(issues),
        )
    else:
        ctx = dict(context) if context is not None else {}
        issues = []
        outcomes: list[ValidationOutcome] = []

        for rule in get_default_rules():
            if rule.applies_to(quantity):
                issue = rule.check(quantity)
                if issue is not None:
                    issues.append(issue)
                    outcomes.append(ValidationOutcome.FAIL)
                else:
                    outcomes.append(ValidationOutcome.PASS)

        for prule in get_profile_rules(profile):
            if quantity.quantity_kind in prule.applicable_kinds:
                p_outcome, p_issue = prule.evaluate(quantity, profile=profile, context=ctx)
                outcomes.append(p_outcome)
                if p_issue is not None:
                    issues.append(p_issue)

        has_error = any(issue.severity == Severity.ERROR for issue in issues)
        if has_error or ValidationOutcome.FAIL in outcomes:
            overall = ValidationOutcome.FAIL
            is_valid = False
        elif ValidationOutcome.INSUFFICIENT_CONTEXT in outcomes:
            overall = ValidationOutcome.INSUFFICIENT_CONTEXT
            is_valid = False
        elif ValidationOutcome.PASS in outcomes:
            overall = ValidationOutcome.PASS
            is_valid = True
        else:
            overall = ValidationOutcome.NOT_APPLICABLE
            is_valid = True

        # Deterministic issue ordering by (severity, code)
        sorted_issues = tuple(sorted(issues, key=lambda item: (item.severity.value, item.code)))
        report = ValidationReport(
            is_valid=is_valid,
            outcome=overall,
            profile=profile.value,
            issues=sorted_issues,
        )

    if not report.is_valid and raise_on_error:
        error_issues = [i for i in report.issues if i.severity == Severity.ERROR]
        target = error_issues[0] if error_issues else report.issues[0]
        raise PhysicalConstraintError(target.message, issue=target)

    return report
