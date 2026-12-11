"""Collect model proposals for the table rows the rules could not read. Paid: stops at the budget."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import bench_corpus  # noqa: E402
import fact_build  # noqa: E402
from riskgraph.adapters.openai_proposal import propose  # noqa: E402
from riskgraph.adapters.qwen import read_private  # noqa: E402
from riskgraph.domain.fact_proposal import offered  # noqa: E402
from riskgraph.domain.table_facts import personal, unread_rows  # noqa: E402

CACHE = ROOT / ".scratch/bench/proposals"
# Assumed upper-bound prices in USD per million tokens (input, output). The real bill is on the provider's
# dashboard; these only make the stop rule err on the side of stopping early.
PRICE = (15, 75)
LARGEST = 300  # cells; bigger tables are left unread


def spent(usages) -> float:
    return sum(usage["input_tokens"] * PRICE[0] + usage["output_tokens"] * PRICE[1] for usage in usages) / 1_000_000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--budget", type=float, required=True, help="stop once the assumed spend reaches this many USD")
    parser.add_argument("--limit", type=int, default=None, help="at most this many new tables")
    args = parser.parse_args()
    key = read_private(Path.home() / ".config/riskgraph/openai.key").strip()
    CACHE.mkdir(parents=True, exist_ok=True)
    usages = [table["usage"] for path in CACHE.glob("*.json") for table in json.loads(path.read_text(encoding="utf-8")).values()]
    asked = failed = skipped = withheld = 0
    raw = bench_corpus.WORK / "raw"
    for row in bench_corpus.selected(bench_corpus.index_rows()):
        archive, target = raw / f"{row['receipt_no']}.zip", CACHE / f"{row['receipt_no']}.json"
        if not archive.is_file():
            continue
        saved = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else {}
        for number, table in enumerate(fact_build.tables(archive.read_bytes())):
            unread = unread_rows(table)
            if not unread or str(number) in saved:
                continue
            cells = offered(table)
            if any(personal(cell["text"], cell["text"]) for cell in cells.values()):
                withheld += 1  # a table that names or could reach a person is not sent to an outside service
                continue
            if len(cells) > LARGEST:
                skipped += 1
                continue
            if spent(usages) >= args.budget or (args.limit is not None and asked >= args.limit):
                print(json.dumps({"asked": asked, "failed": failed, "skipped_large": skipped, "withheld_personal": withheld, "assumed_usd": round(spent(usages), 2),
                                  "stopped": True}))
                return
            proposals, usage = propose(key, cells, unread)
            asked += 1
            usages.append(usage)
            if proposals is None:
                failed += 1
                continue  # not cached, so the next run asks again
            saved[str(number)] = {"proposals": proposals, "usage": usage}
            target.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"asked": asked, "failed": failed, "skipped_large": skipped, "withheld_personal": withheld, "assumed_usd": round(spent(usages), 2), "stopped": False}))


if __name__ == "__main__":
    main()
