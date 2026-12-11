"""Download total assets per company and business year, to match 비교군 on size."""

import argparse
import http.client
import json
from pathlib import Path
import ssl
import sys
import time
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

TARGET = ROOT / ".scratch/cases/financials"
ANNUAL_REPORT = "11011"


def batches(codes: list[str], size: int = 100) -> list[list[str]]:
    """The API takes at most a hundred companies in one call."""
    return [codes[start:start + size] for start in range(0, len(codes), size)]


def total_assets(rows: list[dict]) -> dict[str, int]:
    """Total assets per company, the consolidated statement where there is one."""
    found: dict[str, tuple[int, int]] = {}
    for row in rows:
        amount = row.get("thstrm_amount", "").replace(",", "")
        if row.get("account_nm") != "자산총계" or not amount.lstrip("-").isdigit():
            continue
        rank = 0 if row.get("fs_div") == "CFS" else 1
        if row["corp_code"] not in found or rank < found[row["corp_code"]][0]:
            found[row["corp_code"]] = (rank, int(amount))
    return {code: amount for code, (_, amount) in found.items()}


def rows_of(answer: dict) -> list[dict]:
    """The rows of one API answer; anything but success or "no data" stops the run, so a refusal is not read as unknown size."""
    if answer.get("status") not in ("000", "013"):
        raise RuntimeError(f"OpenDART answered {answer.get('status')}: {answer.get('message')}")
    return answer.get("list", [])


def ask(key: str, name: str, **question: str) -> dict:
    """One OpenDART answer. The key goes in the query only and is never printed."""
    connection = http.client.HTTPSConnection("opendart.fss.or.kr", timeout=30, context=ssl.create_default_context())
    try:
        connection.request("GET", f"/api/{name}.json?" + urlencode({"crtfc_key": key, **question}), headers={"User-Agent": "Mozilla/5.0 (research client)"})
        return json.loads(connection.getresponse().read(16 * 1024 * 1024))
    finally:
        connection.close()


def fetch(key: str, codes: list[str], year: int) -> list[dict]:
    return rows_of(ask(key, "fnlttMultiAcnt", corp_code=",".join(codes), bsns_year=str(year), reprt_code=ANNUAL_REPORT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("years", type=int, nargs="+")
    args = parser.parse_args()
    from case_sample import BACKFILL, COLLECTED, titles
    from opendart_list import read_key

    key = read_key(str(Path.home()))
    codes = sorted({row["dart_corp_code"] for row in titles(COLLECTED + BACKFILL)})
    TARGET.mkdir(parents=True, exist_ok=True)
    for year in args.years:
        target = TARGET / f"{year}.json"
        if target.is_file():
            continue
        rows = []
        for batch in batches(codes):
            rows += fetch(key, batch, year)
            time.sleep(0.3)
        assets = total_assets(rows)
        target.write_text(json.dumps(assets), encoding="utf-8")
        print(json.dumps({"year": year, "companies": len(codes), "with_total_assets": len(assets)}))


if __name__ == "__main__":
    main()
