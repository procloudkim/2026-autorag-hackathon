"""Coordinate point-in-time retrieval, graph evidence and extractive generation."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from itertools import chain
from math import fsum
import re
from time import monotonic
from typing import Iterable, Mapping, NamedTuple, Protocol
from uuid import uuid4

from riskgraph.application.fact_lookup import COMPANY_MARK, pledged_total
from riskgraph.domain.filing_words import filing_words
from riskgraph.domain.table_facts import days_after, masked, mentions_person, plain_name


class TableRow(NamedTuple):
    start: int  # place in the page text
    end: int
    may_quote: bool  # whether a model may see it
    names: tuple[str, ...] = ()  # what its values are called where another row says it
    table: int = 0  # which table of the page
    title: str = ""  # the heading above its table, with the unit
    items: tuple[str, ...] = ()  # the items it states, as a question would say them


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    document_id: str
    title: str
    published_at: str
    source_url: str
    location: str
    quote: str
    entities: Mapping[str, str]
    stance: str
    original_sha256: str | None = None
    original_start: int | None = None
    original_end: int | None = None
    relations: tuple[tuple[str, str, str], ...] = ()
    source_page: int | None = None
    segment_id: str | None = None
    rows: tuple[TableRow, ...] = ()  # the table rows of the whole page

    def source(self) -> dict:
        """Where the quote comes from, without its text."""
        source = {
            "evidence_id": self.evidence_id, "document_id": self.document_id,
            "title": self.title, "published_at": self.published_at,
            "source_url": self.source_url, "location": self.location,
        }
        if self.source_page is not None:
            source["page"] = self.source_page
        if self.original_sha256:
            source["source_sha256"] = self.original_sha256
        if self.original_start is not None and self.original_end is not None:
            source["source_span"] = [self.original_start, self.original_end]
        return source

    def quoted_rows(self) -> list[TableRow]:
        start = self.original_start or 0
        return [row for row in self.rows if start <= row.start and row.end <= start + len(self.quote)]

    def names_above(self) -> list[str]:
        """The title of the quoted rows' table and what their values are called, each unless the quote says it."""
        quote = "".join(self.quote.split())
        quoted = dict.fromkeys(names for row in self.quoted_rows() for names in ((row.title,), row.names))
        return list(dict.fromkeys(chain.from_iterable(names for names in quoted if any("".join(name.split()) not in quote for name in names))))

    def citation(self) -> dict:
        """The source and its text, with the places where a table row begins or the text after a table goes on."""
        edges = {edge - (self.original_start or 0) for row in self.rows for edge in (row.start, row.end + 1)}
        line_starts = sorted(edge for edge in edges if 0 < edge < len(self.quote))
        names = self.names_above()
        return {**self.source(), "quote": masked(self.quote), **({"line_starts": line_starts} if line_starts else {}),
                **({"names_above": names} if names else {})}


class AnalysisUnavailable(Exception):
    """An external boundary could not supply usable data."""


class ETLNotReady(AnalysisUnavailable):
    """No consistent active acquisition, warehouse and graph snapshot."""


class GraphLineageMismatch(AnalysisUnavailable):
    """Neo4j and the ETL warehouse disagree about a returned edge."""


class AnalysisPorts(Protocol):
    def evidence(self) -> list[Evidence]: ...
    def etl(self) -> dict: ...
    def catalog(self, company: str, day: str) -> list[dict]: ...
    def standing_facts(self, **scope: str | None) -> list[dict]: ...
    def search(self, company: str, question: str, allowed: Mapping[str, Evidence]) -> tuple[list[str], list[str], bool]: ...
    def paths(self, company: str, cutoff: str, allowed: Mapping[str, Evidence], seeds: list[str]) -> list[dict]: ...
    def extract(self, evidence: list[Evidence]) -> tuple[str, dict | None, dict | None]: ...
    def generate(self, company: str, cutoff: str, question: str, evidence: list[Evidence]) -> tuple[str, dict | None, dict | None]: ...


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def call_timing(started_at: str, start: float) -> dict:
    return {"started_at": started_at, "elapsed_ms": round((monotonic() - start) * 1000)}


def call_tokens(usage: dict | None, sent: str, received: str) -> dict:
    """The token counts that the provider reported. One that it left out stays out, because missing is not zero."""
    reported = usage if isinstance(usage, dict) else {}
    return {name: reported[field] for name, field in (("input_tokens", sent), ("output_tokens", received))
            if type(reported.get(field)) is int}


class Analysis:
    def __init__(self, ports: AnalysisPorts):
        self.ports = ports

    def analyze(self, company: str, cutoff: str, question: str) -> dict:
        cutoff_day = date.fromisoformat(cutoff)
        if cutoff_day.isoformat() != cutoff or not company.strip() or not question.strip():
            raise ValueError("invalid analysis input")
        company = company.strip()
        question = question.strip()
        warnings = []
        coverage = {name: {"status": "not_run"} for name in ("etl", "evidence", "autorag", "graph", "openai", "qwen")}
        coverage["autorag"].update({"call": None, "retrieved_sources": []})
        coverage["openai"].update({"call": None, "verified_evidence": []})
        coverage["qwen"]["call"] = None
        result = {
            "company": company, "cutoff": cutoff, "cards": [], "coverage": coverage, "warnings": warnings,
            "execution": {
                "id": str(uuid4()), "started_at": utc_now(),
                "cpu_embedding": {"status": "not_used", "scope": "analysis_request"},
            },
        }
        try:
            library = self.ports.evidence()
            coverage["etl"] = self.ports.etl()
        except ETLNotReady:
            coverage["etl"]["status"] = "not_ready"
            warnings.append("활성 ETL 스냅샷이 준비되지 않았습니다. 공시 적재 후 다시 확인하세요.")
            return result
        except AnalysisUnavailable:
            coverage["evidence"]["status"] = "unavailable"
            warnings.append("검증된 원문 발췌를 읽을 수 없어 판단을 유보합니다.")
            return result

        eligible_documents = {
            item.document_id for item in library
            if item.published_at <= cutoff and company in item.entities.values()
        }
        eligible = {
            item.evidence_id: item for item in library
            if item.published_at <= cutoff and item.document_id in eligible_documents
        }
        allowed = {eid: item for eid, item in eligible.items() if item.quote}
        coverage["evidence"] = {
            "status": "ok" if allowed else ("unavailable" if eligible else "no_evidence"),
            "eligible": len(eligible), "available": len(allowed),
            "candidate_document_ids": sorted(eligible_documents),
            "candidate_document_count": len(eligible_documents),
        }
        # Read before the search: a stored total does not depend on the search server, the graph or a model.
        try:
            result["pledged_total"] = pledged_total(self.ports.catalog, self.ports.standing_facts, company, question, cutoff,
                                                    {item.document_id for item in allowed.values()},
                                                    largest_holder(allowed.values(), company, cutoff))
        except AnalysisUnavailable:
            result["pledged_total"] = {"status": "not_connected"}
        if len(allowed) < len(eligible):
            warnings.append("일부 적격 원문 발췌를 확인할 수 없어 인용에서 제외했습니다.")
        if not allowed:
            warnings.append("선택한 기업과 기준일에 적격 원문 근거가 없어 판단을 유보합니다.")
            return result

        def quotes(spans) -> list[dict]:
            return [{**span.citation(), "later_days": days_after(span.quote, cutoff)} for span in spans]

        def closest(evidence) -> list[dict]:
            """What the ranking alone finds. It needs no server and no model, so an outage does not take it away."""
            return quotes(list(offered_segments(evidence, question, set(), allowed).values())[:CLOSEST])

        started_at, started = utc_now(), monotonic()
        words = result["filing_words"] = added_names(question, allowed.values())
        try:
            seeds, methods, stale = self.ports.search(company, " ".join((question, *words)), allowed)
        except AnalysisUnavailable:
            result["closest"] = closest(list(allowed.values()))
            coverage["autorag"].update({"status": "unavailable", "call": call_timing(started_at, started)})
            warnings.append("AutoRAG 응답을 확인하지 못해 판단을 유보합니다.")
            return result
        seeds = list(dict.fromkeys(eid for eid in seeds if eid in allowed))
        coverage["autorag"] = {
            "status": "ok" if seeds else "no_evidence", "evidence_ids": seeds,
            "methods": methods, "stale": stale, "call": call_timing(started_at, started),
            "retrieved_sources": [allowed[eid].source() for eid in seeds],
        }
        if stale:
            warnings.append("AutoRAG 인덱스 갱신이 필요합니다. 원문 발췌와 기준일을 확인한 근거만 표시합니다.")
        if not seeds:
            warnings.append("검색에서 적격 근거를 찾지 못해 판단을 유보합니다.")
            return result
        found = [allowed[eid] for eid in seeds[:SEARCHED]]

        try:
            paths = self.ports.paths(company, cutoff, allowed, seeds)
        except GraphLineageMismatch:
            coverage["graph"]["status"] = "inconsistent_lineage"
            warnings.append("그래프와 ETL 창고의 원천 기록이 일치하지 않아 판단을 유보합니다.")
            return result
        except AnalysisUnavailable:
            result["closest"] = closest(found)
            coverage["graph"]["status"] = "unavailable"
            warnings.append("Neo4j에서 관계 경로를 확인하지 못해 판단을 유보합니다.")
            return result
        paths = [
            path for path in paths
            if len(path["entities"]) == 3 and path["entities"][0] == company
            and len(path["relations"]) == 2 and len(path["evidence_ids"]) == 2
            and all(eid in allowed for eid in path["evidence_ids"])
            and any(eid in seeds for eid in path["evidence_ids"])
        ]
        paths = [{**path, "path_kind": path_kind(path)} for path in paths]
        paths.sort(key=lambda path: path["path_kind"] == "provenance")
        coverage["graph"] = {"status": "ok" if paths else "no_path", "paths": paths}
        if not paths:
            result["closest"] = closest(found)
            warnings.append("적격 근거로 연결되는 두 단계 관계가 없어 판단을 유보합니다.")
            return result

        used, relation_ids = {}, set()
        for path in paths:
            provenance = path["path_kind"] == "provenance"
            evidence = [allowed[eid] for eid in dict.fromkeys(path["evidence_ids"])]
            mitigations = [
                item for item in allowed.values()
                if not provenance and item.stance == "mitigation"
                and set(item.entities.values()).intersection(path["entities"])
            ]
            used.update((item.evidence_id, item) for item in evidence + mitigations)
            relation_ids.update(item.evidence_id for item in evidence + mitigations if not provenance)
            result["cards"].append({
                "title": " → ".join(path["entities"]),
                "path_kind": path["path_kind"],
                "status": "source_provenance" if provenance else "supported_relationship",
                "summary": (
                    "기업, 공시와 원문 구간 연결을 확인했습니다." if provenance
                    else "공개 근거로 관계 경로를 확인했습니다."
                ),
                "graph_path": path,
                "citations": [item.citation() for item in evidence],
                "mitigations": [item.citation() for item in mitigations],
                "uncertainty": (
                    "이 경로는 원문의 출처이며 위험 발생 여부는 판단하지 않습니다." if provenance
                    else "조건의 실제 발생 여부와 최종 재무 영향은 이 관계만으로 확정할 수 없습니다."
                ),
                **({} if provenance else conditional_details(evidence)),
            })

        used.update((item.evidence_id, item) for item in found)
        offered = offered_segments(list(used.values()), question, relation_ids, allowed)
        if not offered:
            coverage["openai"]["status"] = "no_eligible_excerpts"
            coverage["qwen"]["status"] = "not_run_no_verified_selection"
            warnings.append("검증된 원문 카드만 표시합니다. 추출할 수 있는 발췌가 없습니다.")
            return result
        result["closest"] = quotes(list(offered.values())[:CLOSEST])
        extraction_status, selection, extraction_call = self.ports.extract(list(offered.values()))
        selection_coverage = coverage["openai"]
        selection_coverage["call"] = extraction_call
        selections, rejected = verified_selections(selection, offered) if extraction_status == "responded" else ({}, 0)
        selection_coverage["rejected_count"] = rejected
        selection_coverage["status"] = (
            ("verified" if selections else "unverified_output") if extraction_status == "responded" else extraction_status
        )
        selection_coverage["candidate_span_count"] = len(offered)
        for item in selections.values():
            location = item.citation()
            location["segment_id"] = item.segment_id
            selection_coverage["verified_evidence"].append(location)
        coverage["graph"]["verified_claims"] = [
            {**edge, **selections[edge["evidence_id"]].source(), "path_kind": path["path_kind"], "verified_quote": selections[edge["evidence_id"]].quote}
            for path in paths for edge in path.get("lineage", []) if edge["evidence_id"] in selections
        ]
        if not selections:
            coverage["qwen"]["status"] = "not_run_no_verified_selection"
            warnings.append("OpenAI의 선택을 받지 못했거나 확인하지 못해 Qwen에 묻지 않았습니다. 질문과 가까운 원문과 관계만 표시합니다.")
            return result

        qwen_status, answer, qwen_call = self.ports.generate(company, cutoff, question, list(selections.values()))
        coverage["qwen"]["call"] = qwen_call
        if qwen_status == "responded":
            if answer in ({"status": "abstain", "claims": []}, {"status": "abstain", "evidence_ids": []}):
                qwen_status = "abstained"
            else:
                claims = verified_claims(answer, selections)
                qwen_status = "verified" if claims else "unverified_output"
                if claims:
                    result["selected"] = quotes(selections[claim["evidence_id"]] for claim in claims)
                    coverage["qwen"]["selection_mode"] = "evidence_ids" if "evidence_ids" in answer else "quotes"
                    coverage["qwen"]["verified_excerpt"] = next(
                        (claim for claim in claims if len(claim["quote"]) <= JOINED), None
                    )
                    for card in result["cards"]:
                        linked = {item["evidence_id"] for item in card["citations"] + card["mitigations"]}
                        card["generated_claims"] = [claim for claim in claims if claim["evidence_id"] in linked]
        coverage["qwen"]["status"] = qwen_status
        if qwen_status == "unverified_missing_key":
            warnings.append("Qwen 키가 없어 모델에 묻지 않았습니다. 질문과 가까운 원문과 관계만 표시합니다.")
        elif qwen_status == "abstained":
            warnings.append("Qwen은 전달받은 원문에 이 질문의 답이 없다고 판단했습니다. 아래에는 질문과 가까운 원문과 관계만 표시합니다. "
                            "그중에는 Qwen이 받지 않은 원문도 있을 수 있습니다.")
        elif qwen_status != "verified":
            warnings.append("Qwen의 답을 받지 못했거나 확인하지 못했습니다. 질문과 가까운 원문과 관계만 표시합니다.")
        return result


def path_kind(path: dict) -> str:
    provenance_relations = {"FILED_DISCLOSURE", "HAS_SOURCE_SECTION"}
    return "provenance" if provenance_relations.intersection(path["relations"]) else "risk"


def evidence_sentences(quote: str) -> list[str]:
    return re.split(r"(?<=[.?!])\s+", quote)


def conditional_details(evidence: list[Evidence]) -> dict:
    for item in evidence:
        for sentence in evidence_sentences(item.quote):
            condition = re.fullmatch(
                r"(.+?경우(?:\([^)]*\))?)[,，]?\s+(.+(?:상향|하향|상환부담|상환 부담|부담이).*)",
                sentence,
            )
            if condition:
                return {
                    "risk_trigger": condition[1],
                    "potential_impact": condition[2],
                    "conditional_evidence_id": item.evidence_id,
                }
    return {}


SLICE = 900  # db/scripts/filing_catalog.py stores a DART section in slices of this length
SLICED = re.compile(r"(.+-e\d+-[0-9a-f]{12}-)(\d+)$")  # the id of such a slice ends with its offset
JOINED = 320  # the answer screen shows a selected passage of up to this length
LONGEST = 500  # a longer row is taken sentence by sentence
SENT_AT_MOST = 2400
SEARCHED = 30  # search results that join the evidence of the graph paths
CLOSEST = 3  # passages shown when no model has chosen one
CONSOLIDATED = re.compile(r"연결\s?재무")  # the title of a consolidated statement: 요약연결 재무정보, 요약 연결재무제표
SAME_SUBJECT = re.compile(r"(?:년도|연도|시작일|종료일|전년동기실적|전기실적)$")  # a follow-up with only a period or a day
NUMBERING = "Ⅰ-Ⅻ가나다라마바사아자차카타파하"
SENTENCE_END = re.compile(rf"(?<=[.?!])\s+(?!예정)|\s+(?=(?:\d{{1,2}}|[{NUMBERING}])\.\s)"
                          r"|\s+(?=(?:합계\s*\((?!비율)|\d{1,2} (?:주식회사|㈜|\(주\))))")
UNFINISHED = re.compile(rf"(?:^|[^\w.])(?:\d{{1,2}}|\d{{4}}|[{NUMBERING}])\.$")  # an item number or a part of a date, not a sentence


def cut_ends(item: Evidence) -> tuple[bool, bool]:
    """Whether the section goes on before and after a stored slice."""
    sliced = SLICED.match(item.evidence_id)
    if not sliced:
        return False, False
    return sliced[2] != "0", (item.original_end or 0) >= int(sliced[2]) + SLICE - 1  # a space at the cut is not stored


def with_neighbours(item: Evidence, stored: Mapping[str, Evidence]) -> tuple[str, int]:
    """The text of a stored slice between the slices before and after it, and the place on the page where that begins."""
    sliced = SLICED.match(item.evidence_id)
    before, after = (stored.get(f"{sliced[1]}{int(sliced[2]) + step}") if sliced else None for step in (-SLICE, SLICE))
    text, base = "", (before or item).original_start or 0
    for part in filter(None, (before, item, after)):
        text += " " * ((part.original_start or 0) - base - len(text)) + part.quote
    return text, base


def passages(item: Evidence, taken: set[tuple[int, int]], stored: Mapping[str, Evidence]) -> list[tuple[int, str]]:
    """What can be quoted from a stored span, and where it stands on the page: whole table rows joined with their
    neighbours, and whole sentences elsewhere. One that is cut between two slices is completed from the other in `stored`.

    `taken` holds the rows and sentences of this page already offered from another span; new ones are added to it."""
    text, base = with_neighbours(item, stored)
    size, own_start = len(text), (item.original_start or 0) - base
    cut_before, cut_after = cut_ends(item)
    units = []  # (begin, end, the table it is a row of)

    def sentences(begin: int, end: int):
        part = text[begin:max(begin, end)]
        gaps = [gap.span() for gap in SENTENCE_END.finditer(part) if not UNFINISHED.search(part, max(0, gap.start() - 6), gap.start())]
        edges = [0, *chain.from_iterable(gaps), len(part)]
        for first, last in zip(edges[::2], edges[1::2], strict=True):
            first, last = begin + first, begin + last
            if first == 0 and cut_before or last == size and cut_after and not re.search(r"(?<!\d)[.?!]$", text):
                continue  # half a sentence may have lost its condition, and 19. may be the start of 19.03
            units.append((first, last, None))

    position = 0
    for start, stop, may_quote, _, table, *_ in item.rows:
        begin, end = max(start - base, position), min(stop - base, size)
        if begin >= end:
            continue
        sentences(position, begin - 1)
        if may_quote and start >= base and stop - base <= size and end - begin <= LONGEST:
            units.append((begin, end, table))
        elif may_quote:
            sentences(begin, end)
        position = end + 1
    sentences(position, size)

    kept = []
    for begin, end, table in units:
        if not (begin < own_start + len(item.quote) and own_start < end):
            continue  # it stands in the other slice alone
        if begin < end and (base + begin, base + end) not in taken and not mentions_person(text[begin:end]):
            taken.add((base + begin, base + end))
            kept.append((begin, end, table))
    # A header first joins the rows below it, so that it does not end up behind the last rows of the table above.
    kept = joined(kept, lambda before, table: table is not None and before in (None, table))
    kept = joined(kept, lambda before, table: before is not None or table is not None)
    return [(base + begin, text[begin:end]) for begin, end, _ in kept if 12 <= end - begin <= LONGEST]


def joined(parts: list[tuple], belong) -> list[tuple]:
    """Neighbouring (begin, end, table) parts as one, where they belong together and stay within JOINED characters."""
    groups = []
    for begin, end, table in parts:
        if groups and begin == groups[-1][1] + 1 and end - groups[-1][0] <= JOINED and belong(groups[-1][2], table):
            groups[-1] = groups[-1][0], end, groups[-1][2] if table is None else table
        else:
            groups.append((begin, end, table))
    return groups


def letter_pairs(text: str) -> set[str]:
    """Neighbouring letters without spaces: 대구은행에 in a question still meets 대구은행 in a table."""
    text = re.sub(r"\s+", "", text.casefold())
    return {text[i:i + 2] for i in range(len(text) - 1)}


THEMSELVES = re.compile(r"(\S.*?) 사업자등록번호 [\d-]+ \S+ \S+ \S+ 본인 ")  # a company; a person is listed with a birth date


def largest_holder(library: Iterable[Evidence], company: str, day: str) -> str | None:
    """Who the newest filing published by the day calls the largest shareholder of the company; None if none does or two of one day differ.

    An ownership report says it on its cover. A report on the shares of the largest shareholder lists every holder, that one as 본인."""
    known = [item for item in library if item.published_at <= day]
    filed = {item.document_id for item in known for owner, kind, _ in item.relations if (owner, kind) == (company, "FILED_DISCLOSURE")}
    said = {(item.published_at, holder) for item in known for owner, kind, holder in item.relations
            if (owner, kind) == (company, "HAS_MAJOR_SHAREHOLDER")}
    for item in known:
        for row in item.rows if item.document_id in filed else ():
            begin, end = row.start - (item.original_start or 0), row.end - (item.original_start or 0)
            holder = THEMSELVES.match(item.quote[begin:end]) if "총괄현황" in row.title and begin >= 0 else None
            if holder:
                said.add((item.published_at, COMPANY_MARK.sub("", holder[1]).strip()))
    newest = {holder for published_at, holder in said if published_at == max(said)[0]}
    return newest.pop() if len(newest) == 1 else None


def added_names(question: str, evidence: Iterable[Evidence]) -> list[str]:
    """The filing names for the everyday words of the question. Those of the question before a follow-up count only when
    the follow-up has no subject of its own: "언제까지야?", "전년도에는?", "자기자본 대비 몇 %야?"."""
    last = question.rsplit("후속 질문: ", 1)[-1]  # ui.py puts the question before it above a follow-up
    asked = "".join(re.sub(r"\S+\s*대비", "", last).split())
    items = (name for item in evidence for row in item.rows for name in row.items if len(name) > 2 and name in asked)
    own = any(not SAME_SUBJECT.search(name) for name in chain(filing_words(last), items))
    return filing_words(last if own else question)


def offered_segments(evidence: list[Evidence], question: str, relation_ids: set[str],
                     stored: Mapping[str, Evidence] = {}) -> dict[str, Evidence]:
    """The passages a model may choose from, the most relevant first, up to SENT_AT_MOST characters.

    Those from `relation_ids`, the evidence of a graph relation, get their place before the others. `stored` is all the
    evidence that may be used, where a row cut between two slices finds its other half."""
    words = added_names(question, stored.values() or evidence)
    asked = set().union(*map(letter_pairs, re.findall(r"\w+", " ".join((question, *words)))))
    named, unread = set(map(plain_name, words)), "".join(question.split())
    taken = defaultdict(set)
    spans, shared, items = [], {}, {}
    for item in sorted(evidence, key=lambda source: source.evidence_id not in relation_ids):
        placed, base = item.original_start is not None, item.original_start or 0
        seen_before = taken[item.original_sha256, item.source_page] if item.original_sha256 and placed else set()
        for start, text in passages(item, seen_before, stored):
            end = start + len(text)
            span = replace(item, quote=text, segment_id=f"{item.evidence_id}:{start - base}:{end - base}",
                           original_start=start if placed else None, original_end=end if placed else None)
            spans.append(span)
            above = span.names_above()
            items[span.segment_id] = set(map(plain_name, above)).union(*(row.items for row in span.quoted_rows()))
            shared[span.segment_id] = letter_pairs(" ".join((item.title, *above, span.quote))) & asked
    for name in sorted(set().union(*items.values()), key=len, reverse=True):  # 기타 in 기타비유동자산 is not meant
        if len(name) > 1 and name in unread:
            named.add(name)
            unread = unread.replace(name, " ")
    for segment_id, names in items.items():
        shared[segment_id] |= {("item", name) for name in names & named}
    passages_with = Counter(chain.from_iterable(shared.values()))
    wants_total = any(term in question for term in ("담보", "지분", "합계", "주식 수"))
    wants_number = any(term in question for term in ("얼마", "몇", "언제"))
    wants_separate = re.search("별도(?![로의])", question) and "연결" not in question  # 별도로: apart from that

    def relevance(span: Evidence) -> float:
        """A clue found in few passages tells them apart, one found in all of them does not. A row of the consolidated
        statement counts half when the separate one is asked for, because some reports do not say 별도 above that one."""
        figures = len(re.findall(r"\d[\d,.]*", span.quote)) * 60 >= len(span.quote)
        score = (fsum(1 / passages_with[clue] for clue in shared[span.segment_id])
                 + (wants_total and "합계" in span.quote) + (wants_number and figures))
        return score / 2 if wants_separate and any(CONSOLIDATED.search(row.title) for row in span.quoted_rows()) else score

    ranked = sorted(spans, key=relevance, reverse=True)
    offered, remaining = set(), SENT_AT_MOST
    for span in sorted(ranked, key=lambda span: span.evidence_id not in relation_ids):
        if len(span.quote) <= remaining:
            offered.add(span.segment_id)
            remaining -= len(span.quote)
    return {span.segment_id: span for span in ranked if span.segment_id in offered}


def verified_selections(answer: dict | None, offered: Mapping[str, Evidence]) -> tuple[dict[str, Evidence], int]:
    if not isinstance(answer, dict):
        return {}, 0
    selected = {}
    if set(answer) == {"span_ids"} and isinstance(answer["span_ids"], list):
        for segment_id in answer["span_ids"]:
            span = offered.get(segment_id) if isinstance(segment_id, str) else None
            if span:
                selected.setdefault(span.evidence_id, span)
        return selected, len(answer["span_ids"]) - len(selected)

    if set(answer) != {"claims"} or not isinstance(answer["claims"], list):
        return {}, 0
    # Compatibility for ports that return literal citations, bounded to the same offered spans.
    for claim in answer["claims"]:
        if not isinstance(claim, dict) or set(claim) != {"evidence_id", "quote"}:
            continue
        eid, quote = claim["evidence_id"], claim["quote"]
        if not isinstance(eid, str) or not isinstance(quote, str) or len(quote.strip()) < 12 or eid in selected:
            continue
        for span in offered.values():
            if span.evidence_id == eid and quote == span.quote:  # a shorter quote may have lost its condition
                selected[eid] = span
                break
    return selected, len(answer["claims"]) - len(selected)


def verified_claims(answer: dict | None, evidence: Mapping[str, Evidence]) -> list[dict]:
    if not isinstance(answer, dict) or answer.get("status") != "supported":
        return []
    if set(answer) == {"status", "evidence_ids"}:
        ids = answer["evidence_ids"]
        if (
            not isinstance(ids, list) or not 1 <= len(ids) <= 4
            or any(not isinstance(eid, str) or eid not in evidence for eid in ids)
        ):
            return []
        return [{"evidence_id": eid, "quote": evidence[eid].quote} for eid in dict.fromkeys(ids)]
    if set(answer) != {"status", "claims"}:
        return []
    claims = answer["claims"]
    if not isinstance(claims, list) or not 1 <= len(claims) <= 4:
        return []
    for claim in claims:
        if not isinstance(claim, dict) or set(claim) != {"evidence_id", "quote"}:
            return []
        eid, quote = claim["evidence_id"], claim["quote"]
        if not isinstance(eid, str) or not isinstance(quote, str) or len(quote.strip()) < 12:
            return []
        if eid not in evidence:
            return []
        if quote != evidence[eid].quote:  # a shorter quote may have lost its condition
            return []
    return claims


def analyze(company: str, cutoff: str, question: str) -> dict:
    from riskgraph.adapters.analysis_runtime import LocalAnalysisPorts

    return Analysis(LocalAnalysisPorts()).analyze(company, cutoff, question)
