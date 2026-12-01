-- DM–FDE Delivery OS — engagements, versioned artifacts, approvals, patterns, audit.
-- Compatible with SQLite and Postgres (TEXT for UUIDs / JSON).

CREATE TABLE IF NOT EXISTS engagements (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    client_name TEXT NOT NULL,
    dm_name TEXT NOT NULL,
    fde_lead_name TEXT NOT NULL,
    phase TEXT NOT NULL DEFAULT 'intake',
    status TEXT NOT NULL DEFAULT 'active',
    summary TEXT NOT NULL DEFAULT '',
    context_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_engagements_phase
    ON engagements(phase, status, updated_at);

CREATE TABLE IF NOT EXISTS artifacts (
    id TEXT PRIMARY KEY,
    engagement_id TEXT NOT NULL REFERENCES engagements(id),
    artifact_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    current_version INTEGER NOT NULL DEFAULT 1,
    title TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (engagement_id, artifact_type)
);

CREATE INDEX IF NOT EXISTS idx_artifacts_engagement
    ON artifacts(engagement_id, artifact_type);

CREATE TABLE IF NOT EXISTS artifact_versions (
    id TEXT PRIMARY KEY,
    artifact_id TEXT NOT NULL REFERENCES artifacts(id),
    version INTEGER NOT NULL,
    body_json TEXT NOT NULL,
    source TEXT NOT NULL,
    author_role TEXT NOT NULL,
    author_name TEXT NOT NULL DEFAULT '',
    change_summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE (artifact_id, version)
);

CREATE INDEX IF NOT EXISTS idx_artifact_versions_artifact
    ON artifact_versions(artifact_id, version);

CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    artifact_id TEXT NOT NULL REFERENCES artifacts(id),
    version INTEGER NOT NULL,
    role TEXT NOT NULL,
    actor_name TEXT NOT NULL,
    decision TEXT NOT NULL,
    comment TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE (artifact_id, version, role)
);

CREATE INDEX IF NOT EXISTS idx_approvals_artifact
    ON approvals(artifact_id, version);

CREATE TABLE IF NOT EXISTS delivery_audit_events (
    id TEXT PRIMARY KEY,
    engagement_id TEXT NOT NULL REFERENCES engagements(id),
    artifact_id TEXT,
    event_type TEXT NOT NULL,
    actor_role TEXT NOT NULL DEFAULT 'system',
    actor_name TEXT NOT NULL DEFAULT 'system',
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_delivery_audit_engagement
    ON delivery_audit_events(engagement_id, created_at);

CREATE TABLE IF NOT EXISTS pattern_kits (
    id TEXT PRIMARY KEY,
    engagement_id TEXT NOT NULL REFERENCES engagements(id),
    name TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    tags_json TEXT NOT NULL DEFAULT '[]',
    applicable_when_json TEXT NOT NULL DEFAULT '[]',
    anti_patterns_json TEXT NOT NULL DEFAULT '[]',
    kit_body_json TEXT NOT NULL DEFAULT '{}',
    source_artifact_id TEXT REFERENCES artifacts(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_pattern_kits_name
    ON pattern_kits(name, created_at);
