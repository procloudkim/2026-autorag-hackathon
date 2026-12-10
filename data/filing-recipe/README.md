# 공시 재취득

이 디렉터리에서 공유하는 파일은 DART의 공개 문서 URL과 해시를 기록한 `source-catalog.jsonl`, 취득기 `hydrate.py` 및 이 안내입니다. 원문이나 인용문을 담지 않았어요. 입력 목록 생성 근거는 각 발행물의 `official_list_url`, 접수번호, 접수일, 제목 기준 선별값 `title_screen`으로 남겼습니다.

프로젝트 루트에서 아래 명령을 실행합니다. 예시는 이 디렉터리를 `data/filing-recipe`에 둔 경우예요. 설치된 프로젝트 가상환경의 Python과 Beautiful Soup을 사용합니다.

```sh
.venv/bin/python -B data/filing-recipe/hydrate.py --output .scratch/dart-filings
```

기본값은 해당 사례 기준일 이전 또는 당일 자료만 조회해요. 정상 완료되면 `.scratch/dart-filings/as_of/document-inputs.jsonl`을 ETL의 `--filings` 인자로 전달합니다. 문서 34건은 인덱스와 함께 금융 본문이 있고, 추가 1건은 제목만 검증되어 공급되는 본문에서 제외됩니다.

시간 누수 대조군까지 재현할 때는 출력 폴더를 달리합니다.

```sh
.venv/bin/python -B data/filing-recipe/hydrate.py --include-holdout --output .scratch/dart-evaluation
```

이 경우 44개 인덱스 중 본문을 확인한 고유 발행물은 43건입니다. 기준일 이후 9건은 `after_cutoff/document-inputs.jsonl`로 분리돼요. 하나의 발행물을 여러 절로 수집한 경우에도 발행물 수는 한 번만 셉니다.

모든 인덱스, 본문, 파싱한 텍스트의 체크섬을 대조합니다. 공식 사이트가 수정되어 체크섬이 달라지면 해당 버전을 확인하기 전까지 완료 목록 생성을 중단해요. 접수 당일 공개시각은 날짜 단위로만 확인했습니다. 취득한 원본과 전체 파싱 텍스트는 개인 검증 경로에 보관하고, 발행사나 DART의 저작물 재배포 권한은 별도로 확인합니다.


금융감독원 OpenDART 키를 사용하는 공시 목록 대조 방법과 실제 응답 상태는 [공식 API 확인 기록](../../docs/opendart-disclosure-check.md)에서 확인할 수 있어요.
