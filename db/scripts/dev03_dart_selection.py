"""Join a sanitized OpenDART selection receipt to existing public filing metadata."""

from datetime import date
import json
import re


def link_selection(selected, acquired):
    if not isinstance(selected, dict) or set(selected) != {"rcept_no", "rcept_dt", "corp_code"}:
        raise ValueError("selection must contain exactly the three public identifier fields")
    receipt = selected["rcept_no"]
    day = selected["rcept_dt"]
    corp = selected["corp_code"]
    for value, pattern in ((receipt, r"[0-9]{14}"), (day, r"[0-9]{8}"), (corp, r"[0-9]{8}")):
        if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
            raise ValueError("invalid receipt, receipt date or corporation code")
    published = date.fromisoformat(f"{day[:4]}-{day[4:6]}-{day[6:]}")
    if not receipt.startswith(day):
        raise ValueError("receipt and receipt date disagree")
    document_id = "DART-" + receipt
    matches = [row for row in acquired if row.get("document_id") == document_id]
    if len(matches) != 1:
        raise ValueError("receipt has no unique acquired filing")
    filed = matches[0]
    cutoff = date.fromisoformat(filed["cutoff"])
    if (filed.get("time_partition") != "as_of" or published > cutoff
            or filed.get("published_at") != published.isoformat()
            or filed.get("dart_corp_code") != corp):
        raise ValueError("selection and public filing provenance disagree")
    return {
        "status": "matched", "document_id": document_id, "receipt_number": receipt,
        "receipt_date": published.isoformat(), "corp_code": corp, "cutoff": cutoff.isoformat(),
    }


def link_files(selection_path, catalog_path):
    try:
        selected = json.loads(selection_path.read_text(encoding="utf-8"))
        acquired = [json.loads(line) for line in catalog_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, ValueError) as error:
        raise ValueError("could not read sanitized selection or local filing metadata") from error
    return link_selection(selected, acquired)
