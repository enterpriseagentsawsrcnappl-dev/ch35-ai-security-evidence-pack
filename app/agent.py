"""Evidence reporting agent: one plain function-calling loop, no approval gate.

Steps: list controls -> collect read-only evidence -> map each control to evidence or a gap ->
write a summary (checked so no gap is hidden) -> store the hashed pack. The agent holds no write
permission on any AWS resource; its only writes go to our own store.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.llm import SummaryModel
from app.store import Store
from app.tools import collect_evidence, list_controls, map_evidence, store_pack, summarize_text
from app.tools import EvidenceSource


@dataclass
class PackResult:
    pack: dict[str, Any]
    trace: list[str] = field(default_factory=list)


class EvidenceAgent:
    def __init__(self, store: Store, source: EvidenceSource, model: SummaryModel) -> None:
        self._store = store
        self._source = source
        self._model = model

    def generate(self, requested_by: str) -> PackResult:
        trace: list[str] = []
        controls = list_controls(self._store)
        trace.append(f"controls:{len(controls)}")
        found = collect_evidence(self._source, controls)
        trace.append(f"collected:{self._source.name}")
        rows = map_evidence(controls, found)
        gaps = [r["control_id"] for r in rows if r["status"] == "gap"]
        trace.append(f"gaps:{len(gaps)}")

        summary = self._model.summarize(rows)
        if any(gap_id not in summary for gap_id in gaps):
            # A model summary that hides a gap is replaced by the template summary.
            summary = summarize_text(rows)
            trace.append("summary:template-fallback")
        else:
            trace.append(f"summary:{self._model.name}")

        pack = store_pack(self._store, rows, summary, requested_by)
        trace.append("stored")
        return PackResult(pack=pack, trace=trace)
