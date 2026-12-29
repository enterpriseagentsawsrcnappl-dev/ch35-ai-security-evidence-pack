"""AWS evidence adapter: read-only boto3 calls, used only when SECEV_EVIDENCE_SOURCE=aws.

Not exercised by the unit tests (they never call AWS). The policy document below is what the
agent's IAM role should carry; a unit test checks that it contains no write action.
"""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.tools import READ_ONLY_ACTIONS


def agent_role_policy() -> dict[str, Any]:
    return {
        "Version": "2012-10-17",
        "Statement": [{"Sid": "ReadOnlyEvidence", "Effect": "Allow", "Action": list(READ_ONLY_ACTIONS), "Resource": "*"}],
    }


class AwsEvidenceSource:
    """Reads Config compliance and CloudTrail events for a control. Bounded timeouts and retries."""

    name = "aws"

    def __init__(self, settings: Settings) -> None:
        import boto3
        from botocore.config import Config

        cfg = Config(connect_timeout=settings.aws_timeout_seconds, read_timeout=settings.aws_timeout_seconds,
                     retries={"max_attempts": settings.aws_max_attempts, "mode": "standard"})
        self._config = boto3.client("config", region_name=settings.aws_region, config=cfg)
        self._trail = boto3.client("cloudtrail", region_name=settings.aws_region, config=cfg)

    def fetch(self, control: dict[str, Any]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        details = self._config.get_compliance_details_by_config_rule(ConfigRuleName=control["config_rule"])
        for result in details.get("EvaluationResults", []):
            if result["ComplianceType"] == "COMPLIANT":
                items.append({"ref": result["EvaluationResultIdentifier"]["EvaluationResultQualifier"]["ResourceId"], "kind": "config-rule"})
        events = self._trail.lookup_events(LookupAttributes=[{"AttributeKey": "EventName", "AttributeValue": control["event_name"]}], MaxResults=5)
        for event in events.get("Events", []):
            items.append({"ref": event["EventId"], "kind": "cloudtrail"})
        return items
