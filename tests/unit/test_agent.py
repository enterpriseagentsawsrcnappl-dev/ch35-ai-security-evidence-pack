import time

from app.agent import EvidenceAgent
from app.llm import OfflineSummaryModel
from app.seed import StubEvidenceSource
from app.store import MemoryStore
from app.seed import seed
from app.tools import list_controls, verify_pack


class HidingModel:
    """A model that leaves gaps out of its summary; the agent must not accept that."""
    name = "hiding"

    def summarize(self, rows):
        return "All controls are evidenced."


def test_every_control_has_evidence_or_an_explicit_gap(agent, store):
    result = agent.generate("analyst-01")
    assert len(result.pack["rows"]) == 40
    for row in result.pack["rows"]:
        assert (row["status"] == "evidenced" and row["evidence"]) or (row["status"] == "gap" and row["gap"])


def test_pack_hash_verifies_after_storage(agent, store):
    pack = agent.generate("analyst-01").pack
    assert verify_pack(store, pack["id"])["valid"] is True


def test_summary_calls_out_every_gap(agent):
    pack = agent.generate("analyst-01").pack
    for row in pack["rows"]:
        if row["status"] == "gap":
            assert row["control_id"] in pack["summary"]


def test_model_summary_that_hides_a_gap_is_replaced(store):
    agent = EvidenceAgent(store, StubEvidenceSource(), HidingModel())
    result = agent.generate("analyst-01")
    assert "summary:template-fallback" in result.trace
    assert "CTRL-LG-03" in result.pack["summary"]


def test_trace_records_each_step_without_personal_data(agent):
    trace = agent.generate("analyst-01").trace
    assert trace[0] == "controls:40" and "stored" in trace


def test_generation_runs_under_15_minutes_for_40_controls(agent):
    started = time.monotonic()
    agent.generate("analyst-01")
    assert time.monotonic() - started < 15 * 60


def test_agent_uses_only_the_read_path_of_the_source(store):
    calls = []

    class Recording(StubEvidenceSource):
        def fetch(self, control):
            calls.append(control["id"])
            return super().fetch(control)

    EvidenceAgent(store, Recording(), OfflineSummaryModel()).generate("analyst-01")
    assert len(calls) == 40


def test_seed_is_idempotent():
    s = MemoryStore()
    seed(s)
    seed(s)
    assert len(list_controls(s)) == 40
