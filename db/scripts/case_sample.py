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
from riskgraph.domain.watch_events import (SHELL_COMPANY, comparison_sample, market_on, matched_sets,  # noqa: E402
                                           size_bands, watch_companies)

TITLES = ROOT / ".scratch/cases"
SAMPLE = ROOT / "db/seed/bench/comparison-sample.json"
FILINGS = ROOT / "db/seed/bench/comparison-filings.json"
SEED, SIZE, EARLIEST, LOOK_BACK = 4002, 30, "2023-01-01", 730  # two years of titles lie before 2023 in what was collected
# The main comparison (ADR 4002.13): every watch company from 2022 on, a year of titles before it, four controls each.
SETS = ROOT / "db/seed/bench/comparison-sets.json"
SETS_EARLIEST, SETS_LOOK_BACK, CONTROLS = "2022-01-01", 365, 4
FINANCIALS = ROOT / ".scratch/cases/financials"
# The secondary comparison: two years before the event, possible once titles reach back to 2019.
SETS_24 = ROOT / "db/seed/bench/comparison-sets-24m.json"
SETS_24_EARLIEST, SETS_24_LOOK_BACK = "2021-01-01", 730


COLLECTED = ("titles", "titles-delisted")                       # 2021 to 2023, what the main comparison uses
BACKFILL = ("titles-2019", "titles-delisted-2019")              # 2019 and 2020, for the two-year look back only


def titles(folders: tuple[str, ...] = COLLECTED) -> list[dict]:
    rows = []
    for path in sorted(path for folder in folders for path in glob.glob(str(TITLES / folder / "*.json"))):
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


def profiles(rows: list[dict]) -> dict[str, dict]:
    """Every company with what matching needs: its filings, its watch events and its asset band per business year."""
    watch = watch_companies(rows)
    companies: dict[str, dict] = {}
    for row in rows:
        company = companies.setdefault(row["dart_corp_code"], {
            "company": row["company"], "stock_code": row["stock_code"], "filings": [], "bands": {},
            "shell": bool(SHELL_COMPANY.search(row["company"])), "first_event_day": None, "left_censored": False, "events": {}})
        company["filings"].append((row["published_at"], row["receipt_no"]))
    for code, entry in watch.items():
        companies[code].update(first_event_day=entry["first_event_day"], left_censored=entry["left_censored"], events=entry["events"])
    for path in sorted(FINANCIALS.glob("*.json")):
        year, assets = int(path.stem), json.loads(path.read_text(encoding="utf-8"))
        by_market: dict = {}
        for code, company in companies.items():  # fifths are cut within the market the company was on at year end
            by_market.setdefault(market_on(f"{year + 1}-01-01", company["filings"]), {})[code] = assets.get(code)
        for group in by_market.values():
            for code, band in size_bands(group).items():
                companies[code]["bands"][year] = band
    return companies


def fix_sets(target: Path = SETS, folders: tuple[str, ...] = COLLECTED, look_back: int = SETS_LOOK_BACK,
             earliest: str = SETS_EARLIEST) -> None:
    if target.is_file():
        raise SystemExit(f"{target} already exists: the sets are fixed once and not redrawn")
    companies = profiles(titles(folders))
    sets, left_out = matched_sets(companies, SEED, CONTROLS, look_back, earliest)
    for one in sets:  # the rules once more, on what was actually drawn
        case = one["watch"]["corp_code"]
        for control in one["controls"]:
            other = companies[control["corp_code"]]
            assert control["corp_code"] != case and not other["shell"] and not other["left_censored"]
            assert not other["first_event_day"] or other["first_event_day"] > one["cut_off"]
            assert market_on(one["cut_off"], other["filings"]) == one["market"]
            assert other["bands"].get(int(one["cut_off"][:4]) - 1, -1) == one["band"]
    target.write_text(json.dumps({"seed": SEED, "earliest": earliest, "look_back_days": look_back, "controls": CONTROLS,
                                  "title_folders": list(folders),
                                  "left_out": left_out, "sets": sets}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    count = lambda key: dict(sorted(__import__("collections").Counter(one[key] for one in sets).items()))  # noqa: E731
    print(json.dumps({"sets": len(sets), "left_out": left_out, "by_stratum": count("stratum"), "by_market": count("market"),
                      "by_band": {str(band): total for band, total in count("band").items()},
                      "controls_per_set": dict(sorted(__import__("collections").Counter(len(one["controls"]) for one in sets).items())),
                      "distinct_controls": len({control["corp_code"] for one in sets for control in one["controls"]})}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["fix", "fetch", "sets", "sets24"])
    args = parser.parse_args()
    if args.command == "sets":
        fix_sets()
        return
    if args.command == "sets24":
        fix_sets(SETS_24, COLLECTED + BACKFILL, SETS_24_LOOK_BACK, SETS_24_EARLIEST)
        return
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
