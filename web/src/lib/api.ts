import type {
  AgentRunResponse,
  ApiError,
  Artifact,
  ArtifactType,
  AuditEvent,
  Engagement,
  PatternKit,
  WorkflowResponse,
} from "./types";

const API_KEY = import.meta.env.VITE_API_KEY as string | undefined;

function headers(json = true): HeadersInit {
  const h: Record<string, string> = {};
  if (json) h["Content-Type"] = "application/json";
  if (API_KEY) h["X-API-Key"] = API_KEY;
  return h;
}

async function parseError(res: Response): Promise<ApiError> {
  let message = res.statusText || "Request failed";
  let detail: string | undefined;
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") {
      message = body.detail;
    } else if (typeof body?.error === "string") {
      message = body.error;
      detail = body.detail;
    } else if (body?.detail) {
      message = JSON.stringify(body.detail);
    }
  } catch {
    /* ignore non-JSON */
  }
  return { status: res.status, message, detail };
}

export async function runAgents(
  question: string,
  conversationId?: string,
  signal?: AbortSignal,
): Promise<AgentRunResponse> {
  const res = await fetch("/v1/agents/run", {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({
      question,
      conversation_id: conversationId || null,
    }),
    signal,
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function runReconcile(
  body: {
    left_source: string;
    right_source: string;
    amount_tolerance: number;
    include_details: boolean;
  },
  signal?: AbortSignal,
): Promise<WorkflowResponse> {
  const res = await fetch("/v1/workflows/reconcile", {
    method: "POST",
    headers: headers(),
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function runVariance(
  body: {
    actuals_source: string;
    budget_source: string;
    threshold_pct: number;
    threshold_abs: number | null;
    include_details: boolean;
  },
  signal?: AbortSignal,
): Promise<WorkflowResponse> {
  const res = await fetch("/v1/workflows/variance", {
    method: "POST",
    headers: headers(),
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function checkHealth(
  signal?: AbortSignal,
): Promise<{ ok: boolean; status: string }> {
  try {
    const res = await fetch("/health", { signal });
    if (!res.ok) return { ok: false, status: `HTTP ${res.status}` };
    const data = await res.json();
    return { ok: data.status === "ok" || data.status === "healthy", status: data.status };
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    return { ok: false, status: "unreachable" };
  }
}

// ── Delivery OS ─────────────────────────────────────────────────

export async function listEngagements(
  signal?: AbortSignal,
): Promise<Engagement[]> {
  const res = await fetch("/v1/delivery/engagements", {
    headers: headers(false),
    signal,
  });
  if (!res.ok) throw await parseError(res);
  const data = await res.json();
  return data.engagements as Engagement[];
}

export async function getEngagement(
  id: string,
  signal?: AbortSignal,
): Promise<Engagement> {
  const res = await fetch(`/v1/delivery/engagements/${id}`, {
    headers: headers(false),
    signal,
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function createEngagement(
  body: {
    title: string;
    client_name: string;
    dm_name: string;
    fde_lead_name: string;
    summary?: string;
    context?: Record<string, unknown>;
  },
  signal?: AbortSignal,
): Promise<Engagement> {
  const res = await fetch("/v1/delivery/engagements", {
    method: "POST",
    headers: headers(),
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function advanceEngagement(
  id: string,
  actor: { actor_role: string; actor_name: string },
  signal?: AbortSignal,
): Promise<Engagement> {
  const res = await fetch(`/v1/delivery/engagements/${id}/advance`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify(actor),
    signal,
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function draftArtifact(
  engagementId: string,
  artifactType: ArtifactType,
  body: { extra_notes?: string; force_redraft?: boolean } = {},
  signal?: AbortSignal,
): Promise<Artifact> {
  const res = await fetch(
    `/v1/delivery/engagements/${engagementId}/artifacts/${artifactType}/draft`,
    {
      method: "POST",
      headers: headers(),
      body: JSON.stringify(body),
      signal,
    },
  );
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function editArtifact(
  artifactId: string,
  body: {
    body: Record<string, unknown>;
    actor_role: string;
    actor_name: string;
    change_summary?: string;
  },
  signal?: AbortSignal,
): Promise<Artifact> {
  const res = await fetch(`/v1/delivery/artifacts/${artifactId}`, {
    method: "PATCH",
    headers: headers(),
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function submitArtifact(
  artifactId: string,
  actor: { actor_role: string; actor_name: string },
  signal?: AbortSignal,
): Promise<Artifact> {
  const res = await fetch(`/v1/delivery/artifacts/${artifactId}/submit`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify(actor),
    signal,
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function decideArtifact(
  artifactId: string,
  body: {
    role: string;
    actor_name: string;
    decision: "approve" | "reject";
    comment?: string;
  },
  signal?: AbortSignal,
): Promise<Artifact> {
  const res = await fetch(`/v1/delivery/artifacts/${artifactId}/decide`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function listAudit(
  engagementId: string,
  signal?: AbortSignal,
): Promise<AuditEvent[]> {
  const res = await fetch(`/v1/delivery/engagements/${engagementId}/audit`, {
    headers: headers(false),
    signal,
  });
  if (!res.ok) throw await parseError(res);
  const data = await res.json();
  return data.events as AuditEvent[];
}

export async function extractPattern(
  engagementId: string,
  body: { name?: string; tags?: string[]; actor_name?: string } = {},
  signal?: AbortSignal,
): Promise<PatternKit> {
  const res = await fetch(
    `/v1/delivery/engagements/${engagementId}/extract-pattern`,
    {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({
        actor_role: "fde_lead",
        actor_name: body.actor_name || "FDE Lead",
        name: body.name,
        tags: body.tags,
      }),
      signal,
    },
  );
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function listPatterns(
  signal?: AbortSignal,
): Promise<PatternKit[]> {
  const res = await fetch("/v1/delivery/patterns", {
    headers: headers(false),
    signal,
  });
  if (!res.ok) throw await parseError(res);
  const data = await res.json();
  return data.patterns as PatternKit[];
}
