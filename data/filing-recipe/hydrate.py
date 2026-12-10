"""Rehydrate local DART source bytes solely from official URLs and pinned public metadata."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from urllib.request import HTTPRedirectHandler, build_opener
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup


def digest(data):
    return sha256(data).hexdigest()


def safe_write(target, data):
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if target.is_symlink():
        raise ValueError("unexpected output symlink")
    try:
        with target.open("xb") as stream:
            stream.write(data)
    except FileExistsError:
        if target.read_bytes() != data:
            raise ValueError("existing output has different bytes")


def fetch_pinned(url, expected, number, endpoint, destination):
    parts = urlsplit(url)
    if (parts.scheme, parts.netloc, parts.path) != ("https", "dart.fss.or.kr", endpoint):
        raise ValueError("unexpected public source")
    if parse_qs(parts.query).get("rcpNo") != [number]:
        raise ValueError("receipt number does not match source URL")
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("invalid source hash")
    if destination.is_symlink():
        raise ValueError("unexpected output symlink")
    if destination.exists():
        data = destination.read_bytes()
    else:
        class OnlyDirect(HTTPRedirectHandler):
            def redirect_request(self, request, response, code, message, headers, new_url):
                raise ValueError("unexpected official-source redirect")
        with build_opener(OnlyDirect()).open(url, timeout=20) as response:
            if response.status != 200:
                raise ValueError(f"official host returned HTTP {response.status}")
            data = response.read(4_000_001)
    if len(data) > 4_000_000 or digest(data) != expected:
        raise ValueError("source bytes differ from pin")
    safe_write(destination, data)
    return data


def hydrate(record, output):
    window = record["time_partition"]
    is_before = record["published_at"] <= record["cutoff"]
    if window not in {"as_of", "after_cutoff"} or is_before != (window == "as_of"):
        raise ValueError("invalid date partition")
    number = record["receipt_no"]
    doc_id = record["document_id"]
    if not re.fullmatch(r"[0-9]{14}", number) or doc_id != "DART-" + number:
        raise ValueError("invalid filing ID")
    folder = output / window
    index = folder / "index" / (doc_id + ".html")
    fetch_pinned(record["source_url"], record["index_html_sha256"], number, "/dsaf001/main.do", index)
    ledger = {k:v for k,v in record.items() if k != "parts"}
    ledger["index_local_path"] = str(index)
    items = []
    common = ("document_id", "filing_company", "index_company_label", "dart_corp_code", "title", "published_at", "cutoff", "time_partition")
    for part in record["parts"]:
        cid = part["capture_id"]
        if not re.fullmatch(re.escape(doc_id) + r"-e[0-9]+-[0-9a-f]{12}", cid):
            raise ValueError("invalid section capture ID")
        raw = folder / "raw" / (cid + ".html")
        content = fetch_pinned(part["source_url"], part["sha256"], number, "/report/viewer.do", raw)
        if len(content) != part["raw_bytes"]:
            raise ValueError("byte length differs from catalog")
        soup = BeautifulSoup(content, "html.parser", from_encoding="utf-8")
        for element in soup.select("script,style,noscript"):
            element.decompose()
        text = ("\n".join(" ".join(x.split()) for x in soup.stripped_strings if x.strip()) + "\n").encode()
        if digest(text) != part["text_sha256"]:
            raise ValueError("text extraction differs from pin")
        txt = raw.with_suffix(".txt")
        safe_write(txt, text)
        item = {k:record[k] for k in common}
        item.update(part, document_url=record["source_url"], format="html", raw_path=str(raw), text_path=str(txt))
        items.append(item)
    return ledger, items


def jsonlines(items):
    return "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in items).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=Path(__file__).resolve().with_name("source-catalog.jsonl"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--include-holdout", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    records = [json.loads(line) for line in args.catalog.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not args.include_holdout:
        records = [row for row in records if row["time_partition"] == "as_of"]
    if len({r["document_id"] for r in records}) != len(records):
        raise ValueError("duplicate filing")
    with ThreadPoolExecutor(max_workers=2) as pool:
        pairs = list(pool.map(lambda record: hydrate(record, output), records))
    safe_write(output / "filings.jsonl", jsonlines([l for l, _ in pairs]))
    all_items = [r for _, items in pairs for r in items]
    for partition in ("as_of","after_cutoff") if args.include_holdout else ("as_of",):
        items = [r for r in all_items if r["time_partition"] == partition]
        safe_write(output / partition / "document-inputs.jsonl", jsonlines(items))
    print(json.dumps({"filing_indexes": len(pairs), "distinct_filings_with_bodies": len({r["document_id"] for r in all_items}),
                      "capture_parts": len(all_items), "distinct_body_hashes": len({r["sha256"] for r in all_items}),
                      "as_of_documents": len({r["document_id"] for r in all_items if r["time_partition"]=="as_of"}),
                      "after_cutoff_documents": len({r["document_id"] for r in all_items if r["time_partition"]=="after_cutoff"})}))


if __name__ == "__main__":
    main()

