# Agent 전체 평가 실행 방법

LLM을 포함한 답변을 대표 질문 12개로 평가합니다. `python -m evaluation.run`이 다루는 조회 도구와 코드의 시험과는 다른 평가입니다.

**현재 상태: 미실행.** 작성 환경에서 OpenAI API에 접속할 수 없었습니다. 실행 결과는 `evaluation/agent_runs`에 저장되며, 이 폴더가 없으면 아직 실행하지 않은 것입니다.

## 준비물

| 항목 | 설명 |
|---|---|
| `OPENAI_API_KEY` | OpenAI API 키. 사용량에 따라 비용이 발생 |
| `SEC_USER_AGENT` | SEC 접속에 필요한 연락처. 예: `fra-portfolio your_email@example.com` |
| `FRA_MODEL` | 선택. 사용할 모델명. 없으면 openai-agents SDK의 기본 모델을 쓰고 그 이름을 결과에 기록 |

키는 환경변수나 `.env`로만 넣습니다. `.env`는 `.gitignore`에 있어 커밋되지 않습니다. 코드나 노트북 셀에 키를 직접 적지 마세요.

## Colab

왼쪽 열쇠 메뉴(보안 비밀)에 `OPENAI_API_KEY`와 `SEC_USER_AGENT`를 저장하고 노트북 액세스를 켠 뒤 셀을 순서대로 실행합니다. Python 3.12 이상이 필요합니다.

```python
!git clone https://github.com/haa7717/financial-research-agent
%cd financial-research-agent
!pip install -q -r requirements.txt
```

```python
import os
from google.colab import userdata
for name in ("OPENAI_API_KEY", "SEC_USER_AGENT"):
    os.environ[name] = userdata.get(name)
# os.environ["FRA_MODEL"] = "사용할 모델명"
```

```python
# RAG 문항(Q11, Q12)용 색인. 건너뛰면 두 문항은 '건너뜀'으로 기록됩니다.
!python download_filings.py
!python rag/prepare_documents.py
!python rag/build_embeddings.py
!python -m pytest tests/unit/test_rag_index.py -q
```

```python
!python -m evaluation.agent_eval Q01   # 한 문항으로 먼저 확인
!python -m evaluation.agent_eval       # 전체 12문항
```

```python
!zip -qr agent_runs.zip evaluation/agent_runs
from google.colab import files
files.download("agent_runs.zip")
```

## 로컬

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env             # 값을 채운다. Open DART 키는 비워도 됨
python download_filings.py
python rag/prepare_documents.py
python rag/build_embeddings.py
python -m evaluation.agent_eval --list
python -m evaluation.agent_eval
```

## 기록되는 내용

문항마다 요청한 모델명, 질문, 호출한 도구와 인자, 도구가 돌려준 원문, 최종 답변, 토큰 사용량, 기준 답, 원문 위치를 JSON과 Markdown으로 남깁니다. 오류도 지우지 않고 기록합니다.

## 채점

| 단계 | 확인하는 것 |
|---|---|
| 자동 채점 | 필요한 도구를 맞는 인자로 불렀는지, 정답 수치가 있는지, 틀린 기간의 수치가 없는지, 접수번호와 문단 번호가 있는지, 보류해야 할 때 보류했는지 |
| 사람 확인 | 설명이 원문과 맞는지, 수치에 붙은 기간과 범위가 맞는지, 근거 없는 내용이 없는지 |

자동 채점은 문장의 뜻을 판단하지 못합니다. Q07에서 누적 현금흐름을 3개월 값처럼 설명하거나, Q11과 Q12에서 문단 내용을 잘못 요약해도 통과할 수 있습니다. JSON의 `manual_review`에 `"맞음"` 또는 `"틀림: 이유"`를 적어야 평가가 끝납니다.

확인이 끝나면 아래 명령으로 워크북의 `Agent_Eval` 시트에 반영합니다.

```bash
python -m evaluation.build_workbook
```

실패한 문항을 지우거나, 통과할 때까지 반복해 가장 좋은 결과만 남기지 마세요. 질문이나 지시문을 고쳤다면 고친 이유와 이전 결과를 함께 보존합니다.

## Open DART API 확인 (선택)

PDF 기반 검증에는 필요하지 않습니다. 키가 있다면 다음으로 호출 여부만 확인할 수 있습니다. 비츠로셀의 고유번호는 DART 화면 주소에서 확인한 `00154718`입니다.

```bash
python -c "
from dotenv import load_dotenv; load_dotenv()
from verification.open_dart import fetch_filings, effective_filings
for r in effective_filings(fetch_filings('00154718', '20260101', '20261231')):
    print(r['rcept_no'], r['report_nm'], r['is_amended'])
"
```

출력에서 `20261112000289`와 `20260317000858`이 보이면 접수번호도 함께 확인됩니다. 이 명령은 아직 실행해 보지 못했습니다.
