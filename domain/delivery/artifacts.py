"""
Core delivery artifacts and their structured body contracts.

Bodies are JSON-serializable dicts. Agents draft them; humans edit and approve.
"""

from __future__ import annotations

from typing import Any, Literal

ArtifactType = Literal[
    "discovery_brief",
    "control_risk_note",
    "scope_package",
    "value_contract",
    "test_acceptance",
    "retro_pattern",
]

ARTIFACT_TYPES: tuple[ArtifactType, ...] = (
    "discovery_brief",
    "control_risk_note",
    "scope_package",
    "value_contract",
    "test_acceptance",
    "retro_pattern",
)

ARTIFACT_LABELS: dict[ArtifactType, str] = {
    "discovery_brief": "Discovery Brief",
    "control_risk_note": "Control & Risk Note",
    "scope_package": "Scope Package",
    "value_contract": "Value Contract",
    "test_acceptance": "Test / Acceptance Scaffold",
    "retro_pattern": "Retro / Pattern Extraction",
}


def empty_body_for(artifact_type: ArtifactType) -> dict[str, Any]:
    """Canonical empty structured body for each artifact type."""
    if artifact_type == "discovery_brief":
        return {
            "client": "",
            "problem_statement": "",
            "stakeholders": [],
            "systems_in_play": [],
            "data_domains": [],
            "constraints": [],
            "success_signals": [],
            "open_questions": [],
        }
    if artifact_type == "control_risk_note":
        return {
            "materiality": {"threshold": "", "rationale": ""},
            "data_sensitivity": "internal",  # public | internal | confidential | restricted
            "human_gates": [],
            "audit_trail_requirements": [],
            "residual_risks": [],
            "control_owner": "",
            "sign_off_roles": ["dm", "fde_lead"],
        }
    if artifact_type == "scope_package":
        return {
            "in_scope": {"fields": [], "systems": [], "workflows": []},
            "out_of_scope": [],
            "acceptance_criteria": [],
            "assumptions": [],
            "dependencies": [],
            "exclusions": [],
        }
    if artifact_type == "value_contract":
        return {
            "baseline_metric": {"name": "", "value": None, "unit": "", "as_of": ""},
            "target_metric": {"name": "", "value": None, "unit": ""},
            "measurement_method": "",
            "instrumentation": [],
            "reporting_cadence": "",
            "attribution_notes": "",
        }
    if artifact_type == "test_acceptance":
        return {
            "test_cases": [],
            "acceptance_checklist": [],
            "evidence_required": [],
            "rollback_plan": "",
            "go_live_gates": [],
        }
    if artifact_type == "retro_pattern":
        return {
            "what_worked": [],
            "what_failed": [],
            "reusable_pattern": {
                "name": "",
                "summary": "",
                "applicable_when": [],
                "anti_patterns": [],
                "kit_refs": [],
            },
            "metrics_realized": [],
            "follow_ups": [],
        }
    raise ValueError(f"unknown artifact type: {artifact_type}")


def validate_body_shape(artifact_type: ArtifactType, body: dict[str, Any]) -> list[str]:
    """
    Light structural validation — missing top-level keys only.
    Returns a list of issues (empty = ok). Does not invent content.
    """
    expected = empty_body_for(artifact_type)
    issues: list[str] = []
    for key in expected:
        if key not in body:
            issues.append(f"missing key: {key}")
    return issues
