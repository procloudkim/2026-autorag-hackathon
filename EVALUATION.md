# 평가 방법과 결과

2026년 12월 10일 15시 50분 KST에 활성 스냅숏 `3e82bb99f9cb3b5a57f3591c446d08801bca58638f09e1532559c5180ab0cbac`을 대상으로 검색을 비교했습니다. 같은 기업, 기준일, 질문, 최종 인용 예산 4개를 사용했어요. 원문 검색, 화면에 표시한 인용, 생성 모델의 검증 성공은 각각 따로 측정합니다.

## 첫 실험과 확장 실험

기본 공식 문서 3개로 진행한 첫 실험에서는 DuckDB 키워드 검색 B0와 AutoRAG 및 Neo4j를 함께 쓰는 E1 모두 양성 **3/3**의 관계 근거를 확보했습니다. 근거가 없는 대조 질문은 유보했어요. AutoRAG 반환 방식은 `minsync-bm25`였습니다. 이 실험에서는 검색 우위가 관측되지 않았습니다. [당시 비교 구현](db/scripts/dev03_evidence.py), [비교 조건과 결과](docs/adr/2003-product-evidence-graph-and-comparison.md)

확장 실험은 36문서 중 기업과 기준일로 허용한 원문만 채점합니다. UI 기본 질문 세 개와 그 질문의 계약 관계를 확인하는 구간 다섯 개를 실행 전에 고정했어요. 신라젠은 발행 결정과 조건 조항, 태영건설은 한국신용평가 2쪽, 영풍제지는 공시 표지와 담보 계약표입니다. 최종 4개 인용 안에 이 구간이 몇 개 들어왔는지를 셉니다.

| 사례 | 기준일 | 후보 문서 / 구간 | B0 핵심 구간 | E1 핵심 구간 |
| --- | --- | ---: | ---: | ---: |
| 신라젠 | 2019-07-10 | 9 / 41 | 1/2 | 2/2 |
| 태영건설 | 2023-06-30 | 9 / 56 | 1/1 | 0/1 |
| 영풍제지 | 2023-08-31 | 9 / 38 | 0/2 | 2/2 |
| 전체 | 3질문 | 사례별 후보 | **2/5** | **4/5** |

지정한 근거를 모두 찾은 질문은 B0 **1/3**, E1 **2/3**입니다. 태영건설에서 B0는 한국신용평가 2쪽을 세 번째로 찾아냈고, E1의 네 인용에는 이 쪽이 없었어요. B0는 조사와 어미가 붙은 질문 단어의 부분 문자열 일치 개수를 사용합니다. E1은 실제 MinSync BM25가 돌려준 후보 중 허용된 상위 4개를 그래프 시드로 삼고 검증된 두 단계 경로와 시드를 합쳐 4개를 선택했어요. 실서비스는 허용된 시드를 더 넓게 사용하므로 이 제한 실험과 화면 결과는 다를 수 있습니다. 평가자가 정한 세 사례만으로 다른 문서, 벡터 검색, 답변 품질에 대한 성능 차이는 추정할 수 없어요.

## 2026-12-11 재검토

위 표의 실행 기록을 다시 계산했습니다. 같은 질문에서 BM25가 돌려준 상위 4개만 보면 **2/5**로 키워드와 같았고, 그래프 경로를 더했을 때 **4/5**가 됩니다. 늘어난 두 개는 검색된 구간과 같은 공시 안에서 그래프 간선이 이어 준 구간이에요. [당시 실행 기록](docs/benchmark/runs/20261210T065008Z-hackathon-3q.json)

| 방식 | 핵심 구간 |
| --- | ---: |
| B0 키워드 | 2/5 |
| BM25 상위 4개 | 2/5 |
| BM25와 그래프 결합 (E1) | 4/5 |

이 비교에는 한계가 있습니다. 정답 구간 5개는 모두 서식별 파서가 관계로 만든 구간이라 그래프 방식에 구조적으로 유리해요. 후보도 질문당 38~56개뿐입니다. 그래서 조각을 바꿔도 채점할 수 있는 질문 세트와 같은 조건의 비교를 새로 만들었습니다. [검색 실험](docs/benchmark/README.md), [채점 기준](docs/adr/4000-retrieval-benchmark.md)

## 실제 서비스와 원문 대조

독립 ETL 검증에서는 기준일까지의 추가 공시 **34/34**가 들어갔고 기준일 이후 대조 공시는 **0/9**였습니다. 기본 문서와 합친 **36문서**에서 원문 구간 **180/180**이 SHA-256과 정규화된 위치에 일치했어요. 금융 의미 관계 18개와 출처 연결 158개를 구분합니다. 새 빈 폴더에서 공식 파일을 다시 취득하는 방법은 [데이터 명세](DATA_MANIFEST.md)에 있습니다.

기본 3문서 장애 실험에서는 DuckDB 커밋 직후 네트워크 연결 오류를 주입했습니다. 해당 시도에는 완료 영수증과 그래프 노드가 생기지 않았어요. 정상 재시도에서 기존 DuckDB 행을 재사용해 Neo4j 34노드와 8관계를 복구했고, 세 번째 실행에서 두 저장소 모두 신규 적재가 0이었습니다.

운영 스냅숏의 실제 Streamlit 폼과 FastAPI 응답을 같은 스냅숏의 원문과 대조했습니다. 15시 40분의 세 사례에서 화면 인용 **21/21**, 두 단계 경로의 간선 **24/24**가 문서 ID, 발행일, 출처 URL, 해시, 쪽, 문자 위치에 일치했어요. 신라젠, 태영건설, 영풍제지의 위험 카드는 각각 2개, 3개, 1개이고 나머지 6개는 자료 출처 카드입니다. 신라젠의 첫 수집 공시 전날인 2019-03-18을 입력하면 후보와 카드가 0개였고, 화면에 판단 유보가 표시됐습니다. [실제 서비스 회귀 테스트](tests/integration/test_live_analysis.py), [시점 경로 쿼리](db/neo4j/queries/dev03_etl_paths.cypher)

| 실행 시각 KST | 질문 및 시점 | 모델 관측 |
| --- | --- | --- |
| 15:40:08 | 세 기업 기본 사례 | 세 요청 모두 OpenAI HTTP 200, 검증된 인용 선택 0개. Qwen을 호출하지 않고 원문과 그래프를 표시했어요. |
| 15:41:54 | 신라젠 공시 전날 | 적격 근거, OpenAI와 Qwen 호출이 모두 0입니다. |
| 15:42:46 | 영풍제지, 2023-08-31 | 선택 처리 수정 후 같은 스냅숏에서 `gpt-6-luna`와 `qwen3.7-plus` 모두 `verified`였어요. |
| 15:44:20 / 15:45:39 | 영풍제지의 2023-08-18 공시 당일 / 신라젠의 2019-03-21 납입 공시 질문 | 서로 별개의 두 요청에서도 같은 스냅숏의 두 공급자 상태가 `verified`였습니다. |

모델의 `verified`는 지정한 근거 ID와 연속 인용이 검증 계약을 충족했다는 뜻입니다. 앞선 기본 질문 세 건 중 두 건의 재시험 증거는 이 표의 다른 날짜 질문으로 대체할 수 없어요. 확장 검색 비교에서는 외부 모델을 호출하지 않았습니다. [인용 검증 구현](src/riskgraph/application/analysis.py), [실행 증빙 필드](docs/dev02-execution-evidence.md)

## 확장 검색 비교 재현

[데이터 명세](DATA_MANIFEST.md)에 따라 스냅숏과 AutoRAG 색인을 만들고 Neo4j와 AutoRAG Lite가 실행 중인 WSL 저장소 루트에서 다음 명령을 실행합니다. 모델 키가 필요하지 않아요. 결과에는 실행한 스냅숏, 질문별 후보 수, 반환 순서와 정답 적중 개수가 담깁니다.

<details>
<summary>세 질문의 B0 및 E1 재현 명령</summary>

```bash
.venv/bin/python -B - <<'PY'
from pathlib import Path
import json
import re
import sys
from datetime import datetime, timezone
import duckdb

root = Path.cwd()
sys.path.insert(0, str(root / "src"))
from riskgraph.adapters.analysis_runtime import LocalAnalysisPorts
from riskgraph.ui import CASES

gold = {
    "신라젠": {"KIND-20190319002301-4", "KIND-20190319002301-20C"},
    "태영건설": {"KIS-rs20230616-39-p2"},
    "영풍제지": {"DART-20230818000424-COVER", "DART-20230818000424-PLEDGE"},
}
db = duckdb.connect(":memory:")
ports = LocalAnalysisPorts()
library = ports.evidence()
sql = (root / "db/duckdb/queries/dev03_keyword.sql").read_text()
result = {"snapshot": ports.etl()["run_id"], "utc": datetime.now(timezone.utc).isoformat(), "budget": 4, "cases": []}
for company, (_, cutoff, question) in CASES.items():
    docs = {v.document_id for v in library if v.published_at <= cutoff and company in v.entities.values()}
    allowed = {v.evidence_id: v for v in library if v.published_at <= cutoff and v.document_id in docs and v.quote}
    assert gold[company] <= allowed.keys()
    snippets = [{"evidence_id": k, "content": v.quote} for k, v in allowed.items()]
    terms = list(dict.fromkeys(re.findall(r"[0-9A-Za-z가-힣]+", f"기업 {company} {question}")))
    b0 = [row[0] for row in db.execute(sql, [snippets, terms, 4]).fetchall()]
    seeds, methods, stale = ports.search(company, question, allowed)
    assert not stale and methods, "active AutoRAG index unavailable"
    seeds = list(dict.fromkeys(seeds))[:4]
    paths = ports.paths(company, cutoff, allowed, seeds)
    e1 = list(dict.fromkeys([v for p in paths for v in p["evidence_ids"]] + seeds))[:4]
    result["cases"].append({
        "company": company, "cutoff": cutoff, "documents": len(docs), "allowed_spans": len(allowed),
        "gold": sorted(gold[company]), "b0": b0, "e1": e1, "seeds": seeds, "method": methods,
        "b0_gold": len(gold[company] & set(b0)), "e1_gold": len(gold[company] & set(e1)),
        "b0_complete": gold[company] <= set(b0), "e1_complete": gold[company] <= set(e1),
    })
print(json.dumps(result, ensure_ascii=False, indent=2))
PY
```

</details>
