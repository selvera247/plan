"""
Engagement phase machine and control-aware advancement rules.

Nothing advances past a gate without the required artifacts in *approved* status
and the required dual human sign-offs (DM + FDE lead) on control-bearing artifacts.
"""

from __future__ import annotations

from typing import Any, Literal

EngagementPhase = Literal[
    "intake",
    "discovery",
    "control_review",
    "scope_lock",
    "build",
    "testing",
    "value_capture",
    "closed",
]

ENGAGEMENT_PHASES: tuple[EngagementPhase, ...] = (
    "intake",
    "discovery",
    "control_review",
    "scope_lock",
    "build",
    "testing",
    "value_capture",
    "closed",
)

# Which artifact must be approved before leaving a phase (into the next).
PHASE_EXIT_ARTIFACTS: dict[EngagementPhase, tuple[str, ...]] = {
    "intake": (),
    "discovery": ("discovery_brief",),
    "control_review": ("control_risk_note",),
    "scope_lock": ("scope_package", "value_contract"),
    "build": (),
    "testing": ("test_acceptance",),
    "value_capture": ("retro_pattern",),
    "closed": (),
}

# Dual-control roles required for finance-sensitive artifacts.
REQUIRED_APPROVALS: dict[str, tuple[str, ...]] = {
    "discovery_brief": ("dm",),
    "control_risk_note": ("dm", "fde_lead"),
    "scope_package": ("dm", "fde_lead"),
    "value_contract": ("dm", "fde_lead"),
    "test_acceptance": ("dm", "fde_lead"),
    "retro_pattern": ("dm", "fde_lead"),
}

# Auto-draft triggers when entering a phase (or on explicit close).
DRAFT_TRIGGERS: dict[EngagementPhase, tuple[str, ...]] = {
    "discovery": ("discovery_brief",),
    "control_review": ("control_risk_note",),
    "scope_lock": ("scope_package", "value_contract"),
    "testing": ("test_acceptance",),
    "value_capture": ("retro_pattern",),
}


def next_phase(phase: EngagementPhase) -> EngagementPhase | None:
    try:
        idx = ENGAGEMENT_PHASES.index(phase)
    except ValueError:
        return None
    if idx >= len(ENGAGEMENT_PHASES) - 1:
        return None
    return ENGAGEMENT_PHASES[idx + 1]


def required_artifacts_for_phase(phase: EngagementPhase) -> tuple[str, ...]:
    return PHASE_EXIT_ARTIFACTS.get(phase, ())


def can_advance(
    phase: EngagementPhase,
    *,
    approved_artifact_types: set[str],
    approvals_by_type: dict[str, set[str]],
) -> tuple[bool, list[str]]:
    """
    Return (ok, blocking_reasons).

    approvals_by_type maps artifact_type -> set of roles that have approved
    the current version.
    """
    if phase == "closed":
        return False, ["engagement already closed"]

    blockers: list[str] = []
    for artifact_type in required_artifacts_for_phase(phase):
        if artifact_type not in approved_artifact_types:
            blockers.append(f"{artifact_type} must be approved")
            continue
        needed = set(REQUIRED_APPROVALS.get(artifact_type, ()))
        have = approvals_by_type.get(artifact_type, set())
        missing = needed - have
        if missing:
            blockers.append(
                f"{artifact_type} missing approvals: {', '.join(sorted(missing))}"
            )
    return (len(blockers) == 0), blockers


def summarize_gate_status(
    phase: EngagementPhase,
    *,
    approved_artifact_types: set[str],
    approvals_by_type: dict[str, set[str]],
) -> dict[str, Any]:
    ok, blockers = can_advance(
        phase,
        approved_artifact_types=approved_artifact_types,
        approvals_by_type=approvals_by_type,
    )
    return {
        "phase": phase,
        "next": next_phase(phase),
        "can_advance": ok,
        "blockers": blockers,
        "required_artifacts": list(required_artifacts_for_phase(phase)),
    }
