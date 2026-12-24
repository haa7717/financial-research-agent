"""실제 공시 스냅샷 회귀 테스트. 정답은 evaluation/gold에 원문을 읽어 따로 적은 값이다."""
import pytest

from evaluation.run import run
from verification.compare import identities
from verification.pipeline import load_store


@pytest.fixture(scope="module")
def result():
    return run()


def test_extraction_matches_gold(result):
    assert [x["id"] for x in result["extraction"] if not (x["value_ok"] and x["unit_ok"] and x["source_ok"])] == []


def test_calculation_matches_gold(result):
    assert [x["id"] for x in result["calculation"] if not x["ok"]] == []


def test_unsupported_questions_are_withheld(result):
    assert [x["id"] for x in result["abstention"] if not x["ok"]] == []


def test_microsoft_xbrl_selection(result):
    assert [x["id"] for x in result["sec"] if not x["ok"]] == []


def test_known_unbalanced_balance_sheet_is_found():
    failed = [i for i in identities(load_store()) if not i.ok]
    assert {(i.rcept_no, i.scope, i.period, i.diff) for i in failed} == {
        ("20261112000504", "CFS", "2026-09-30", -26_776_092_280)}
