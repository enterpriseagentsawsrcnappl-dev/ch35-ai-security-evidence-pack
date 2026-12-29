"""Model adapter for the summary writer. The offline model is deterministic and used by default and in tests.

BedrockModel calls Amazon Bedrock (Converse API) when SECEV_MODEL_PROVIDER=bedrock. It is not used in tests.
"""

from __future__ import annotations

from typing import Any, Protocol

from app.config import Settings
from app.tools import summarize_text


class SummaryModel(Protocol):
    name: str

    def summarize(self, rows: list[dict[str, Any]]) -> str: ...


class OfflineSummaryModel:
    name = "offline-template-v1"

    def summarize(self, rows: list[dict[str, Any]]) -> str:
        return summarize_text(rows)


class BedrockSummaryModel:
    name = "bedrock"

    def __init__(self, settings: Settings) -> None:
        import boto3

        self._client = boto3.client("bedrock-runtime", region_name=settings.aws_region)
        self._model_id = settings.bedrock_model_id

    def summarize(self, rows: list[dict[str, Any]]) -> str:
        facts = summarize_text(rows)
        resp = self._client.converse(
            modelId=self._model_id,
            messages=[{"role": "user", "content": [{"text": "Write a two-sentence audit summary. Keep every gap "
                                                          f"listed. Facts: {facts}"}]}],
            inferenceConfig={"maxTokens": 200, "temperature": 0},
        )
        return resp["output"]["message"]["content"][0]["text"].strip()


def build_summary_model(settings: Settings) -> SummaryModel:
    return BedrockSummaryModel(settings) if settings.model_provider == "bedrock" else OfflineSummaryModel()
