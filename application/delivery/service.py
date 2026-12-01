"""
DeliveryService — engagement lifecycle, agent drafts, HITL edits/approvals, patterns.

Control rules:
- Agent drafts never auto-approve.
- Human edits create a new version (source=human_edit) and clear prior approvals.
- Finance-sensitive artifacts require dual sign-off (dm + fde_lead) before phase advance.
- Every mutation writes a delivery_audit_events row.
"""

from __future__ import annotations

from typing import Any

from application.delivery.drafting import artifact_title, draft_artifact
from domain.delivery.artifacts import ARTIFACT_TYPES, ArtifactType, validate_body_shape
from domain.delivery.lifecycle import (
    DRAFT_TRIGGERS,
    REQUIRED_APPROVALS,
    can_advance,
    next_phase,
    summarize_gate_status,
)
from infrastructure.persistence.connection import _database_url, get_connection
from infrastructure.persistence.delivery_repository import DeliveryRepository


def _driver() -> str:
    return "postgres" if _database_url().startswith(("postgres://", "postgresql://")) else "sqlite"


class DeliveryService:
    def _repo(self, conn: Any) -> DeliveryRepository:
        return DeliveryRepository(conn, driver=_driver())

    # ── Engagements ──────────────────────────────────────────────

    def create_engagement(
        self,
        *,
        title: str,
        client_name: str,
        dm_name: str,
        fde_lead_name: str,
        summary: str = "",
        context: dict[str, Any] | None = None,
        auto_start_discovery: bool = True,
    ) -> dict[str, Any]:
        with get_connection() as conn:
            repo = self._repo(conn)
            eng = repo.create_engagement(
                title=title,
                client_name=client_name,
                dm_name=dm_name,
                fde_lead_name=fde_lead_name,
                summary=summary,
                context=context,
            )
            repo.record_event(
                engagement_id=eng["id"],
                event_type="engagement_created",
                actor_role="system",
                detail={"title": title, "client_name": client_name},
            )
            if auto_start_discovery:
                eng = self._advance_unlocked(repo, eng, to_phase="discovery")
                self._auto_draft_for_phase(repo, eng, "discovery")
            return self._engagement_bundle(repo, eng["id"])

    def list_engagements(self, *, limit: int = 50, status: str | None = None) -> list[dict[str, Any]]:
        with get_connection() as conn:
            repo = self._repo(conn)
            return repo.list_engagements(limit=limit, status=status)

    def get_engagement(self, engagement_id: str) -> dict[str, Any]:
        with get_connection() as conn:
            repo = self._repo(conn)
            bundle = self._engagement_bundle(repo, engagement_id)
            if not bundle:
                raise ValueError("engagement not found")
            return bundle

    def update_engagement(
        self,
        engagement_id: str,
        *,
        summary: str | None = None,
        context: dict[str, Any] | None = None,
        actor_name: str = "operator",
    ) -> dict[str, Any]:
        with get_connection() as conn:
            repo = self._repo(conn)
            eng = repo.update_engagement_context(
                engagement_id, summary=summary, context=context
            )
            if not eng:
                raise ValueError("engagement not found")
            repo.record_event(
                engagement_id=engagement_id,
                event_type="engagement_updated",
                actor_role="human",
                actor_name=actor_name,
                detail={"summary": summary is not None, "context": context is not None},
            )
            return self._engagement_bundle(repo, engagement_id)

    def advance_engagement(
        self,
        engagement_id: str,
        *,
        actor_role: str = "dm",
        actor_name: str = "operator",
    ) -> dict[str, Any]:
        with get_connection() as conn:
            repo = self._repo(conn)
            eng = repo.get_engagement(engagement_id)
            if not eng:
                raise ValueError("engagement not found")

            approved, approvals_by_type = self._approval_maps(repo, engagement_id)
            ok, blockers = can_advance(
                eng["phase"],
                approved_artifact_types=approved,
                approvals_by_type=approvals_by_type,
            )
            if not ok:
                raise PermissionError("; ".join(blockers))

            nxt = next_phase(eng["phase"])
            if not nxt:
                raise PermissionError("no further phase")

            status = "closed" if nxt == "closed" else None
            repo.update_engagement_phase(engagement_id, nxt, status=status)
            repo.record_event(
                engagement_id=engagement_id,
                event_type="phase_advanced",
                actor_role=actor_role,
                actor_name=actor_name,
                detail={"from": eng["phase"], "to": nxt},
            )
            eng = repo.get_engagement(engagement_id)
            assert eng is not None
            drafted = self._auto_draft_for_phase(repo, eng, nxt)
            bundle = self._engagement_bundle(repo, engagement_id)
            bundle["auto_drafted"] = drafted
            return bundle

    def _advance_unlocked(
        self, repo: DeliveryRepository, eng: dict[str, Any], *, to_phase: str
    ) -> dict[str, Any]:
        repo.update_engagement_phase(eng["id"], to_phase)
        repo.record_event(
            engagement_id=eng["id"],
            event_type="phase_advanced",
            detail={"from": eng["phase"], "to": to_phase, "bootstrapped": True},
        )
        updated = repo.get_engagement(eng["id"])
        assert updated is not None
        return updated

    # ── Artifacts / drafting ─────────────────────────────────────

    def draft_artifact(
        self,
        engagement_id: str,
        artifact_type: ArtifactType,
        *,
        extra_notes: str = "",
        actor_name: str = "system",
        prefer_llm: bool = True,
        force_redraft: bool = False,
    ) -> dict[str, Any]:
        if artifact_type not in ARTIFACT_TYPES:
            raise ValueError(f"unknown artifact type: {artifact_type}")

        with get_connection() as conn:
            repo = self._repo(conn)
            eng = repo.get_engagement(engagement_id)
            if not eng:
                raise ValueError("engagement not found")

            existing = repo.get_artifact_by_type(engagement_id, artifact_type)
            if existing and existing["status"] == "approved" and not force_redraft:
                raise PermissionError(
                    "artifact already approved; set force_redraft to create a new draft version"
                )

            prior = repo.list_artifacts(engagement_id)
            tags = list((eng.get("context") or {}).get("tags") or [])
            kits = repo.search_kits_for_grounding(tags=tags or None, limit=5)

            body, source = draft_artifact(
                artifact_type,
                engagement=eng,
                prior_artifacts=prior,
                pattern_kits=kits,
                extra_notes=extra_notes,
                prefer_llm=prefer_llm,
            )
            title = artifact_title(artifact_type, eng)

            if existing:
                art = repo.append_artifact_version(
                    existing["id"],
                    body=body,
                    source=source,
                    author_role="agent",
                    author_name=actor_name,
                    change_summary=f"agent redraft ({source})",
                    status="draft",
                )
            else:
                art = repo.create_artifact(
                    engagement_id=engagement_id,
                    artifact_type=artifact_type,
                    title=title,
                    body=body,
                    source=source,
                    author_role="agent",
                    author_name=actor_name,
                    change_summary=f"agent draft ({source})",
                )

            repo.record_event(
                engagement_id=engagement_id,
                artifact_id=art["id"],
                event_type="agent_draft",
                actor_role="agent",
                actor_name=actor_name,
                detail={
                    "artifact_type": artifact_type,
                    "source": source,
                    "version": art["current_version"],
                    "kit_ids": [k["id"] for k in kits],
                },
            )
            return art

    def _auto_draft_for_phase(
        self, repo: DeliveryRepository, eng: dict[str, Any], phase: str
    ) -> list[str]:
        drafted: list[str] = []
        for artifact_type in DRAFT_TRIGGERS.get(phase, ()):  # type: ignore[arg-type]
            existing = repo.get_artifact_by_type(eng["id"], artifact_type)
            if existing and existing["status"] in ("in_review", "approved"):
                continue
            # Call drafting inline with same connection/repo
            prior = repo.list_artifacts(eng["id"])
            tags = list((eng.get("context") or {}).get("tags") or [])
            kits = repo.search_kits_for_grounding(tags=tags or None, limit=5)
            body, source = draft_artifact(
                artifact_type,  # type: ignore[arg-type]
                engagement=eng,
                prior_artifacts=prior,
                pattern_kits=kits,
                prefer_llm=True,
            )
            title = artifact_title(artifact_type, eng)  # type: ignore[arg-type]
            if existing:
                art = repo.append_artifact_version(
                    existing["id"],
                    body=body,
                    source=source,
                    author_role="agent",
                    change_summary=f"phase trigger draft ({source})",
                    status="draft",
                )
            else:
                art = repo.create_artifact(
                    engagement_id=eng["id"],
                    artifact_type=artifact_type,
                    title=title,
                    body=body,
                    source=source,
                    author_role="agent",
                    change_summary=f"phase trigger draft ({source})",
                )
            repo.record_event(
                engagement_id=eng["id"],
                artifact_id=art["id"],
                event_type="agent_draft",
                actor_role="agent",
                detail={
                    "artifact_type": artifact_type,
                    "source": source,
                    "trigger": f"enter:{phase}",
                    "version": art["current_version"],
                },
            )
            drafted.append(artifact_type)
        return drafted

    def edit_artifact(
        self,
        artifact_id: str,
        *,
        body: dict[str, Any],
        actor_role: str,
        actor_name: str,
        change_summary: str = "human edit",
    ) -> dict[str, Any]:
        with get_connection() as conn:
            repo = self._repo(conn)
            art = repo.get_artifact(artifact_id)
            if not art:
                raise ValueError("artifact not found")
            issues = validate_body_shape(art["artifact_type"], body)
            if issues:
                raise ValueError(f"invalid body: {', '.join(issues)}")

            updated = repo.append_artifact_version(
                artifact_id,
                body=body,
                source="human_edit",
                author_role=actor_role,
                author_name=actor_name,
                change_summary=change_summary,
                status="draft",
            )
            repo.record_event(
                engagement_id=art["engagement_id"],
                artifact_id=artifact_id,
                event_type="human_edit",
                actor_role=actor_role,
                actor_name=actor_name,
                detail={
                    "from_version": art["current_version"],
                    "to_version": updated["current_version"],
                    "change_summary": change_summary,
                },
            )
            return updated

    def submit_for_review(
        self,
        artifact_id: str,
        *,
        actor_role: str,
        actor_name: str,
    ) -> dict[str, Any]:
        with get_connection() as conn:
            repo = self._repo(conn)
            art = repo.get_artifact(artifact_id)
            if not art:
                raise ValueError("artifact not found")
            if art["status"] == "approved":
                raise PermissionError("already approved")
            repo.set_artifact_status(artifact_id, "in_review")
            repo.record_event(
                engagement_id=art["engagement_id"],
                artifact_id=artifact_id,
                event_type="submitted_for_review",
                actor_role=actor_role,
                actor_name=actor_name,
                detail={"version": art["current_version"]},
            )
            return repo.get_artifact(artifact_id)  # type: ignore[return-value]

    def decide_artifact(
        self,
        artifact_id: str,
        *,
        role: str,
        actor_name: str,
        decision: str,
        comment: str = "",
    ) -> dict[str, Any]:
        if decision not in ("approve", "reject"):
            raise ValueError("decision must be approve or reject")
        if role not in ("dm", "fde_lead"):
            raise ValueError("role must be dm or fde_lead")

        with get_connection() as conn:
            repo = self._repo(conn)
            art = repo.get_artifact(artifact_id)
            if not art:
                raise ValueError("artifact not found")
            if art["status"] not in ("draft", "in_review"):
                raise PermissionError(f"cannot decide artifact in status={art['status']}")

            required = REQUIRED_APPROVALS.get(art["artifact_type"], ())
            if role not in required:
                raise PermissionError(
                    f"role {role} is not a required approver for {art['artifact_type']}"
                )

            version = int(art["current_version"])
            repo.upsert_approval(
                artifact_id=artifact_id,
                version=version,
                role=role,
                actor_name=actor_name,
                decision=decision,
                comment=comment,
            )
            repo.record_event(
                engagement_id=art["engagement_id"],
                artifact_id=artifact_id,
                event_type=f"approval_{decision}",
                actor_role=role,
                actor_name=actor_name,
                detail={"version": version, "comment": comment},
            )

            if decision == "reject":
                repo.set_artifact_status(artifact_id, "draft")
                return repo.get_artifact(artifact_id)  # type: ignore[return-value]

            # Approve path: promote when all required roles have approved this version.
            approvals = repo.list_approvals(artifact_id, version)
            approved_roles = {
                a["role"] for a in approvals if a["decision"] == "approve"
            }
            if set(required).issubset(approved_roles):
                repo.set_artifact_status(artifact_id, "approved")
                repo.record_event(
                    engagement_id=art["engagement_id"],
                    artifact_id=artifact_id,
                    event_type="artifact_approved",
                    actor_role="system",
                    detail={"version": version, "roles": sorted(approved_roles)},
                )

            return repo.get_artifact(artifact_id)  # type: ignore[return-value]

    def get_artifact(self, artifact_id: str) -> dict[str, Any]:
        with get_connection() as conn:
            art = self._repo(conn).get_artifact(artifact_id)
            if not art:
                raise ValueError("artifact not found")
            return art

    def list_artifact_versions(self, artifact_id: str) -> list[dict[str, Any]]:
        with get_connection() as conn:
            repo = self._repo(conn)
            art = repo.get_artifact(artifact_id)
            if not art:
                raise ValueError("artifact not found")
            return repo.list_artifact_versions(artifact_id)

    def list_audit(self, engagement_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        with get_connection() as conn:
            repo = self._repo(conn)
            if not repo.get_engagement(engagement_id):
                raise ValueError("engagement not found")
            return repo.list_events(engagement_id, limit=limit)

    # ── Pattern reuse ────────────────────────────────────────────

    def extract_pattern(
        self,
        engagement_id: str,
        *,
        actor_role: str = "fde_lead",
        actor_name: str = "operator",
        name: str | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        with get_connection() as conn:
            repo = self._repo(conn)
            eng = repo.get_engagement(engagement_id)
            if not eng:
                raise ValueError("engagement not found")

            retro = repo.get_artifact_by_type(engagement_id, "retro_pattern")
            if not retro or retro["status"] != "approved":
                raise PermissionError("approved retro_pattern required before kit extraction")

            body = retro.get("body") or {}
            pattern = body.get("reusable_pattern") or {}
            kit_name = name or pattern.get("name") or f"{eng['client_name']} pattern"
            kit_tags = tags or list((eng.get("context") or {}).get("tags") or ["ocfo", "delivery"])
            kit = repo.create_pattern_kit(
                engagement_id=engagement_id,
                name=kit_name,
                summary=pattern.get("summary") or eng.get("summary") or "",
                tags=kit_tags,
                applicable_when=list(pattern.get("applicable_when") or []),
                anti_patterns=list(pattern.get("anti_patterns") or []),
                kit_body={
                    "retro": body,
                    "engagement_summary": eng.get("summary"),
                    "client_name": eng.get("client_name"),
                    "source_phase": eng.get("phase"),
                },
                source_artifact_id=retro["id"],
            )
            repo.record_event(
                engagement_id=engagement_id,
                artifact_id=retro["id"],
                event_type="pattern_extracted",
                actor_role=actor_role,
                actor_name=actor_name,
                detail={"kit_id": kit["id"], "name": kit_name, "tags": kit_tags},
            )
            return kit

    def list_patterns(self, *, limit: int = 50, query: str | None = None) -> list[dict[str, Any]]:
        with get_connection() as conn:
            return self._repo(conn).list_pattern_kits(limit=limit, query=query)

    def get_pattern(self, kit_id: str) -> dict[str, Any]:
        with get_connection() as conn:
            kit = self._repo(conn).get_pattern_kit(kit_id)
            if not kit:
                raise ValueError("pattern kit not found")
            return kit

    # ── Bundling helpers ─────────────────────────────────────────

    def _approval_maps(
        self, repo: DeliveryRepository, engagement_id: str
    ) -> tuple[set[str], dict[str, set[str]]]:
        approved: set[str] = set()
        approvals_by_type: dict[str, set[str]] = {}
        for art in repo.list_artifacts(engagement_id):
            if art["status"] == "approved":
                approved.add(art["artifact_type"])
                roles = {
                    a["role"]
                    for a in art.get("approvals") or []
                    if a.get("decision") == "approve"
                }
                approvals_by_type[art["artifact_type"]] = roles
        return approved, approvals_by_type

    def _engagement_bundle(
        self, repo: DeliveryRepository, engagement_id: str
    ) -> dict[str, Any] | None:
        eng = repo.get_engagement(engagement_id)
        if not eng:
            return None
        artifacts = repo.list_artifacts(engagement_id)
        approved, approvals_by_type = self._approval_maps(repo, engagement_id)
        gate = summarize_gate_status(
            eng["phase"],
            approved_artifact_types=approved,
            approvals_by_type=approvals_by_type,
        )
        return {
            **eng,
            "artifacts": artifacts,
            "gate": gate,
        }
