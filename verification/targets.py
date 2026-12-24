"""재무모델의 검증 대상 셀 정의.

셀마다 비교할 계정, 기간, 범위, 단위, 부호를 사람이 지정한다. 모델 이름만 보고 자동으로 추정하지 않는다.
항목명과 열 제목도 함께 기록해, 행이나 열이 이동하면 비교하지 않고 '매핑 확인'으로 표시한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

WON, THOUSAND, MILLION = 1, 1_000, 1_000_000
UNIT_NAME = {WON: "원", THOUSAND: "천원", MILLION: "백만원"}


@dataclass(frozen=True)
class Target:
    company: str
    workbook: str
    sheet: str
    cells: tuple[str, ...]        # 두 개 이상이면 합계를 비교한다
    item: str
    period: str
    scope: str
    unit: int
    terms: tuple[tuple, ...]      # (부호, 계정, "optional") 형태. 값은 부호를 곱해 더한다
    sign: int = 1                 # 모델이 공시와 반대 부호로 적는 항목은 -1
    anchors: tuple[tuple[str, str], ...] = field(default=())   # (셀, 기대 문자열)

    @property
    def cell(self) -> str:
        return "+".join(self.cells)


REV, COGS, GP = "ifrs-full_Revenue", "ifrs-full_CostOfSales", "ifrs-full_GrossProfit"
SGA, OP = "dart_TotalSellingGeneralAdministrativeExpenses", "dart_OperatingIncomeLoss"
PBT, TAX, NI = ("ifrs-full_ProfitLossBeforeTax", "ifrs-full_IncomeTaxExpenseContinuingOperations",
                "ifrs-full_ProfitLoss")
CFO = "ifrs-full_CashFlowsFromUsedInOperatingActivities"
CAPEX = "ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"
INTAN = "ifrs-full_PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities"
DIV = "ifrs-full_DividendsPaidClassifiedAsFinancingActivities"
TAXPAID = "ifrs-full_IncomeTaxesPaidRefundClassifiedAsOperatingActivities"
CASH, INV = "ifrs-full_CashAndCashEquivalents", "ifrs-full_Inventories"
ASSETS, LIAB, EQ = "ifrs-full_Assets", "ifrs-full_Liabilities", "ifrs-full_Equity"
EQL = "ifrs-full_EquityAndLiabilities"
STD, LS, LL = "ifrs-full_ShorttermBorrowings", "ifrs-full_CurrentLeaseLiabilities", "ifrs-full_NoncurrentLeaseLiabilities"
AP = "x_TradePayablesCurrent"
NC = ["note_Goods", "note_RawMaterials", "note_InventoryChange", "note_Employee", "note_Welfare",
      "note_Outsourcing", "note_Power", "note_DepreciationPPE", "note_Amortization", "note_Fees", "note_ExportCost"]
DEP3 = ["note_DepreciationPPE", "note_Amortization", "note_DepreciationROU"]


def _t(spec) -> tuple[tuple, ...]:
    return ((1, spec),) if isinstance(spec, str) else tuple(spec)


def _grid(company, workbook, rows, cols, unit, scope="CFS", header_row=None, label_col="C"):
    """rows: {행: (항목명, terms, 부호)}, cols: {열: (열 제목, 기간)}"""
    out = []
    for r, (item, spec, sign) in rows.items():
        for c, (head, period) in cols.items():
            anchors = [(f"{label_col}{r}", item)]
            if header_row:
                anchors.append((f"{c}{header_row}", head))
            out.append(Target(company, workbook, "Raw_Data", (f"{c}{r}",), item, period, scope, unit,
                              _t(spec), sign, tuple(anchors)))
    return out


def vitzrocell() -> list[Target]:
    co, wb = "비츠로셀", "Vitzrocell_Financial_Model.xlsx"
    q = {"D": ("q3_2026", "2026Q3"), "E": ("m9_2026", "2026Q3YTD"),
         "F": ("q3_2025", "2025Q3"), "G": ("m9_2025", "2025Q3YTD")}
    ytd = {k: q[k] for k in "EG"}
    out = _grid(co, wb, {
        11: ("매출액", REV, 1), 12: ("매출원가", COGS, 1), 13: ("매출총이익", GP, 1),
        14: ("판매비와관리비", SGA, 1), 15: ("영업이익", OP, 1), 16: ("영업외수익(비용)", "x_NonOperatingNet", 1),
        17: ("법인세차감전순이익", PBT, 1), 18: ("법인세비용", TAX, 1), 19: ("당기순이익", NI, 1)}, q, WON, header_row=10)
    out += _grid(co, wb, {
        32: ("영업활동현금흐름", CFO, 1), 33: ("유형자산의 취득", CAPEX, -1),
        34: ("감가상각비", "note_DepreciationPPE", 1), 35: ("무형자산상각비", "note_Amortization", 1)},
        ytd, WON, header_row=10)
    out += _grid(co, wb, {
        43: ("현금및현금성자산", CASH, 1), 44: ("단기금융상품", "x_ShortTermFinancialInstruments", 1),
        45: ("장기금융상품", "x_LongTermFinancialInstruments", 1),
        47: ("매출채권 및 기타채권 (유동)", "x_TradeAndOtherReceivablesCurrent", 1), 48: ("재고자산", INV, 1),
        53: ("매입채무 및 기타채무 (유동)", "x_TradeAndOtherPayablesCurrent", 1), 54: ("단기차입금", STD, 1),
        55: ("유동성장기리스부채", LS, 1), 56: ("장기리스부채", LL, 1),
        57: ("순확정급여부채 (자산은 음수)", ((1, "x_NetDefinedBenefitLiability"), (-1, "x_NetDefinedBenefitAsset")), 1),
        58: ("자산총계", ASSETS, 1), 59: ("부채총계", LIAB, 1), 60: ("자본총계", EQ, 1)},
        {"D": ("sep_2026", "2026-09-30"), "E": ("dec_2025", "2025-12-31")}, WON, header_row=42)
    cost_cols = {"D": ("fy2024", "FY2024"), "E": ("fy2025", "FY2025"), "F": ("m9_2025", "2025Q3YTD"),
                 "G": ("m9_2026", "2026Q3YTD"), "H": ("q3_2025", "2025Q3"), "I": ("q3_2026", "2026Q3")}
    # 연간 주석에는 '기타' 한 줄이 없어 합계에서 이름 있는 항목을 뺀다. 분기 주석은 인쇄된 '기타'와 바로 비교한다.
    rest = ((1, "note_Total"),) + tuple((-1, a) for a in NC)
    out += _grid(co, wb, {
        75: ("상품원가", NC[0], 1), 76: ("원재료와 저장품 사용", NC[1], 1), 77: ("제품과 재공품 변동", NC[2], 1),
        78: ("종업원급여", NC[3], 1), 80: ("외주가공비", NC[5], 1), 81: ("전력비", NC[6], 1),
        82: ("감가상각비", NC[7], 1), 83: ("무형자산상각비", NC[8], 1), 84: ("지급수수료", NC[9], 1),
        85: ("수출제비용", NC[10], 1),
        87: ("합계 (매출원가와 판매비와관리비)", "note_Total", 1)}, cost_cols, THOUSAND, header_row=74)
    out += _grid(co, wb, {79: ("복리후생비 (분기는 기타에 포함)", "note_Welfare", 1)},
                 {k: cost_cols[k] for k in "DE"}, THOUSAND, header_row=74)
    out += _grid(co, wb, {86: ("기타", rest, 1)}, {k: cost_cols[k] for k in "DE"}, THOUSAND, header_row=74)
    out += _grid(co, wb, {86: ("기타", "note_Other", 1)}, {k: cost_cols[k] for k in "FGHI"}, THOUSAND, header_row=74)
    # 분기 손익 (백만원). 4분기는 공시되지 않으므로 연간에서 1~9월 누적을 뺀다.
    flows = {"C": ("매출액", "revenue", REV), "D": ("매출원가", "cogs", COGS),
             "E": ("영업이익", "operating_income", OP), "F": ("당기순이익", "net_income", NI)}
    for row, name, period in [(163, "1Q24", "2024Q1"), (164, "2Q24", "2024Q2"), (165, "3Q24", "2024Q3"),
                              (166, "4Q24", "2024Q4"), (167, "1Q25", "2025Q1"), (168, "2Q25", "2025Q2"),
                              (169, "3Q25", "2025Q3"), (170, "4Q25", "2025Q4=FY2025-2025Q3YTD"),
                              (171, "1Q26", "2026Q1"), (172, "2Q26", "2026Q2"), (173, "3Q26", "2026Q3")]:
        for c, (item, head, acc) in flows.items():
            out.append(Target(co, wb, "Raw_Data", (f"{c}{row}",), item, period, "CFS", MILLION, _t(acc), 1,
                              ((f"B{row}", name), (f"{c}162", head))))
    years = {"D": ("fy2021", "FY2021"), "E": ("fy2022", "FY2022"), "F": ("fy2023", "FY2023"),
             "G": ("fy2024", "FY2024"), "H": ("fy2025", "FY2025")}
    out += _grid(co, wb, {
        178: ("revenue", REV, 1), 179: ("gross_profit", GP, 1), 180: ("operating_income", OP, 1),
        181: ("net_income", NI, 1), 182: ("da", ((1, NC[7]), (1, NC[8])), 1), 183: ("cfo", CFO, 1),
        184: ("capex", CAPEX, -1), 185: ("dividends", DIV, -1)}, years, MILLION, header_row=177, label_col="B")
    ends = {c: (h, f"{p[2:]}-12-31") for c, (h, p) in years.items()}
    out += _grid(co, wb, {
        186: ("cash", CASH, 1), 187: ("st_fin", "x_ShortTermFinancialInstruments", 1),
        188: ("lt_fin", "x_LongTermFinancialInstruments", 1),
        189: ("receivables", "x_TradeAndOtherReceivablesCurrent", 1), 190: ("inventory", INV, 1),
        191: ("total_assets", ASSETS, 1),
        192: ("debt", ((1, STD), (1, "x_ConvertibleBonds", "optional"), (1, LS), (1, LL)), 1),
        193: ("equity", EQ, 1)}, ends, MILLION, header_row=177, label_col="B")
    return out


def dypower() -> list[Target]:
    co, wb = "디와이파워", "LBO_Financial_Model.xlsx"
    fy = {"C": ("2021", "FY2021"), "D": ("2022", "FY2022"), "E": ("2023", "FY2023"),
          "F": ("2024", "FY2024"), "G": ("2025", "FY2025")}
    ytd = {"H": ("9M25", "2025Q3YTD"), "I": ("9M26", "2026Q3YTD")}
    q3 = {"J": ("3Q25", "2025Q3"), "K": ("3Q26", "2026Q3")}
    out = _grid(co, wb, {
        6: ("매출액", REV, 1), 7: ("매출원가", COGS, 1), 8: ("판매비와관리비", SGA, 1), 9: ("영업이익", OP, 1),
        10: ("세전이익", PBT, 1), 11: ("법인세비용", TAX, 1), 12: ("당기순이익", NI, 1)},
        fy | ytd | q3, WON, header_row=5, label_col="B")
    out += _grid(co, wb, {
        16: ("유형자산", DEP3[0], 1), 17: ("무형자산", DEP3[1], 1), 18: ("사용권자산", DEP3[2], 1),
        19: ("상각비 합계", [(1, a) for a in DEP3], 1)}, fy | ytd | q3, WON, header_row=15, label_col="B")
    out += _grid(co, wb, {
        23: ("영업활동현금흐름", CFO, 1), 24: ("유형자산 취득", CAPEX, 1), 25: ("무형자산 취득", INTAN, 1),
        26: ("정부보조금 수취", "x_GovernmentGrantsInvesting", 1), 27: ("리스부채 지급", "x_LeasePayments", 1),
        28: ("배당금 지급", DIV, 1), 29: ("법인세 납부", TAXPAID, 1)}, fy | ytd, WON, header_row=22, label_col="B")
    cost = {"C": ("2024", "FY2024"), "D": ("2025", "FY2025"), "E": ("9M25", "2025Q3YTD"), "F": ("9M26", "2026Q3YTD")}
    named = ["note_InventoryChange", "note_RawMaterials", "note_Employee", "note_Supplies", "note_Outsourcing",
             "note_Freight", "note_Fees", "note_Warranty"] + DEP3
    out += _grid(co, wb, {
        41: ("재료비", ((1, named[0]), (1, named[1])), 1), 42: ("급여", named[2], 1), 43: ("소모품비", named[3], 1),
        44: ("외주가공비", named[4], 1), 45: ("운반보관비", named[5], 1), 46: ("지급수수료", named[6], 1),
        47: ("판매보증", named[7], 1), 48: ("기타", "note_Other", 1),
        49: ("상각비", [(1, a) for a in DEP3], 1)}, cost, THOUSAND, header_row=40, label_col="B")
    bs = {c: (h, f"{h}-12-31") for c, (h, _) in fy.items()} | {"H": ("2026.9", "2026-09-30")}
    rows = {
        53: ("현금및현금성자산", CASH), 54: ("매출채권", "x_TradeReceivablesCurrent"), 55: ("재고자산", INV),
        56: ("파생상품자산", "x_DerivativeAssetsCurrent"),
        57: ("기타유동금융자산", "ifrs-full_OtherCurrentFinancialAssets"),
        58: ("기타유동자산", ((1, "x_OtherCurrentAssets"), (1, "ifrs-full_CurrentTaxAssetsCurrent", "optional"))),
        59: ("유형자산", "ifrs-full_PropertyPlantAndEquipment"),
        60: ("무형자산", "ifrs-full_IntangibleAssetsOtherThanGoodwill"), 61: ("사용권자산", "x_RightOfUseAssets"),
        62: ("관계기업투자", "ifrs-full_InvestmentAccountedForUsingEquityMethod"),
        63: ("기타비유동금융자산", "x_OtherNonCurrentFinancialAssets"),
        64: ("기타비유동자산", ((1, "ifrs-full_DeferredTaxAssets"), (1, "x_OtherNonCurrentAssets", "optional"),
                          (1, "x_NetDefinedBenefitAsset", "optional"), (1, "x_FVTPLDesignatedNonCurrent", "optional"))),
        65: ("자산총계", ASSETS), 66: ("매입채무", AP), 67: ("차입금", STD), 68: ("리스부채", ((1, LS), (1, LL))),
        69: ("기타부채", ((1, LIAB), (-1, AP), (-1, STD), (-1, LS), (-1, LL))),
        70: ("부채총계", LIAB), 71: ("자본총계", EQ)}
    out += _grid(co, wb, {r: (n, t, 1) for r, (n, t) in rows.items()}, bs, WON, header_row=52, label_col="B")
    out += _grid(co, wb, {
        110: ("자산총계", ASSETS, 1), 111: ("부채총계, 표시 금액", LIAB, 1), 112: ("자본총계", EQ, 1),
        113: ("자본과부채총계, 표시 금액", EQL, 1),
        114: ("비유동 순확정급여부채, 표시 금액", "x_NetDefinedBenefitLiability", 1)},
        {"C": ("", "2026-09-30")}, WON, label_col="B")
    out += _grid(co, wb, {
        118: ("현금및현금성자산", CASH, 1), 123: ("이익잉여금", "ifrs-full_RetainedEarnings", 1),
        124: ("자본총계", EQ, 1), 125: ("자본금", "ifrs-full_IssuedCapital", 1),
        126: ("자본잉여금", "x_CapitalSurplus", 1)}, {"C": ("", "2026-09-30")}, WON, "OFS", label_col="B")
    out += _grid(co, wb, {
        119: ("매출, 1~9월", REV, 1), 120: ("매출원가, 1~9월", COGS, 1), 121: ("판관비, 1~9월", SGA, 1),
        122: ("영업이익, 1~9월", OP, 1), 127: ("영업에서 창출된 현금, 1~9월", "x_CashGeneratedFromOperations", 1),
        128: ("이자 수취, 1~9월", "x_InterestReceived", 1), 129: ("종속기업 배당 수취, 1~9월", "x_DividendsReceived", 1),
        130: ("법인세 납부, 1~9월", TAXPAID, 1), 131: ("유형자산 취득, 1~9월", CAPEX, 1)},
        {"C": ("", "2026Q3YTD")}, WON, "OFS", label_col="B")
    sep = fy | {"H": ("9M26", "2026Q3YTD")}
    out += _grid(co, wb, {
        135: ("별도 영업활동현금흐름 (배당 수취 포함)", CFO, 1),
        136: ("종속기업 배당 수취 (중국 법인)", "x_DividendsReceived", 1), 137: ("유형자산 취득", CAPEX, 1),
        138: ("무형자산 취득", INTAN, 1), 139: ("정부보조금", "x_GovernmentGrantsInvesting", 1),
        142: ("주주 배당", DIV, 1)}, sep, WON, "OFS", header_row=134, label_col="B")
    out += _grid(co, wb, {143: ("기말 현금", CASH, 1)},
                 {c: (h, f"{h}-12-31") for c, (h, _) in fy.items()} | {"H": ("9M26", "2026-09-30")},
                 WON, "OFS", header_row=134, label_col="B")
    return out


ALL = {"비츠로셀": vitzrocell, "디와이파워": dypower}
