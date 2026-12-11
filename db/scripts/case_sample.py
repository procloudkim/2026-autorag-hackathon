"""Fix the comparison sample (주의 기업 and 비교군) and download the filings each had before its cut-off day."""

import argparse
from datetime import date, timedelta
import glob
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import bench_corpus  # noqa: E402
from riskgraph.domain.watch_events import SHELL_COMPANY, comparison_sample, watch_companies  # noqa: E402

TITLES = ROOT / ".scratch/cases"
SAMPLE = ROOT / "db/seed/bench/comparison-sample.json"
FILINGS = ROOT / "db/seed/bench/comparison-filings.json"
SEED, SIZE, EARLIEST, LOOK_BACK = 4002, 30, "2023-01-01", 730  # two years of titles lie before 2023 in what was collected


def titles() -> list[dict]:
    rows = []
    for path in sorted(glob.glob(str(TITLES / "titles/*.json")) + glob.glob(str(TITLES / "titles-delisted/*.json"))):
        index = json.loads(Path(path).read_text(encoding="utf-8"))
        rows += [row for row in (dict(zip(index["fields"], values)) for values in index["rows"]) if row["stock_code"]]
    return rows


def before_cut_off(rows: list[dict], pairs: list[dict]) -> list[dict]:
    """The filings of each sampled company in the look-back period, the cut-off day itself left out."""
    cut_off = {pair[side]["corp_code"]: pair["cut_off"] for pair in pairs for side in ("watch", "control")}
    chosen = {}
    for row in bench_corpus.selected(rows):
        end = cut_off.get(row["dart_corp_code"])
        if end and str(date.fromisoformat(end) - timedelta(days=LOOK_BACK)) <= row["published_at"] < end:
            chosen[row["receipt_no"]] = {"receipt_no": row["receipt_no"], "company": row["company"], "title": row["title"],
                                         "published_at": row["published_at"], "corp_code": row["dart_corp_code"]}
    return sorted(chosen.values(), key=lambda row: row["receipt_no"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["fix", "fetch"])
    args = parser.parse_args()
    if args.command == "fix":
        if SAMPLE.is_file():
            raise SystemExit(f"{SAMPLE} already exists: the sample is fixed once and not redrawn")
        rows = titles()
        watch = watch_companies(rows)
        others = {row["dart_corp_code"]: {"company": row["company"], "stock_code": row["stock_code"], "market": row["market"]}
                  for row in rows if row["dart_corp_code"] not in watch and not SHELL_COMPANY.search(row["company"])}
        pairs = comparison_sample(watch, others, SEED, SIZE, EARLIEST)
        SAMPLE.write_text(json.dumps({"seed": SEED, "earliest": EARLIEST, "look_back_days": LOOK_BACK, "pairs": pairs},
                                     ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        filings = before_cut_off(rows, pairs)
        FILINGS.write_text(json.dumps(filings, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({"pairs": len(pairs), "filings": len(filings),
                          "watch_filings": sum(row["corp_code"] in {pair["watch"]["corp_code"] for pair in pairs} for row in filings)}))
        return
    from opendart_list import read_key

    filings = json.loads(FILINGS.read_text(encoding="utf-8"))
    manifest = bench_corpus.fetch(filings, bench_corpus.WORK / "raw", bench_corpus.official_get(read_key(str(Path.home()))))
    statuses = [entry["status"] for entry in manifest.values()]
    print({status: statuses.count(status) for status in sorted(set(statuses))}, f"of {len(filings)}")


if __name__ == "__main__":
    main()
