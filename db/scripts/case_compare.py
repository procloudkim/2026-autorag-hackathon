"""Compare 주의 기업 with their 비교군: which 행동 공시 appeared in the year before the first watch event."""

import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from case_sample import BACKFILL, COLLECTED, SETS, SETS_24, titles  # noqa: E402
from riskgraph.domain.watch_events import behaviour_filing, benjamini_hochberg, comparison  # noqa: E402

# Fixed before any result was seen (ADR 4002.14). The other behaviours are reported for reference only.
PRIMARY = ("convertible_bond_issue", "controlling_stake_pledged", "lending", "controlling_shareholder_change")
FALSE_DISCOVERY_RATE = 0.05


def report(sets: list[dict], by_company: dict, include_subsidiary: bool = False) -> dict:
    found = comparison(sets, by_company, include_subsidiary)
    kept = benjamini_hochberg({kind: found[kind]["p_value"] for kind in PRIMARY}, FALSE_DISCOVERY_RATE)
    for kind, row in found.items():
        row["primary"], row["kept"] = kind in PRIMARY, kind in kept
    return {"sets": len(sets), "behaviours": found}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="keep this run under docs/benchmark/runs/")
    parser.add_argument("--show", type=int, default=0, help="print the behaviour filings of this many seeded sets, to recount by hand")
    parser.add_argument("--two-years", action="store_true", help="the secondary comparison: two years before the event")
    args = parser.parse_args()
    fixed = json.loads((SETS_24 if args.two_years else SETS).read_text(encoding="utf-8"))
    sets, by_company = fixed["sets"], {}
    for row in titles(COLLECTED + BACKFILL if args.two_years else COLLECTED):
        by_company.setdefault(row["dart_corp_code"], []).append((row["published_at"], row["title"]))
    result = {"run": "case-compare-two-years" if args.two_years else "case-compare", "seed": fixed["seed"], "look_back_days": fixed["look_back_days"], "primary": list(PRIMARY),
              "all": report(sets, by_company),
              "severe": report([one for one in sets if one["stratum"] == "severe"], by_company),
              "unfaithful_only": report([one for one in sets if one["stratum"] == "unfaithful_only"], by_company),
              "with_subsidiaries": report(sets, by_company, include_subsidiary=True),
              "without_konex": report([one for one in sets if one["market"] != "N"], by_company)}
    print(json.dumps(result, ensure_ascii=False))
    for one in random.Random(fixed["seed"]).sample(sets, args.show):
        print(f"\n== {one['watch']['company']} cut-off {one['cut_off']} window from {one['window_start']}")
        for role, member in [("watch", one["watch"]), *[("control", control) for control in one["controls"]]]:
            inside = [(day, title) for day, title in sorted(by_company.get(member["corp_code"], []))
                      if one["window_start"] <= day < one["cut_off"] and behaviour_filing(title)]
            print(f"  {role} {member['company']}: {inside}")
    if args.record:
        target = ROOT / f"docs/benchmark/runs/{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{result['run']}.json"
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(target)


if __name__ == "__main__":
    main()
