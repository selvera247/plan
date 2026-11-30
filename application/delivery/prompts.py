"""
System prompts and structured-output contracts for delivery artifact agents.

Grounding rules (finance / OCFO):
- Never invent client numbers, control thresholds, or acceptance criteria facts
  that are not present in engagement context or retrieved kits.
- Mark unknowns explicitly under open_questions / residual_risks / assumptions.
- Every draft is provisional until DM + required FDE lead sign-off.
"""

from __future__ import annotations

from typing import Any

from domain.delivery.artifacts import ARTIFACT_LABELS, ArtifactType, empty_body_for

BASE_SYSTEM = """You are a control-aware drafting agent for an OCFO / finance AI delivery practice.
You draft structured engagement artifacts for a Deployment Manager (DM) and Forward Deployed Engineer (FDE) lead.

Hard rules:
1. Output ONLY valid JSON matching the provided schema keys — no markdown fences.
2. Do NOT invent financial figures, materiality thresholds, or production facts.
   If unknown, use empty strings / empty arrays and add an open question.
3. Prefer reuse of retrieved pattern kits when they clearly apply; cite kit names in notes fields.
4. Treat every draft as provisional. Humans must approve before client or production use.
5. Be specific, terse, and evidence-oriented — finance-appropriate tone.
"""

TYPE_INSTRUCTIONS: dict[ArtifactType, str] = {
    "discovery_brief": (
        "Draft a Discovery Brief: problem, stakeholders, systems, data domains, "
        "constraints, success signals, and open questions."
    ),
    "control_risk_note": (
        "Draft a Control & Risk Note: materiality, data sensitivity, human gates, "
        "audit trail requirements, residual risks, control owner, and sign-off roles. "
        "Always include dm and fde_lead in sign_off_roles for finance work."
    ),
    "scope_package": (
        "Draft a Scope Package: in-scope fields/systems/workflows, out-of-scope, "
        "acceptance criteria, assumptions, dependencies, exclusions."
    ),
    "value_contract": (
        "Draft a Value Contract: baseline metric, target, measurement method, "
        "instrumentation, reporting cadence, attribution notes. "
        "Leave metric values null if not evidenced in context."
    ),
    "test_acceptance": (
        "Draft a Test / Acceptance Scaffold: test cases, acceptance checklist, "
        "evidence required, rollback plan, go-live gates."
    ),
    "retro_pattern": (
        "Draft a Retro / Pattern Extraction: what worked, what failed, reusable "
        "pattern (name, summary, applicable_when, anti_patterns), metrics realized, follow-ups."
    ),
}


def build_draft_messages(
    artifact_type: ArtifactType,
    *,
    engagement: dict[str, Any],
    prior_artifacts: list[dict[str, Any]],
    pattern_kits: list[dict[str, Any]],
    extra_notes: str = "",
) -> list[dict[str, str]]:
    schema = empty_body_for(artifact_type)
    label = ARTIFACT_LABELS[artifact_type]
    kit_summaries = [
        {
            "name": k.get("name"),
            "summary": k.get("summary"),
            "applicable_when": k.get("applicable_when"),
            "anti_patterns": k.get("anti_patterns"),
            "tags": k.get("tags"),
        }
        for k in pattern_kits
    ]
    prior = [
        {
            "type": a.get("artifact_type"),
            "status": a.get("status"),
            "body": a.get("body"),
        }
        for a in prior_artifacts
    ]
    user = {
        "task": TYPE_INSTRUCTIONS[artifact_type],
        "artifact_label": label,
        "schema_keys": list(schema.keys()),
        "empty_schema": schema,
        "engagement": {
            "title": engagement.get("title"),
            "client_name": engagement.get("client_name"),
            "dm_name": engagement.get("dm_name"),
            "fde_lead_name": engagement.get("fde_lead_name"),
            "phase": engagement.get("phase"),
            "summary": engagement.get("summary"),
            "context": engagement.get("context"),
        },
        "prior_artifacts": prior,
        "retrieved_pattern_kits": kit_summaries,
        "extra_notes": extra_notes,
    }
    import json

    return [
        {"role": "system", "content": BASE_SYSTEM},
        {
            "role": "user",
            "content": json.dumps(user, indent=2, default=str),
        },
    ]


def system_prompt_for(artifact_type: ArtifactType) -> str:
    return f"{BASE_SYSTEM}\n\nFocus: {TYPE_INSTRUCTIONS[artifact_type]}"
