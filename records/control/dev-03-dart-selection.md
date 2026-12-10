State: AUTHENTICATED_SELECTION_PENDING

# OpenDART 선별 메타 연결

운영 담당이 인증 검색과 납품용 정제 출력을 단일 소유합니다. 데이터 담당은 키 저장소와 요청 URL을 읽지 않았고 OpenDART 호출도 실행하지 않았습니다.

기존 공개 DART 수집에서 영풍제지 `20230818000424`의 접수일 `2023-08-18`과 조회 대상 법인코드 `00141404`를 확인했습니다. 실제 보고자 대양금속과 법인코드 조회 대상 영풍제지는 용도가 다른 메타입니다. 인증 결과로 공개일이나 원문 SHA를 새 값으로 덮어쓰지 않습니다.

운영자가 전달하는 세 필드 `rcept_no`, `rcept_dt`, `corp_code`를 로컬 `link-selection` 명령으로 공개 취득 원장의 동일 접수 건과 연결합니다. 필드 추가, 접수번호·접수일·법인코드 불일치와 기준일 이후 건은 거부합니다. 공개 취득 메타에서 만든 대조 입력은 연결에 통과했습니다. 이는 인증 조회 결과가 아닙니다.

[명령과 입력 계약](../../data/README-dev03-etl.md) · [ADR 2007](../../docs/adr/2007-opendart-selection-join.md)

## 15:44 KST 운영 인계

운영 담당이 인증 GET의 HTTP 302를 보고했습니다. 응답 코드, 접수일, 접수번호는 미확인이며 선별 세 필드가 확보되지 않아 `link-selection`을 실행하지 않았습니다. 데이터 담당의 추가 인증 요청은 없었습니다. [운영 기록](../../docs/opendart-disclosure-check.md), [정제 응답 기록](../../docs/evidence/opendart-list-check.json)

공개 DART의 독립 점검 9/9와 공식 원문의 SHA-256 근거는 기존 ETL 증거로 유지합니다. 이 관측은 인증 목록 선별의 성공을 뜻하지 않습니다. [ETL 실행 인계](dev-03-etl.md)
