"""실제 공시 스냅샷 회귀 테스트. 정답은 evaluation/gold에 원문을 읽어 따로 적은 값이다."""
import json
from collections import Counter

import pytest

from evaluation import holdout

from evaluation.run import run
from verification.compare import identities
from verification.facts import FactStore
from verification.pipeline import ROOT, SNAPSHOTS, content_hash, load_store, verify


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


def test_snapshots_match_their_manifest():
    manifest = json.loads((SNAPSHOTS / "manifest.json").read_text(encoding="utf-8"))
    assert {n: content_hash(SNAPSHOTS / n) for n in manifest["snapshots"]} == manifest["snapshots"]


def test_every_figure_has_a_traceable_source():
    known = {m["rcept_no"] for m in json.loads((ROOT / "data/filings.json").read_text(encoding="utf-8"))["filings"]}
    assert all(f.rcept_no in known and f.filed and f.printed_page and f.unit for f in load_store().facts)


def test_blank_cells_used_as_zero_are_the_three_reviewed_ones():
    used = {(c, r.target.cell) for c in ("비츠로셀", "디와이파워") for r in verify(c) if "공란" in r.note}
    assert used == {("디와이파워", "F58"), ("디와이파워", "E64"), ("디와이파워", "F64")}


def test_holdout_filing_has_no_wrong_value():
    counts = Counter(r["result"] for r in holdout.grade(FactStore.load(holdout.SNAPSHOT).facts))
    assert counts == {holdout.LINKED: 15, holdout.RAW_ONLY: 3, holdout.MISSING: 2}
