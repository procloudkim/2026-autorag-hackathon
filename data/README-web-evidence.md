# 기업 사건 타임라인과 위험 그래프 근거

[web-evidence.json](web-evidence.json)은 화면 표시용입니다. 자료 공개 시점 분석의 입력은 [manifest.jsonl](manifest.jsonl)과 해당 로컬 발췌입니다. 현재 패키지는 세 기업의 공개 사건, 근거 그래프, 사실·조건부 영향·완화 또는 판단 유보를 제공합니다. KST 종일 기준으로 비교합니다.

| 화면 | 사용할 키와 표시 |
| --- | --- |
| 기업·사건 타임라인 | `case.company`, `ticker`, `cutoff`, `timeline[].event_date`. 각 마커의 `citations[]`에서 공개일, 원문 위치 및 링크를 표시합니다. 사건일과 공개일을 별도로 둘 수 있고, 조회 기준일을 바꾸는 화면은 인용 공개일이 기준일 안에 있는 경우만 마커를 표시합니다. |
| 위험 관계 그래프 | `graph_edges[].from`, `to`, `relation`, `stance`. 기업 기준일을 그래프 상단에 두고, 각 간선의 상세 정보에 근거 ID, 공개일, 원문 위치와 링크를 노출합니다. 기준일 안에 남은 근거로 두 단계 경로가 성립할 때 표시합니다. |
| 근거 카드 | `claims[].kind`를 사용해 사실, 조건부 영향, 완화 근거, 불확실성을 구분합니다. 영풍제지에 대해서는 해당 접수 문서에서 확인 가능한 완화 조치가 없음을 표시합니다. |

각 사례의 `price_series_status`는 `not_loaded`입니다. 현재 촬영 가능 구간은 날짜 축의 **공시 사건 타임라인**과 **위험 관계 그래프**입니다. 가격 값, 예시 가격선, 가격축을 생성하거나 화면 녹화에 넣지 않습니다.

## 공식 역사 가격 및 사건 원천

| 원천 | 사용 가능 범위와 확인 수준 |
| --- | --- |
| KRX Data Marketplace 개별종목 시세 추이 | 기본 통계 → 주식 → 종목시세 → 개별종목 시세 추이. 신라젠 215600, 태영건설 009410, 영풍제지 006740, 대양금속 009190의 역사 가격을 확인할 후보입니다. 메뉴를 확인했습니다. 종목별 CSV 다운로드 및 공개 영상 재사용 범위는 미확인입니다. [KRX Data Marketplace](https://data.krx.co.kr/) |
| KRX Data Marketplace OPEN API | KOSDAQ 신라젠은 코스닥 일별매매정보, KOSPI의 나머지는 유가증권 일별매매정보를 사용합니다. 공식 문서는 양쪽 모두 2010-01-04부터 제공한다고 명시합니다. 서비스 요청이나 인증 실호출 및 출력 파일은 미확인입니다. [코스닥 일별매매정보](https://openapi.krx.co.kr/contents/OPP/USES/service/OPPUSES002_S2.cmd?BO_ID=hZjGpkllgCBCWqeTsYFj), [유가증권 일별매매정보](https://openapi.krx.co.kr/contents/OPP/USES/service/OPPUSES002_S2.cmd?BO_ID=JvJFzlAENzZlPBDNGAWC) |
| 금융위원회 주식시세정보 | 공공데이터포털의 KRX 연계 API입니다. 공개 영상과 시각화에 재사용할 때는 포털이 표기한 제3자 권리와 이용 제약을 먼저 확인합니다. 현재 데이터나 영상에 사용하지 않았습니다. [공공데이터포털](https://www.data.go.kr/data/15094808/openapi.do) |
| 공식 사건 | 분석 입력은 신라젠 제30회 발행결정 KIND 본문, 태영건설 한국신용평가 PDF, 영풍제지·대양금속 DART 원본입니다. 각 공개일과 위치는 패키지의 인용 필드에 있습니다. [KIND](https://kind.krx.co.kr/external/2019/03/19/000667/20190319002301/11324.htm), [한국신용평가](https://m.kisrating.com/fileDown.do?fileName=rs20230616-39.pdf&gubun=2&menuCd=R8), [DART](https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20230818000424) |

실제 가격 연결 시 거래일, 공급원, 화폐 단위, 수정주가 여부, 수집 시각을 함께 보관합니다. 거래정지나 결측일을 0 또는 가상 체결가로 메우지 않습니다. 사건 마커의 인용은 가격의 출처와 분리합니다. 사후 사건과 후속 조치 출처는 [별도 회고 문서](../docs/dev03-retrospective-sources.md)에만 정리했습니다.
