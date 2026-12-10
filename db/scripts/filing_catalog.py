"""Import point-in-time DART indexes and their original viewer sections into the shared ETL."""
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup

from dev03_etl import Capture, Records, extract_additional


def serving_rows(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("empty filing catalog")
    for row in rows:
        if row["time_partition"] != "as_of" or date.fromisoformat(row["published_at"]) > date.fromisoformat(row["cutoff"]):
            raise ValueError("post-cutoff catalog cannot be used for serving")
    return rows


def index_heading(title, published):
    company, report, day = title.split("/", 2)
    if day.replace(".", "-") != published or not company.strip() or not report.strip():
        raise ValueError("DART index heading or publication date differs from catalog")
    return company.strip(), report.strip()


def filing_identity(row, index, current_label, raw_index):
    name, code = row["filing_company"], row["dart_corp_code"]
    search = urlsplit(index["official_list_url"])
    if (not re.fullmatch(r"\d{8}", code) or not name.strip()
            or any(index[key] != row[key] for key in ("filing_company", "dart_corp_code", "index_company_label"))
            or current_label != row["index_company_label"]
            or search.netloc != "dart.fss.or.kr" or parse_qs(search.query).get("textCrpNm") != [name]
            or code not in re.findall(r"openCorpInfoNew\('([0-9]{8})'", raw_index)):
        raise ValueError("DART historical company and corporate code do not match index and search receipt")
    return name, code


def official_receipt(url, endpoint):
    parsed = urlsplit(url)
    params = parse_qs(parsed.query)
    if (parsed.scheme != "https" or parsed.netloc != "dart.fss.or.kr" or parsed.path != endpoint
            or len(params.get("rcpNo", [])) != 1 or not re.fullmatch(r"\d{14}", params["rcpNo"][0])):
        raise ValueError("invalid DART filing URL")
    return "DART-" + params["rcpNo"][0]


def capture(capture_id, url, path, pin, folder, store):
    path = Path(path).resolve()
    if not path.is_relative_to(folder.resolve()) or path.suffix.lower() != ".html":
        raise ValueError("raw filing path is outside its partition")
    content = path.read_bytes()
    if sha256(content).hexdigest() != pin:
        raise ValueError(f"{capture_id}: original SHA-256 mismatch")
    stored = store / (pin + ".html")
    try:
        with stored.open("xb") as handle:
            handle.write(content)
    except FileExistsError:
        if stored.read_bytes() != content:
            raise ValueError("conflicting cached original bytes")
    soup = BeautifulSoup(content, "html.parser")
    text = " ".join(soup.get_text(" ", strip=True).split())
    if not text:
        raise ValueError(f"{capture_id}: empty original")
    title = " ".join(soup.title.get_text().split()) if soup.title else ""
    return Capture(capture_id, url, pin, stored.name), str(stored), text, title


def import_filing_catalog(records, pages, catalog_path, work):
    catalog_path = Path(catalog_path).resolve()
    rows = serving_rows(catalog_path)
    docs = defaultdict(list)
    for row in rows:
        doc = official_receipt(row["source_url"], "/report/viewer.do")
        if doc != row["document_id"] or doc != official_receipt(row["document_url"], "/dsaf001/main.do"):
            raise ValueError("DART captured section points to another filing")
        docs[doc].append(row)
    ledger = [json.loads(line) for line in (catalog_path.parent.parent / "filings.jsonl").read_text().splitlines() if line]
    indexes = {item["document_id"]: item for item in ledger if item["time_partition"] == "as_of" and item["document_id"] in docs}
    if indexes.keys() != docs.keys():
        raise ValueError("missing official index for a filing")
    raw = work / "raw"
    raw.mkdir(exist_ok=True)
    captures = []
    body = []
    dates = {}
    paths = {}
    additions = Records([], pages)
    additions.entities.update({item["entity_id"]: item["name"] for item in records["entity"]})
    company_codes = {}
    existing_docs = {item["document_id"]: item for item in records["document"]}

    def add_source(ident, url, path, pin, folder):
        source, location, text, title = capture(ident, url, path, pin, folder, raw)
        if ident in pages:
            raise ValueError(f"duplicate filing capture ID: {ident}")
        pages[ident] = {0: text}
        captures.append(source)
        paths[ident] = location
        additions.rows["source"].append({"source_id": ident, "url": url, "raw_sha256": pin, "filename": source.file})
        return text, title

    for doc, parts in sorted(docs.items()):
        index = indexes[doc]
        section = parts[0]
        day = section["published_at"]
        ref = doc + "-INDEX"
        text, title = add_source(ref, section["document_url"], index["index_local_path"], index["index_html_sha256"], catalog_path.parent / "index")
        current_label, report = index_heading(title, day)
        company, code = filing_identity(section, index, current_label, Path(paths[ref]).read_text(encoding="utf-8"))
        if company_codes.setdefault(company, code) != code:
            raise ValueError("ambiguous filing-company identity")

        if day != index["published_at"] or section["document_url"] != index["source_url"]:
            raise ValueError("index does not match its section catalog")
        start = text.index(title)
        proof = additions.span(ref + "-TITLE", doc, ref, 0, start, start + len(title), "DART 접수 색인 표제")
        if doc in existing_docs and existing_docs[doc]["published_at"] != day:
            raise ValueError("conflicting publication dates for one filing")
        if doc not in existing_docs:
            additions.rows["document"].append({"document_id": doc, "title": section["title"],
                "published_at": day, "date_span_id": proof, "source_url": section["document_url"]})
        additions.event(doc, "DISCLOSURE_INDEX_ENTRY", company, proof, day, {
            "filing_company": company, "dart_corp_code": code, "index_company_label": current_label,
            "official_list_url": index["official_list_url"],
        })
        document_node = f"{report} [{doc}]"
        additions.relation(company, document_node, "FILED_DISCLOSURE", proof, "provenance")
        for part in sorted(parts, key=lambda row: row["capture_id"]):
            if part["published_at"] != day or part["document_url"] != section["document_url"]:
                raise ValueError("conflicting metadata across filing sections")
            ident = part["capture_id"]
            text, _ = add_source(ident, part["source_url"], part["raw_path"], part["sha256"], catalog_path.parent / "raw")
            body.append(captures[-1])
            dates[ident] = day
            location = f"DART {part['section_title']} (dcmNo {part['document_number']}, eleId {part['element_id']})"
            for start in range(0, len(text), 900):
                end = min(start + 900, len(text))
                span = additions.span(f"{ident}-{start}", doc, ident, 0, start, end, location)
                additions.relation(document_node, f"{part['section_title']} [{ident}, {start}:{end}]",
                                   "HAS_SOURCE_SECTION", span, "provenance")

    outcomes = extract_additional(records, body, pages, dates, raw_paths=paths)
    for table, rows in additions.rows.items():
        known = {next(iter(row.values())) for row in records[table]}
        records[table].extend(row for row in rows if next(iter(row.values())) not in known)
    stable_ids = {}
    for entity in records["entity"]:
        code = company_codes.get(entity["name"])
        if code:
            stable_ids[entity["entity_id"]] = "dartcorp-" + code
            entity["entity_id"] = stable_ids[entity["entity_id"]]
    for event in records["event"]:
        event["subject_id"] = stable_ids.get(event["subject_id"], event["subject_id"])
    for rel in records["relation"]:
        for field in ("origin_id", "target_id"):
            rel[field] = stable_ids.get(rel[field], rel[field])
        rel["relation_id"] = f"{rel['span_id']}:{rel['kind']}:{rel['origin_id']}:{rel['target_id']}"
    (work / "filing-parser-outcomes.json").write_text(
        json.dumps(outcomes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return captures, paths
