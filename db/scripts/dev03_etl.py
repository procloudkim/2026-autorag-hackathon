"""Rebuild the three RiskGraph cases from pinned official captures."""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "db"
REGISTRY = ROOT / "data/dev03-sources.json"
TABLES = ("source", "document", "span", "entity", "event", "relation")


@dataclass(frozen=True)
class Capture:
    source_id: str
    url: str
    sha256: str
    file: str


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
    if "무용성 평가가 부정적일 경우" in condition and re.search(r"연복리 [\d.]+%로 상향", condition):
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
        if "상환부담이 동사로 전이될 가능성" in text:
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
    if date.fromisoformat(decided).strftime("%Y%m%d") != receipt[:8]:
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


def parse_issue_result(records, source):
    text = records.pages[source.source_id][0]
    heading = match(r"^([^/]+)/증권 발행결과\(자율공시\)/\((\d{4}\.\d{2}\.\d{2})\)", text)
    company = normalized_name(heading[1])
    receipt = parse_qs(urlsplit(source.url).query)["rcpNo"][0]
    document = "DART-" + receipt
    published = records.date_document(document, f"{company} 증권 발행결과", source.source_id, 0,
                                      match(r"/\((\d{4}\.\d{2}\.\d{2})\)", text), "DART 본문 표제 접수일")
    if published.replace("-", "") != receipt[:8]:
        raise ValueError("DART issue-result receipt/date mismatch")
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


def extract(captures, pages):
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
            else:
                branch = ("index" if url.path.endswith("/main.do") else
                          "cover" if "보고자 :" in text and "발행회사와의 관계" in text else
                          "contract" if text.startswith("2. 보유주식등에 관한 계약") else "")
                if not branch:
                    raise ValueError("unsupported DART document section")
                document = holdings.setdefault(query["rcpNo"][0], {})
                if branch in document:
                    raise ValueError("duplicate DART section")
                document[branch] = source
        else:
            raise ValueError("unsupported official document layout")
    for parts in holdings.values():
        parse_dart_holdings(records, parts["cover"], parts["contract"], parts["index"])
    return records.rows
