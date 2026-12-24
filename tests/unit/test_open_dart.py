"""Open DART 응답 해석 테스트. 응답은 공식 필드 구조를 따라 만든 합성 예시다."""
import pytest

from verification import open_dart
from verification.facts import NotAvailable
from verification.open_dart import OpenDartError, check_status, effective_filings, parse_statements


def row(sj, amount, add=None, account="ifrs-full_Revenue"):
    return {"rcept_no": "20990101000001", "sj_div": sj, "account_id": account, "account_nm": "항목",
            "thstrm_amount": amount, "thstrm_add_amount": add}


def test_income_statement_and_cash_flow_use_the_same_field_for_different_periods():
    body = {"list": [row("CIS", "100", "300"), row("CF", "-70"), row("BS", "900")]}
    facts = parse_statements("가상", body, 2026, "11014", "CFS")
    assert [(f.statement, f.period, f.value) for f in facts] == [
        ("IS", "2026Q3", 100), ("IS", "2026Q3YTD", 300), ("CF", "2026Q3YTD", -70), ("BS", "2026-09-30", 900)]


def test_annual_report_has_no_quarter_and_blank_is_not_zero():
    facts = parse_statements("가상", {"list": [row("IS", "1,200"), row("IS", ""), row("IS", "-")]}, 2025, "11011", "OFS")
    assert [(f.period, f.value, f.scope) for f in facts] == [("FY2025", 1200, "OFS")]


def test_nonstandard_account_is_left_unmapped():
    f, = parse_statements("가상", {"list": [row("BS", "1", account="-표준계정코드 미사용-")]}, 2025, "11011", "CFS")
    assert f.account == ""


def test_amended_report_supersedes_original():
    rows = [{"corp_code": "1", "report_nm": "분기보고서 (2026.09)", "rcept_no": "20261112000001"},
            {"corp_code": "1", "report_nm": "[기재정정]분기보고서 (2026.09)", "rcept_no": "20261201000001"},
            {"corp_code": "1", "report_nm": "사업보고서 (2025.12)", "rcept_no": "20260316000001"}]
    latest, annual = effective_filings(rows)
    assert latest["rcept_no"] == "20261201000001" and latest["is_amended"]
    assert latest["superseded"] == ["20261112000001"]
    assert not annual["is_amended"]


def test_status_codes():
    with pytest.raises(NotAvailable):
        check_status({"status": "013", "message": "없음"})
    with pytest.raises(OpenDartError):
        check_status({"status": "020", "message": "한도 초과"})


def test_missing_key_is_explained(monkeypatch):
    monkeypatch.delenv("OPEN_DART_API_KEY", raising=False)
    with pytest.raises(OpenDartError, match="OPEN_DART_API_KEY"):
        open_dart.fetch_filings("1", "20260101", "20261231")
