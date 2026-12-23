"""Benchmark corpus B: filing bodies from the official OpenDART document API, cut into searchable pieces."""

import argparse
import http.client
import io
import json
import re
import ssl
import sys
import time
import warnings
import zipfile
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from riskgraph.application.analysis import Evidence  # noqa: E402

# Forms that are mostly about individuals (birth dates, addresses, phone numbers): never collected.
PERSONAL_FORMS = ("임원ㆍ주요주주특정증권등소유상황보고서", "주식등의대량보유상황보고서", "최대주주등소유주식변동신고서",
                  "의결권대리행사권유")
EXCHANGE_HEADING = re.compile(r"^([^/]{1,40})/[^/]{1,80}/\(\d{4}\.\d{2}\.\d{2}\)")
API_STATUS = re.compile(rb"<status>(\d{3})</status>")
DAILY_LIMIT = "020"
WORK = ROOT / ".scratch/bench/corpus-b"


def selected(rows):
    return [row for row in rows if not any(form in row["title"] for form in PERSONAL_FORMS)]


def parsed(archive: bytes):
    """The filing body as a parsed tree; exchange filings are cp949 HTML and DART reports are utf-8 XML."""
    from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
        raw = bundle.read(bundle.infolist()[0])
    try:
        markup = raw.decode("utf-8")
    except UnicodeDecodeError:
        markup = raw.decode("cp949", "replace")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        return BeautifulSoup(markup, "html.parser")


def body_text(archive: bytes) -> tuple[str, str | None]:
    """Flat text of the filing and the company name as the filing itself writes it."""
    soup = parsed(archive)
    for tag in soup(["style", "script"]):
        tag.decompose()
    text = " ".join(soup.get_text(" ").split())
    named, heading = soup.find("company-name"), EXCHANGE_HEADING.match(text)
    return text, named.get_text(strip=True) if named else heading.group(1) if heading else None


def pieces(row, archive: bytes, size: int = 900) -> list[Evidence]:
    """One title piece and fixed windows with exact offsets, mirroring the product layout."""
    text, company = body_text(archive)
    company = company or row["company"]  # the list API returns today's name; the filing has the name of its day
    document_id, published_at = f"DART-{row['receipt_no']}", row["published_at"]
    url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={row['receipt_no']}"
    section = f"{document_id}-e0-{sha256(text.encode()).hexdigest()[:12]}"

    def piece(evidence_id, quote, start):
        return Evidence(evidence_id, document_id, row["title"], published_at, url, "본문", quote,
                        {"issuer": company}, "provenance", original_start=start)

    title = piece(f"{document_id}-INDEX-TITLE", f"{company}/{row['title']}/{published_at.replace('-', '.')}", None)
    return [title] + [piece(f"{section}-{start}", text[start:start + size], start) for start in range(0, len(text), size)]


def fetch(rows, directory: Path, get, pause: float = 0.35) -> dict:
    """Download each body once; a refusal is recorded with its API status and the daily limit ends the run."""
    manifest = {}
    for row in rows:
        receipt, path = row["receipt_no"], directory / f"{row['receipt_no']}.zip"
        if not path.is_file():
            body = get(receipt)
            if not body.startswith(b"PK"):
                status = API_STATUS.search(body)
                manifest[receipt] = {"status": status.group(1).decode() if status else "not_zip"}
                if manifest[receipt]["status"] == DAILY_LIMIT:
                    break
                continue
            path.write_bytes(body)
            time.sleep(pause)
        saved = path.read_bytes()
        manifest[receipt] = {"status": "ok", "bytes": len(saved), "sha256": sha256(saved).hexdigest()}
    return manifest


def official_get(key: str):
    def get(receipt):
        connection = http.client.HTTPSConnection("opendart.fss.or.kr", timeout=30, context=ssl.create_default_context())
        try:
            connection.request("GET", "/api/document.xml?" + urlencode({"crtfc_key": key, "rcept_no": receipt}),
                               headers={"User-Agent": "Mozilla/5.0 (research client)", "Accept": "*/*"})
            return connection.getresponse().read(16 * 1024 * 1024)
        finally:
            connection.close()
    return get


def index_rows():
    index = json.loads((ROOT / "db/seed/opendart-disclosure-index.json").read_text(encoding="utf-8"))
    return [dict(zip(index["fields"], values)) for values in index["rows"]]


def filing_versions():
    """Public DART receipt links, stripped of versions published after each filing."""
    from riskgraph.domain.filing import sources_by_receipt

    index = json.loads((ROOT / "db/seed/bench/filing-versions.json").read_text(encoding="utf-8"))
    return sources_by_receipt(dict(zip(index["fields"], values, strict=True)) for values in index["rows"])


def load(path: Path) -> list[Evidence]:
    return [Evidence(item["evidence_id"], item["document_id"], item["title"], item["published_at"], item["source_url"],
                     "본문", item["quote"], {"issuer": item["company"]}, "provenance", original_start=item["start"])
            for item in json.loads(path.read_text(encoding="utf-8"))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["fetch", "build"])
    parser.add_argument("--limit", type=int, help="only the first N selected filings (pilot)")
    args = parser.parse_args()
    rows = selected(index_rows())[:args.limit]
    raw = WORK / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    if args.command == "fetch":
        from opendart_list import read_key

        manifest = fetch(rows, raw, official_get(read_key(str(Path.home()))))
        (WORK / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
        statuses = [entry["status"] for entry in manifest.values()]
        print({status: statuses.count(status) for status in sorted(set(statuses))}, f"of {len(rows)} selected")
    else:
        library = [item for row in rows if (raw / f"{row['receipt_no']}.zip").is_file()
                   for item in pieces(row, (raw / f"{row['receipt_no']}.zip").read_bytes())]
        records = [{"evidence_id": item.evidence_id, "document_id": item.document_id, "title": item.title,
                    "published_at": item.published_at, "source_url": item.source_url, "quote": item.quote,
                    "company": item.entities["issuer"], "start": item.original_start} for item in library]
        (WORK / "pieces.json").write_text(json.dumps(records, ensure_ascii=False) + "\n", encoding="utf-8")
        documents = {item.document_id for item in library}
        print(f"{len(documents)} documents, {len(library)} pieces, {sum(len(item.quote) for item in library)} characters")


if __name__ == "__main__":
    main()
