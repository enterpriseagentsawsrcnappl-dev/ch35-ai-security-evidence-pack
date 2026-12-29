# AI Security Governance Evidence Pack (ch35)

A small agent that gathers read-only evidence for a list of AI security controls, maps each piece of
evidence to its control, writes a summary that calls out every gap, and stores the pack with a SHA-256
hash so an auditor can check it later. The domain is regulated enterprise compliance. All data is synthetic.

PRD: [PRD-CH35-AI-SECURITY-EVIDENCE-PACK](../../../PRDs/PRD-CH35-AI-SECURITY-EVIDENCE-PACK.md)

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

Postgres (pgvector image, no vector columns are needed by this PRD) listens on port 25035.
The demo database password in `docker-compose.yml` is local only.

## Tests

```
python -m pytest -q tests/unit --cov=app --cov-report=term
```

Measured: **32 passed**. Line coverage of `app/` is **84%** overall; **86%** when `app/aws.py`
(the AWS branch, excluded by convention) is left out. `PostgresStore` is covered by the compose check, not by unit tests.

Unit tests map to PRD acceptance criteria:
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
- AWS Security Hub, AWS Audit Manager and Amazon S3 (evidence store) are named in the PRD but are not called in code. Security Hub is only in the policy document.
- Live-account acceptance (the 15-minute target against real accounts) and the infrastructure-as-code deployment from PRD section 9 step 3.
- Dashboards, runbook and certification decisions are out of scope in the PRD.
