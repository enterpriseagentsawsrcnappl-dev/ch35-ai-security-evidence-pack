import asyncio

import pytest

from app import mcp_server
from app.agent import EvidenceAgent
from app.llm import OfflineSummaryModel
from app.seed import StubEvidenceSource, seed
from app.store import MemoryStore


@pytest.fixture(autouse=True)
def bound():
    store = MemoryStore()
    seed(store)
    mcp_server.bind(store, EvidenceAgent(store, StubEvidenceSource(), OfflineSummaryModel()))


def test_mcp_server_exposes_the_four_evidence_tools():
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert names == {"controls.list", "evidence.collect", "pack.generate", "pack.verify"}


def test_mcp_controls_list_call_returns_forty():
    result = asyncio.run(mcp_server.mcp.call_tool("controls.list", {"role": "auditor"}))
    assert str(result).count("CTRL-") >= 40


def test_mcp_pack_generate_is_denied_for_auditor():
    with pytest.raises(Exception, match="may not generate"):
        asyncio.run(mcp_server.mcp.call_tool("pack.generate", {"role": "auditor", "requested_by": "x"}))
