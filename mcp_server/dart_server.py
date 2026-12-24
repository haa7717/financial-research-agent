"""국내 공시 수치와 재무모델 검증 결과를 제공하는 MCP 서버.

값은 data/snapshots의 추출 결과에서만 나온다. 없는 값은 추정하지 않고 사유를 돌려준다.
"""
import json
from pathlib import Path

from mcp.server import MCPServer

from verification.compare import EMPTY, MAPPING, MATCH, MISMATCH, ROUNDED, UNVERIFIABLE, identities
from verification.facts import FactStore, NotAvailable
from verification.pipeline import SNAPSHOTS, verify

mcp = MCPServer("dart-filing-verification")

ACCOUNTS = {
    "revenue": "ifrs-full_Revenue",
    "cost_of_sales": "ifrs-full_CostOfSales",
    "gross_profit": "ifrs-full_GrossProfit",
    "operating_income": "dart_OperatingIncomeLoss",
    "net_income": "ifrs-full_ProfitLoss",
    "operating_cash_flow": "ifrs-full_CashFlowsFromUsedInOperatingActivities",
    "capex": "ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
    "cash": "ifrs-full_CashAndCashEquivalents",
    "assets": "ifrs-full_Assets",
    "liabilities": "ifrs-full_Liabilities",
    "equity": "ifrs-full_Equity",
}


def dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


@mcp.tool()
def get_dart_fact(company: str, metric: str, period: str, scope: str = "CFS") -> str:
    """
    Get one reported figure of a Korean company from its DART filing, in KRW.

    Args:
        company: 비츠로셀 or 디와이파워.
        metric: revenue, cost_of_sales, gross_profit, operating_income, net_income,
            operating_cash_flow, capex, cash, assets, liabilities, equity.
        period: FY2025 (annual), 2026Q3 (three months), 2026Q3YTD (year to date),
            or 2026-09-30 (balance sheet date).
        scope: CFS (consolidated) or OFS (separate).
    """
    if metric not in ACCOUNTS:
        return dump({"error": "지원하지 않는 항목", "supported": list(ACCOUNTS)})
    try:
        f = FactStore.load(SNAPSHOTS / "dart_facts.json").get(company, ACCOUNTS[metric], scope, period)
    except NotAvailable as e:
        return dump({"error": "확인 불가", "reason": str(e)})
    return dump({"company": company, "metric": metric, "label": f.label, "value_krw": f.value, "printed": f.raw,
                 "printed_unit": f.unit, "scope": scope, "period": f.period, "start": f.start, "end": f.end,
                 "filed": f.filed, "rcept_no": f.rcept_no, "page": f.printed_page, "url": f.url})


def count_by_status(results) -> dict[str, int]:
    n = {s: sum(r.status == s for r in results) for s in (MATCH, ROUNDED, MISMATCH, UNVERIFIABLE, EMPTY, MAPPING)}
    return {"targets": len(results), "compared": n[MATCH] + n[ROUNDED] + n[MISMATCH], "matched": n[MATCH],
            "matched_within_rounding": n[ROUNDED], "mismatched": n[MISMATCH], "unverifiable": n[UNVERIFIABLE],
            "empty_in_model": n[EMPTY], "mapping_check_needed": n[MAPPING]}


@mcp.tool()
def list_model_mismatches(company: str) -> str:
    """
    Summarize how a financial model compares with the filings: counts by status, the cells
    that differ, and filing tables that do not add up. `compared` is the number of cells
    actually checked against a filing. `unverifiable` cells were not checked.
    A mismatch is a difference, not proof of an input error.

    Args:
        company: 비츠로셀 or 디와이파워.
    """
    store = FactStore.load(SNAPSHOTS / "dart_facts.json")
    try:
        results = verify(company, store)
    except KeyError:
        return dump({"error": "확인 불가", "reason": f"'{company}' 모델이 자료에 없음"})
    return dump({
        "counts": count_by_status(results),
        "mismatches": [{"cell": f"{r.target.sheet}!{r.target.cell}", "item": r.target.item, "period": r.target.period,
                        "model_krw": r.model_won, "filing_krw": r.filing_won, "difference_krw": r.diff,
                        "diagnosis": r.diagnosis, "rcept_no": [f.rcept_no for f in r.facts]}
                       for r in results if r.status == MISMATCH],
        "filing_identity_failures": [{"rule": i.rule, "period": i.period, "scope": i.scope, "difference_krw": i.diff,
                                      "rcept_no": i.rcept_no}
                                     for i in identities(store) if i.company == company and not i.ok]})


if __name__ == "__main__":
    mcp.run(transport="stdio")
