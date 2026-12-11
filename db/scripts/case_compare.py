"""Compare 주의 기업 with their 비교군: which 행동 공시 appeared in the year before the first watch event."""

import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import case_allotment  # noqa: E402
from case_sample import BACKFILL, COLLECTED, SETS, SETS_24, titles  # noqa: E402
from riskgraph.domain.watch_events import (ALLOTMENT_RULES, BEHAVIOUR_RULES, BEHAVIOUR_RULES_V2, NOT_ITS_OWN_EVENT, TitleRules,  # noqa: E402
                                           allotment_titles, behaviour_filing, benjamini_hochberg, comparison, narrowed,
                                           watch_companies, watch_event)

# Fixed before any result was seen (ADR 4002.14). The other behaviours are reported for reference only.
PRIMARY = ("convertible_bond_issue", "controlling_stake_pledged", "lending", "controlling_shareholder_change")
FALSE_DISCOVERY_RATE = 0.05


def report(sets: list[dict], by_company: dict, include_subsidiary: bool = False, rules: TitleRules = BEHAVIOUR_RULES) -> dict:
    found = comparison(sets, by_company, include_subsidiary, rules)
    kept = benjamini_hochberg({kind: found[kind]["p_value"] for kind in PRIMARY}, FALSE_DISCOVERY_RATE)
    for kind, row in found.items():
        row["primary"], row["kept"] = kind in PRIMARY, kind in kept
    return {"sets": len(sets), "behaviours": found}


def allotment_report(sets: list[dict], filings: dict, methods: dict, every_candidate: bool = True) -> dict:
    """Reference only (ADR 4002.19): third-party rights issues apart from the others, counted the way the main run counts."""
    by_company = {code: allotment_titles(rows, methods, every_candidate) for code, rows in filings.items()}
    return {"sets": len(sets), "behaviours": comparison(sets, by_company, rules=ALLOTMENT_RULES)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="keep this run under docs/benchmark/runs/")
    parser.add_argument("--show", type=int, default=0, help="print the behaviour filings of this many seeded sets, to recount by hand")
    parser.add_argument("--two-years", action="store_true", help="the secondary comparison: two years before the event")
    parser.add_argument("--allotment", action="store_true", help="the reference comparison of rights issues by allotment method")
    parser.add_argument("--rules-v2", action="store_true", help="a sensitivity run under the title rules written after the results")
    args = parser.parse_args()
    if args.allotment and (args.two_years or args.rules_v2 or args.show):
        parser.error("the allotment comparison runs on the one-year sets under its own rules and has nothing to show")
    rules = BEHAVIOUR_RULES_V2 if args.rules_v2 else BEHAVIOUR_RULES
    fixed = json.loads((SETS_24 if args.two_years else SETS).read_text(encoding="utf-8"))
    sets, by_company = fixed["sets"], {}
    for row in titles(COLLECTED + BACKFILL if args.two_years else COLLECTED):
        by_company.setdefault(row["dart_corp_code"], []).append((row["published_at"], row["title"]))
    # Checks added after the result, on a code review's findings (ADR 4002.18). They narrow the fixed sets; they do not redraw them.
    every = titles(COLLECTED + BACKFILL)
    first_event = {code: entry["first_event_day"] for code, entry in watch_companies(every).items()}
    days: dict[str, list[str]] = {}
    for row in every:
        days.setdefault(row["dart_corp_code"], []).append(row["published_at"])

    def no_earlier_event(code: str, one: dict) -> bool:
        earliest = first_event.get(code)
        return earliest is None or earliest >= one["cut_off"] if code == one["watch"]["corp_code"] else earliest is None or earliest > one["cut_off"]

    # Found later still (ADR 4002.21): some first events are not the company's own trouble, such as leaving an overseas market.
    event_titles: dict[tuple[str, str], list[str]] = {}
    for row in every:
        if watch_event(row["title"]):
            event_titles.setdefault((row["dart_corp_code"], row["published_at"]), []).append("".join(row["title"].split()))

    def first_event_is_its_own(code: str, one: dict) -> bool:
        named = event_titles.get((code, one["cut_off"]), [])
        return code != one["watch"]["corp_code"] or not named or not all(NOT_ITS_OWN_EVENT.search(title) for title in named)

    def seen_through_the_window(code: str, one: dict) -> bool:
        filed = days.get(code, [])
        return any(day < one["window_start"] for day in filed) and any(one["window_start"] <= day < one["cut_off"] for day in filed)

    both = narrowed(narrowed(sets, no_earlier_event), seen_through_the_window)
    if args.allotment:
        downloaded = case_allotment.downloaded()
        missing = set(case_allotment.with_a_rights_issue(sets, case_allotment.receipts_by_company(titles(COLLECTED)))) - set(downloaded)
        if missing:  # an unasked company would be read as "no third-party allotment"
            raise SystemExit(f"{len(missing)} companies with a rights issue have no downloaded method")
        filings, methods = case_allotment.with_the_download(case_allotment.receipts_by_company(titles(COLLECTED)), downloaded)
        result = {"run": "case-compare-allotment", "seed": fixed["seed"], "look_back_days": fixed["look_back_days"], "reference_only": True,
                  "companies_asked": len(downloaded), "against_result_filings": {"every_candidate": case_allotment.checked_against_result_filings(sets, filings, methods),
                                             "one_candidate_is_enough": case_allotment.checked_against_result_filings(sets, filings, methods, False)},
                  "all": allotment_report(sets, filings, methods),
                  "severe": allotment_report([one for one in sets if one["stratum"] == "severe"], filings, methods),
                  "unfaithful_only": allotment_report([one for one in sets if one["stratum"] == "unfaithful_only"], filings, methods),
                  "both_checks": allotment_report(both, filings, methods),
                  "one_candidate_is_enough": allotment_report(sets, filings, methods, every_candidate=False)}
    else:
        result = {"run": ("case-compare-two-years" if args.two_years else "case-compare") + ("-rules-v2" if args.rules_v2 else ""), "seed": fixed["seed"], "look_back_days": fixed["look_back_days"], "primary": list(PRIMARY),
                  "all": report(sets, by_company, rules=rules),
                  "severe": report([one for one in sets if one["stratum"] == "severe"], by_company, rules=rules),
                  "unfaithful_only": report([one for one in sets if one["stratum"] == "unfaithful_only"], by_company, rules=rules),
                  "with_subsidiaries": report(sets, by_company, include_subsidiary=True, rules=rules),
                  "without_konex": report([one for one in sets if one["market"] != "N"], by_company, rules=rules),
                  "no_event_since_2019": report(narrowed(sets, no_earlier_event), by_company, rules=rules),
                  "seen_through_the_window": report(narrowed(sets, seen_through_the_window), by_company, rules=rules),
                  "both_checks": report(both, by_company, rules=rules),
                  "first_event_is_its_own": report(narrowed(sets, first_event_is_its_own), by_company, rules=rules)}
    print(json.dumps(result, ensure_ascii=False))
    for one in random.Random(fixed["seed"]).sample(sets, args.show):
        print(f"\n== {one['watch']['company']} cut-off {one['cut_off']} window from {one['window_start']}")
        for role, member in [("watch", one["watch"]), *[("control", control) for control in one["controls"]]]:
            inside = [(day, title) for day, title in sorted(by_company.get(member["corp_code"], []))
                      if one["window_start"] <= day < one["cut_off"] and behaviour_filing(title, rules=rules)]
            print(f"  {role} {member['company']}: {inside}")
    if args.record:
        target = ROOT / f"docs/benchmark/runs/{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{result['run']}.json"
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(target)


if __name__ == "__main__":
    main()
