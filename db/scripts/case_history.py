"""Write the 공시 이력 of every company as the one data file the public lookup reads (ADR 4003).

    .venv/bin/python -B db/scripts/case_history.py     # writes deploy/history/data.json and copies the comparison figure beside it
"""

import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from case_sample import BACKFILL, COLLECTED, titles  # noqa: E402
from riskgraph.adapters.fact_store import behavior_cases  # noqa: E402
from riskgraph.domain.disclosure_history import KINDS, disclosure_histories, size_text  # noqa: E402

FACTS = ROOT / ".scratch/bench/facts.duckdb"
TARGET = ROOT / "deploy/history/data.json"
FIGURE = ROOT / "docs/benchmark/comparison.svg"  # the page shows the same picture as the results document


def sizes(cases: list[dict]) -> dict[str, str]:
    """The size text of each 행동 사례 that has a value, under the receipt number of its filing."""
    return {case["document_id"].removeprefix("DART-"): size_text(case["measure"], case["value"])
            for case in cases if case["value"] is not None}


def main():
    rows = titles(COLLECTED + BACKFILL)
    found = disclosure_histories(rows, sizes(behavior_cases(FACTS)(day=max(row["published_at"] for row in rows))))
    found["kinds"] = {kind: {"label": label, "lane": lane, "plain": plain} for kind, (label, lane, plain) in KINDS.items()}
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(json.dumps(found, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    shutil.copyfile(FIGURE, TARGET.with_name(FIGURE.name))
    events = [event for company in found["companies"] for event in company["events"]]
    print(json.dumps({"companies": len(found["companies"]), "with_events": sum(bool(company["events"]) for company in found["companies"]),
                      "events": len(events), "with_size": sum(bool(event[4]) for event in events), "period": found["period"],
                      "bytes": TARGET.stat().st_size}))


if __name__ == "__main__":
    main()
