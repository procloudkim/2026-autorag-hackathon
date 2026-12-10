"""The three historical cases whose source and benchmark date were verified."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    case_id: str
    company: str
    related_companies: tuple[str, ...]
    stock_code: str
    risk_type: str
    summary: str
    relation_chain: tuple[str, ...]
    question: str
    benchmark_as_of: str
    source_title: str
    source_url: str


CASES: tuple[Case, ...] = (
    Case(
        "RG-CASE-01", "신라젠", (), "215600", "조건부 채무 및 임상 위험",
        "2019년 3월 19일 전환사채 발행 공시에는 펙사벡 임상 무용성 평가 결과에 따라 채권자의 만기보장수익률을 상향하는 조건이 포함되어 있었습니다.",
        ("신라젠", "펙사벡", "임상시험", "무용성 평가", "전환사채 계약 조건", "잠재적 재무 부담"),
        "임상시험 결과가 부정적일 경우 연구개발 성과 외에 어떤 재무적 영향이 발생할 수 있는가?",
        "2019-07-10", "KRX 전환사채 발행 공시 (2019-03-19)",
        "https://kind.krx.co.kr/external/2019/03/19/000667/20190319002301/11324.htm",
    ),
    Case(
        "RG-CASE-02", "태영건설", (), "009410", "우발채무 및 유동성 위험",
        "2023년 6월 한국신용평가 보고서는 태영건설의 PF 보증 규모와 미착공 사업장에 따른 잠재적인 상환 부담을 지적했습니다.",
        ("부동산 사업장", "분양 및 착공 지연", "PF 상환 부담", "보증기업", "유동성 위험"),
        "재무제표상 차입금 이외에 특정 조건에서 회사가 추가로 부담할 가능성이 있는 채무는 무엇인가?",
        "2023-06-30", "한국신용평가 태영건설 평가보고서 (2023-06-16)",
        "https://m.kisrating.com/fileDown.do?fileName=rs20230616-39.pdf&gubun=2&menuCd=R8",
    ),
    Case(
        "RG-CASE-03", "영풍제지", ("대양금속",), "006740", "담보 노출 및 지배구조 위험",
        "2023년 8월 대량보유상황보고서에는 최대주주의 주식담보 관련 계약이 공개되어 있었습니다.",
        ("영풍제지", "최대주주", "주식담보대출", "담보권 실행 가능성", "지분 및 경영권 변동 가능성"),
        "최대주주의 자금조달 구조가 해당 기업의 지분 및 경영권에 영향을 줄 수 있는가?",
        "2023-08-31", "DART 대량보유상황보고서 (2023-08-18, 접수번호 20230818000424)",
        "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20230818000424",
    ),
)
