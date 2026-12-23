"""Find and download the original filings that loaded corrections point to, so answers can change over time."""

import http.client
import json
import ssl
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import bench_corpus  # noqa: E402
import fact_build  # noqa: E402

from riskgraph.adapters.fact_store import reader  # noqa: E402
from riskgraph.domain.filing import FIRST_SUBMISSION_FORMS, is_correction  # noqa: E402
from riskgraph.domain.filing import base_form as base_form_of  # noqa: E402

SEED = ROOT / "db/seed/bench/corpus-b-originals.json"


def original(listed: list[dict], base_form: str) -> dict | None:
    """Never seed an arbitrary receipt. Only an exchange reference can target a correction."""
    same = [row for row in listed if base_form_of(row["report_nm"]) == base_form]
    candidates = [row for row in same if not row["report_nm"].lstrip().startswith("[")]
    if not candidates and not base_form.startswith(FIRST_SUBMISSION_FORMS):
        candidates = [row for row in same if is_correction(row["report_nm"])]
    return candidates[0] if len(candidates) == 1 else None


def listed_on(key: str, corp_code: str, day: str) -> list[dict]:
    connection = http.client.HTTPSConnection("opendart.fss.or.kr", timeout=30, context=ssl.create_default_context())
    try:
        query = urlencode({"crtfc_key": key, "corp_code": corp_code, "bgn_de": day, "end_de": day, "page_count": 100})
        connection.request("GET", "/api/list.json?" + query, headers={"User-Agent": "Mozilla/5.0 (research client)"})
        return json.loads(connection.getresponse().read(4 * 1024 * 1024)).get("list", [])
    finally:
        connection.close()


def main():
    from opendart_list import read_key

    key = read_key(str(Path.home()))
    corporation = {f"DART-{row['receipt_no']}": row for row in bench_corpus.index_rows()}
    versions = bench_corpus.filing_versions()
    found = {row["receipt_no"]: row for row in json.loads(SEED.read_text(encoding="utf-8"))} if SEED.is_file() else {}
    wanted = reader(fact_build.DATABASE, "fact_missing_originals")()
    for want in wanted:
        source = corporation.get(want["document_id"])
        if source is None:
            continue  # a fetched original that is itself a correction: its company code is not in the index
        reference = versions.get(source["receipt_no"], {})
        receipt = reference.get("first_receipt_no")
        day = (reference.get("first_published_at") or str(want["corrects_day"])).replace("-", "")
        listed = listed_on(key, source["dart_corp_code"], day)
        if receipt:
            listed = [item for item in listed if item["rcept_no"] == receipt]
        match = original(listed, want["base_form"])
        time.sleep(0.2)
        if match and not any(form in match["report_nm"] for form in bench_corpus.PERSONAL_FORMS):
            if match["corp_code"] != source["dart_corp_code"] or match["rcept_dt"] != day:
                raise ValueError("DART issuer or publication date mismatch")
            found[match["rcept_no"]] = {"receipt_no": match["rcept_no"], "company": source["company"], "title": match["report_nm"].strip(),
                                        "corp_code": match["corp_code"],
                                        "published_at": f"{match['rcept_dt'][:4]}-{match['rcept_dt'][4:6]}-{match['rcept_dt'][6:]}"}
    rows = sorted(found.values(), key=lambda row: row["receipt_no"])
    SEED.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    manifest = bench_corpus.fetch(rows, bench_corpus.WORK / "raw", bench_corpus.official_get(key))
    statuses = [entry["status"] for entry in manifest.values()]
    print({"corrections_without_original": len(wanted), "originals_found": len(rows),
           **{status: statuses.count(status) for status in sorted(set(statuses))}})


if __name__ == "__main__":
    main()
