"""Rebuild the three RiskGraph cases from pinned official captures."""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "db"
REGISTRY = ROOT / "data/dev03-sources.json"
COLUMNS = {
    "source": ("source_id", "url", "raw_sha256", "filename"),
    "document": ("document_id", "title", "published_at", "date_span_id", "source_url"),
    "span": (
        "span_id", "document_id", "source_id", "page", "start_offset", "end_offset", "quote",
        "location", "normalized_sha256",
    ),
    "entity": ("entity_id", "name"),
    "event": ("event_id", "document_id", "event_type", "subject_id", "span_id", "event_date", "details"),
    "relation": ("relation_id", "origin_id", "target_id", "kind", "span_id", "stance"),
}
TABLES = tuple(COLUMNS)


@dataclass(frozen=True)
class Capture:
    source_id: str
    url: str
    sha256: str
    file: str


class UnsupportedLayout(ValueError):
    """Official capture has no matching semantic extraction rule."""


def source_registry(path=REGISTRY):
    rows = json.loads(path.read_text(encoding="utf-8"))
    fields = {"source_id", "url", "sha256", "file"}
    if any(set(row) != fields for row in rows):
        raise ValueError("source catalog must contain capture metadata only")
    return rows


def match(pattern, text):
    found = re.search(pattern, text)
    if found is None:
        raise ValueError(f"source does not match required parser pattern: {pattern}")
    return found


def parse_day(value):
    parts = re.findall(r"\d+", value)
    if len(parts) != 3:
        raise ValueError("invalid date")
    return date(*map(int, parts)).isoformat()


def normalized_name(value):
    return re.sub(r"㈜|주식회사|\(주\)", "", value).strip()


def entity_key(name):
    return "entity-" + sha256(name.encode()).hexdigest()[:20]


class Records:
    def __init__(self, captures, pages):
        self.pages = pages
        self.captures = {capture.source_id: capture for capture in captures}
        self.rows = {table: [] for table in TABLES}
        self.entities = {}
        for capture in captures:
            self.rows["source"].append({
                "source_id": capture.source_id, "url": capture.url,
                "raw_sha256": capture.sha256, "filename": Path(capture.file).name,
            })

    def span(self, span_id, document, source, page, start, end, location):
        text = self.pages[source][page]
        while start < end and text[start].isspace():
            start += 1
        while end > start and text[end - 1].isspace():
            end -= 1
        if start == end:
            raise ValueError("empty evidence span")
        self.rows["span"].append({
            "span_id": span_id, "document_id": document, "source_id": source,
            "page": page, "start_offset": start, "end_offset": end, "quote": text[start:end],
            "location": location, "normalized_sha256": sha256(text.encode()).hexdigest(),
        })
        return span_id

    def date_document(self, document, title, source, page, date_match, basis, url=None):
        begin, end = date_match.span(1)
        span = self.span(document + "-DATE", document, source, page, begin, end, basis)
        published = parse_day(date_match[1])
        self.rows["document"].append({
            "document_id": document, "title": title, "published_at": published,
            "date_span_id": span, "source_url": url or self.captures[source].url,
        })
        return published

    def section(self, document, source, page, suffix, start, end, location):
        text = self.pages[source][page]
        begin = text.index(start)
        return self.span(document + "-" + suffix, document, source, page,
                         begin, text.index(end, begin + len(start)), location)

    def entity(self, name):
        key = entity_key(name)
        if key not in self.entities:
            self.entities[key] = name
            self.rows["entity"].append({"entity_id": key, "name": name})
        return key

    def event(self, document, kind, subject, span, event_date, details=None):
        self.rows["event"].append({
            "event_id": span + ":" + kind, "document_id": document, "event_type": kind,
            "subject_id": self.entity(subject), "span_id": span, "event_date": event_date,
            "details": json.dumps(details or {}, ensure_ascii=False, sort_keys=True),
        })

    def relation(self, origin, target, kind, span, stance="risk"):
        a, b = self.entity(origin), self.entity(target)
        self.rows["relation"].append({
            "relation_id": f"{span}:{kind}:{a}:{b}", "origin_id": a,
            "target_id": b, "kind": kind, "span_id": span, "stance": stance,
        })

    def quote(self, span):
        return next(row["quote"] for row in self.rows["span"] if row["span_id"] == span)


def parse_bond(records, source):
    text = records.pages[source.source_id][0]
    company = normalized_name(match(r"회 사 명\s*:\s*(.+?)\s+대 표", text)[1])
    round_number = match(r"사채의 종류 회차 (\d+)", text)[1]
    bond = f"{company} 제{round_number}회 전환사채"
    ident = re.search(r"/(\d{14})/", source.url)
    document = "KIND-" + (ident[1] if ident else source.source_id)
    day = records.date_document(document, f"{bond} 발행결정", source.source_id, 0,
                                match(r"귀중 (\d{4}년 \d{1,2}월 \d{1,2}일)", text), "KIND 공시 표제의 날짜")
    terms = records.section(document, source.source_id, 0, "4",
                            "1. 사채의 종류", "5. 사채만기일", "§1~4")
    amount = re.search(r"권면총액 \(원\) ([\d,]+)", records.quote(terms))
    details = {"round": int(round_number)}
    if amount:
        details["principal_krw"] = int(amount[1].replace(",", ""))
    records.event(document, "BOND_ISSUANCE_DECISION", company, terms, day, details)
    records.relation(company, bond, "ANNOUNCED_BOND_ISSUANCE", terms)
    start = re.search(r"[A-Za-z][A-Za-z-]*(?: [A-Za-z][A-Za-z-]*){0,5}\(([^)]+)\)의 무용성 평가", text)
    positive = "무용성 평가가 긍정적일 경우"
    if not start or positive not in text:
        return
    drug = start[1] + " 임상 무용성 평가"
    clause = records.section(document, source.source_id, 0, "20C",
                             start[0], positive, "§20 무용성 평가 1)~2)")
    condition = records.quote(clause)
    if re.search(r"무용성 평가(?: 결과)?가 부정적일 경우", condition) and re.search(r"연복리 [\d.]+%로 상향", condition):
        records.relation(bond, drug, "YIELD_CONDITIONED_ON", clause)
    counter = records.section(document, source.source_id, 0, "20C-COUNTER",
                              positive, "라. 자금사용목적", "§20 무용성 평가 2) 긍정 조건")
    if "조정되지 않는다" in records.quote(counter):
        records.relation(drug, "긍정적 평가 시 수익률 유지", "POSITIVE_RESULT_PRESERVES_YIELD", counter, "mitigation")


def parse_credit_report(records, source):
    page = records.pages[source.source_id][1]
    company = normalized_name(match(r"^(㈜\S+)", page)[1])
    document = "KIS-" + match(r"fileName=([^.&]+)", source.url)[1]
    day = records.date_document(document, f"한국신용평가 {company} 정기평가", source.source_id, 1,
                                match(r"평가일 (\d{4}\.\d{2}\.\d{2})", page), "PDF 1쪽 평가일")
    risk = records.section(document, source.source_id, 2, "p2", "과중한 PF보증 규모",
                           "수익성이 저하된 가운데", "PDF 2쪽 주요 등급논리")
    text = records.quote(risk)
    amount = re.search(r"(\d+(?:\.\d+)?)조원까지 확대", text)
    if amount and "PF보증" in text:
        guarantee = company + " PF 보증"
        records.event(document, "CREDIT_REVIEW", company, risk, day, {"guarantee_trillion_krw": amount[1]})
        records.relation(company, guarantee, "PROVIDES_GUARANTEE", risk)
        if re.search(
            r"착공\s*(?:및|또는|[·ㆍ])\s*분양이\s*지연"
            r"(?:되면|(?:되거나|되는|될)[^.!?]*?경우)\s+"
            r"(?:PF차입금\s+)?상환\s*부담이\s+동사로\s+전이될\s+가능성이\s+"
            r"(?:상존하고\s+있다|상존한다|있다|높다)(?=[.!?]|$)",
            text,
        ):
            records.relation(guarantee, "착공·분양 지연 시 PF 상환 부담 전이 가능성",
                             "MAY_TRANSFER_REPAYMENT_BURDEN", risk)
    support = records.section(document, source.source_id, 1, "p1", "차입금 및 PF우발채무로 인한",
                              "등급변동추이", "PDF 1쪽 등급전망")
    if all(term in records.quote(support) for term in ("분양실적", "계열 지원", "유동성 대응능력")):
        records.relation(company, "계열 지원 및 분양 실적에 따른 유동성 대응",
                         "HAS_LIQUIDITY_MITIGATION", support, "mitigation")


def parse_dart_holdings(records, cover, contract, index):
    text = records.pages[cover.source_id][0]
    receipt = parse_qs(urlsplit(index.url).query)["rcpNo"][0]
    if not re.fullmatch(r"\d{14}", receipt):
        raise ValueError("invalid DART receipt")
    document = "DART-" + receipt
    issuer = normalized_name(match(r"발행회사명 (\S+)", text)[1])
    holder = normalized_name(match(r"보고자\s*:\s*(.+?)\s+요약정보", text)[1])
    opened = match(r"/(\d{4}\.\d{2}\.\d{2})", records.pages[index.source_id][0])
    decided = records.date_document(document, f"{holder}의 {issuer} 주식등 대량보유상황보고서",
                                    index.source_id, 0, opened, "DART 뷰어 접수일")
    if decided.replace("-", "") != receipt[:8]:
        raise ValueError("DART receipt/date mismatch")
    cover_params = parse_qs(urlsplit(cover.url).query)
    contract_params = parse_qs(urlsplit(contract.url).query)
    dcm = cover_params["dcmNo"][0]
    if dcm != contract_params["dcmNo"][0]:
        raise ValueError("DART parts refer to different document versions")
    headline = records.section(document, cover.source_id, 0, "COVER", "보고자 :",
                               "보고구분", f"표지 요약정보 (dcmNo {dcm}, eleId {cover_params['eleId'][0]})")
    filing = match(r"보고의무발생일\s*:\s*(\d{4}년 \d{1,2}월 \d{1,2}일)", text)
    obligation = records.span(document + "-OBLIGATION-DATE", document, cover.source_id, 0,
                              *filing.span(1), "표지 보고의무발생일")
    records.event(document, "HOLDINGS_REPORT_OBLIGATION", holder, obligation, parse_day(filing[1]))
    if match(r"발행회사와의 관계 (.+?) 보고구분", text)[1].strip() == "최대주주":
        records.relation(issuer, holder, "HAS_MAJOR_SHAREHOLDER", headline)
    pledge = records.section(document, contract.source_id, 0, "PLEDGE", "2. 보유주식등에 관한 계약",
                             "다. 주요계약이 담보계약인 경우 추가 기재사항",
                             f"제2부 2. 보유주식등에 관한 계약 (dcmNo {dcm}, eleId {contract_params['eleId'][0]})")
    terms = records.quote(pledge)
    if all(term in terms for term in (holder, "근질권설정", "주식담보")):
        total = match(r"합계\(주식등의 수\) ([\d,]+)", terms)[1]
        records.event(document, "SHARE_PLEDGE_DISCLOSURE", holder, pledge, decided,
                      {"contract_shares": int(total.replace(",", ""))})
        records.relation(holder, f"{issuer} 주식담보계약", "PLEDGES_SHARES", pledge)


def dart_decision_heading(records, source, heading_pattern):
    text = records.pages[source.source_id][0]
    heading = match(rf"^([^/]+)/({heading_pattern})/\((\d{{4}}\.\d{{2}}\.\d{{2}})\)", text)
    company = normalized_name(heading[1])
    receipt = parse_qs(urlsplit(source.url).query)["rcpNo"][0]
    if re.fullmatch(r"\d{14}", receipt) is None:
        raise ValueError("invalid DART receipt")
    document = "DART-" + receipt
    published = records.date_document(document, f"{company} {heading[2]}", source.source_id, 0,
                                      match(r"/\((\d{4}\.\d{2}\.\d{2})\)", text), "DART 본문 표제 접수일")
    if published.replace("-", "") != receipt[:8]:
        raise ValueError("DART receipt/date mismatch")
    return company, document, published


def parse_issue_result(records, source):
    company, document, _ = dart_decision_heading(records, source, r"증권 발행결과\(자율공시\)")
    span = records.section(document, source.source_id, 0, "SETTLEMENT", "1. 증권의 종류",
                           "4. 상장예정 여부", "본문 §1~3 실제 발행과 납입")
    term = records.quote(span)
    bond_round = int(match(r"증권의 종류 제(\d+)회 .*?전환사채", term)[1])
    amount = int(match(r"실제발행금액\(원\) ([\d,]+)", term)[1].replace(",", ""))
    paid = parse_day(match(r"납입일 (\d{4}-\d{2}-\d{2})", term)[1])
    if amount > 0:
        records.event(document, "BOND_SETTLEMENT", company, span, paid,
                      {"round": bond_round, "issued_krw": amount})
        records.relation(company, f"{company} 제{bond_round}회 전환사채", "REPORTED_BOND_SETTLEMENT", span)


def financial_table(raw_path, labels):
    from bs4 import BeautifulSoup

    if raw_path is None:
        raise UnsupportedLayout("financial decision requires the original HTML table")
    soup = BeautifulSoup(Path(raw_path).read_bytes(), "html.parser")
    candidates = []
    for table in soup.find_all("table"):
        fields = {}
        for row in table.find_all("tr"):
            if row.find_parent("table") is not table:
                continue
            cells = [" ".join(cell.get_text(" ", strip=True).split())
                     for cell in row.find_all(["td", "th"], recursive=False)]
            for name, value in zip(cells, cells[1:]):
                if name in labels:
                    if name in fields:
                        raise ValueError(f"ambiguous field in financial table: {name}")
                    fields[name] = value
        if fields.keys() == set(labels):
            candidates.append(fields)
    if len(candidates) != 1:
        raise UnsupportedLayout("financial decision requires one complete original HTML table")
    fields = candidates[0]
    if any(value in {"", "-"} for value in fields.values()):
        raise ValueError("financial decision has missing field values")
    return fields


def validate_table_span(fields, quote):
    if any(f"{name} {value}" not in quote for name, value in fields.items()):
        raise ValueError("normalized citation does not contain each financial table field")


def won(value):
    return int(match(r"^([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)$", value)[1].replace(",", ""))


def parse_guarantee(records, source, raw_path):
    decision_label = "6. 이사회결의일(결정일)"
    amount_label = "채무보증금액(원)"
    fields = financial_table(raw_path, ("1. 채무자", "2. 채권자", amount_label, decision_label))
    company, document, _ = dart_decision_heading(records, source, r"타인에\s*대한\s*채무보증\s*결정")
    span = records.section(document, source.source_id, 0, "GUARANTEE", "1. 채무자",
                           "7. 기타", "본문 §1~6 채무자·채권자·보증금액·결의일")
    validate_table_span(fields, records.quote(span))
    debtor = normalized_name(fields["1. 채무자"])
    creditor = normalized_name(fields["2. 채권자"])
    amount = won(fields[amount_label])
    decided = parse_day(fields[decision_label])
    if amount > 0:
        records.event(document, "DEBT_GUARANTEE_DECISION", company, span, decided, {
            "amount": amount, "currency": "KRW", "amount_field": amount_label,
            "debtor": debtor, "creditor": creditor,
        })
        records.relation(company, debtor, "ANNOUNCED_DEBT_GUARANTEE", span)
        records.relation(debtor, creditor, "NAMED_GUARANTEE_CREDITOR", span)


def parse_loan(records, source, raw_path):
    decision_label = "5. 이사회결의일(결정일)"
    amount_label = "대여금액(원)"
    fields = financial_table(raw_path, ("1. 대여 상대", amount_label, decision_label))
    company, document, _ = dart_decision_heading(records, source, r"금전대여\s*결정")
    span = records.section(document, source.source_id, 0, "LOAN", "1. 대여 상대",
                           "6. 기타", "본문 §1~5 대여 상대·대여금액·결의일")
    validate_table_span(fields, records.quote(span))
    borrower = normalized_name(fields["1. 대여 상대"])
    amount = won(fields[amount_label])
    decided = parse_day(fields[decision_label])
    if amount <= 0:
        return
    loan = f"{company} 금전대여 결정 [{document}]"
    records.event(document, "LOAN_DECISION", company, span, decided, {
        "amount": amount, "currency": "KRW", "amount_field": amount_label, "borrower": borrower,
    })
    records.relation(company, loan, "ANNOUNCED_LOAN_DECISION", span)
    records.relation(loan, borrower, "NAMES_LOAN_BORROWER", span)
    source_text = records.pages[source.source_id][0]
    mitigation = re.search(r"본 금전대여는 .*?주\([^)]*\)를 담보로 .*?담보권실행에 의한 최대주주변경을 동반하지 않습니다\.", source_text)
    if mitigation:
        reference = records.span(document + "-LOAN-MITIGATION", document, source.source_id, 0,
                                 *mitigation.span(), "본문 §6 해당 대여의 담보권 실행 관련 설명")
        records.relation(loan, "해당 대여 담보권 행사 시 최대주주 변경 미수반",
                         "DISCLOSES_NO_CONTROL_CHANGE_FOR_THIS_LOAN", reference, "mitigation")


def extract(captures, pages, raw_paths=None):
    records = Records(captures, pages)
    holdings = {}
    for source in captures:
        url = urlsplit(source.url)
        text = pages[source.source_id].get(0, "")
        if url.hostname == "kind.krx.co.kr" and "전환사채권 발행결정" in text:
            parse_bond(records, source)
        elif url.hostname in {"m.kisrating.com", "kisrating.com", "www.kisrating.com"} and "KIS Credit Opinion" in pages[source.source_id].get(1, ""):
            parse_credit_report(records, source)
        elif url.hostname == "dart.fss.or.kr":
            query = parse_qs(url.query)
            if "실제발행금액" in text and "증권 발행결과" in text:
                parse_issue_result(records, source)
            elif "타인에 대한 채무보증 결정" in text and "채무보증금액(원)" in text:
                parse_guarantee(records, source, (raw_paths or {}).get(source.source_id))
            elif "금전대여 결정" in text and "대여금액(원)" in text:
                parse_loan(records, source, (raw_paths or {}).get(source.source_id))
            else:
                branch = ("index" if url.path.endswith("/main.do") else
                          "cover" if "보고자 :" in text and "발행회사와의 관계" in text else
                          "contract" if text.startswith("2. 보유주식등에 관한 계약") else "")
                if not branch:
                    raise UnsupportedLayout("unsupported DART document section")
                document = holdings.setdefault(query["rcpNo"][0], {})
                if branch in document:
                    raise ValueError("duplicate DART section")
                document[branch] = source
        else:
            raise UnsupportedLayout("unsupported official document layout")
    for parts in holdings.values():
        if parts.keys() != {"index", "cover", "contract"}:
            raise UnsupportedLayout("DART holding extraction needs index, cover and contract")
        parse_dart_holdings(records, parts["cover"], parts["contract"], parts["index"])
    return records.rows


def extract_additional(records, captures, pages, expected_dates=None, raw_paths=None):
    outcomes = []
    document_ids = {row["document_id"] for row in records["document"]}
    entities = {row["entity_id"] for row in records["entity"]}
    for capture in captures:
        outcome = {"source_id": capture.source_id, "source_url": capture.url}
        try:
            parsed = extract([capture], pages, raw_paths=raw_paths)
        except UnsupportedLayout as error:
            outcomes.append(outcome | {"status": "unsupported", "reason": str(error)})
            continue
        except (OSError, KeyError, ValueError, IndexError) as error:
            outcomes.append(outcome | {"status": "rejected", "reason": type(error).__name__})
            continue
        docs = [row["document_id"] for row in parsed["document"]]
        expected_date = (expected_dates or {}).get(capture.source_id)
        if expected_date and any(row["published_at"] != expected_date for row in parsed["document"]):
            outcomes.append(outcome | {"status": "rejected", "reason": "publication date mismatch"})
            continue
        if document_ids.intersection(docs):
            outcomes.append(outcome | {"status": "already_present", "document_ids": docs})
            continue
        for table in TABLES:
            rows = parsed[table]
            if table == "entity":
                rows = [row for row in rows if row["entity_id"] not in entities]
                entities.update(row["entity_id"] for row in rows)
            records[table].extend(rows)
        document_ids.update(docs)
        outcomes.append(outcome | {"status": "parsed", "document_ids": docs})
    return outcomes


def query(engine, name, folder="queries"):
    return (DB / engine / folder / name).read_text(encoding="utf-8")


def list_rows(cursor):
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def stage(path, namespace, snapshot, records):
    import duckdb

    schema = query("duckdb", "dev03_etl_001_staging.sql", "migrations")
    commands = query("duckdb", "dev03_etl_stage.sql").strip().rstrip(";").split(";")
    selects = query("duckdb", "dev03_etl_read.sql").strip().rstrip(";").split(";")
    counts_sql = query("duckdb", "dev03_etl_counts.sql")
    keys = [namespace, snapshot]
    with duckdb.connect(str(path)) as connection:
        connection.execute(schema)
        before = list_rows(connection.execute(counts_sql, keys))[0]
        connection.execute("BEGIN")
        try:
            for table, insert in zip(TABLES, commands, strict=True):
                if records[table]:
                    connection.executemany(insert, [
                        keys + [row[column] for column in COLUMNS[table]] for row in records[table]
                    ])
            after = list_rows(connection.execute(counts_sql, keys))[0]
            if after != {table: len(records[table]) for table in TABLES}:
                raise ValueError("staging counts do not match parsed records")
            connection.execute("COMMIT")
        except BaseException:
            connection.execute("ROLLBACK")
            raise
        staged = {
            table: list_rows(connection.execute(select, keys))
            for table, select in zip(TABLES, selects, strict=True)
        }
        lineage = list_rows(connection.execute(query("duckdb", "dev03_etl_lineage.sql"), keys))
    if len(lineage) != len(staged["relation"]):
        raise ValueError("relation lineage join is incomplete")
    return staged, lineage, before, after


def project(driver, args, records, lineage):
    from neo4j import RoutingControl

    nodes = []
    for table in TABLES[:-1]:
        for row in records[table]:
            identifier = row[COLUMNS[table][0]]
            props = {key: value.isoformat() if isinstance(value, date) else value for key, value in row.items()}
            nodes.append({
                "record_id": f"{table}:{identifier}", "label": f"RG_ETL_{table.title()}",
                "properties": props,
            })
    event_by_span = {row["span_id"]: row for row in records["event"]}
    edges = []
    for row in lineage:
        event = event_by_span.get(row["span_id"])
        details = json.loads(event["details"]) if event else {}
        edges.append(
            {key: row[key] for key in ("relation_id", "origin_id", "target_id", "kind", "span_id", "stance", "document_id")}
            | {
                "published_at": row["published_at"].isoformat(), "relationship_type": "RG_ETL_" + row["kind"],
                "decision_event_id": event["event_id"] if event else None,
                "amount": details.get("amount"), "currency": details.get("currency"),
                "amount_field": details.get("amount_field"),
            }
        )
    driver.execute_query(query("neo4j", "dev03_etl_001_record_constraint.cypher", "migrations"), database_="neo4j")
    counts = query("neo4j", "dev03_etl_counts.cypher")
    before, _, _ = driver.execute_query(counts, args, routing_=RoutingControl.READ, database_="neo4j")
    with driver.session(database="neo4j") as session:
        def load(tx):
            node_result = tx.run(query("neo4j", "dev03_etl_nodes.cypher"), args | {"nodes": nodes})
            node_count = node_result.single(strict=True)["count"]
            node_summary = node_result.consume()
            edge_result = tx.run(query("neo4j", "dev03_etl_edges.cypher"), args | {"edges": edges})
            edge_count = edge_result.single(strict=True)["count"]
            edge_summary = edge_result.consume()
            if (node_count, edge_count) != (len(nodes), len(edges)):
                raise ValueError("Neo4j projection counts do not match staging")
            return {"nodes": node_summary.counters.nodes_created, "relationships": edge_summary.counters.relationships_created}

        created = session.execute_write(load)
    after, _, _ = driver.execute_query(counts, args, routing_=RoutingControl.READ, database_="neo4j")
    return {"before": before[0].data(), "after": after[0].data(), "created": created}


def packaged_manifest(records, lineage, include_document_spans=False):
    names = {row["entity_id"]: row["name"] for row in records["entity"]}
    docs = {
        row["document_id"]: {
            "document_id": row["document_id"], "title": row["title"],
            "published_at": row["published_at"].isoformat(), "source_url": row["source_url"],
            "date_span_id": row["date_span_id"], "status": "verified", "evidence": [],
        }
        for row in records["document"]
    }
    evidence = {}
    for row in lineage:
        if row["span_id"] not in evidence:
            evidence[row["span_id"]] = {
                "evidence_id": row["span_id"], "location": row["location"], "capture_url": row["url"],
                "source_sha256": row["raw_sha256"], "normalized_sha256": row["normalized_sha256"],
                "page": row["page"], "start_offset": row["start_offset"], "end_offset": row["end_offset"],
                "anchor": row["quote"][: min(40, len(row["quote"]))],
                "stance": row["stance"], "entities": [], "relations": [],
            }
            docs[row["document_id"]]["evidence"].append(evidence[row["span_id"]])
        item = evidence[row["span_id"]]
        for key in (row["origin_id"], row["target_id"]):
            entity = {"id": key, "name": names[key]}
            if entity not in item["entities"]:
                item["entities"].append(entity)
        item["relations"].append({"from": row["origin_id"], "to": row["target_id"], "type": row["kind"]})
    if include_document_spans:
        sources = {row["source_id"]: row for row in records["source"]}
        owners = {}
        for event in records["event"]:
            owners.setdefault(event["document_id"], set()).add(event["subject_id"])
        for span in records["span"]:
            document = docs[span["document_id"]]
            if span["span_id"] in evidence or span["span_id"] == document["date_span_id"]:
                continue
            source = sources[span["source_id"]]
            document["evidence"].append({
                "evidence_id": span["span_id"], "location": span["location"], "capture_url": source["url"],
                "source_sha256": source["raw_sha256"], "normalized_sha256": span["normalized_sha256"],
                "page": span["page"], "start_offset": span["start_offset"], "end_offset": span["end_offset"],
                "anchor": span["quote"][:40], "stance": "context",
                "entities": [{"id": key, "name": names[key]} for key in sorted(owners.get(span["document_id"], ()))],
                "relations": [],
            })
    return list(docs.values())


def verify_path_lineage(paths, sources):
    for path in paths:
        for evidence_id, ref in zip(path["evidence_ids"], path["lineage"], strict=True):
            expected = sources[evidence_id]
            same_span = all(ref[key] == expected[key] for key in (
                "document_id", "quote", "location", "page", "start_offset", "end_offset",
            ))
            if not (
                same_span and ref["source_sha256"] == expected["raw_sha256"]
                and ref["source_url"] == expected["url"]
                and ref["published_at"] == expected["published_at"].isoformat()
            ):
                raise ValueError("graph citation contradicts staged lineage")


def parse_as_of(values):
    requests = []
    for value in values:
        company, separator, cutoff = value.rpartition("=")
        company = company.strip()
        if not separator or not company or re.fullmatch(r"\d{4}-\d{2}-\d{2}", cutoff) is None:
            raise ValueError("--as-of requires COMPANY=YYYY-MM-DD")
        requests.append((company, date.fromisoformat(cutoff)))
    return requests


def query_as_of(driver, projection, entities, lineage, requests):
    from neo4j import RoutingControl

    sql = query("neo4j", "dev03_etl_paths.cypher")
    responses = []
    for company, cutoff in requests:
        subjects = [row["entity_id"] for row in entities if row["name"] == normalized_name(company)]
        if len(subjects) > 1:
            raise ValueError("company name resolves to more than one ETL entity")
        sources = {row["span_id"]: row for row in lineage if row["published_at"] <= cutoff}
        paths = []
        if subjects and sources:
            allowed = sorted(sources)
            rows, _, _ = driver.execute_query(
                sql, projection | {"subject": subjects[0], "cutoff": cutoff.isoformat(),
                                   "budget": 4, "allowed_ids": allowed, "seed_ids": allowed},
                database_="neo4j", routing_=RoutingControl.READ,
            )
            paths = [row.data() for row in rows]
            verify_path_lineage(paths, sources)
        responses.append({"company": company, "cutoff": cutoff.isoformat(), "path_count": len(paths), "paths": paths})
    return responses


def validate_cutoffs(driver, args, records, lineage):
    from datetime import timedelta
    from neo4j import RoutingControl

    sql = query("neo4j", "dev03_etl_paths.cypher")
    sources = {row["span_id"]: row for row in lineage}
    subjects = {row["entity_id"]: row["name"] for row in records["entity"]}
    possible_starts = {
        "BOND_ISSUANCE_DECISION": "ANNOUNCED_BOND_ISSUANCE",
        "CREDIT_REVIEW": "PROVIDES_GUARANTEE",
        "HOLDINGS_REPORT_OBLIGATION": "HAS_MAJOR_SHAREHOLDER",
        "DEBT_GUARANTEE_DECISION": "ANNOUNCED_DEBT_GUARANTEE",
        "LOAN_DECISION": "ANNOUNCED_LOAN_DECISION",
    }
    checks = []
    for event in records["event"]:
        kind = possible_starts.get(event["event_type"])
        related = [row for row in lineage if row["document_id"] == event["document_id"]]
        if not kind or not related:
            continue
        start = next((row["origin_id"] for row in related if row["kind"] == kind), event["subject_id"])
        if kind == "HAS_MAJOR_SHAREHOLDER" and not any(row["kind"] == kind for row in related):
            # The issuer remains identifiable in the cover even if the role is no longer asserted.
            cover = next(row["quote"] for row in records["span"] if row["span_id"] == event["document_id"] + "-COVER")
            start = entity_key(normalized_name(match(r"발행회사명 (\S+)", cover)[1]))
        published = related[0]["published_at"]
        before = published - timedelta(days=1)
        allowed = sorted({row["span_id"] for row in related})
        options = args | {"subject": start, "budget": 4, "allowed_ids": allowed, "seed_ids": allowed}
        early, _, _ = driver.execute_query(sql, options | {"cutoff": before.isoformat()}, database_="neo4j", routing_=RoutingControl.READ)
        on_day, _, _ = driver.execute_query(sql, options | {"cutoff": published.isoformat()}, database_="neo4j", routing_=RoutingControl.READ)
        paths = [row.data() for row in on_day if row["lineage"][0]["document_id"] == event["document_id"]]
        if any(ref["document_id"] == event["document_id"] for row in early for ref in row["lineage"]):
            raise ValueError("graph returned unpublished evidence")
        verify_path_lineage(paths, sources)
        checks.append({
            "document_id": event["document_id"], "subject_id": start, "subject": subjects.get(start),
            "prior_cutoff": before.isoformat(), "prior_paths": 0, "published_at": published.isoformat(),
            "day_paths": paths,
        })
    return checks


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    temporary.replace(path)


def refresh_autorag():
    try:
        result = subprocess.run(
            ["docker", "exec", "autorag-hackathon", "autorag", "lite", "refresh", "--json"],
            capture_output=True, check=True, timeout=180,
        )
        status = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        raise ValueError("AutoRAG refresh could not be verified; active snapshot was preserved") from error
    if status.get("ok") is not True or (status.get("minsync") or {}).get("ok") is not True:
        raise ValueError("AutoRAG refresh did not confirm MinSync; active snapshot was preserved")
    return {"status": "ok", "minsync": True}


def serving_database(output, namespace, snapshot, records):
    destination = output / "serving.duckdb"
    if not destination.exists():
        with TemporaryDirectory(dir=output) as directory:
            prepared = Path(directory) / destination.name
            stage(prepared, namespace, snapshot, records)
            prepared.chmod(0o400)
            try:
                os.link(prepared, destination)
            except FileExistsError:
                # A concurrent rebuild already published the identical immutable snapshot.
                pass
    return destination


def rebuild(options):
    from dev03_evidence import bolt, plain_text, retrieve
    from pypdf.errors import PdfReadError

    namespace = options.namespace
    if re.fullmatch(r"[a-z][a-z0-9-]{2,63}", namespace) is None:
        raise ValueError("invalid namespace")
    work = options.work_dir.resolve()
    product = (namespace == "dev03-etl-v1" and options.sources.resolve() == REGISTRY
               and options.additional_inputs is None and options.raw_dir.resolve() == ROOT / "corpus/dev03")
    if namespace == "dev03-etl-v1" and not product:
        raise ValueError("alternate inputs require a separate namespace")
    if not product and work == (ROOT / ".scratch/dev03-etl").resolve():
        raise ValueError("alternate namespace requires a separate work directory")
    work.mkdir(mode=0o700, parents=True, exist_ok=True)
    captures = [Capture(**row) for row in source_registry(options.sources)]
    raw_paths = {capture.source_id: options.raw_dir / capture.file for capture in captures}
    optional = []
    expected_dates = {}
    processing = []
    if options.additional_inputs:
        rows = [json.loads(line) for line in options.additional_inputs.read_text().splitlines() if line.strip()]
        selected = set()
        for row in rows:
            if row["document_id"] not in options.additional_document:
                continue
            selected.add(row["document_id"])
            ident = row.get("capture_id") or row["document_id"]
            if (row.get("time_partition") == "after_cutoff" or
                (row.get("cutoff") and date.fromisoformat(row["published_at"]) > date.fromisoformat(row["cutoff"]))):
                processing.append({"source_id": ident, "status": "excluded_after_cutoff"})
                continue
            original = Path(row["raw_path"])
            optional.append(Capture(ident, row["source_url"], row["sha256"], original.name))
            raw_paths[ident] = original
            expected_dates[ident] = row.get("published_at")
        if not set(options.additional_document) or not set(options.additional_document) <= selected:
            raise ValueError("requested additional document was not found")
    elif options.additional_document:
        raise ValueError("additional document requires an input list")
    if not captures or len(raw_paths) != len(captures) + len(optional):
        raise ValueError("empty source catalog or duplicate source IDs")

    pages = {}
    raw_dir = work / "raw"
    raw_dir.mkdir(exist_ok=True)
    capture_paths = {}
    def read_capture(capture):
        url = urlsplit(capture.url)
        if (url.scheme != "https" or url.username is not None or
            url.hostname not in {"kind.krx.co.kr", "dart.fss.or.kr", "m.kisrating.com", "kisrating.com", "www.kisrating.com"}):
            raise ValueError("invalid official source URL")
        if Path(capture.file).name != capture.file or re.fullmatch(r"[a-f0-9]{64}", capture.sha256) is None:
            raise ValueError("invalid source pin")
        try:
            content = retrieve(capture.url) if options.fetch else raw_paths[capture.source_id].read_bytes()
        except OSError as error:
            raise ValueError(f"{capture.source_id}: official capture unavailable ({type(error).__name__})") from error
        if sha256(content).hexdigest() != capture.sha256:
            raise ValueError(f"{capture.source_id}: official capture SHA-256 mismatch")
        cache = raw_dir / f"{capture.sha256}{Path(capture.file).suffix}"
        if not cache.exists():
            cache.write_bytes(content)
        if sha256(cache.read_bytes()).hexdigest() != capture.sha256:
            raise ValueError("working raw cache does not match source pin")
        capture_paths[capture.source_id] = str(cache)
        numbered = (1, 2) if capture.file.lower().endswith(".pdf") else (0,)
        pages[capture.source_id] = {p: plain_text(content, p or None) for p in numbered}

    for capture in captures:
        read_capture(capture)
    records = extract(captures, pages, raw_paths=capture_paths)
    ready_optional = []
    for capture in optional:
        try:
            read_capture(capture)
        except (OSError, ValueError, PdfReadError, IndexError) as error:
            processing.append({"source_id": capture.source_id, "status": "rejected", "reason": str(error)})
        else:
            ready_optional.append(capture)
    processing.extend(extract_additional(records, ready_optional, pages, expected_dates, capture_paths))
    base_documents = {row["document_id"] for row in records["document"]}
    if options.filings:
        from filing_catalog import import_filing_catalog

        extra_captures, extra_paths = import_filing_catalog(records, pages, options.filings, work)
        capture_paths.update(extra_paths)
        processing.extend({"source_id": capture.source_id, "status": "catalogued"} for capture in extra_captures)
    for span in records["span"]:
        text = pages[span["source_id"]][span["page"]]
        if text[span["start_offset"]:span["end_offset"]] != span["quote"]:
            raise ValueError("normalized span does not match its raw capture")
    serial = json.dumps(records, sort_keys=True, ensure_ascii=False)
    snapshot = sha256(serial.encode()).hexdigest()
    stage_path = work / "staging.duckdb"
    records, lineage, before, after = stage(stage_path, namespace, snapshot, records)
    projection = {"namespace": namespace, "snapshot": snapshot}
    requested = getattr(options, "as_of", [])
    with bolt() as driver:
        graph = project(driver, projection, records, lineage)
        if graph["after"] != {"nodes": sum(after[table] for table in TABLES[:-1]), "relationships": after["relation"]}:
            raise ValueError("stored Neo4j counts do not match DuckDB")
        cutoffs = validate_cutoffs(driver, projection, records, lineage)
        as_of = query_as_of(driver, projection, records["entity"], lineage, requested) if requested else []
    core_checks = [row for row in cutoffs if row["document_id"] in base_documents]
    if product and (len(core_checks) != 3 or any(not row["day_paths"] for row in core_checks)):
        raise ValueError("canonical rebuild must supply all three dated paths")
    output = work / snapshot
    output.mkdir(exist_ok=True)
    serving_path = serving_database(output, namespace, snapshot, records)
    excerpts = ROOT / "corpus/dev03-etl" / snapshot if product else output / "excerpts"
    excerpts.mkdir(parents=True, exist_ok=True)
    manifest_path = output / "manifest.jsonl"
    generated = packaged_manifest(records, lineage, include_document_spans=bool(options.filings))
    manifest_path.write_text("".join(json.dumps(doc, ensure_ascii=False) + "\n" for doc in generated), encoding="utf-8")
    text_by_id = {row["span_id"]: row["quote"] for row in records["span"]}
    for doc in generated:
        for evidence in doc["evidence"]:
            evidence_id = evidence["evidence_id"]
            (excerpts / f"{evidence_id}.txt").write_text(text_by_id[evidence_id] + "\n", encoding="utf-8")
    stored_sources = {row["source_id"]: row["raw_sha256"] for row in records["source"]}
    pointer = projection | {
        "duckdb_path": str(serving_path), "manifest_path": str(manifest_path),
        "corpus_path": str(excerpts),
        "raw_paths": {ident: path for ident, path in capture_paths.items() if ident in stored_sources},
        "autorag_scope": f"/corpus/dev03-etl/{snapshot}" if product else None,
    }
    receipt = pointer | {
        "status": "ok", "source_hashes": stored_sources, "processing": processing,
        "staging_duckdb_path": str(stage_path),
        "duckdb": {"before": before, "after": after,
                   "created": {name: after[name] - before[name] for name in after}},
        "neo4j": graph, "cutoffs": cutoffs,
    }
    if requested:
        receipt["as_of"] = as_of
    write_json(output / "lineage.json", lineage)
    receipt["lineage_path"] = str(output / "lineage.json")
    if product:
        receipt["autorag_refresh"] = refresh_autorag()
    write_json(work / "receipt.json", receipt)
    if product:
        write_json(work / "active.json", pointer)
    return receipt
