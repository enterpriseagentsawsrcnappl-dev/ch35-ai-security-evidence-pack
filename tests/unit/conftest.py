import pytest

from app.agent import EvidenceAgent
from app.config import Settings
from app.llm import OfflineSummaryModel
from app.seed import StubEvidenceSource, seed
from app.store import MemoryStore


@pytest.fixture
def store():
    s = MemoryStore()
    seed(s)
    return s


@pytest.fixture
def settings():
    return Settings(model_provider="offline", evidence_source="stub")


@pytest.fixture
def agent(store):
    return EvidenceAgent(store, StubEvidenceSource(), OfflineSummaryModel())
