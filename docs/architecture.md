# Architecture

This diagram shows the components of the AI security evidence service and how read-only evidence becomes a hashed pack. The REST API and the MCP server both check the role before any work, and the evidence agent reads from one evidence source chosen at startup. The default source is a synthetic stub, and the AWS source is not called by the unit tests. The store is PostgreSQL records, with an in-memory store in tests.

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
