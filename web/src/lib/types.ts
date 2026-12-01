export type Lineage = {
  workflow?: string;
  version?: string;
  inputs?: Record<string, unknown>;
  [key: string]: unknown;
};

export type AgentTraceStep = {
  agent?: string;
  role?: string;
  status?: string;
  message?: string;
  detail?: string;
  [key: string]: unknown;
};

export type AgentRunResponse = {
  answer: string;
  intent: string;
  lineage: Lineage | null;
  run_id: string | null;
  cache_hit: boolean;
  review: Record<string, unknown>;
  trace: AgentTraceStep[];
  result: Record<string, unknown> | null;
};

export type WorkflowResponse = {
  run_id: string;
  cache_hit: boolean;
  duration_ms: number | null;
  lineage: Lineage | null;
  result: Record<string, unknown>;
};

export type ApiError = {
  status: number;
  message: string;
  detail?: string;
};

export type ArtifactType =
  | "discovery_brief"
  | "control_risk_note"
  | "scope_package"
  | "value_contract"
  | "test_acceptance"
  | "retro_pattern";

export type ArtifactStatus = "draft" | "in_review" | "approved" | "superseded";

export type Approval = {
  id: string;
  artifact_id: string;
  version: number;
  role: string;
  actor_name: string;
  decision: string;
  comment: string;
  created_at: string;
};

export type Artifact = {
  id: string;
  engagement_id: string;
  artifact_type: ArtifactType;
  status: ArtifactStatus;
  current_version: number;
  title: string;
  body: Record<string, unknown>;
  approvals: Approval[];
  version_meta?: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type GateStatus = {
  phase: string;
  next: string | null;
  can_advance: boolean;
  blockers: string[];
  required_artifacts: string[];
};

export type Engagement = {
  id: string;
  title: string;
  client_name: string;
  dm_name: string;
  fde_lead_name: string;
  phase: string;
  status: string;
  summary: string;
  context: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  artifacts?: Artifact[];
  gate?: GateStatus;
  auto_drafted?: string[];
};

export type AuditEvent = {
  id: string;
  engagement_id: string;
  artifact_id: string | null;
  event_type: string;
  actor_role: string;
  actor_name: string;
  detail: Record<string, unknown>;
  created_at: string;
};

export type PatternKit = {
  id: string;
  engagement_id: string;
  name: string;
  summary: string;
  tags: string[];
  applicable_when: string[];
  anti_patterns: string[];
  kit_body: Record<string, unknown>;
  source_artifact_id: string | null;
  created_at: string;
  updated_at: string;
};
