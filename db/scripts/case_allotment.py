"""Download how each rights issue was allotted, for the companies of the fixed 대응 묶음 that decided one in their window."""

from datetime import date
import http.client
import json
from pathlib import Path
import ssl
import sys
import time
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from case_financials import rows_of  # noqa: E402
from case_sample import COLLECTED, SETS, titles  # noqa: E402
from riskgraph.domain.watch_events import ALLOTMENT_RULES, behaviour_counts  # noqa: E402

TARGET = ROOT / ".scratch/cases/allotments"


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


def fetch(key: str, code: str, first_day: str, last_day: str) -> list[dict]:
    connection = http.client.HTTPSConnection("opendart.fss.or.kr", timeout=30, context=ssl.create_default_context())
    try:
        query = urlencode({"crtfc_key": key, "corp_code": code, "bgn_de": first_day.replace("-", ""), "end_de": last_day.replace("-", "")})
        connection.request("GET", "/api/piicDecsn.json?" + query, headers={"User-Agent": "Mozilla/5.0 (research client)"})
        return rows_of(json.loads(connection.getresponse().read(16 * 1024 * 1024)))
    finally:
        connection.close()


def methods() -> dict[str, dict[str, str]]:
    """Per downloaded company: the allotment method under the receipt number of each decision's latest version."""
    return {path.stem: {row["receipt_no"]: row["method"] for row in json.loads(path.read_text(encoding="utf-8"))}
            for path in sorted(TARGET.glob("*.json"))}


def main():
    from opendart_list import read_key

    sets = json.loads(SETS.read_text(encoding="utf-8"))["sets"]
    asked = with_a_rights_issue(sets, receipts_by_company(titles(COLLECTED)))
    key = read_key(str(Path.home()))
    TARGET.mkdir(parents=True, exist_ok=True)
    first_day = min(one["window_start"] for one in sets)
    for code in asked:
        target = TARGET / f"{code}.json"
        if target.is_file():
            continue
        rows = fetch(key, code, first_day, str(date.today()))
        target.write_text(json.dumps([{"receipt_no": row["rcept_no"], "method": row["ic_mthn"]} for row in rows], ensure_ascii=False), encoding="utf-8")
        time.sleep(0.3)
    print(json.dumps({"companies_asked": len(asked), "downloaded": len(methods())}))


if __name__ == "__main__":
    main()
