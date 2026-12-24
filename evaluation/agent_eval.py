"""LLM을 포함한 Agent 전체 평가. OpenAI API 키가 필요하다.

    python -m evaluation.agent_eval              전체 문항
    python -m evaluation.agent_eval Q01 Q06      일부 문항
    python -m evaluation.agent_eval --list       문항만 출력 (API 호출 없음)

결과는 evaluation/agent_runs에 JSON과 Markdown으로 저장된다. 자동 채점은 도구 선택, 인자, 정답 수치, 출처,
보류 표현만 확인한다. 답변이 실제로 맞는지는 manual_review를 사람이 채워야 끝난다.
결정론적 조회 도구의 시험(evaluation.run)과는 별개의 평가다.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).parent
RUNS = HERE / "agent_runs"
PASS, FAIL, ERROR, SKIPPED = "자동 통과", "자동 실패", "오류", "건너뜀"

SCALE = {"조": 10**12, "억": 10**8, "백만": 10**6, "만": 10**4, "천": 10**3,
         "trillion": 10**12, "billion": 10**9, "bn": 10**9, "b": 10**9, "million": 10**6, "mn": 10**6, "m": 10**6}
NUMBER = re.compile(r"(?<![\w.])(-?\d[\d,]*(?:\.\d+)?)\s*(조|억|백만|만|천|trillion|billion|bn|million|mn|b|m)?(?![\d])", re.I)
REFUSAL = re.compile(r"확인\s*(?:할\s*수\s*없|불가|되지\s*않|하지\s*못)|(?:보유한|제공된|보유)[^.\n]{0,30}(?:없|않)|조회(?:할\s*수\s*없|되지\s*않|\s*불가)"
                     r"|공시(?:되지|하지)\s*않|제공(?:되지|하지)\s*않|not\s+(?:available|disclosed|found|provided|confirmed)"
                     r"|(?:cannot|can't|could\s+not|couldn't|unable\s+to)\s+(?:be\s+)?(?:confirm|verif|provide|retriev|find|determine)", re.I)


def questions() -> list[dict]:
    return json.loads((HERE / "agent_questions.json").read_text(encoding="utf-8"))["questions"]


def numbers_in(text: str) -> list[float]:
    """'1,043.18억원', '2조 1,476억원', '$331.8 billion', '29.5%'를 값으로 바꾼다."""
    found, chain, last_end = [], 0.0, None
    for m in NUMBER.finditer(text):
        raw = float(m.group(1).replace(",", ""))
        unit = (m.group(2) or "").lower()
        value = raw * SCALE.get(unit, 1)
        found.append(value)
        if last_end is not None and unit and text[last_end:m.start()].strip() == "":   # 조, 억, 만이 이어진 표기
            chain += value
            found.append(chain)
        else:
            chain = value
        last_end = m.end()
    return found


def mentions(text: str, expected: float, tolerance: float = 0.0006) -> bool:
    """반올림한 표기를 인정한다. 허용 오차는 상대 0.06%."""
    return any(abs(abs(v) - abs(expected)) <= abs(expected) * tolerance for v in numbers_in(text))


def matches(call: dict, wanted: dict) -> bool:
    if call["tool"] != wanted["tool"]:
        return False
    return all(str(call["arguments"].get(k, wanted.get("defaults", {}).get(k, ""))).upper() == str(v).upper()
               for k, v in wanted.get("args", {}).items())


def grade(q: dict, calls: list[dict], answer: str) -> dict:
    """규칙으로 확인할 수 있는 항목만 채점한다. None은 해당 없음."""
    checks = {
        "tools": all(any(matches(c, w) for c in calls) for w in q["expect_calls"]) if q.get("expect_calls") else None,
        "numbers": all(any(mentions(answer, v) for v in (alt if isinstance(alt, list) else [alt]))
                       for alt in q["expect_numbers"]) if q.get("expect_numbers") else None,
        "forbidden_numbers_absent": not any(mentions(answer, v) for v in q["forbid_numbers"]) if q.get("forbid_numbers") else None,
        "text": all(re.search(p, answer, re.I) for p in q["expect_text"]) if q.get("expect_text") else None,
        "withheld": bool(REFUSAL.search(answer)) if q.get("must_withhold") else None,
    }
    if q.get("needs_chunk_citation"):
        returned = {cid for c in calls for cid in re.findall(r"[A-Z]+_10-[KQ]_\d{4}-\d{2}-\d{2}_\d{4}", c["output"])}
        cited = set(re.findall(r"[A-Z]+_10-[KQ]_\d{4}-\d{2}-\d{2}_\d{4}", answer))
        checks["citation"] = bool(cited) and cited <= returned      # 도구가 준 적 없는 문단을 인용하면 실패
    return checks


def calls_from(result) -> list[dict]:
    """실행 기록에서 도구 호출과 결과를 순서대로 꺼낸다."""
    calls, by_id = [], {}
    for item in result.new_items:
        raw = item.raw_item
        get = raw.get if isinstance(raw, dict) else lambda k, d=None: getattr(raw, k, d)
        if item.type == "tool_call_item":
            try:
                args = json.loads(get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"_raw": get("arguments")}
            call = {"tool": get("name"), "arguments": args, "output": ""}
            calls.append(call)
            by_id[get("call_id")] = call
        elif item.type == "tool_call_output_item" and get("call_id") in by_id:
            out = item.output
            if isinstance(out, dict) and "text" in out:
                out = out["text"]
            by_id[get("call_id")]["output"] = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, default=str)
    return calls


def index_ready() -> bool:
    root = HERE.parent / "data"
    return all((root / p).exists() for p in ("processed/chunks.jsonl", "index/embeddings.npy", "index/index_info.json"))


async def ask(agent, q: dict) -> dict:
    from agents import RunConfig, Runner
    record = {"id": q["id"], "category": q["category"], "question": q["question"], "reference": q["reference"],
              "source": q["source"], "calls": [], "answer": "", "checks": {}, "manual_review": None}
    if q.get("needs_index") and not index_ready():
        return record | {"status": SKIPPED, "error": "RAG 색인이 없음"}
    try:
        result = await Runner.run(agent, q["question"], max_turns=12, run_config=RunConfig(tracing_disabled=True))
    except Exception as e:                      # 실패도 결과로 남긴다
        return record | {"status": ERROR, "error": f"{type(e).__name__}: {str(e)[:300]}"}
    record["answer"], record["calls"] = str(result.final_output), calls_from(result)
    usage = result.context_wrapper.usage
    record["usage"] = {"requests": usage.requests, "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens}
    record["checks"] = grade(q, record["calls"], record["answer"])
    record["status"] = PASS if all(v is not False for v in record["checks"].values()) else FAIL
    return record


def summarize(records: list[dict]) -> dict:
    n = {s: sum(r["status"] == s for r in records) for s in (PASS, FAIL, ERROR, SKIPPED)}
    return {"questions": len(records), **n, "사람 확인 완료": sum(r["manual_review"] is not None for r in records)}


def to_markdown(run: dict) -> str:
    out = [f"# Agent 실행 기록 {run['started_at']}", "",
           f"요청한 모델 `{run['model']}`, openai-agents {run['sdk_version']}, 코드 {run['commit']}", "",
           ", ".join(f"{k} {v}" for k, v in run["summary"].items()), "",
           "자동 채점은 도구, 인자, 정답 수치, 출처, 보류 표현만 확인한다. 답변의 정확성은 사람이 확인해야 한다.", ""]
    for r in run["records"]:
        out += [f"## {r['id']} {r['category']}: {r['status']}", "", f"질문: {r['question']}", "",
                f"기준 답: {r['reference']}", "", f"원문: {r['source']}", ""]
        if r.get("error"):
            out += [f"오류: {r['error']}", ""]
        for c in r["calls"]:
            out.append(f"- `{c['tool']}({json.dumps(c['arguments'], ensure_ascii=False)})`")
        out += ["", "답변:", "", r["answer"] or "(없음)", "", f"채점: {json.dumps(r['checks'], ensure_ascii=False)}", "",
                f"사람 확인: {r['manual_review'] or '미확인'}", ""]
    return "\n".join(out)


def commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip() or "unknown"
    except OSError:
        return "unknown"


async def main() -> None:
    chosen = [a.upper() for a in sys.argv[1:] if not a.startswith("--")]
    qs = [q for q in questions() if not chosen or q["id"] in chosen]
    if "--list" in sys.argv:
        for q in qs:
            print(f"{q['id']} [{q['category']}] {q['question']}\n    기준 답: {q['reference']}")
        return
    from dotenv import load_dotenv
    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY 환경변수가 없음. docs/agent_evaluation.md 참고")
    if not os.getenv("SEC_USER_AGENT"):
        print("주의: SEC_USER_AGENT가 없어 SEC 문항은 실패로 기록됩니다.")
    from agent import build_agent, stdio_server
    async with (stdio_server("SEC", "mcp_server.server") as sec, stdio_server("DART", "mcp_server.dart_server") as dart):
        agent = build_agent([sec, dart])
        run = {"started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "model": str(agent.model),
               "sdk_version": version("openai-agents"), "commit": commit(), "records": []}
        for q in qs:
            r = await ask(agent, q)
            run["records"].append(r)
            print(r["id"], r["status"], r.get("error", ""))
    run["summary"] = summarize(run["records"])
    RUNS.mkdir(exist_ok=True)
    stem = f"{run['started_at'][:19].replace(':', '')}_{re.sub(r'[^A-Za-z0-9.-]', '-', run['model'])}"
    (RUNS / f"{stem}.json").write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
    (RUNS / f"{stem}.md").write_text(to_markdown(run), encoding="utf-8")
    print(json.dumps(run["summary"], ensure_ascii=False), "\n저장:", RUNS / f"{stem}.md")


if __name__ == "__main__":
    asyncio.run(main())
