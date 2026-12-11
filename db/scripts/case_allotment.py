"""Download how each rights issue was allotted, for the companies of the fixed 대응 묶음 that decided one in their window.

What is kept (db/seed/bench/allotment-methods.json): per company the method under the receipt number of each decision's
latest version, and the rights-issue titles filed after the collected titles end, since a latest version may be that late.
"""

from datetime import date, timedelta
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from case_financials import ask, rows_of  # noqa: E402
from case_sample import COLLECTED, SETS, titles  # noqa: E402
from riskgraph.domain.watch_events import ALLOTMENT_RULES, THIRD_PARTY_TITLE, allotment_titles, behaviour_counts  # noqa: E402

DOWNLOAD = ROOT / "db/seed/bench/allotment-methods.json"
RESULT_WITHIN = 180  # days from a decision to the exchange's result filing for the two to be the same issue


def receipts_by_company(rows: list[dict]) -> dict[str, list[tuple[str, str, str]]]:
    filings: dict[str, list[tuple[str, str, str]]] = {}
    for row in rows:
        filings.setdefault(row["dart_corp_code"], []).append((row["published_at"], row["title"], row["receipt_no"]))
    return filings


def with_a_rights_issue(sets: list[dict], filings: dict[str, list[tuple[str, str, str]]]) -> list[str]:
    """Companies of the sets whose own first rights-issue decision falls inside their window: the only ones worth a call."""
    return sorted({member["corp_code"] for one in sets for member in (one["watch"], *one["controls"])
                   if behaviour_counts([row[:2] for row in filings.get(member["corp_code"], [])],
                                       one["window_start"], one["cut_off"], rules=ALLOTMENT_RULES)})


def rights_issue_filings(listed: list[dict]) -> list[list[str]]:
    """The rights-issue titles of a filing list as [day, title, receipt number], refiled versions included."""
    return sorted([f"{row['rcept_dt'][:4]}-{row['rcept_dt'][4:6]}-{row['rcept_dt'][6:]}", " ".join(row["report_nm"].split()), row["rcept_no"]]
                  for row in listed if "유상증자결정" in row["report_nm"])


def stored(answered: list[dict], listed: list[dict]) -> dict:
    return {"methods": {row["rcept_no"]: row["ic_mthn"] for row in answered}, "later_filings": rights_issue_filings(listed)}


def with_the_download(filings: dict[str, list[tuple[str, str, str]]], downloaded: dict[str, dict]) -> tuple[dict, dict[str, str]]:
    """The collected filings with each company's later rights-issue titles added, and every method by receipt number."""
    joined = {code: rows + [tuple(row) for row in downloaded.get(code, {}).get("later_filings", [])] for code, rows in filings.items()}
    return joined, {receipt: method for company in downloaded.values() for receipt, method in company["methods"].items()}


def downloaded() -> dict[str, dict]:
    return json.loads(DOWNLOAD.read_text(encoding="utf-8"))["companies"]


def checked_against_result_filings(sets: list[dict], filings: dict, methods: dict[str, str], every_candidate: bool = True) -> dict[str, int]:
    """How often the method found for a decision is the one its result filing names in the title, a check apart from the API."""
    compared = same = 0
    seen = set()
    for one in sets:
        for code in (member["corp_code"] for member in (one["watch"], *one["controls"])):
            rows = filings.get(code, [])
            for day, title in allotment_titles(rows, methods, every_candidate):
                found = behaviour_counts([(day, title)], one["window_start"], one["cut_off"], rules=ALLOTMENT_RULES)
                if not found or (code, day) in seen:
                    continue
                seen.add((code, day))
                until = str(date.fromisoformat(day) + timedelta(days=RESULT_WITHIN))
                named = {"제3자배정" in result for result_day, result, _ in rows
                         if day <= result_day <= until and "증권발행결과" in result and "유상증자" in result}
                if len(named) == 1:
                    compared, same = compared + 1, same + ((title == THIRD_PARTY_TITLE) in named)
    return {"compared": compared, "same": same}


def later_list(key: str, code: str, first_day: str, last_day: str) -> list[dict]:
    rows, page, pages = [], 1, 1
    while page <= pages:
        answer = ask(key, "list", corp_code=code, bgn_de=first_day, end_de=last_day, pblntf_ty="B", page_no=str(page), page_count="100")
        rows += rows_of(answer)
        pages, page = int(answer.get("total_page", 1)), page + 1
        time.sleep(0.3)
    return rows


def main():
    from opendart_list import read_key

    if DOWNLOAD.is_file():  # a later download would reach a later day and could change a recorded result
        raise SystemExit(f"{DOWNLOAD.relative_to(ROOT)} is already there; the recorded comparison was run on it")
    sets, collected = json.loads(SETS.read_text(encoding="utf-8"))["sets"], titles(COLLECTED)
    asked = with_a_rights_issue(sets, receipts_by_company(collected))
    key = read_key(str(Path.home()))
    today = f"{date.today():%Y%m%d}"
    first_window_day = min(one["window_start"] for one in sets).replace("-", "")
    after_collected = f"{date.fromisoformat(max(row['published_at'] for row in collected)) + timedelta(days=1):%Y%m%d}"
    companies = {}
    for code in asked:
        answered = rows_of(ask(key, "piicDecsn", corp_code=code, bgn_de=first_window_day, end_de=today))
        companies[code] = stored(answered, later_list(key, code, after_collected, today))
        time.sleep(0.3)
    DOWNLOAD.write_text(json.dumps({"asked_through": str(date.today()), "titles_after": after_collected, "companies": companies},
                                   ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"companies_asked": len(asked), "decisions": sum(len(company["methods"]) for company in companies.values()),
                      "later_filings": sum(len(company["later_filings"]) for company in companies.values())}))


if __name__ == "__main__":
    main()
