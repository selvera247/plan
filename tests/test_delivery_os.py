"""Tests for DM–FDE Delivery OS: lifecycle, HITL gates, audit, patterns."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class DeliveryOsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        os.environ["SQLITE_PATH"] = str(Path(cls._tmpdir.name) / "delivery.db")
        os.environ.pop("DATABASE_URL", None)
        os.environ.pop("GOVERNED_API_KEY", None)
        os.environ.pop("OPENAI_API_KEY", None)

        import cache.result_cache as rc
        import db.connection as dbc
        import infrastructure.cache.result_cache as irc
        import infrastructure.persistence.connection as idbc

        rc._CACHE = None
        irc._CACHE = None
        dbc.reset_sqlite_pool()
        idbc.reset_sqlite_pool()
        idbc.init_db()

        from fastapi.testclient import TestClient

        from api.app import app

        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()

    def _create(self) -> dict:
        resp = self.client.post(
            "/v1/delivery/engagements",
            json={
                "title": "Cash Reconcile",
                "client_name": "Acme OCFO",
                "dm_name": "Alex DM",
                "fde_lead_name": "Jordan FDE",
                "summary": "Governed bank–ledger reconcile pod",
                "context": {
                    "tags": ["reconcile", "ocfo"],
                    "systems": ["bank", "ledger"],
                    "data_domains": ["cash"],
                },
            },
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        self.assertEqual(data["phase"], "discovery")
        types = {a["artifact_type"] for a in data["artifacts"]}
        self.assertIn("discovery_brief", types)
        return data

    def _approve(self, artifact_id: str, roles: list[str]) -> None:
        for role in roles:
            r = self.client.post(
                f"/v1/delivery/artifacts/{artifact_id}/decide",
                json={
                    "role": role,
                    "actor_name": f"{role}-tester",
                    "decision": "approve",
                },
            )
            self.assertEqual(r.status_code, 200, r.text)

    def test_create_auto_drafts_discovery(self) -> None:
        eng = self._create()
        brief = next(
            a for a in eng["artifacts"] if a["artifact_type"] == "discovery_brief"
        )
        self.assertEqual(brief["status"], "draft")
        self.assertEqual(brief["body"]["client"], "Acme OCFO")
        self.assertIn("version_meta", brief)
        self.assertTrue(str(brief["version_meta"]["source"]).startswith("agent_"))

    def test_human_edit_versions_and_audit(self) -> None:
        eng = self._create()
        brief = next(
            a for a in eng["artifacts"] if a["artifact_type"] == "discovery_brief"
        )
        body = dict(brief["body"])
        body["problem_statement"] = "Human-refined problem statement"
        edited = self.client.patch(
            f"/v1/delivery/artifacts/{brief['id']}",
            json={
                "body": body,
                "actor_role": "dm",
                "actor_name": "Alex DM",
                "change_summary": "clarify problem",
            },
        )
        self.assertEqual(edited.status_code, 200, edited.text)
        payload = edited.json()
        self.assertEqual(payload["current_version"], 2)
        self.assertEqual(payload["version_meta"]["source"], "human_edit")
        self.assertEqual(payload["body"]["problem_statement"], "Human-refined problem statement")

        audit = self.client.get(f"/v1/delivery/engagements/{eng['id']}/audit")
        self.assertEqual(audit.status_code, 200)
        types = {e["event_type"] for e in audit.json()["events"]}
        self.assertIn("agent_draft", types)
        self.assertIn("human_edit", types)

    def test_dual_approval_gate_and_advance(self) -> None:
        eng = self._create()
        eid = eng["id"]
        brief = next(
            a for a in eng["artifacts"] if a["artifact_type"] == "discovery_brief"
        )

        # Cannot advance without discovery approval
        blocked = self.client.post(
            f"/v1/delivery/engagements/{eid}/advance",
            json={"actor_role": "dm", "actor_name": "Alex"},
        )
        self.assertEqual(blocked.status_code, 409)

        self._approve(brief["id"], ["dm"])
        advanced = self.client.post(
            f"/v1/delivery/engagements/{eid}/advance",
            json={"actor_role": "dm", "actor_name": "Alex"},
        )
        self.assertEqual(advanced.status_code, 200, advanced.text)
        data = advanced.json()
        self.assertEqual(data["phase"], "control_review")
        types = {a["artifact_type"] for a in data["artifacts"]}
        self.assertIn("control_risk_note", types)

        control = next(
            a for a in data["artifacts"] if a["artifact_type"] == "control_risk_note"
        )
        # Single approval insufficient for control note
        self._approve(control["id"], ["dm"])
        still = self.client.post(
            f"/v1/delivery/engagements/{eid}/advance",
            json={"actor_role": "dm", "actor_name": "Alex"},
        )
        self.assertEqual(still.status_code, 409)

        self._approve(control["id"], ["fde_lead"])
        ok = self.client.post(
            f"/v1/delivery/engagements/{eid}/advance",
            json={"actor_role": "fde_lead", "actor_name": "Jordan"},
        )
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.json()["phase"], "scope_lock")

    def test_reject_resets_to_draft(self) -> None:
        eng = self._create()
        brief = next(
            a for a in eng["artifacts"] if a["artifact_type"] == "discovery_brief"
        )
        self.client.post(
            f"/v1/delivery/artifacts/{brief['id']}/submit",
            json={"actor_role": "dm", "actor_name": "Alex"},
        )
        rejected = self.client.post(
            f"/v1/delivery/artifacts/{brief['id']}/decide",
            json={
                "role": "dm",
                "actor_name": "Alex",
                "decision": "reject",
                "comment": "needs systems list",
            },
        )
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(rejected.json()["status"], "draft")

    def test_pattern_extraction_requires_approved_retro(self) -> None:
        eng = self._create()
        eid = eng["id"]
        fail = self.client.post(
            f"/v1/delivery/engagements/{eid}/extract-pattern",
            json={"actor_name": "Jordan"},
        )
        self.assertEqual(fail.status_code, 409)

        # Fast-forward: draft + approve retro directly (force path)
        retro = self.client.post(
            f"/v1/delivery/engagements/{eid}/artifacts/retro_pattern/draft",
            json={"prefer_llm": False},
        )
        self.assertEqual(retro.status_code, 200, retro.text)
        rid = retro.json()["id"]
        self._approve(rid, ["dm", "fde_lead"])
        kit = self.client.post(
            f"/v1/delivery/engagements/{eid}/extract-pattern",
            json={
                "name": "Acme Cash Reconcile Kit",
                "tags": ["reconcile", "ocfo"],
                "actor_name": "Jordan",
            },
        )
        self.assertEqual(kit.status_code, 200, kit.text)
        self.assertEqual(kit.json()["name"], "Acme Cash Reconcile Kit")

        listed = self.client.get("/v1/delivery/patterns")
        self.assertEqual(listed.status_code, 200)
        self.assertGreaterEqual(listed.json()["count"], 1)

    def test_lifecycle_helpers(self) -> None:
        from domain.delivery.lifecycle import can_advance, next_phase

        self.assertEqual(next_phase("discovery"), "control_review")
        ok, blockers = can_advance(
            "discovery",
            approved_artifact_types=set(),
            approvals_by_type={},
        )
        self.assertFalse(ok)
        self.assertTrue(any("discovery_brief" in b for b in blockers))


if __name__ == "__main__":
    unittest.main()
