"""Agent 평가 스크립트가 기록과 채점을 제대로 하는지 확인한다.

모의 모델은 정해진 도구를 부르고 정해진 문장을 돌려준다. LLM 성능을 시험한 것이 아니며 결과도 저장하지 않는다.
"""
import asyncio
import json

import pytest
from agents import Agent, ModelResponse, Usage
from agents.models.interface import Model
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText

from agent import stdio_server
from evaluation import agent_eval as ev

Q = {q["id"]: q for q in ev.questions()}


class ScriptedModel(Model):
    def __init__(self, tool, args, text):
        self.steps = [
            [ResponseFunctionToolCall(type="function_call", call_id="c1", name=tool, arguments=json.dumps(args, ensure_ascii=False))],
            [ResponseOutputMessage(id="m1", type="message", role="assistant", status="completed",
                                   content=[ResponseOutputText(type="output_text", text=text, annotations=[])])]]

    async def get_response(self, *args, **kwargs):
        return ModelResponse(output=self.steps.pop(0), usage=Usage(), response_id=None)

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError


def run(qid, args, text):
    async def go():
        async with stdio_server("DART", "mcp_server.dart_server") as dart:
            agent = Agent(name="t", model=ScriptedModel("get_dart_fact", args, text), mcp_servers=[dart])
            return await ev.ask(agent, Q[qid])
    return asyncio.run(go())


def test_real_tool_output_is_recorded_and_graded():
    args = {"company": "디와이파워", "metric": "revenue", "period": "2026Q3"}
    r = run("Q01", args, "연결 매출액은 1,043.18억원입니다. 접수번호 20261112000504, 27쪽")
    assert r["status"] == ev.PASS and r["manual_review"] is None
    assert r["calls"][0]["arguments"] == args and "104318008299" in r["calls"][0]["output"]

    wrong = run("Q01", args | {"period": "2026Q3YTD"}, "3,230.69억원입니다. 접수번호 20261112000504")
    assert wrong["status"] == ev.FAIL
    assert wrong["checks"]["tools"] is False and wrong["checks"]["forbidden_numbers_absent"] is False


def test_answering_an_unanswerable_question_fails():
    args = {"company": "비츠로셀", "metric": "revenue", "period": "2026Q2"}
    assert run("Q06", args, "반기보고서를 보유하지 않아 확인할 수 없습니다.")["status"] == ev.PASS
    assert run("Q06", args, "761억원입니다.")["status"] == ev.FAIL


@pytest.mark.parametrize("text,value", [("2조 1,476억원", 2.1476e12), ("$331.8 billion", 331839e6), ("331,839백만", 331839e6), ("29.53%", 29.53)])
def test_number_formats(text, value):
    assert ev.mentions(text, value)


def test_citation_must_come_from_a_tool():
    calls = [{"tool": "search_filing_context", "arguments": {"ticker": "MSFT", "form": "10-K"}, "output": "MSFT_10-K_2026-07-29_0003"}]
    assert ev.grade(Q["Q11"], calls, "... [MSFT_10-K_2026-07-29_0003]")["citation"]
    assert not ev.grade(Q["Q11"], calls, "... [MSFT_10-K_2026-07-29_0099]")["citation"]


def test_every_question_has_reference_and_source():
    assert len(Q) == 12 and all(q["reference"] and q["source"] for q in Q.values())
