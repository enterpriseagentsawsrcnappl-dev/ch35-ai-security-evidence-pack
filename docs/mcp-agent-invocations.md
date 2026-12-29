# MCP agent invocations

This sequence diagram shows how an MCP client calls the four tools in `app/mcp_server.py`. Each tool takes a `role` argument and runs `authorize` first, the same check as the REST routes. Only `pack.generate` runs the evidence agent, and the other tools read the catalogue, read one control's evidence, or verify a stored hash.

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
