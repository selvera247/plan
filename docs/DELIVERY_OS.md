# DM–FDE Delivery Operating System

Control-aware engagement loop for an AI-native OCFO / finance practice. Agents draft structured artifacts; DM + FDE lead review, edit, and approve. Nothing reaches the client or production without human sign-off.

## Architecture overview

```
Web (Delivery Console) ──┐
CLI / curl               ├──► FastAPI /v1/delivery/*
                         │
                         ▼
              DeliveryService (application)
                 │         │
                 ▼         ▼
         Drafting agents   Lifecycle / gates
         (offline + LLM)   (domain rules)
                 │
                 ▼
         DeliveryRepository ──► SQLite / Postgres
         engagements · artifacts · versions
         approvals · audit · pattern_kits
```

Extends the existing clean architecture:

| Layer | Delivery OS pieces |
|-------|--------------------|
| `domain/delivery/` | Artifact schemas, phase machine, dual-control rules |
| `application/delivery/` | Service, drafting agents, system prompts |
| `infrastructure/persistence/` | `delivery_repository.py`, migration `002_delivery_os.sql` |
| `interfaces/api/` | `/v1/delivery/*` routes + schemas |
| `web/` | Delivery Console tab |

## Engagement phases

```
intake → discovery → control_review → scope_lock → build → testing → value_capture → closed
```

| Exit from | Required approved artifacts | Approvers |
|-----------|----------------------------|-----------|
| discovery | Discovery Brief | DM |
| control_review | Control & Risk Note | DM + FDE lead |
| scope_lock | Scope Package + Value Contract | DM + FDE lead each |
| testing | Test / Acceptance Scaffold | DM + FDE lead |
| value_capture | Retro / Pattern Extraction | DM + FDE lead |

Entering a phase **auto-drafts** the relevant artifacts (agent source, status `draft`).

## Core artifacts

1. **Discovery Brief** — problem, stakeholders, systems, domains, constraints, open questions  
2. **Control & Risk Note** — materiality, sensitivity, human gates, audit requirements  
3. **Scope Package** — in/out of scope, acceptance criteria, assumptions  
4. **Value Contract** — baseline/target metrics, measurement, instrumentation  
5. **Test / Acceptance Scaffold** — cases, checklist, evidence, rollback, go-live gates  
6. **Retro / Pattern Extraction** — wins/fails + reusable pattern kit payload  

Each artifact is **versioned**. Sources are audited distinctly:

- `agent_offline` / `agent_llm` — machine drafts  
- `human_edit` — DM/FDE edits (clears approval state; new version)

## API surface

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/v1/delivery/engagements` | Create (+ optional auto discovery draft) |
| `GET` | `/v1/delivery/engagements` | List |
| `GET` | `/v1/delivery/engagements/{id}` | Bundle: phase, gate, artifacts |
| `PATCH` | `/v1/delivery/engagements/{id}` | Update summary/context |
| `POST` | `/v1/delivery/engagements/{id}/advance` | Advance if gates pass |
| `POST` | `/v1/delivery/engagements/{id}/artifacts/{type}/draft` | Agent draft / redraft |
| `GET` | `/v1/delivery/engagements/{id}/artifacts` | List artifacts |
| `GET` | `/v1/delivery/artifacts/{id}` | Current version + approvals |
| `GET` | `/v1/delivery/artifacts/{id}/versions` | Full version history |
| `PATCH` | `/v1/delivery/artifacts/{id}` | Human edit → new version |
| `POST` | `/v1/delivery/artifacts/{id}/submit` | Mark `in_review` |
| `POST` | `/v1/delivery/artifacts/{id}/decide` | Approve / reject as `dm` or `fde_lead` |
| `GET` | `/v1/delivery/engagements/{id}/audit` | Evidence trail |
| `POST` | `/v1/delivery/engagements/{id}/extract-pattern` | Persist pattern kit |
| `GET` | `/v1/delivery/patterns` | Search reusable kits |
| `GET` | `/v1/delivery/patterns/{id}` | Kit detail |

## Agent prompting strategy

1. **Grounding inputs:** engagement summary/context, prior artifact bodies, top pattern kits (tag overlap).  
2. **System prompt:** control-aware, no invented figures, unknowns → open questions, provisional until human approve.  
3. **Structured output:** JSON matching `domain/delivery/artifacts.empty_body_for(type)`.  
4. **Offline-first:** deterministic scaffolds when `OPENAI_API_KEY` absent (CI + week-one MVP).  
5. **Fail closed:** LLM errors fall back to offline scaffold; never auto-approve.

Example system prompt (abbreviated) — see `application/delivery/prompts.py`:

```
You are a control-aware drafting agent for an OCFO / finance AI delivery practice.
Hard rules:
1. Output ONLY valid JSON matching the provided schema keys.
2. Do NOT invent financial figures or materiality thresholds.
3. Prefer retrieved pattern kits when clearly applicable.
4. Treat every draft as provisional until DM (+ FDE lead) sign-off.
```

## Human approval workflow

```
agent draft → (optional) human edit → submit in_review
    → role-based decide(approve|reject)
    → when all REQUIRED_APPROVALS roles approve current version → status=approved
    → phase advance allowed when exit artifacts approved
```

Reject returns status to `draft`. Editing after approvals creates a **new version** and requires re-approval.

## Pattern reuse over time

1. Engagement closes through value capture with an **approved** Retro artifact.  
2. `POST .../extract-pattern` writes a `pattern_kits` row (tags, applicable_when, anti_patterns, kit body).  
3. Future drafts call `search_kits_for_grounding(tags=...)` and inject kit summaries into the agent prompt.  
4. Kits accumulate as a practice library — no client/production side effects without human gates on the new engagement.

## File / folder structure

```
domain/delivery/
  artifacts.py          # schemas + empty bodies
  lifecycle.py          # phases, gates, dual control
application/delivery/
  prompts.py            # system prompts
  drafting.py           # offline + OpenAI drafters
  service.py            # orchestration use cases
infrastructure/persistence/
  delivery_repository.py
migrations/002_delivery_os.sql
interfaces/api/
  delivery_routes.py
  delivery_schemas.py
web/src/components/finance/DeliveryConsole.tsx
docs/DELIVERY_OS.md
tests/test_delivery_os.py
```

## Quickstart (two-person team)

```bash
# API
uvicorn interfaces.api.app:app --reload --port 8000

# UI
cd web && npm install && npm run dev
# open Delivery OS tab
```

Smoke via curl:

```bash
curl -s -X POST http://127.0.0.1:8000/v1/delivery/engagements \
  -H 'Content-Type: application/json' \
  -d '{
    "title":"Cash Reconcile",
    "client_name":"Acme OCFO",
    "dm_name":"Alex DM",
    "fde_lead_name":"Jordan FDE",
    "summary":"Governed bank–ledger reconcile",
    "context":{"tags":["reconcile","ocfo"],"systems":["bank","ledger"]}
  }'
```

## Why this shape

- **Auditable:** every agent draft and human edit is a versioned event.  
- **Control-aware:** dual human gates on finance-sensitive artifacts.  
- **Lean MVP:** SQLite default, offline drafts, React console on the existing stack.  
- **Extensible:** swap in stronger retrieval, OIDC roles, or workflow queues without changing domain rules.
