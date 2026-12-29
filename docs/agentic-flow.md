# Agentic flow

This state diagram shows the single pass that `EvidenceAgent.generate` makes for one pack. The agent collects evidence, maps every control to evidence or a gap, and writes a summary. If the model summary leaves out a gap, the template summary replaces it before the pack is stored. The agent has no write permission on any AWS resource.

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
