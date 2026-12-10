"""Deterministic disclosure title patterns and the company screen built on them."""

from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable, Mapping, Sequence


@dataclass(frozen=True)
class DisclosurePattern:
    code: str
    label: str
    description: str
    title_needles: tuple[str, ...]


PATTERNS: tuple[DisclosurePattern, ...] = (
    DisclosurePattern("cb_issuance", "전환사채 발행 및 조정", "전환사채 발행 결정, 발행 결과와 전환가액 조정을 알리는 공시입니다.",
                      ("전환사채권발행결정", "전환사채발행결정", "증권발행결과", "전환가액의조정",
                       "전환가액신주인수권행사가액교환가액의조정")),
    DisclosurePattern("insider_holdings", "임원 및 주요주주 지분 보고", "임원과 주요주주가 특정증권 소유 상황을 보고한 공시입니다.",
                      ("임원주요주주특정증권등소유상황보고서",)),
    DisclosurePattern("major_shareholder_change", "최대주주 등 소유주식 변동", "최대주주 등의 소유주식 변동을 신고한 공시입니다.",
                      ("최대주주등소유주식변동신고서",)),
    DisclosurePattern("block_holding", "주식 대량보유 보고", "주식 등의 대량보유 상황을 보고한 공시입니다.",
                      ("주식등의대량보유상황보고서", "주식등대량보유상황보고서")),
    DisclosurePattern("debt_guarantee", "타인에 대한 채무보증", "타인을 위한 채무보증 결정을 알리는 공시입니다.",
                      ("타인에대한채무보증결정",)),
    DisclosurePattern("lending", "금전대여 결정", "금전대여 결정을 알리는 공시입니다.", ("금전대여결정",)),
    DisclosurePattern("short_term_borrowing", "단기차입금 증가", "단기차입금 증가 결정을 알리는 공시입니다.",
                      ("단기차입금증가결정",)),
    DisclosurePattern("correction", "정정공시", "이미 제출한 공시의 기재 내용을 정정한 공시입니다.", ("기재정정", "정정")),
    DisclosurePattern("board_change", "이사 선임 및 해임", "이사, 사외이사와 독립이사의 선임이나 해임을 알리는 공시입니다.",
                      ("이사의선임해임", "독립이사의선임해임또는중도퇴임에관한신고", "사외이사의선임해임")),
)
PATTERN_BY_CODE: Mapping[str, DisclosurePattern] = {pattern.code: pattern for pattern in PATTERNS}
SEPARATORS = "".join(map(chr, (0x318D, 0x00B7, 0x30FB)))


def normalized(text: str) -> str:
    return "".join(character for character in text if not character.isspace() and character not in SEPARATORS)


@lru_cache(maxsize=8192)
def classify(title: str) -> tuple[str, ...]:
    compact = normalized(title)
    return tuple(pattern.code for pattern in PATTERNS
                 if any(normalized(needle) in compact for needle in pattern.title_needles))


def selected_patterns(codes: Iterable[str]) -> tuple[str, ...]:
    requested = set(codes)
    unknown = requested - set(PATTERN_BY_CODE)
    if unknown:
        raise ValueError("unknown disclosure pattern")
    return tuple(pattern.code for pattern in PATTERNS if pattern.code in requested)


def newest_first(documents: Iterable[Mapping]) -> list[Mapping]:
    return sorted(documents, key=lambda document: (document["published_at"], document["document_id"]), reverse=True)


def matched_patterns(documents: Sequence[Mapping], selected_codes: Sequence[str]) -> list[dict]:
    matches = []
    for code in selected_patterns(selected_codes):
        hits = newest_first(document for document in documents if code in classify(document["title"]))
        if hits:
            matches.append({"code": code, "label": PATTERN_BY_CODE[code].label, "count": len(hits),
                            "latest_published_at": hits[0]["published_at"], "documents": [dict(hit) for hit in hits]})
    return matches


def screen(documents_by_company: Mapping[str, Sequence[Mapping]], selected_codes: Sequence[str],
           min_matches: int) -> list[dict]:
    rows = []
    for company in sorted(documents_by_company):
        documents = documents_by_company[company]
        if not documents:
            continue
        matched = matched_patterns(documents, selected_codes)
        if len(matched) < min_matches:
            continue
        rows.append({
            "company": company, "matched_count": len(matched),
            "latest_matched_at": max((match["latest_published_at"] for match in matched), default=None),
            "document_count": len(documents), "matched": matched,
        })
    rows.sort(key=lambda row: (row["matched_count"], row["latest_matched_at"] or ""), reverse=True)
    return rows
