# AI Security Governance Evidence Pack (ch35)

A small agent that gathers read-only evidence for a list of AI security controls, maps each piece of
evidence to its control, writes a summary that calls out every gap, and stores the pack with a SHA-256
hash so an auditor can check it later. The domain is regulated enterprise compliance. All data is synthetic.

## Architecture and flow diagrams

### Architecture

Full description: [docs/architecture.md](docs/architecture.md)

```mermaid
flowchart LR
    RL["Caller with X-Role header"] --> API["FastAPI app (app/main.py)"]
    MC["MCP client with role argument"] --> MCP["FastMCP server (app/mcp_server.py)"]
    API --> AZ["authorize(role, action), deny by default (app/tools.py)"]
    MCP --> AZ
    API --> EA["EvidenceAgent (app/agent.py)"]
    MCP --> EA
    EA --> TL["Tools (app/tools.py): list_controls, collect_evidence, map_evidence, store_pack, verify_pack"]
    EA --> SM["SummaryModel (app/llm.py): OfflineSummaryModel or BedrockSummaryModel"]
    EA --> ES["StubEvidenceSource, default synthetic source (app/seed.py)"]
    EA -.-> AWS["AwsEvidenceSource (app/aws.py): Config and CloudTrail reads, not run by tests"]
    TL --> ST[("Store: PostgreSQL records, MemoryStore in tests")]
```

### Request flow

Full description: [docs/request-flow.md](docs/request-flow.md)

```mermaid
sequenceDiagram
    participant U as Compliance analyst
    participant API as FastAPI (app/main.py)
    participant AZ as authorize (app/tools.py)
    participant EA as EvidenceAgent (app/agent.py)
    participant SRC as EvidenceSource (app/seed.py or app/aws.py)
    participant SM as SummaryModel (app/llm.py)
    participant ST as Store (app/store.py)
    U->>API: POST /v1/packs with X-Role
    API->>AZ: require generate
    alt role not allowed
        AZ-->>API: denied
        API-->>U: 403 forbidden
    else role allowed
        API->>EA: generate(requested_by)
        EA->>ST: list control catalogue
        EA->>SRC: collect read-only evidence per control
        SRC-->>EA: evidence, or an error that becomes a gap
        EA->>EA: map each control to evidence or gap
        EA->>SM: summarize rows
        EA->>EA: check that every gap is named, else use template summary
        EA->>ST: store pack with SHA-256 hash
        EA-->>API: pack and trace
        API-->>U: 201 GenerateOut
    end
```

### Agentic flow

Full description: [docs/agentic-flow.md](docs/agentic-flow.md)

```mermaid
stateDiagram-v2
    [*] --> Listed: list controls
    Listed --> Collected: collect read-only evidence
    Collected --> Mapped: map each control to evidence or gap
    Mapped --> ModelSummary: model summarizes rows
    ModelSummary --> Checked: check every gap is named
    Checked --> Stored: all gaps named, store hashed pack
    Checked --> TemplateSummary: a gap is missing from summary
    TemplateSummary --> Stored: template summary, store hashed pack
    Stored --> [*]
```

### MCP and agent invocations

Full description: [docs/mcp-agent-invocations.md](docs/mcp-agent-invocations.md)

```mermaid
sequenceDiagram
    participant C as MCP client
    participant M as FastMCP (app/mcp_server.py)
    participant AZ as authorize (app/tools.py)
    participant EA as EvidenceAgent (app/agent.py)
    participant ST as Store (app/store.py)
    C->>M: tool controls.list(role)
    M->>AZ: authorize(role, read)
    M->>ST: list control catalogue
    M-->>C: 40 controls
    C->>M: tool pack.generate(role, requested_by)
    M->>AZ: authorize(role, generate)
    M->>EA: generate(requested_by)
    EA->>ST: store hashed pack
    M-->>C: pack and trace
    C->>M: tool pack.verify(role, pack_id)
    M->>AZ: authorize(role, read)
    M->>ST: read stored pack and recompute hash
    M-->>C: valid flag or no result
```

## Architecture

```
X-Role header ──> FastAPI / FastMCP ──> authorize(role, action)   deny by default
                                      │
                         EvidenceAgent (app/agent.py, plain loop, no approval gate)
                 list controls -> collect evidence (read-only) -> map to control or gap
                 -> summarise (checked: a summary that hides a gap is replaced) -> store hashed pack
                                      │
          tools.py (shared by REST and MCP)      EvidenceSource
                                      ├── StubEvidenceSource (default, synthetic, offline)
                                      └── AwsEvidenceSource (app/aws.py: Config + CloudTrail reads)
                                      │
                         Store: MemoryStore (tests) / PostgresStore (compose)
```

- **Read-only.** The agent's evidence reads are `config:GetComplianceDetailsByConfigRule` and
  `cloudtrail:LookupEvents`. `securityhub:GetFindings` is in the agent policy document (`app/aws.py`),
  but the code path that calls it is not implemented yet. A unit test checks that no action in the
  policy has a write verb.
- **Failures are gaps.** A source error becomes `gap: source error: <type>`, never a success.
- **Masking.** 12-digit account numbers and e-mail addresses are masked before any pack is stored.
- **Hash.** The pack body is canonical JSON hashed with SHA-256. `GET /v1/packs/{id}/verify` recomputes it.
- **Roles.** `compliance-analyst` may generate and read; `control-owner` and `auditor` may read only.

## Endpoints

Swagger UI: http://localhost:19035/docs (OpenAPI at `/openapi.json`). Protected routes need `X-Role`.

| Method | Path | Role | Purpose |
|---|---|---|---|
| GET | `/health/live` | none | liveness |
| GET | `/health/ready` | none | readiness, model and source |
| GET | `/v1/controls` | read | control catalogue (40 synthetic controls) |
| POST | `/v1/packs` | generate | run the agent, store a pack, return pack and trace |
| GET | `/v1/packs` | read | list stored packs |
| GET | `/v1/packs/{pack_id}/verify` | read | check the stored hash |

Errors use `{"code", "message"}`: 401 `unauthenticated`, 403 `forbidden`, 404 `not_found`.

## MCP tools

`python -m app.mcp_server` (stdio). Each tool takes `role`.

| Tool | Permission | Purpose |
|---|---|---|
| `controls.list` | read | control catalogue |
| `evidence.collect` | read | read-only evidence for one control (not stored) |
| `pack.generate` | generate | run the agent and store a pack |
| `pack.verify` | read | verify a stored pack's hash |

## Run with Docker Compose

```
docker compose up --build
curl http://localhost:19035/health/live
```

Postgres (pgvector image, no vector columns are needed by this project) listens on port 25035.
The demo database password in `docker-compose.yml` is local only.

## Tests

```
python -m pytest -q tests/unit --cov=app --cov-report=term
```

Measured: **32 passed**. Line coverage of `app/` is **84%** overall; **86%** when `app/aws.py`
(the AWS branch, excluded by convention) is left out. `PostgresStore` is covered by the compose check, not by unit tests.

Unit tests map to acceptance criteria:
- every control has evidence or an explicit gap; pack hash verifies after storage; summary calls out every gap
- generation runs under 15 minutes for 40 controls (offline timing check only)
- the agent role has no write permission (policy test); read-only actions contain no write verb
- safety: source failure is a gap; masking of account numbers and e-mail; deny by default for roles; tampered pack fails verification

## Docker verification (measured)

- `GET /health/live` returned `{"status":"ok"}`.
- `GET /v1/controls` (role `auditor`) returned the 40 controls.
- `POST /v1/packs` (role `compliance-analyst`) returned 201 with "36 of 40 controls evidenced" and the gaps listed; `GET /v1/packs/{id}/verify` returned `valid: true`.

## Not exercised

- AWS calls: `AwsEvidenceSource` (Config and CloudTrail) and `BedrockSummaryModel` are not called by any test; they need AWS credentials.
- AWS Security Hub, AWS Audit Manager and Amazon S3 (evidence store) are named in the target design but are not called in code. Security Hub is only in the policy document.
- Live-account acceptance (the 15-minute target against real accounts) and the infrastructure-as-code deployment planned for the target design.
- Dashboards, runbook and certification decisions are out of scope for this project.
