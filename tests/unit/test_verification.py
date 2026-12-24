"""검증 엔진의 규칙 테스트. 모두 합성 데이터이며 실제 공시 수치가 아니다."""
import pytest

from verification.compare import EMPTY, MATCH, MISMATCH, ROUNDED, UNVERIFIABLE, compare, identities
from verification.dart_pdf import (FilingMeta, Line, WrongFiling, assign, blank_columns, check_cover, drop_broken,
                                   parse_number, split_row)
from verification.facts import ANNUAL, INSTANT, QUARTER, YTD, Fact, FactStore, NotAvailable, classify_duration, period_key
from verification.mapping import account_for, clean_label
from verification.targets import ASSETS, CAPEX, EQ, EQL, LIAB, REV, Target


def fact(account, value, ptype=YTD, end="2026-09-30", scope="CFS", unit="원", rcept="1", filed="2026-11-12", label="항목", st="IS"):
    return Fact("가상", account, label, "", st, scope, ptype, None, end, value, str(value), unit, rcept, filed, 1, 1)


def target(account=REV, period="2026Q3YTD", unit=1, sign=1, scope="CFS"):
    return Target("가상", "m.xlsx", "Raw_Data", ("A1",), "항목", period, scope, unit, ((1, account),), sign)


STORE = FactStore([
    fact(REV, 300_123_456), fact(REV, 100_000_000, QUARTER), fact(REV, 200_000_000, scope="OFS"),
    fact(CAPEX, -50_000_000, st="CF"),
])


@pytest.mark.parametrize("token,value", [("1,234", 1234), ("(1,234)", -1234), ("-", 0), ("0", 0)])
def test_parse_number(token, value):
    assert parse_number(token) == value


def word(text, x1):
    return {"text": text, "x0": x1 - 10, "x1": x1, "top": 0}


def test_blank_cell_does_not_shift_values_to_another_period():
    label, numbers = split_row(Line("", [word("당기법인세자산", 100), word("16,111,229", 543)]))
    assert label == "당기법인세자산"
    assert assign(numbers, [340, 440, 543]) == {2: "16,111,229"}


def test_duration_classification():
    assert classify_duration("2026-01-01", "2026-12-31") == ANNUAL
    assert classify_duration("2026-01-01", "2026-09-30") == YTD
    assert classify_duration("2026-01-01", "2026-09-30", three_month_column=True) == QUARTER
    assert period_key(QUARTER, "2026-09-30") == "2026Q3"
    assert period_key(INSTANT, "2026-09-30") == "2026-09-30"


def test_label_cleaning_and_ambiguous_mapping():
    assert clean_label("XⅢ.당기순이익(손실)") == "당기순이익"
    assert clean_label("(2)유동 매출채권") == "유동매출채권"
    assert account_for("가상", "BS", "유동자산", "매출채권및기타채권") == "x_TradeAndOtherReceivablesCurrent"
    assert account_for("가상", "BS", "비유동자산", "매출채권및기타채권") == ""      # 비유동은 별도 계정
    assert account_for("가상", "IS", "", "조정영업이익") == ""


def test_wrong_company_pdf_is_rejected():
    meta = FilingMeta("가상", "가상전자", "1", "2026-11-12", "분기보고서", "2026-01-01", "2026-09-30")
    check_cover(["가상 전자", "2026년 09월 30일"], meta)
    with pytest.raises(WrongFiling):
        check_cover(["다른회사", "2026년 09월 30일"], meta)
    with pytest.raises(WrongFiling):
        check_cover(["가상전자", "2025년 09월 30일"], meta)


@pytest.mark.parametrize("args,reason", [
    (("다른회사", REV, "CFS", "2026Q3"), "공시가 자료에 없음"),
    (("가상", REV, "CFS", "FY2026"), "기간의 수치가"),
    (("가상", CAPEX, "OFS", "2026Q3YTD"), "별도 기준"),
    (("가상", "x_Unknown", "CFS", "2026Q3"), "추출되지 않음"),
])
def test_missing_fact_is_withheld_with_reason(args, reason):
    with pytest.raises(NotAvailable, match=reason):
        STORE.get(*args)


def test_match_rounding_and_sign_convention():
    assert compare(STORE, target(), 300_123_456).status == MATCH
    assert compare(STORE, target(unit=1_000_000), 300).status == ROUNDED
    assert compare(STORE, target(unit=1_000_000), 301).status == MISMATCH
    assert compare(STORE, target(CAPEX, sign=-1), 50_000_000).status == MATCH
    assert compare(STORE, target(period="2021Q3"), 1).status == UNVERIFIABLE
    assert compare(STORE, target(), "미수집").status == EMPTY


@pytest.mark.parametrize("value,expected", [
    (-300_123_456, "부호"), (300_123, "단위"), (300_123_456_000, "단위"),
    (100_000_000, "기간 (2026Q3"), (200_000_000, "범위 (별도"), (300_123_999, "원인 미분류"),
])
def test_diagnosis(value, expected):
    assert compare(STORE, target(), value).diagnosis.startswith(expected)


def test_latest_filing_wins_and_restatement_is_reported():
    old, new = fact(REV, 100, ANNUAL, "2025-12-31", rcept="1", filed="2026-03-01"), fact(REV, 90, ANNUAL, "2025-12-31", rcept="2", filed="2026-05-01")
    store = FactStore([old, new])
    assert store.get("가상", REV, "CFS", "FY2025").value == 90
    assert store.restatements() == [(new, old)]


def test_filing_that_does_not_balance_is_reported():
    bs = [fact(a, v, INSTANT, st="BS") for a, v in ((ASSETS, 1_000_000), (LIAB, 900_000), (EQ, 300_000), (EQL, 1_200_000))]
    assert [i.ok for i in identities(FactStore(bs))] == [False, False]
    r = compare(FactStore(bs), target(LIAB, "2026-09-30"), 700_000)
    assert r.status == MISMATCH and "공시 표 산식 불일치" in r.diagnosis


def blank_fact(account, **kw):
    f = fact(account, 0, **kw)
    return Fact(**{**f.__dict__, "raw": ""})


def test_optional_account_is_zero_only_with_blank_evidence():
    t = Target("가상", "m.xlsx", "Raw_Data", ("A1",), "합계", "2026Q3YTD", "CFS", 1, ((1, REV), (1, "x_Opt", "optional")))
    missing = FactStore([fact(REV, 100), fact("x_Other", 5)])           # 같은 기간의 다른 수치는 근거가 아니다
    assert compare(missing, t, 100).status == UNVERIFIABLE

    seen = FactStore([fact(REV, 100), blank_fact("x_Opt")])
    r = compare(seen, t, 100)
    assert r.status == MATCH and "공란을 0으로 처리" in r.note
    with pytest.raises(NotAvailable, match="공란"):                      # 직접 조회하면 0이 아니라 공란이라고 답한다
        seen.get("가상", "x_Opt", "CFS", "2026Q3YTD")

    required = Target("가상", "m.xlsx", "Raw_Data", ("A1",), "단일", "2026Q3YTD", "CFS", 1, ((1, "x_Opt"),))
    assert compare(seen, required, 0).status == UNVERIFIABLE


def test_printed_value_in_another_filing_beats_blank():
    store = FactStore([blank_fact("x_Opt", rcept="2", filed="2026-12-01"), fact("x_Opt", 7)])
    assert store.get("가상", "x_Opt", "CFS", "2026Q3YTD").value == 7


def test_blank_is_not_claimed_when_a_number_was_not_understood():
    edges = [340, 440, 543]
    label = [word("항목", 100)]
    assert blank_columns(label, [word("16", 543)], edges) == [0, 1]
    assert blank_columns(label, [word("16", 500)], edges) == []                       # 열에 배정하지 못한 숫자
    assert blank_columns(label + [word("(5,950,45", 330)], [word("16", 543)], edges) == []
    assert blank_columns(label + [word("N/A", 341)], [word("16", 543)], edges) == [1]  # 글자가 있는 칸


def test_number_split_across_lines_is_dropped_not_joined():
    rows = [("기타비용", [word("22,045,761", 340)]), ("합계 135,979,19", []), ("", [word("49,893,826", 200)]),
            ("", [word("1", 340)]), ("다음", [word("5", 340)])]
    assert [r[0] for r in drop_broken(rows)] == ["기타비용", "다음"]
    assert split_row(Line("", [word("7)", 100)]))[1] == []


def test_mcp_summary_separates_targets_from_compared():
    from mcp_server.dart_server import count_by_status
    results = [compare(STORE, target(), 300_123_456), compare(STORE, target(), 1),
               compare(STORE, target(period="2021Q3"), 1), compare(STORE, target(), None)]
    n = count_by_status(results)
    assert (n["targets"], n["compared"], n["matched"], n["mismatched"], n["unverifiable"], n["empty_in_model"]) == (4, 2, 1, 1, 1, 1)
