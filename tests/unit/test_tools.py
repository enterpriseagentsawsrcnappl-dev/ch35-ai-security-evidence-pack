import pytest

from app.aws import agent_role_policy
from app.seed import CONTROLS, MISSING, UNAVAILABLE, StubEvidenceSource
from app.tools import (READ_ONLY_ACTIONS, WRITE_VERBS, authorize, collect_evidence, list_controls, map_evidence,
                       mask_sensitive, store_pack, verify_pack)


def test_mask_sensitive_hides_account_numbers_and_emails():
    text = mask_sensitive("account 123456789012 owner jane.doe@example.com")
    assert "123456789012" not in text and "jane.doe" not in text
    assert "9012" in text


def test_list_controls_returns_the_forty_seeded_controls(store):
    assert len(list_controls(store)) == 40


def test_collect_records_source_failure_as_error_not_success():
    found = collect_evidence(StubEvidenceSource(), [c for c in CONTROLS if c["id"] in UNAVAILABLE])
    assert found["CTRL-AC-04"] == [{"error": "TimeoutError", "source": "stub"}]


def test_map_evidence_gives_gap_with_reason_for_failed_control():
    rows = map_evidence([{"id": "C1", "title": "t"}], {"C1": [{"error": "TimeoutError", "source": "stub"}]})
    assert rows[0]["status"] == "gap" and rows[0]["gap"] == "source error: TimeoutError"


def test_map_evidence_gives_gap_when_nothing_is_found():
    rows = map_evidence([{"id": "C1", "title": "t"}], {"C1": []})
    assert rows[0]["gap"] == "no evidence found"


def test_authorize_denies_unknown_role_and_ungranted_action():
    with pytest.raises(PermissionError):
        authorize(None, "read")
    with pytest.raises(PermissionError):
        authorize("auditor", "generate")
    with pytest.raises(PermissionError):
        authorize("intruder", "read")


def test_read_only_actions_contain_no_write_verbs():
    for action in READ_ONLY_ACTIONS:
        verb = action.split(":")[1]
        assert not any(verb.startswith(w) for w in WRITE_VERBS), action


def test_agent_role_policy_document_has_no_write_action():
    actions = agent_role_policy()["Statement"][0]["Action"]
    assert actions == list(READ_ONLY_ACTIONS)
    assert all(not a.split(":")[1].startswith(tuple(WRITE_VERBS)) for a in actions)


def test_stored_pack_hash_verifies_and_tampering_is_detected(store):
    rows = map_evidence(list_controls(store), {})
    pack = store_pack(store, rows, "summary", "analyst-01")
    assert verify_pack(store, pack["id"])["valid"] is True
    store.put("pack", {**pack, "summary": "edited"})
    assert verify_pack(store, pack["id"])["valid"] is False


def test_verify_unknown_pack_returns_none(store):
    assert verify_pack(store, "missing") is None


def test_seeded_missing_controls_are_gaps(store):
    controls = list_controls(store)
    rows = map_evidence(controls, collect_evidence(StubEvidenceSource(), controls))
    gaps = {r["control_id"] for r in rows if r["status"] == "gap"}
    assert gaps == MISSING | UNAVAILABLE
