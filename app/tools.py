"""Tools for the evidence pack. Each tool is plain Python; the agent, the REST API and the MCP server share them.

Read-only rule: evidence sources expose only read methods (see `READ_ONLY_ACTIONS` and the policy
document in `aws.py`). Nothing in this module changes an AWS resource. The only writes are to our own
store: evidence, the pack and its hash.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any, Protocol

from app.store import Store

ACCOUNT_RE = re.compile(r"\b\d{12}\b")  # AWS account numbers
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

# Every AWS action the evidence agent may use. The policy test checks that none of them writes.
READ_ONLY_ACTIONS = (
    "securityhub:GetFindings",
    "config:GetComplianceDetailsByConfigRule",
    "cloudtrail:LookupEvents",
)
WRITE_VERBS = ("Create", "Delete", "Put", "Update", "Modify", "Tag", "Attach", "Detach", "Remove", "Enable", "Disable", "Set", "Start", "Stop")


class EvidenceSource(Protocol):
    name: str

    def fetch(self, control: dict[str, Any]) -> list[dict[str, Any]]: ...


def mask_sensitive(text: str) -> str:
    """Account numbers and e-mail addresses never reach a stored pack or a reply."""
    text = ACCOUNT_RE.sub(lambda m: "************" + m.group(0)[-4:], text)
    return EMAIL_RE.sub("[masked-email]", text)


def list_controls(store: Store) -> list[dict[str, Any]]:
    return sorted(store.list("control"), key=lambda c: c["id"])


def collect_evidence(source: EvidenceSource, controls: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Read evidence for each control. A source failure becomes a recorded error, never a success."""
    found: dict[str, list[dict[str, Any]]] = {}
    for control in controls:
        try:
            items = source.fetch(control)
        except Exception as exc:  # the failure is reported as a gap below
            items = [{"error": type(exc).__name__}]
        found[control["id"]] = [{**item, "source": source.name} for item in items]
    return found


def map_evidence(controls: list[dict[str, Any]], found: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """One row per control: its evidence with sources, or an explicit gap with the reason."""
    rows = []
    for control in controls:
        items = found.get(control["id"], [])
        errors = [i["error"] for i in items if "error" in i]
        good = [i for i in items if "error" not in i]
        if good:
            status, gap = "evidenced", None
        elif errors:
            status, gap = "gap", f"source error: {errors[0]}"
        else:
            status, gap = "gap", "no evidence found"
        rows.append({
            "control_id": control["id"], "title": control["title"], "status": status, "gap": gap,
            "evidence": [{"source": e["source"], "ref": mask_sensitive(str(e.get("ref", "")))} for e in good],
        })
    return rows


def summarize_text(rows: list[dict[str, Any]]) -> str:
    gaps = [r for r in rows if r["status"] == "gap"]
    return (f"{len(rows) - len(gaps)} of {len(rows)} controls evidenced. "
            + ("Gaps: " + "; ".join(f"{r['control_id']} ({r['gap']})" for r in gaps) if gaps else "No gaps."))


def canonical(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def pack_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(payload).encode()).hexdigest()


def store_pack(store: Store, rows: list[dict[str, Any]], summary: str, requested_by: str) -> dict[str, Any]:
    generated_at = datetime.now(timezone.utc).isoformat()
    body = {"generated_at": generated_at, "requested_by": requested_by, "summary": mask_sensitive(summary), "rows": rows}
    record = store.put("pack", {**body, "sha256": pack_hash(body)})
    return record


def verify_pack(store: Store, pack_id: str) -> dict[str, Any] | None:
    pack = store.get("pack", pack_id)
    if pack is None:
        return None
    body = {k: pack[k] for k in ("generated_at", "requested_by", "summary", "rows")}
    return {"pack_id": pack_id, "valid": pack_hash(body) == pack["sha256"], "sha256": pack["sha256"]}


ROLE_ACTIONS = {
    "compliance-analyst": {"read", "generate"},
    "control-owner": {"read"},
    "auditor": {"read"},
}


def authorize(role: str | None, action: str) -> None:
    """Deny by default: unknown roles and actions not granted to a role raise PermissionError."""
    if not role or action not in ROLE_ACTIONS.get(role, set()):
        raise PermissionError(f"role {role!r} may not {action}")
