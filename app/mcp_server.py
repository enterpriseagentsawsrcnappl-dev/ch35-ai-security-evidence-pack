"""MCP server exposing the evidence tools (Model Context Protocol, official Python SDK / FastMCP).

Run over stdio for an MCP client:  python -m app.mcp_server
Each tool takes `role`, which the host passes after its own check; `authorize` still applies.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from app import tools as evidence_tools
from app.agent import EvidenceAgent
from app.config import get_settings
from app.seed import StubEvidenceSource, seed
from app.store import Store, build_store

mcp = FastMCP("ai-security-evidence")
_store: Store | None = None
_agent: EvidenceAgent | None = None


def bind(store: Store, agent: EvidenceAgent) -> None:
    global _store, _agent
    _store, _agent = store, agent


def _s() -> Store:
    global _store, _agent
    if _store is None or _agent is None:
        settings = get_settings()
        store = build_store(settings.database_url)
        seed(store)
        bind(store, EvidenceAgent(store, StubEvidenceSource(), _default_model()))
    assert _store is not None
    return _store


def _default_model():
    from app.llm import OfflineSummaryModel
    return OfflineSummaryModel()


@mcp.tool(name="controls.list")
def controls_list(role: str) -> list[dict[str, Any]]:
    """The AI security control catalogue. Requires the read permission."""
    evidence_tools.authorize(role, "read")
    return evidence_tools.list_controls(_s())


@mcp.tool(name="evidence.collect")
def evidence_collect(role: str, control_id: str) -> list[dict[str, Any]]:
    """Read-only evidence for one control (not stored). Requires the read permission."""
    evidence_tools.authorize(role, "read")
    control = next((c for c in evidence_tools.list_controls(_s()) if c["id"] == control_id), None)
    if control is None:
        return []
    found = evidence_tools.collect_evidence(StubEvidenceSource(), [control])
    return found[control_id]


@mcp.tool(name="pack.generate")
def pack_generate(role: str, requested_by: str) -> dict[str, Any]:
    """Generate and store an evidence pack. Requires the generate permission."""
    evidence_tools.authorize(role, "generate")
    _s()
    assert _agent is not None
    return _agent.generate(requested_by).pack


@mcp.tool(name="pack.verify")
def pack_verify(role: str, pack_id: str) -> dict[str, Any] | None:
    """Check that a stored pack still matches its SHA-256 hash. Requires the read permission."""
    evidence_tools.authorize(role, "read")
    return evidence_tools.verify_pack(_s(), pack_id)


if __name__ == "__main__":
    mcp.run()
