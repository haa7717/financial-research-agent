"""공시 계정명을 표준 계정 코드로 연결한다.

코드는 Open DART 전체 재무제표 API의 account_id(IFRS 택소노미)를 따르고,
표준 코드가 없는 항목은 x_ 접두어를 붙였다. 표에 없는 계정명은 추정하지 않고 미매핑으로 둔다.
"""
from __future__ import annotations

import re

_PREFIX = re.compile(r"^(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩXVI]+\s*\.|\(\d+\)|\d+\s*\.)\s*")


def clean_label(label: str) -> str:
    """번호, 공백, '(손실)' 같은 부호 안내를 제거한다."""
    s = _PREFIX.sub("", label.strip())
    s = re.sub(r"\s+", "", s)
    return re.sub(r"\((?:손실|수익|결손금|매출액|\*\d+)\)", "", s)


# (재무제표, 상위 구분 또는 None, 계정 코드): 허용 계정명
_MAP: dict[tuple[str, str | None, str], set[str]] = {
    ("IS", None, "ifrs-full_Revenue"): {"매출액", "수익"},
    ("IS", None, "ifrs-full_CostOfSales"): {"매출원가"},
    ("IS", None, "ifrs-full_GrossProfit"): {"매출총이익"},
    ("IS", None, "dart_TotalSellingGeneralAdministrativeExpenses"): {"판매비와관리비"},
    ("IS", None, "dart_OperatingIncomeLoss"): {"영업이익"},
    ("IS", None, "x_NonOperatingNet"): {"영업외수익(비용)"},
    ("IS", None, "ifrs-full_ProfitLossBeforeTax"): {"법인세차감전순이익", "법인세비용차감전순이익"},
    ("IS", None, "ifrs-full_IncomeTaxExpenseContinuingOperations"): {"법인세비용"},
    ("IS", None, "ifrs-full_ProfitLoss"): {"당기순이익"},
    ("CF", None, "ifrs-full_CashFlowsFromUsedInOperatingActivities"): {"영업활동현금흐름"},
    ("CF", None, "x_CashGeneratedFromOperations"): {"영업에서창출된현금흐름", "영업활동으로부터창출된현금흐름"},
    ("CF", None, "x_InterestReceived"): {"이자수취", "이자의수취", "영업활동으로분류된이자수취"},
    ("CF", None, "x_DividendsReceived"): {"영업활동으로분류된배당금수취", "배당금수취", "배당금수취(영업)"},
    ("CF", None, "ifrs-full_IncomeTaxesPaidRefundClassifiedAsOperatingActivities"): {
        "법인세환급(납부)", "영업활동으로분류된법인세납부(환급)", "법인세의납부"},
    ("CF", None, "ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"): {
        "유형자산의취득", "투자활동으로분류된유형자산의취득"},
    ("CF", None, "ifrs-full_PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities"): {
        "무형자산의취득", "투자활동으로분류된무형자산의취득"},
    ("CF", None, "x_GovernmentGrantsInvesting"): {"투자활동으로분류된정부보조금", "정부보조금의수취"},
    ("CF", None, "x_LeasePayments"): {"금융리스부채의지급,재무활동으로분류된", "유동성장기리스부채의상환", "리스부채의지급", "리스부채의원금지급"},
    ("CF", None, "ifrs-full_DividendsPaidClassifiedAsFinancingActivities"): {
        "배당금지급", "배당금의지급", "재무활동으로분류된배당금지급"},
    ("BS", "유동자산", "ifrs-full_CashAndCashEquivalents"): {"현금및현금성자산"},
    ("BS", "유동자산", "x_ShortTermFinancialInstruments"): {"단기금융상품"},
    ("BS", "유동자산", "x_TradeAndOtherReceivablesCurrent"): {"매출채권및기타채권"},
    ("BS", "유동자산", "x_TradeReceivablesCurrent"): {"유동매출채권"},
    ("BS", "유동자산", "ifrs-full_Inventories"): {"재고자산", "유동재고자산"},
    ("BS", "유동자산", "x_DerivativeAssetsCurrent"): {"유동파생상품자산"},
    ("BS", "유동자산", "ifrs-full_OtherCurrentFinancialAssets"): {"기타유동금융자산"},
    ("BS", "유동자산", "x_OtherCurrentAssets"): {"기타유동자산"},
    ("BS", "유동자산", "ifrs-full_CurrentTaxAssetsCurrent"): {"당기법인세자산"},
    ("BS", "비유동자산", "x_LongTermFinancialInstruments"): {"장기금융상품"},
    ("BS", "비유동자산", "ifrs-full_PropertyPlantAndEquipment"): {"유형자산"},
    ("BS", "비유동자산", "ifrs-full_IntangibleAssetsOtherThanGoodwill"): {"영업권이외의무형자산", "무형자산"},
    ("BS", "비유동자산", "x_RightOfUseAssets"): {"사용권자산"},
    ("BS", "비유동자산", "ifrs-full_InvestmentAccountedForUsingEquityMethod"): {"지분법적용투자지분", "관계기업투자"},
    ("BS", "비유동자산", "x_NetDefinedBenefitAsset"): {"순확정급여자산", "비유동순확정급여자산"},
    ("BS", "비유동자산", "x_FVTPLDesignatedNonCurrent"): {"최초인식시점또는그이후에지정된비유동당기손익인식금융자산"},
    ("BS", "비유동자산", "ifrs-full_DeferredTaxAssets"): {"이연법인세자산"},
    ("BS", "비유동자산", "x_OtherNonCurrentFinancialAssets"): {"기타비유동금융자산"},
    ("BS", "비유동자산", "x_OtherNonCurrentAssets"): {"기타비유동자산"},
    ("BS", None, "ifrs-full_Assets"): {"자산총계"},
    ("BS", "유동부채", "x_TradeAndOtherPayablesCurrent"): {"매입채무및기타채무"},
    ("BS", "유동부채", "x_TradePayablesCurrent"): {"유동매입채무"},
    ("BS", "유동부채", "ifrs-full_ShorttermBorrowings"): {
        "단기차입금", "단기금융기관차입금(사채제외)",
        "유동금융기관차입금및비유동금융기관차입금(사채제외)의유동성대체부분"},
    ("BS", "유동부채", "x_ConvertibleBonds"): {"전환사채"},
    ("BS", "유동부채", "ifrs-full_CurrentLeaseLiabilities"): {"유동성장기리스부채", "유동리스부채"},
    ("BS", "비유동부채", "ifrs-full_NoncurrentLeaseLiabilities"): {"장기리스부채", "비유동리스부채"},
    ("BS", "비유동부채", "x_NetDefinedBenefitLiability"): {"순확정급여부채", "비유동순확정급여부채"},
    ("BS", None, "ifrs-full_Liabilities"): {"부채총계"},
    ("BS", None, "ifrs-full_IssuedCapital"): {"자본금"},
    ("BS", None, "x_CapitalSurplus"): {"자본잉여금"},
    ("BS", None, "ifrs-full_RetainedEarnings"): {"이익잉여금"},
    ("BS", None, "ifrs-full_Equity"): {"자본총계"},
    ("BS", None, "ifrs-full_EquityAndLiabilities"): {"자본과부채총계"},
}

NOTE_ACCOUNTS: dict[str, str] = {
    "상품원가": "note_Goods", "상품매출원가": "note_Goods",
    "원재료와저장품사용": "note_RawMaterials", "원재료와소모품의사용액": "note_RawMaterials",
    "원재료와상품의매입액": "note_RawMaterials", "원재료와상품의사용액": "note_RawMaterials",
    "제품과재공품변동": "note_InventoryChange", "제품과재공품의감소(증가)": "note_InventoryChange",
    "재고자산의변동": "note_InventoryChange",
    "종업원급여": "note_Employee", "종업원급여비용": "note_Employee",
    "복리후생비": "note_Welfare",
    "외주가공비": "note_Outsourcing", "외주용역비": "note_Outsourcing",
    "전력비": "note_Power",
    "감가상각비": "note_DepreciationPPE", "유형자산감가상각비": "note_DepreciationPPE",
    "사용권자산상각비": "note_DepreciationROU",
    "무형자산상각비": "note_Amortization", "무형자산감가상각비": "note_Amortization",
    "소모품비": "note_Supplies",
    "운반및보관비": "note_Freight", "운반및보관료": "note_Freight",
    "지급수수료": "note_Fees",
    "수출제비용": "note_ExportCost",
    "판매보증충당금전입": "note_Warranty", "판매보증충당부채전입액": "note_Warranty",
    "기타": "note_Other", "성격별기타비용": "note_Other",
    "합계": "note_Total", "성격별비용합계": "note_Total",
}


def account_for(company: str, statement: str, group: str, label: str) -> str:
    """하나로 정해지지 않으면 빈 문자열을 돌려준다."""
    hits = {code for (st, grp, code), names in _MAP.items()
            if st == statement and label in names and (grp is None or grp == group)}
    return hits.pop() if len(hits) == 1 else ""
