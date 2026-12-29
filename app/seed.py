"""Demo data: a synthetic list of 40 AI security controls and a stub evidence source. No real account data."""

from __future__ import annotations

from typing import Any

from app.store import Store

FAMILIES = {
    "AC": ("Access control", "AccessKeyRotation", "ConsoleLogin"),
    "LG": ("Logging", "CloudTrailEnabled", "StopLogging"),
    "EN": ("Encryption", "S3EncryptionEnabled", "PutBucketEncryption"),
    "CF": ("Configuration", "RestrictedCommonPorts", "AuthorizeSecurityGroupIngress"),
}


def build_controls() -> list[dict[str, Any]]:
    controls = []
    for family, (label, rule, event) in FAMILIES.items():
        for n in range(1, 11):
            controls.append({
                "id": f"CTRL-{family}-{n:02d}",
                "title": f"{label} control {n}",
                "config_rule": f"synthetic-{rule.lower()}-{n}",
                "event_name": event,
            })
    return controls


CONTROLS = build_controls()

# Synthetic evidence: every control except the ones listed in MISSING has one item.
MISSING = {"CTRL-LG-03", "CTRL-EN-06", "CTRL-CF-09"}
UNAVAILABLE = {"CTRL-AC-04"}  # the stub source errors for this control, to test failure reporting


class StubEvidenceSource:
    """Offline evidence source. Returns synthetic references; raises for UNAVAILABLE controls."""

    name = "stub"

    def fetch(self, control: dict[str, Any]) -> list[dict[str, Any]]:
        if control["id"] in UNAVAILABLE:
            raise TimeoutError("stub source timed out")
        if control["id"] in MISSING:
            return []
        return [{"ref": f"stub://{control['config_rule']}", "kind": "config-rule"}]


def seed(store: Store) -> None:
    if store.list("control"):
        return
    for control in CONTROLS:
        store.put("control", control)
