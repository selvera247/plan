import { useCallback, useEffect, useState } from "react";
import {
  advanceEngagement,
  createEngagement,
  decideArtifact,
  draftArtifact,
  editArtifact,
  extractPattern,
  getEngagement,
  listAudit,
  listEngagements,
  listPatterns,
  submitArtifact,
} from "../../lib/api";
import type {
  Artifact,
  ArtifactType,
  AuditEvent,
  Engagement,
  PatternKit,
} from "../../lib/types";
import {
  Alert,
  Badge,
  Button,
  EmptyState,
  Panel,
  SelectField,
  Skeleton,
  TextArea,
  TextField,
} from "../ui";

const PHASES = [
  "intake",
  "discovery",
  "control_review",
  "scope_lock",
  "build",
  "testing",
  "value_capture",
  "closed",
] as const;

const ARTIFACT_LABELS: Record<ArtifactType, string> = {
  discovery_brief: "Discovery Brief",
  control_risk_note: "Control & Risk Note",
  scope_package: "Scope Package",
  value_contract: "Value Contract",
  test_acceptance: "Test / Acceptance",
  retro_pattern: "Retro / Pattern",
};

function statusTone(
  status: string,
): "neutral" | "ok" | "warn" | "danger" | "info" {
  if (status === "approved") return "ok";
  if (status === "in_review") return "info";
  if (status === "draft") return "warn";
  return "neutral";
}

function phaseTone(phase: string): "neutral" | "ok" | "warn" | "info" {
  if (phase === "closed") return "ok";
  if (phase === "control_review" || phase === "scope_lock") return "warn";
  return "info";
}

export function DeliveryConsole() {
  const [engagements, setEngagements] = useState<Engagement[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [engagement, setEngagement] = useState<Engagement | null>(null);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [patterns, setPatterns] = useState<PatternKit[]>([]);
  const [selectedArtifactId, setSelectedArtifactId] = useState<string | null>(
    null,
  );
  const [editor, setEditor] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [actorRole, setActorRole] = useState<"dm" | "fde_lead">("dm");
  const [actorName, setActorName] = useState("Alex DM");

  const [form, setForm] = useState({
    title: "Bank–Ledger Reconcile Pod",
    client_name: "Acme OCFO",
    dm_name: "Alex DM",
    fde_lead_name: "Jordan FDE",
    summary:
      "Stand up governed reconcile for cash accounts with dual human gates.",
  });

  const refreshList = useCallback(async () => {
    const [engs, kits] = await Promise.all([listEngagements(), listPatterns()]);
    setEngagements(engs);
    setPatterns(kits);
  }, []);

  const loadEngagement = useCallback(async (id: string) => {
    const [eng, events] = await Promise.all([getEngagement(id), listAudit(id)]);
    setEngagement(eng);
    setAudit(events);
    setSelectedId(id);
    const arts = eng.artifacts || [];
    if (arts.length) {
      const pick =
        arts.find((a) => a.status !== "approved") || arts[arts.length - 1];
      setSelectedArtifactId(pick.id);
      setEditor(JSON.stringify(pick.body, null, 2));
    } else {
      setSelectedArtifactId(null);
      setEditor("");
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        setLoading(true);
        await refreshList();
      } catch (err) {
        if (!cancelled) setError((err as Error).message || "Failed to load");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [refreshList]);

  useEffect(() => {
    if (actorRole === "dm") setActorName(engagement?.dm_name || "Alex DM");
    else setActorName(engagement?.fde_lead_name || "Jordan FDE");
  }, [actorRole, engagement?.dm_name, engagement?.fde_lead_name]);

  const selectedArtifact: Artifact | undefined = engagement?.artifacts?.find(
    (a) => a.id === selectedArtifactId,
  );

  async function withBusy(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (err) {
      const e = err as { message?: string };
      setError(e?.message || "Request failed");
    } finally {
      setBusy(false);
    }
  }

  async function onCreate() {
    await withBusy(async () => {
      const eng = await createEngagement({
        ...form,
        context: {
          tags: ["reconcile", "ocfo", "cash"],
          systems: ["bank_feed", "gl_ledger"],
          data_domains: ["cash", "clearing"],
          stakeholders: [
            { name: form.dm_name, role: "DM" },
            { name: form.fde_lead_name, role: "FDE Lead" },
          ],
        },
      });
      await refreshList();
      await loadEngagement(eng.id);
    });
  }

  async function onAdvance() {
    if (!selectedId) return;
    await withBusy(async () => {
      await advanceEngagement(selectedId, {
        actor_role: actorRole,
        actor_name: actorName,
      });
      await refreshList();
      await loadEngagement(selectedId);
    });
  }

  async function onDraft(type: ArtifactType) {
    if (!selectedId) return;
    await withBusy(async () => {
      const art = await draftArtifact(selectedId, type, {
        force_redraft: true,
      });
      await loadEngagement(selectedId);
      setSelectedArtifactId(art.id);
      setEditor(JSON.stringify(art.body, null, 2));
    });
  }

  async function onSaveEdit() {
    if (!selectedArtifact || !selectedId) return;
    await withBusy(async () => {
      let body: Record<string, unknown>;
      try {
        body = JSON.parse(editor);
      } catch {
        throw new Error("Editor JSON is invalid");
      }
      const art = await editArtifact(selectedArtifact.id, {
        body,
        actor_role: actorRole,
        actor_name: actorName,
        change_summary: "HITL edit from Delivery Console",
      });
      await loadEngagement(selectedId);
      setSelectedArtifactId(art.id);
      setEditor(JSON.stringify(art.body, null, 2));
    });
  }

  async function onSubmit() {
    if (!selectedArtifact || !selectedId) return;
    await withBusy(async () => {
      await submitArtifact(selectedArtifact.id, {
        actor_role: actorRole,
        actor_name: actorName,
      });
      await loadEngagement(selectedId);
    });
  }

  async function onDecide(decision: "approve" | "reject") {
    if (!selectedArtifact || !selectedId) return;
    await withBusy(async () => {
      await decideArtifact(selectedArtifact.id, {
        role: actorRole,
        actor_name: actorName,
        decision,
        comment: decision === "approve" ? "Looks control-aware" : "Needs edits",
      });
      await loadEngagement(selectedId);
    });
  }

  async function onExtract() {
    if (!selectedId) return;
    await withBusy(async () => {
      await extractPattern(selectedId, {
        actor_name: actorName,
        tags: ["reconcile", "ocfo"],
      });
      await refreshList();
      await loadEngagement(selectedId);
    });
  }

  if (loading) {
    return (
      <Panel title="Delivery OS">
        <Skeleton height={180} />
      </Panel>
    );
  }

  return (
    <div className="gf-grid" style={{ gap: "1.25rem" }}>
      {error && (
        <Alert tone="error" title="Delivery OS">
          {error}
        </Alert>
      )}

      <Panel
        title="New engagement"
        description="Creates intake → discovery and auto-drafts the Discovery Brief."
      >
        <div className="gf-grid gf-grid-2" style={{ gap: "0.75rem" }}>
          <TextField
            label="Title"
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
          />
          <TextField
            label="Client"
            value={form.client_name}
            onChange={(e) => setForm({ ...form, client_name: e.target.value })}
          />
          <TextField
            label="DM"
            value={form.dm_name}
            onChange={(e) => setForm({ ...form, dm_name: e.target.value })}
          />
          <TextField
            label="FDE lead"
            value={form.fde_lead_name}
            onChange={(e) =>
              setForm({ ...form, fde_lead_name: e.target.value })
            }
          />
        </div>
        <TextArea
          label="Summary"
          value={form.summary}
          onChange={(e) => setForm({ ...form, summary: e.target.value })}
          rows={2}
        />
        <div className="gf-row" style={{ marginTop: "0.75rem" }}>
          <Button onClick={onCreate} loading={busy}>
            Open engagement
          </Button>
        </div>
      </Panel>

      <div className="gf-grid gf-grid-2">
        <Panel title="Engagements" description={`${engagements.length} total`}>
          {engagements.length === 0 ? (
            <EmptyState
              title="No engagements yet"
              description="Open one above to start the DM–FDE loop."
            />
          ) : (
            <ul className="dos-list">
              {engagements.map((e) => (
                <li key={e.id}>
                  <button
                    type="button"
                    className={
                      e.id === selectedId
                        ? "dos-list__btn dos-list__btn--active"
                        : "dos-list__btn"
                    }
                    onClick={() => loadEngagement(e.id)}
                  >
                    <span className="dos-list__title">{e.title}</span>
                    <span className="dos-list__meta">
                      {e.client_name}
                      <Badge tone={phaseTone(e.phase)}>{e.phase}</Badge>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel
          title="Pattern kits"
          description="Reusable after retro approval"
        >
          {patterns.length === 0 ? (
            <EmptyState
              title="No kits yet"
              description="Extract after an approved Retro / Pattern artifact."
            />
          ) : (
            <ul className="dos-list">
              {patterns.map((p) => (
                <li key={p.id}>
                  <div className="dos-kit">
                    <strong>{p.name}</strong>
                    <p>{p.summary || "—"}</p>
                    <div className="gf-row" style={{ gap: "0.35rem" }}>
                      {p.tags.map((t) => (
                        <Badge key={t}>{t}</Badge>
                      ))}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      {engagement && (
        <>
          <Panel
            title={engagement.title}
            description={`${engagement.client_name} · DM ${engagement.dm_name} · FDE ${engagement.fde_lead_name}`}
          >
            <div className="dos-phases" aria-label="Engagement phases">
              {PHASES.map((p) => (
                <span
                  key={p}
                  className={
                    p === engagement.phase
                      ? "dos-phase dos-phase--current"
                      : "dos-phase"
                  }
                >
                  {p.replace(/_/g, " ")}
                </span>
              ))}
            </div>

            <div
              className="gf-row"
              style={{
                marginTop: "1rem",
                flexWrap: "wrap",
                gap: "0.75rem",
                alignItems: "flex-end",
              }}
            >
              <SelectField
                label="Acting as"
                value={actorRole}
                onChange={(e) =>
                  setActorRole(e.target.value as "dm" | "fde_lead")
                }
                options={[
                  { value: "dm", label: "DM" },
                  { value: "fde_lead", label: "FDE lead" },
                ]}
              />
              <TextField
                label="Actor name"
                value={actorName}
                onChange={(e) => setActorName(e.target.value)}
              />
              <Button
                onClick={onAdvance}
                loading={busy}
                disabled={!engagement.gate?.can_advance}
                title={
                  engagement.gate?.blockers?.join("; ") || "Advance phase"
                }
              >
                Advance phase
              </Button>
              <Button
                variant="secondary"
                onClick={onExtract}
                loading={busy}
              >
                Extract pattern kit
              </Button>
            </div>

            {engagement.gate && !engagement.gate.can_advance && (
              <Alert tone="warning" title="Gate blocked" className="dos-mt">
                {engagement.gate.blockers.join(" · ") ||
                  "Complete required approvals to advance."}
              </Alert>
            )}
            {engagement.gate?.can_advance && engagement.gate.next && (
              <Alert tone="success" title="Ready to advance" className="dos-mt">
                Next phase: {engagement.gate.next}
              </Alert>
            )}
          </Panel>

          <div className="gf-grid gf-grid-2">
            <Panel title="Artifacts" description="Agent draft → human edit → approve">
              <ul className="dos-list">
                {(engagement.artifacts || []).map((a) => (
                  <li key={a.id}>
                    <button
                      type="button"
                      className={
                        a.id === selectedArtifactId
                          ? "dos-list__btn dos-list__btn--active"
                          : "dos-list__btn"
                      }
                      onClick={() => {
                        setSelectedArtifactId(a.id);
                        setEditor(JSON.stringify(a.body, null, 2));
                      }}
                    >
                      <span className="dos-list__title">
                        {ARTIFACT_LABELS[a.artifact_type] || a.artifact_type}
                      </span>
                      <span className="dos-list__meta">
                        v{a.current_version}
                        <Badge tone={statusTone(a.status)}>{a.status}</Badge>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              <div
                className="gf-row"
                style={{ marginTop: "0.75rem", flexWrap: "wrap", gap: "0.5rem" }}
              >
                {(
                  Object.keys(ARTIFACT_LABELS) as ArtifactType[]
                ).map((t) => (
                  <Button
                    key={t}
                    size="sm"
                    variant="ghost"
                    onClick={() => onDraft(t)}
                    loading={busy}
                  >
                    Draft {ARTIFACT_LABELS[t].split(" ")[0]}
                  </Button>
                ))}
              </div>
            </Panel>

            <Panel
              title={
                selectedArtifact
                  ? ARTIFACT_LABELS[selectedArtifact.artifact_type]
                  : "Artifact editor"
              }
              description={
                selectedArtifact
                  ? `v${selectedArtifact.current_version} · ${selectedArtifact.status}`
                  : "Select an artifact"
              }
            >
              {!selectedArtifact ? (
                <EmptyState
                  title="Nothing selected"
                  description="Pick an artifact to review and edit."
                />
              ) : (
                <>
                  <TextArea
                    label="Structured body (JSON)"
                    value={editor}
                    onChange={(e) => setEditor(e.target.value)}
                    rows={14}
                    className="dos-editor"
                  />
                  <div
                    className="gf-row"
                    style={{
                      marginTop: "0.75rem",
                      flexWrap: "wrap",
                      gap: "0.5rem",
                    }}
                  >
                    <Button onClick={onSaveEdit} loading={busy}>
                      Save human edit
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={onSubmit}
                      loading={busy}
                    >
                      Submit for review
                    </Button>
                    <Button
                      variant="primary"
                      onClick={() => onDecide("approve")}
                      loading={busy}
                    >
                      Approve as {actorRole}
                    </Button>
                    <Button
                      variant="danger"
                      onClick={() => onDecide("reject")}
                      loading={busy}
                    >
                      Reject
                    </Button>
                  </div>
                  {selectedArtifact.approvals?.length > 0 && (
                    <div className="dos-mt">
                      <p className="dos-label">Approvals (this version)</p>
                      <ul className="dos-approvals">
                        {selectedArtifact.approvals.map((ap) => (
                          <li key={ap.id}>
                            <Badge
                              tone={
                                ap.decision === "approve" ? "ok" : "danger"
                              }
                            >
                              {ap.role}
                            </Badge>{" "}
                            {ap.actor_name} — {ap.decision}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </>
              )}
            </Panel>
          </div>

          <Panel title="Audit trail" description="Agent drafts vs human edits">
            {audit.length === 0 ? (
              <EmptyState title="No events" description="Actions will appear here." />
            ) : (
              <ol className="dos-audit">
                {audit.map((ev) => (
                  <li key={ev.id}>
                    <code className="gf-mono">{ev.created_at}</code>{" "}
                    <Badge>{ev.event_type}</Badge>{" "}
                    <span>
                      {ev.actor_role}/{ev.actor_name}
                    </span>
                  </li>
                ))}
              </ol>
            )}
          </Panel>
        </>
      )}
    </div>
  );
}
