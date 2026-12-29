# Request flow

This diagram follows one evidence pack request from the REST API through the role check, the evidence agent, the evidence source, the summary model and the store, and back as a response. The role is read from the `X-Role` header, and a role without the generate permission gets a 403 before any evidence is read. Any evidence read that fails is recorded as a gap, never as a success.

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
