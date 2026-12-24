# Financial Research Agent: Filing-to-Model Verification

재무모델에 입력된 숫자를 공시 원문과 셀 단위로 대조하고, 공시 수치와 서술에 대한 질문에 출처와 함께 답하는 금융 리서치 도구입니다.

An LLM agent for SEC and DART filings, with a deterministic layer that reconciles financial model inputs against the original filings.

- [Case Study PDF (2쪽)](reports/Financial_Research_Agent_Case_Study.pdf)
- [Validation Workbook](reports/FRA_Validation_Workbook.xlsx)
- 이전 버전 문서: [2026년 12월 20일 기술 노트](reports/Financial_Research_Agent_Note_KR_202612.pdf). 확장 이전의 내용입니다.

## 결과 요약

비츠로셀 기업분석 모델과 디와이파워 인수검토 모델(모두 개인 프로젝트)의 `Raw_Data` 시트를 DART 정기보고서 4건과 대조했습니다. 기준일은 2026년 12월 24일입니다.

| 모델 | 대상 셀 | 일치 | 반올림 일치 | 불일치 | 확인 불가 | 입력 없음 | 입력 숫자 셀 대비 대조 비율 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 비츠로셀 | 268 | 143 | 53 | 7 | 65 | 0 | 27.2% |
| 디와이파워 | 359 | 264 | 0 | 3 | 88 | 4 | 63.4% |
| 합계 | 627 | 407 | 53 | 10 | 153 | 4 | 40.3% |

불일치 10개 셀은 원인이 여섯 가지입니다. 상세 내용은 [`evaluation/findings.json`](evaluation/findings.json)과 워크북의 Findings 시트에 있습니다.

- 디와이파워 2026년 3분기 연결 재무상태표는 공시 표 자체에서 자산총계와 부채 및 자본총계가 267.8억원 다릅니다. 모델은 주석을 근거로 이미 조정한 상태입니다.
- 비츠로셀의 과거 매출총이익과 장기금융상품은 공시가 아닌 외부 데이터에서 옮긴 값이라 계정 구분이 달랐습니다.
- 디와이파워 2025년 말 기타비유동자산에는 30만원의 입력 오류가 있습니다.

모델 원본은 수정하지 않습니다. 공시 값을 넣은 사본을 재계산했을 때 비츠로셀 적정가치 21,400원은 그대로였습니다.

## 구조

```mermaid
flowchart LR
    subgraph V[숫자 검증, 결정론적 코드]
        A[DART PDF] --> B[재무제표 추출] --> C[계정 연결] --> E[셀별 대조]
        D[재무모델 Excel] --> T[검증 대상 셀 정의] --> E
        E --> F[불일치와 원인]
        E --> G[검증 워크북]
    end
    subgraph Q[질의응답, LLM]
        H[질문] --> I[Agent]
        I --> J[DART MCP 서버]
        I --> K[SEC MCP 서버]
        I --> L[SEC 공시 RAG]
        I --> M[계산 함수]
    end
    E -.-> J
```

| 작업 | 담당 |
|---|---|
| 수치 추출, 단위 환산, 비교, 계산 | Python 코드 |
| 질문 해석, 도구 선택, 문장 작성 | LLM |
| 불일치가 났을 때 어느 쪽이 맞는지 | 사람 |

## 설치

Python 3.13에서 확인했습니다.

```bash
git clone https://github.com/haa7717/financial-research-agent
cd financial-research-agent
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### API 키 없이 실행

공시에서 추출한 수치와 검증 대상 셀 값이 `data/snapshots`에 있어 바로 실행됩니다.

```bash
python -m verification.pipeline verify   # 모델과 공시 대조
python -m evaluation.run                 # 정답 대조와 오류 삽입 평가
python -m pytest                         # 자동 테스트
python -m evaluation.build_workbook      # 검증 워크북 생성 (Excel에서 열면 수식 계산)
python test_mcp_connection.py            # MCP 서버 연결 확인. SEC 호출은 SEC_USER_AGENT 필요
```

### 공시 PDF에서 다시 추출

PDF와 재무모델 원본은 저장소에 없습니다. `data/filings.json`의 접수번호로 DART에서 PDF를 내려받아 지정된 파일명으로 `data/private/filings`에 두고 실행합니다. 모델 파일은 `data/private/models`에 두며, 없으면 기존 스냅샷을 씁니다.

```bash
python -m verification.pipeline extract
```

### Agent 실행

`.env.example`을 `.env`로 복사해 값을 채웁니다.

| 환경변수 | 용도 |
|---|---|
| `OPENAI_API_KEY` | Agent와 RAG 임베딩 |
| `SEC_USER_AGENT` | SEC 자동 접속 규정에 따른 연락처 |
| `OPEN_DART_API_KEY` | Open DART API. PDF 추출만 쓸 때는 불필요 |

```bash
python download_filings.py
python rag/prepare_documents.py
python rag/build_embeddings.py
python agent.py "디와이파워 2026년 3분기 연결 매출과 재무모델 불일치 내용을 알려줘"
python agent.py "How did Microsoft's latest annual revenue change, and what is driving cloud demand?"
```

## 금융 데이터 처리 규칙

| 항목 | 처리 |
|---|---|
| 기간 | 3개월, 누적, 연간, 시점을 구분. 4분기와 최근 12개월은 공시 수치에서 계산 |
| 현금흐름 | 분기보고서는 누적만 있으므로 3개월 조회는 보류 |
| 연결과 별도 | 분리해 저장하고 서로 대신하지 않음 |
| 단위 | 표마다 적힌 단위로 원 환산. 단위를 찾지 못하면 중단 |
| 부호 | 공시 부호를 유지하고, 모델이 반대로 적는 셀만 지정 |
| 허용 오차 | 모델 단위가 더 크면 단위의 절반, 천원 주석을 원으로 옮긴 셀은 1천원, 그 밖은 0 |
| 계정 | 허용 목록에서 하나로 정해질 때만 연결. 표준 계정 코드는 Open DART의 `account_id`를 따름 |
| 정정과 중복 | 최근 제출분을 사용하고 값이 달라지면 기록 |
| 다른 문서 혼입 | PDF 표지의 회사명과 기간 종료일을 확인 |
| 추적 | 수치마다 접수번호, 제출일, 쪽수, 인쇄된 원래 값을 보관 |

## 평가

성격이 다른 시험이라 합산하지 않습니다. 재현 명령은 `python -m evaluation.run`이고 결과는 [`evaluation/results.json`](evaluation/results.json)에 저장됩니다.

| 구분 | 시험 | 표본 | 통과 |
|---|---|---:|---:|
| 실제 공시 검증 | 국내 공시 수치 추출 (값, 기간, 단위, 쪽수) | 48 | 48 |
| | 계산 | 12 | 12 |
| | 근거 없는 질의 보류 12건, 근거 있는 질의 응답 12건 | 24 | 24 |
| | Microsoft XBRL 기간 선택 | 8 | 8 |
| | 공시 표의 합계와 산식 | 136 | 134 |
| 의도적 오류 삽입 | 단위, 부호, 기간, 범위, 자리 바뀜 | 2,528 | 2,528 |
| | 최소 단위 1 차이 | 459 | 432 |
| 자동 테스트 | 단위 테스트 (2건은 RAG 색인이 없어 건너뜀) | 46 | 44 |
| | 공시 스냅샷 회귀 | 5 | 5 |

읽을 때 주의할 점은 다음과 같습니다.

- 추출 정답은 공시 페이지 이미지를 파서와 따로 읽어 작성했으며 이 과정에 AI 도구를 사용했습니다. 파서를 만들 때 쓴 공시 4건에서 뽑았으므로 새로운 문서에 대한 정확도가 아닙니다.
- 오류 삽입의 높은 탐지율은 비교 규칙이 의도대로 작동한다는 뜻입니다. 확인 불가 셀과 대상 밖 셀의 오류는 찾지 못합니다.
- 답변 보류는 조회 도구의 응답을 평가한 것이며 LLM의 답변을 평가한 것이 아닙니다.
- 질문, 정답, 근거를 함께 두는 구성은 [FinanceBench](https://arxiv.org/abs/2311.11944)를 참고했습니다. FinanceBench의 문항은 사용하지 않았습니다.

## 2026년 12월 변경 사항

- DART 재무제표 추출, 계정 연결, 모델 대조, 원인 진단, 공시 표 산식 점검 추가
- DART MCP 서버와 Open DART API 클라이언트 추가
- SEC XBRL의 `fy`는 수치의 기간이 아니라 제출 보고서의 회계연도인데 이를 `fiscal_year`로 표시하던 오류 수정. FY2025 매출이 2026으로 표시되던 문제
- 10-K/A, 10-Q/A 정정 보고서 반영
- RAG 검색을 회사, 서식, 제출일로 제한하고 접수번호와 원문 주소를 함께 반환
- 전기 값이 음수일 때 증가율 계산을 보류
- 새 환경에서 색인 파일이 없어 실패하던 테스트 2건을 건너뛰도록 수정. `requirements.txt`를 UTF-8로 변경

## 한계

- LLM의 최종 답변과 RAG 검색 정확도는 평가하지 않았습니다. 이번 개편 후 LLM을 포함한 전체 실행도 하지 않았습니다.
- Open DART API는 응답 해석만 합성 예시로 시험했습니다. 실제 서버 호출은 확인하지 않았습니다.
- 정정공시 처리는 합성 예시로만 시험했습니다. 사용한 공시 4건 중 정정보고서는 없습니다.
- 12월 결산 제조업 2개사의 재무제표 본문과 비용의 성격별 분류 주석만 지원합니다. 숫자가 칸 안에서 줄바꿈되는 금융수익 주석 등은 추출하지 않습니다.
- DART 공시의 서술 검색은 지원하지 않습니다. RAG는 SEC 공시에만 적용됩니다.
- 접수번호는 PDF에 인쇄되지 않아 `data/filings.json`에 직접 적은 값을 씁니다.

## 향후 계획

아래 항목은 구현하지 않았습니다.

- 파서를 만들 때 쓰지 않은 기업의 공시로 추출 정확도 측정
- LLM 답변과 RAG 검색의 정답셋 평가
- Open DART API 값과 PDF 추출 값의 교차 확인

## 폴더

```text
verification/    추출, 계정 연결, 대조, 원인 진단, Open DART 클라이언트
evaluation/      정답셋, 평가, 워크북 생성, 불일치 정리
mcp_server/      SEC와 DART MCP 서버
rag/             SEC 공시 분할, 임베딩, 검색
finance_tools/   증가율과 이익률 계산
data/snapshots/  추출된 공시 수치와 검증 대상 셀 값
tests/unit       합성 데이터 규칙 테스트
tests/filing     실제 공시 회귀 테스트
```

## 작성과 AI 도구 사용

문제 정의, 검증 항목 선정, 공시 원문 수집은 작성자가 했습니다. 2026년 12월 개편의 코드, 테스트, 문서 초안과 정답 판독에는 AI 도구(Claude)를 사용했습니다. 공개 자료와 개인 프로젝트만 사용했습니다.

교육과 포트폴리오 목적이며 투자 조언이 아닙니다.
