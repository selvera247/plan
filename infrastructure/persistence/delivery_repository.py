"""Persistence for DM–FDE delivery engagements, artifacts, approvals, patterns."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return str(uuid.uuid4())


def _ph(driver: str) -> str:
    return "%s" if driver == "postgres" else "?"


def _loads(value: Any, default: Any = None) -> Any:
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return value


class DeliveryRepository:
    def __init__(self, conn: Any, *, driver: str = "sqlite") -> None:
        self.conn = conn
        self.driver = driver
        self.q = _ph(driver)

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
    ) -> dict[str, Any]:
        eid = _new_id()
        now = _utcnow()
        self.conn.execute(
            f"""
            INSERT INTO engagements (
                id, title, client_name, dm_name, fde_lead_name, phase, status,
                summary, context_json, created_at, updated_at
            ) VALUES (
                {self.q}, {self.q}, {self.q}, {self.q}, {self.q}, {self.q}, {self.q},
                {self.q}, {self.q}, {self.q}, {self.q}
            )
            """,
            (
                eid,
                title,
                client_name,
                dm_name,
                fde_lead_name,
                "intake",
                "active",
                summary,
                json.dumps(context or {}),
                now,
                now,
            ),
        )
        return self.get_engagement(eid)  # type: ignore[return-value]

    def get_engagement(self, engagement_id: str) -> dict[str, Any] | None:
        cur = self.conn.execute(
            f"SELECT * FROM engagements WHERE id = {self.q}",
            (engagement_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        return self._engagement_row(dict(row))

    def list_engagements(self, *, limit: int = 50, status: str | None = None) -> list[dict[str, Any]]:
        if status:
            cur = self.conn.execute(
                f"""
                SELECT * FROM engagements
                WHERE status = {self.q}
                ORDER BY updated_at DESC
                LIMIT {self.q}
                """,
                (status, limit),
            )
        else:
            cur = self.conn.execute(
                f"""
                SELECT * FROM engagements
                ORDER BY updated_at DESC
                LIMIT {self.q}
                """,
                (limit,),
            )
        return [self._engagement_row(dict(r)) for r in cur.fetchall()]

    def update_engagement_phase(
        self, engagement_id: str, phase: str, *, status: str | None = None
    ) -> None:
        if status:
            self.conn.execute(
                f"""
                UPDATE engagements
                SET phase = {self.q}, status = {self.q}, updated_at = {self.q}
                WHERE id = {self.q}
                """,
                (phase, status, _utcnow(), engagement_id),
            )
        else:
            self.conn.execute(
                f"""
                UPDATE engagements
                SET phase = {self.q}, updated_at = {self.q}
                WHERE id = {self.q}
                """,
                (phase, _utcnow(), engagement_id),
            )

    def update_engagement_context(
        self, engagement_id: str, *, summary: str | None = None, context: dict[str, Any] | None = None
    ) -> dict[str, Any] | None:
        eng = self.get_engagement(engagement_id)
        if not eng:
            return None
        new_summary = summary if summary is not None else eng["summary"]
        new_context = context if context is not None else eng["context"]
        self.conn.execute(
            f"""
            UPDATE engagements
            SET summary = {self.q}, context_json = {self.q}, updated_at = {self.q}
            WHERE id = {self.q}
            """,
            (new_summary, json.dumps(new_context), _utcnow(), engagement_id),
        )
        return self.get_engagement(engagement_id)

    def _engagement_row(self, data: dict[str, Any]) -> dict[str, Any]:
        data["context"] = _loads(data.pop("context_json", "{}"), {})
        return data

    # ── Artifacts ────────────────────────────────────────────────

    def create_artifact(
        self,
        *,
        engagement_id: str,
        artifact_type: str,
        title: str,
        body: dict[str, Any],
        source: str,
        author_role: str,
        author_name: str = "",
        change_summary: str = "initial draft",
    ) -> dict[str, Any]:
        aid = _new_id()
        vid = _new_id()
        now = _utcnow()
        self.conn.execute(
            f"""
            INSERT INTO artifacts (
                id, engagement_id, artifact_type, status, current_version,
                title, created_at, updated_at
            ) VALUES (
                {self.q}, {self.q}, {self.q}, {self.q}, {self.q},
                {self.q}, {self.q}, {self.q}
            )
            """,
            (aid, engagement_id, artifact_type, "draft", 1, title, now, now),
        )
        self.conn.execute(
            f"""
            INSERT INTO artifact_versions (
                id, artifact_id, version, body_json, source, author_role,
                author_name, change_summary, created_at
            ) VALUES (
                {self.q}, {self.q}, {self.q}, {self.q}, {self.q}, {self.q},
                {self.q}, {self.q}, {self.q}
            )
            """,
            (
                vid,
                aid,
                1,
                json.dumps(body, default=str),
                source,
                author_role,
                author_name,
                change_summary,
                now,
            ),
        )
        return self.get_artifact(aid)  # type: ignore[return-value]

    def get_artifact(self, artifact_id: str) -> dict[str, Any] | None:
        cur = self.conn.execute(
            f"SELECT * FROM artifacts WHERE id = {self.q}",
            (artifact_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        art = dict(row)
        version = self.get_artifact_version(artifact_id, art["current_version"])
        art["body"] = version["body"] if version else {}
        art["version_meta"] = version
        art["approvals"] = self.list_approvals(artifact_id, art["current_version"])
        return art

    def get_artifact_by_type(
        self, engagement_id: str, artifact_type: str
    ) -> dict[str, Any] | None:
        cur = self.conn.execute(
            f"""
            SELECT id FROM artifacts
            WHERE engagement_id = {self.q} AND artifact_type = {self.q}
            """,
            (engagement_id, artifact_type),
        )
        row = cur.fetchone()
        if not row:
            return None
        return self.get_artifact(dict(row)["id"])

    def list_artifacts(self, engagement_id: str) -> list[dict[str, Any]]:
        cur = self.conn.execute(
            f"""
            SELECT id FROM artifacts
            WHERE engagement_id = {self.q}
            ORDER BY created_at ASC
            """,
            (engagement_id,),
        )
        return [self.get_artifact(dict(r)["id"]) for r in cur.fetchall()]  # type: ignore[misc]

    def get_artifact_version(
        self, artifact_id: str, version: int
    ) -> dict[str, Any] | None:
        cur = self.conn.execute(
            f"""
            SELECT * FROM artifact_versions
            WHERE artifact_id = {self.q} AND version = {self.q}
            """,
            (artifact_id, version),
        )
        row = cur.fetchone()
        if not row:
            return None
        data = dict(row)
        data["body"] = _loads(data.pop("body_json", "{}"), {})
        return data

    def list_artifact_versions(self, artifact_id: str) -> list[dict[str, Any]]:
        cur = self.conn.execute(
            f"""
            SELECT * FROM artifact_versions
            WHERE artifact_id = {self.q}
            ORDER BY version ASC
            """,
            (artifact_id,),
        )
        rows = []
        for row in cur.fetchall():
            data = dict(row)
            data["body"] = _loads(data.pop("body_json", "{}"), {})
            rows.append(data)
        return rows

    def append_artifact_version(
        self,
        artifact_id: str,
        *,
        body: dict[str, Any],
        source: str,
        author_role: str,
        author_name: str = "",
        change_summary: str = "",
        status: str = "draft",
    ) -> dict[str, Any]:
        art = self.get_artifact(artifact_id)
        if not art:
            raise ValueError("artifact not found")
        new_version = int(art["current_version"]) + 1
        now = _utcnow()
        self.conn.execute(
            f"""
            INSERT INTO artifact_versions (
                id, artifact_id, version, body_json, source, author_role,
                author_name, change_summary, created_at
            ) VALUES (
                {self.q}, {self.q}, {self.q}, {self.q}, {self.q}, {self.q},
                {self.q}, {self.q}, {self.q}
            )
            """,
            (
                _new_id(),
                artifact_id,
                new_version,
                json.dumps(body, default=str),
                source,
                author_role,
                author_name,
                change_summary,
                now,
            ),
        )
        self.conn.execute(
            f"""
            UPDATE artifacts
            SET current_version = {self.q}, status = {self.q}, updated_at = {self.q}
            WHERE id = {self.q}
            """,
            (new_version, status, now, artifact_id),
        )
        return self.get_artifact(artifact_id)  # type: ignore[return-value]

    def set_artifact_status(self, artifact_id: str, status: str) -> None:
        self.conn.execute(
            f"""
            UPDATE artifacts SET status = {self.q}, updated_at = {self.q}
            WHERE id = {self.q}
            """,
            (status, _utcnow(), artifact_id),
        )

    # ── Approvals ────────────────────────────────────────────────

    def upsert_approval(
        self,
        *,
        artifact_id: str,
        version: int,
        role: str,
        actor_name: str,
        decision: str,
        comment: str = "",
    ) -> dict[str, Any]:
        existing = self.get_approval(artifact_id, version, role)
        now = _utcnow()
        if existing:
            self.conn.execute(
                f"""
                UPDATE approvals
                SET actor_name = {self.q}, decision = {self.q},
                    comment = {self.q}, created_at = {self.q}
                WHERE id = {self.q}
                """,
                (actor_name, decision, comment, now, existing["id"]),
            )
            return self.get_approval(artifact_id, version, role)  # type: ignore[return-value]
        aid = _new_id()
        self.conn.execute(
            f"""
            INSERT INTO approvals (
                id, artifact_id, version, role, actor_name, decision, comment, created_at
            ) VALUES (
                {self.q}, {self.q}, {self.q}, {self.q}, {self.q}, {self.q}, {self.q}, {self.q}
            )
            """,
            (aid, artifact_id, version, role, actor_name, decision, comment, now),
        )
        return self.get_approval(artifact_id, version, role)  # type: ignore[return-value]

    def get_approval(
        self, artifact_id: str, version: int, role: str
    ) -> dict[str, Any] | None:
        cur = self.conn.execute(
            f"""
            SELECT * FROM approvals
            WHERE artifact_id = {self.q} AND version = {self.q} AND role = {self.q}
            """,
            (artifact_id, version, role),
        )
        row = cur.fetchone()
        return dict(row) if row else None

    def list_approvals(self, artifact_id: str, version: int | None = None) -> list[dict[str, Any]]:
        if version is None:
            cur = self.conn.execute(
                f"""
                SELECT * FROM approvals
                WHERE artifact_id = {self.q}
                ORDER BY created_at ASC
                """,
                (artifact_id,),
            )
        else:
            cur = self.conn.execute(
                f"""
                SELECT * FROM approvals
                WHERE artifact_id = {self.q} AND version = {self.q}
                ORDER BY created_at ASC
                """,
                (artifact_id, version),
            )
        return [dict(r) for r in cur.fetchall()]

    # ── Audit ────────────────────────────────────────────────────

    def record_event(
        self,
        *,
        engagement_id: str,
        event_type: str,
        artifact_id: str | None = None,
        actor_role: str = "system",
        actor_name: str = "system",
        detail: dict[str, Any] | None = None,
    ) -> str:
        eid = _new_id()
        self.conn.execute(
            f"""
            INSERT INTO delivery_audit_events (
                id, engagement_id, artifact_id, event_type, actor_role,
                actor_name, detail_json, created_at
            ) VALUES (
                {self.q}, {self.q}, {self.q}, {self.q}, {self.q},
                {self.q}, {self.q}, {self.q}
            )
            """,
            (
                eid,
                engagement_id,
                artifact_id,
                event_type,
                actor_role,
                actor_name,
                json.dumps(detail or {}, default=str),
                _utcnow(),
            ),
        )
        return eid

    def list_events(self, engagement_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        cur = self.conn.execute(
            f"""
            SELECT * FROM delivery_audit_events
            WHERE engagement_id = {self.q}
            ORDER BY created_at DESC
            LIMIT {self.q}
            """,
            (engagement_id, limit),
        )
        rows = []
        for row in cur.fetchall():
            data = dict(row)
            data["detail"] = _loads(data.pop("detail_json", "{}"), {})
            rows.append(data)
        return rows

    # ── Pattern kits ─────────────────────────────────────────────

    def create_pattern_kit(
        self,
        *,
        engagement_id: str,
        name: str,
        summary: str,
        tags: list[str],
        applicable_when: list[str],
        anti_patterns: list[str],
        kit_body: dict[str, Any],
        source_artifact_id: str | None = None,
    ) -> dict[str, Any]:
        kid = _new_id()
        now = _utcnow()
        self.conn.execute(
            f"""
            INSERT INTO pattern_kits (
                id, engagement_id, name, summary, tags_json,
                applicable_when_json, anti_patterns_json, kit_body_json,
                source_artifact_id, created_at, updated_at
            ) VALUES (
                {self.q}, {self.q}, {self.q}, {self.q}, {self.q},
                {self.q}, {self.q}, {self.q},
                {self.q}, {self.q}, {self.q}
            )
            """,
            (
                kid,
                engagement_id,
                name,
                summary,
                json.dumps(tags),
                json.dumps(applicable_when),
                json.dumps(anti_patterns),
                json.dumps(kit_body, default=str),
                source_artifact_id,
                now,
                now,
            ),
        )
        return self.get_pattern_kit(kid)  # type: ignore[return-value]

    def get_pattern_kit(self, kit_id: str) -> dict[str, Any] | None:
        cur = self.conn.execute(
            f"SELECT * FROM pattern_kits WHERE id = {self.q}",
            (kit_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        return self._kit_row(dict(row))

    def list_pattern_kits(self, *, limit: int = 50, query: str | None = None) -> list[dict[str, Any]]:
        if query:
            like = f"%{query.lower()}%"
            # SQLite / Postgres both support LOWER + LIKE
            cur = self.conn.execute(
                f"""
                SELECT * FROM pattern_kits
                WHERE LOWER(name) LIKE {self.q}
                   OR LOWER(summary) LIKE {self.q}
                   OR LOWER(tags_json) LIKE {self.q}
                ORDER BY updated_at DESC
                LIMIT {self.q}
                """,
                (like, like, like, limit),
            )
        else:
            cur = self.conn.execute(
                f"""
                SELECT * FROM pattern_kits
                ORDER BY updated_at DESC
                LIMIT {self.q}
                """,
                (limit,),
            )
        return [self._kit_row(dict(r)) for r in cur.fetchall()]

    def search_kits_for_grounding(
        self, *, tags: list[str] | None = None, limit: int = 5
    ) -> list[dict[str, Any]]:
        """Retrieve recent kits; prefer tag overlap when tags provided."""
        kits = self.list_pattern_kits(limit=50)
        if not tags:
            return kits[:limit]
        tag_set = {t.lower() for t in tags}
        scored: list[tuple[int, str, dict[str, Any]]] = []
        for kit in kits:
            kit_tags = {str(t).lower() for t in kit.get("tags", [])}
            score = len(tag_set & kit_tags)
            scored.append((score, kit.get("updated_at") or "", kit))
        # Highest tag overlap first; ties break to newest updated_at (ISO desc).
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return [k for _, _, k in scored[:limit]]

    def _kit_row(self, data: dict[str, Any]) -> dict[str, Any]:
        data["tags"] = _loads(data.pop("tags_json", "[]"), [])
        data["applicable_when"] = _loads(data.pop("applicable_when_json", "[]"), [])
        data["anti_patterns"] = _loads(data.pop("anti_patterns_json", "[]"), [])
        data["kit_body"] = _loads(data.pop("kit_body_json", "{}"), {})
        return data
