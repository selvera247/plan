"""
Artifact drafting agents — offline templates first, optional OpenAI structured JSON.

Grounding: engagement context + prior approved/in-flight artifacts + retrieved pattern kits.
"""

from __future__ import annotations

import json
import os
from copy import deepcopy
from typing import Any

from application.delivery.prompts import build_draft_messages
from domain.delivery.artifacts import (
    ARTIFACT_LABELS,
    ArtifactType,
    empty_body_for,
    validate_body_shape,
)


def _merge_known(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """Shallow-merge overlay onto base for known keys only."""
    out = deepcopy(base)
    for key, value in overlay.items():
        if key in out:
            out[key] = value
    return out


def draft_offline(
    artifact_type: ArtifactType,
    *,
    engagement: dict[str, Any],
    prior_artifacts: list[dict[str, Any]],
    pattern_kits: list[dict[str, Any]],
    extra_notes: str = "",
) -> dict[str, Any]:
    """
    Deterministic scaffold draft from engagement context — no LLM required.
    Suitable for CI and week-one MVP when OPENAI_API_KEY is absent.
    """
    body = empty_body_for(artifact_type)
    ctx = engagement.get("context") or {}
    client = engagement.get("client_name") or ""
    title = engagement.get("title") or ""
    summary = engagement.get("summary") or ""
    systems = list(ctx.get("systems") or [])
    domains = list(ctx.get("data_domains") or [])
    stakeholders = list(ctx.get("stakeholders") or [])
    kit_names = [k.get("name") for k in pattern_kits if k.get("name")]

    if artifact_type == "discovery_brief":
        body.update(
            {
                "client": client,
                "problem_statement": summary or f"Clarify delivery goals for {title}.",
                "stakeholders": stakeholders
                or [
                    {"name": engagement.get("dm_name"), "role": "DM"},
                    {"name": engagement.get("fde_lead_name"), "role": "FDE Lead"},
                ],
                "systems_in_play": systems,
                "data_domains": domains,
                "constraints": list(ctx.get("constraints") or []),
                "success_signals": list(ctx.get("success_signals") or []),
                "open_questions": list(ctx.get("open_questions") or [
                    "What is the materiality threshold for automated vs human review?",
                    "Which systems are source-of-truth for the in-scope fields?",
                ]),
            }
        )
    elif artifact_type == "control_risk_note":
        body.update(
            {
                "materiality": {
                    "threshold": ctx.get("materiality_threshold") or "",
                    "rationale": ctx.get("materiality_rationale")
                    or "Confirm with client control owner before automation.",
                },
                "data_sensitivity": ctx.get("data_sensitivity") or "confidential",
                "human_gates": list(
                    ctx.get("human_gates")
                    or [
                        "DM approves Discovery Brief before control drafting",
                        "DM + FDE lead dual-approve Control & Risk Note",
                        "No production write without Test/Acceptance sign-off",
                    ]
                ),
                "audit_trail_requirements": [
                    "Persist agent draft vs human edit versions",
                    "Record approver role, name, timestamp, and artifact version",
                    "Retain lineage of pattern kits used for grounding",
                ],
                "residual_risks": list(
                    ctx.get("residual_risks")
                    or ["Incomplete source mappings may cause false matches"]
                ),
                "control_owner": ctx.get("control_owner") or engagement.get("dm_name") or "",
                "sign_off_roles": ["dm", "fde_lead"],
            }
        )
    elif artifact_type == "scope_package":
        prior_discovery = _find_prior(prior_artifacts, "discovery_brief")
        systems_in = systems or (prior_discovery or {}).get("systems_in_play") or []
        body.update(
            {
                "in_scope": {
                    "fields": list(ctx.get("in_scope_fields") or []),
                    "systems": systems_in if isinstance(systems_in, list) else [],
                    "workflows": list(ctx.get("workflows") or []),
                },
                "out_of_scope": list(ctx.get("out_of_scope") or ["Production write-back without dual approval"]),
                "acceptance_criteria": list(
                    ctx.get("acceptance_criteria")
                    or [
                        "All in-scope fields reconcile within agreed tolerance",
                        "Human gates enforced in UI and API",
                        "Audit log shows agent draft and human edits separately",
                    ]
                ),
                "assumptions": list(ctx.get("assumptions") or []),
                "dependencies": list(ctx.get("dependencies") or []),
                "exclusions": list(ctx.get("exclusions") or []),
            }
        )
    elif artifact_type == "value_contract":
        metric = ctx.get("baseline_metric") or {}
        body.update(
            {
                "baseline_metric": {
                    "name": metric.get("name") or ctx.get("metric_name") or "",
                    "value": metric.get("value"),
                    "unit": metric.get("unit") or "",
                    "as_of": metric.get("as_of") or "",
                },
                "target_metric": {
                    "name": (ctx.get("target_metric") or {}).get("name")
                    or metric.get("name")
                    or ctx.get("metric_name")
                    or "",
                    "value": (ctx.get("target_metric") or {}).get("value"),
                    "unit": (ctx.get("target_metric") or {}).get("unit")
                    or metric.get("unit")
                    or "",
                },
                "measurement_method": ctx.get("measurement_method")
                or "Compare pre/post governed workflow run metrics with lineage.",
                "instrumentation": list(
                    ctx.get("instrumentation")
                    or ["workflow_runs lineage", "delivery_audit_events"]
                ),
                "reporting_cadence": ctx.get("reporting_cadence") or "weekly during build; at close",
                "attribution_notes": ctx.get("attribution_notes")
                or "Attribute only to changes with approved Value Contract.",
            }
        )
    elif artifact_type == "test_acceptance":
        scope = _find_prior(prior_artifacts, "scope_package") or {}
        criteria = list(scope.get("acceptance_criteria") or [])
        body.update(
            {
                "test_cases": [
                    {
                        "id": f"TC-{i+1:02d}",
                        "name": c if isinstance(c, str) else str(c),
                        "steps": ["Prepare fixtures", "Run workflow", "Compare evidence"],
                        "expected": "Pass with lineage present",
                    }
                    for i, c in enumerate(criteria[:5])
                ]
                or [
                    {
                        "id": "TC-01",
                        "name": "Happy-path reconcile with lineage",
                        "steps": ["Load sample sources", "Run reconcile", "Verify lineage"],
                        "expected": "matched_count present; lineage.workflow set",
                    }
                ],
                "acceptance_checklist": criteria
                or [
                    "DM + FDE lead approved Test/Acceptance",
                    "Rollback plan documented",
                ],
                "evidence_required": [
                    "Workflow run IDs",
                    "Approval records for control + scope + test artifacts",
                    "Screenshot or API dump of audit trail",
                ],
                "rollback_plan": ctx.get("rollback_plan")
                or "Disable agent draft triggers; revert to last approved artifact versions.",
                "go_live_gates": [
                    "control_risk_note approved",
                    "scope_package approved",
                    "test_acceptance approved",
                ],
            }
        )
    elif artifact_type == "retro_pattern":
        kit_hint = kit_names[0] if kit_names else f"{client or 'OCFO'} delivery pattern"
        body.update(
            {
                "what_worked": list(ctx.get("what_worked") or ["Dual human gates on control artifacts"]),
                "what_failed": list(ctx.get("what_failed") or []),
                "reusable_pattern": {
                    "name": ctx.get("pattern_name") or kit_hint,
                    "summary": summary
                    or "Control-aware DM–FDE loop with agent drafts and dual approval.",
                    "applicable_when": list(
                        ctx.get("applicable_when")
                        or ["Finance reconciliations with materiality gates"]
                    ),
                    "anti_patterns": list(
                        ctx.get("anti_patterns")
                        or ["Shipping agent drafts without human edit/approval"]
                    ),
                    "kit_refs": kit_names,
                },
                "metrics_realized": list(ctx.get("metrics_realized") or []),
                "follow_ups": list(ctx.get("follow_ups") or []),
            }
        )

    if extra_notes:
        # Park freeform notes without inventing structured facts.
        if "open_questions" in body and isinstance(body["open_questions"], list):
            body["open_questions"].append(f"Note from operator: {extra_notes}")
        elif "follow_ups" in body and isinstance(body["follow_ups"], list):
            body["follow_ups"].append(extra_notes)

    issues = validate_body_shape(artifact_type, body)
    if issues:
        raise RuntimeError(f"offline draft invalid: {issues}")
    return body


def _find_prior(artifacts: list[dict[str, Any]], artifact_type: str) -> dict[str, Any] | None:
    for a in artifacts:
        if a.get("artifact_type") == artifact_type:
            return a.get("body") or {}
    return None


def draft_with_openai(
    artifact_type: ArtifactType,
    *,
    engagement: dict[str, Any],
    prior_artifacts: list[dict[str, Any]],
    pattern_kits: list[dict[str, Any]],
    extra_notes: str = "",
) -> dict[str, Any]:
    """Optional LLM draft; falls back to offline on any failure."""
    api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not api_key or api_key.startswith("sk-..."):
        return draft_offline(
            artifact_type,
            engagement=engagement,
            prior_artifacts=prior_artifacts,
            pattern_kits=pattern_kits,
            extra_notes=extra_notes,
        )

    try:
        from openai import OpenAI
    except ImportError:
        return draft_offline(
            artifact_type,
            engagement=engagement,
            prior_artifacts=prior_artifacts,
            pattern_kits=pattern_kits,
            extra_notes=extra_notes,
        )

    messages = build_draft_messages(
        artifact_type,
        engagement=engagement,
        prior_artifacts=prior_artifacts,
        pattern_kits=pattern_kits,
        extra_notes=extra_notes,
    )
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    client = OpenAI(api_key=api_key)
    try:
        resp = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.2,
            response_format={"type": "json_object"},
        )
        raw = resp.choices[0].message.content or "{}"
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("non-object JSON")
        body = _merge_known(empty_body_for(artifact_type), parsed)
        issues = validate_body_shape(artifact_type, body)
        if issues:
            raise ValueError(f"schema issues: {issues}")
        return body
    except Exception:  # noqa: BLE001 — always fail closed to offline scaffold
        return draft_offline(
            artifact_type,
            engagement=engagement,
            prior_artifacts=prior_artifacts,
            pattern_kits=pattern_kits,
            extra_notes=extra_notes,
        )


def draft_artifact(
    artifact_type: ArtifactType,
    *,
    engagement: dict[str, Any],
    prior_artifacts: list[dict[str, Any]],
    pattern_kits: list[dict[str, Any]],
    extra_notes: str = "",
    prefer_llm: bool = True,
) -> tuple[dict[str, Any], str]:
    """
    Returns (body, source) where source is 'agent_llm' or 'agent_offline'.

    Auditability: offline scaffolds are labeled agent_offline. When an API key
    is present we attempt LLM drafting; if the result differs from the offline
    scaffold we label agent_llm, otherwise agent_offline (safe fallback).
    """
    offline = draft_offline(
        artifact_type,
        engagement=engagement,
        prior_artifacts=prior_artifacts,
        pattern_kits=pattern_kits,
        extra_notes=extra_notes,
    )
    if not prefer_llm:
        return offline, "agent_offline"

    api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not api_key or api_key.startswith("sk-..."):
        return offline, "agent_offline"

    body = draft_with_openai(
        artifact_type,
        engagement=engagement,
        prior_artifacts=prior_artifacts,
        pattern_kits=pattern_kits,
        extra_notes=extra_notes,
    )
    source = "agent_llm" if body != offline else "agent_offline"
    return body, source


def artifact_title(artifact_type: ArtifactType, engagement: dict[str, Any]) -> str:
    label = ARTIFACT_LABELS[artifact_type]
    client = engagement.get("client_name") or "Engagement"
    return f"{label} — {client}"
