"""FRA Validation Workbook 생성: python -m evaluation.build_workbook

비교 결과는 Excel 수식으로 다시 계산한다. Python 판정과 수식 판정이 다르면 Summary에 드러난다.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

from evaluation.run import run
from verification.compare import SOURCE_UNIT, identities, tolerance
from verification.pipeline import ROOT, input_count, load_store, verify
from verification.targets import ALL, UNIT_NAME

HERE = Path(__file__).parent
OUT = ROOT / "reports" / "FRA_Validation_Workbook.xlsx"
INK, ACCENT, HEAD, LINE = "292929", "4F6157", "EDF0ED", "BFC5C0"
KR = "맑은 고딕"
NUM, SCOPE = "#,##0;(#,##0);-", {"CFS": "연결", "OFS": "별도"}
PTYPE = {"instant": "시점", "quarter": "3개월", "ytd": "누적", "annual": "연간"}


def font(**k):
    return Font(name=KR, size=k.pop("size", 9), color=k.pop("color", INK), **k)


class Sheet:
    def __init__(self, wb, name, title, note, widths):
        self.ws = ws = wb.create_sheet(name)
        ws.sheet_view.showGridLines = False
        ws["B1"], ws["B2"] = title, note
        ws["B1"].font, ws["B2"].font = font(size=14, bold=True, color=ACCENT), font(color="6B6B6B")
        ws.column_dimensions["A"].width = 2
        for i, w in enumerate(widths, 2):
            ws.column_dimensions[L(i)].width = w
        self.row = 4

    def section(self, text):
        c = self.ws.cell(self.row, 2, text)
        c.font = font(size=11, bold=True)
        self.row += 1

    def table(self, head, rows, formats=None, wrap=(), inputs=(), links=()):
        """head 행 번호와 첫 자료 행 번호를 돌려준다."""
        ws, top = self.ws, self.row
        for j, h in enumerate(head, 2):
            c = ws.cell(top, j, h)
            c.font, c.fill = font(bold=True), PatternFill("solid", fgColor=HEAD)
            c.border = Border(top=Side("thin", color=INK), bottom=Side("thin", color=INK))
            c.alignment = Alignment(vertical="center", wrap_text=True, horizontal="right" if formats and j - 2 in formats else "left",
                                    indent=1 if formats and j - 3 in formats and j - 2 not in formats else 0)
        for i, r in enumerate(rows, top + 1):
            for j, v in enumerate(r, 2):
                c = ws.cell(i, j, v)
                k = j - 2
                link = isinstance(v, str) and v.startswith("=") and "!" in v
                c.font = font(color="0000FF" if k in inputs else "006100" if link else INK)
                c.border = Border(bottom=Side("hair", color=LINE))
                after_number = bool(formats) and k - 1 in formats and k not in formats
                c.alignment = Alignment(vertical="top", wrap_text=k in wrap, indent=1 if after_number else 0,
                                        horizontal="right" if formats and k in formats else "left" if k not in links or v else None)
                if formats and k in formats:
                    c.number_format = formats[k]
                if k in links and v:
                    c.hyperlink, c.font = v, font(color="4F6157", underline="single")
                    c.value = "원문"
            if wrap:      # LibreOffice와 Excel 모두에서 글이 잘리지 않게 행 높이를 직접 지정
                need = max((-(-sum(2 if ord(ch) > 0x2000 else 1.1 for ch in str(r[k])) // (ws.column_dimensions[L(k + 2)].width - 1))
                            for k in wrap if k < len(r) and r[k]), default=1)
                ws.row_dimensions[i].height = max(15, 13.5 * need + 3)
        self.row = top + len(rows) + 2
        return top, top + 1

    def freeze(self, top, cols):
        self.ws.freeze_panes = self.ws.cell(top + 1, 2 + cols)
        self.ws.auto_filter.ref = f"B{top}:{L(self.ws.max_column)}{self.ws.max_row}"


def flag(sheet, rng, first, bad):
    sheet.conditional_formatting.add(rng, FormulaRule(formula=[f'{first}="{bad}"'], font=Font(color="9C2F2F", bold=True)))


def unit_tests() -> list[tuple]:
    with tempfile.TemporaryDirectory() as d:
        xml = Path(d) / "r.xml"
        subprocess.run([sys.executable, "-m", "pytest", "-q", f"--junitxml={xml}"], cwd=ROOT, stdout=subprocess.DEVNULL)
        out = []
        for c in ET.parse(xml).iter("testcase"):
            bad = next((x.tag for x in c if x.tag in ("failure", "error", "skipped")), None)
            kind = "공시 스냅샷 회귀" if ".filing." in c.get("classname") else "단위"
            out.append((kind, c.get("classname").split(".")[-1], c.get("name"),
                        {"skipped": "건너뜀", None: "통과"}.get(bad, "실패")))
        return out


def build() -> None:
    store, ev, tests = load_store(), run(), unit_tests()
    findings = json.loads((HERE / "findings.json").read_text(encoding="utf-8"))
    impact = json.loads((HERE / "impact.json").read_text(encoding="utf-8"))
    filings = json.loads((ROOT / "data/filings.json").read_text(encoding="utf-8"))["filings"]
    wb = Workbook()
    wb.remove(wb.active)
    S = Sheet(wb, "Summary", "FRA Validation Workbook", "Financial Research Agent, Filing-to-Model Verification. 작성 임민하, 기준일 2026-12-24. 검증 대상은 개인 프로젝트로 작성한 재무모델 2개", [34, 15, 15, 15, 15, 15, 15, 40])

    F = Sheet(wb, "Findings", "불일치와 판단", "모델과 공시가 다른 셀을 원인별로 정리. 모델 값은 변경하지 않음", [6, 12, 14, 40, 52, 46, 34, 32])
    F.table(["번호", "회사", "모델 셀 (Raw_Data)", "내용", "원인", "판단", "영향", "작성자 결정 사항"],
            [(x["id"], x["company"], x["cells"], x["title"], x["cause"], x["judgement"], x["impact"], x["action"]) for x in findings], wrap=range(8))
    F.section("공시 값을 반영했을 때의 모델 결과")
    r0 = F.row
    F.table(["", "회사", "", "항목", "현재 모델", "공시 값 반영", "차이"],
            [("", c, "", n, a, b, f"=G{r0 + 1 + i}-F{r0 + 1 + i}") for i, (c, n, a, b) in enumerate(impact["rows"])],
            {4: "#,##0.00", 5: "#,##0.00", 6: "#,##0.00;(#,##0.00);-"}, inputs=(4, 5))
    F.ws.cell(F.row - 1, 3, impact["method"]).font = font(color="6B6B6B")

    # 공시 수치
    D = Sheet(wb, "Filing_Data", "공시 추출 수치", "공시 PDF에서 코드로 추출해 계정에 연결한 수치. 인쇄 값과 표 단위를 그대로 두고 원 환산은 수식으로 계산", [6, 11, 16, 9, 7, 34, 44, 8, 13, 11, 11, 19, 8, 9, 19, 9, 11])
    facts = [f for f in store.facts if f.account]
    at = {}
    rows = []
    for i, f in enumerate(facts):
        n = D.row + 1 + i
        at[id(f)] = n
        rows.append((i + 1, f.company, f.rcept_no, f.statement, SCOPE[f.scope], f.label, f.account, PTYPE[f.period_type], f.period,
                     f.start, f.end, f.value // SOURCE_UNIT[f.unit], f.unit, SOURCE_UNIT[f.unit], f"=M{n}*O{n}", f.printed_page, f.filed))
    top, _ = D.table(["번호", "회사", "접수번호", "표", "범위", "공시 계정명", "표준 계정 코드", "기간 구분", "기간", "시작일", "종료일",
                      "공시 값", "단위", "원 환산", "원 단위 값", "쪽 (PDF 하단)", "제출일"], rows, {11: NUM, 13: "#,##0", 14: NUM}, inputs=(11,))
    D.freeze(top, 3)

    # 셀별 대조
    R = Sheet(wb, "Reconciliation", "모델 셀별 대조", "모델 값과 공시 값을 원 단위로 환산해 비교. 공시 값은 Filing_Data 참조 수식. 기간이 'A=B-C'이면 B에서 C를 뺀 계산값",
              [6, 11, 10, 34, 26, 7, 19, 8, 7, 19, 19, 17, 13, 13, 15, 30, 34, 32, 14, 8])
    rows, py = [], []
    n0 = R.row + 1
    for company in ALL:
        for r in verify(company, store):
            n, t = n0 + len(rows), r.target
            formula = tol = None
            if r.filing_won is not None:
                refs, k = [], 0
                signs = [s for s, _, *_ in t.terms]
                if "=" in t.period:
                    refs = [f"+Filing_Data!P{at[id(r.facts[0])]}", f"-Filing_Data!P{at[id(r.facts[1])]}"]
                else:
                    by = {a: s for s, a, *_ in t.terms}
                    refs = [f"{'+' if by[f.account] * t.sign > 0 else '-'}Filing_Data!P{at[id(f)]}" for f in r.facts]
                formula, tol = "=" + "".join(refs).lstrip("+"), tolerance(t, r.facts)
            kind = "계산" if "=" in t.period else next((PTYPE[f.period_type] for f in r.facts), "")
            pages = ", ".join(dict.fromkeys(f"p.{f.printed_page}" for f in r.facts))
            acc = ", ".join(dict.fromkeys(f.rcept_no for f in r.facts))
            status = (f'=IF(M{n}=0,"일치",IF(ABS(M{n})<=N{n},"반올림 일치","불일치"))' if formula else r.status)
            value = r.model_raw if r.model_raw is not None else r.note or None
            rows.append((len(rows) + 1, company, t.cell, t.item, t.period, SCOPE[t.scope], value, UNIT_NAME[t.unit],
                         "반대" if t.sign < 0 else "같음", f"=H{n}*{t.unit}" if r.model_won is not None else None, formula,
                         f"=K{n}-L{n}" if formula else None, tol, status, kind, r.diagnosis,
                         r.note if r.status != "입력 없음" else "모델에 값이 없음", acc, pages,
                         r.facts[0].url if r.facts else None))
            py.append(r.status)
    top, first = R.table(["번호", "회사", "모델 셀", "항목", "기간", "범위", "모델 값", "모델 단위", "부호", "모델 값 (원)", "공시 값 (원)",
                          "차이 (원)", "허용 오차 (원)", "상태", "기간 구분", "불일치 진단", "처리 내용 또는 보류 사유", "접수번호", "쪽", "원문"],
                         rows, {6: "#,##0;(#,##0);0", 9: NUM, 10: NUM, 11: NUM, 12: "#,##0"}, inputs=(6,), links=(19,))
    last = first + len(rows) - 1
    R.freeze(top, 4)
    flag(R.ws, f"O{first}:O{last}", f"O{first}", "불일치")

    # 문서 내 산식
    I = Sheet(wb, "Identity_Checks", "공시 문서 내 산식 점검", "같은 보고서 안에서 합계와 차감이 맞는지 확인. 성격별 비용은 천원으로 반올림된 12개 항목의 합계라 6,000원까지 허용", [6, 11, 16, 7, 13, 40, 20, 20, 18, 11, 10])
    ids, rows = identities(store), []
    for i, c in enumerate(ids):
        n = I.row + 1 + i
        rows.append((i + 1, c.company, c.rcept_no, SCOPE[c.scope], c.period, c.rule, c.left, c.right, f"=H{n}-I{n}", c.tolerance,
                     f'=IF(ABS(J{n})<=K{n},"통과","불일치")'))
    top, i1 = I.table(["번호", "회사", "접수번호", "범위", "기간", "산식", "좌변 (원)", "우변 (원)", "차이", "허용 오차", "결과"], rows, {6: NUM, 7: NUM, 8: NUM, 9: "#,##0"})
    i2 = i1 + len(rows) - 1
    I.freeze(top, 4)
    flag(I.ws, f"L{i1}:L{i2}", f"L{i1}", "불일치")

    # 정답 대조
    G = Sheet(wb, "Gold_Extraction", "추출 정확도, 원문 정답 대조", "정답은 공시 페이지 이미지를 파서와 따로 읽어 작성 (AI 도구 사용). 마지막 열은 작성자가 원문을 직접 확인한 뒤 기입하는 칸",
              [6, 11, 16, 8, 7, 34, 7, 13, 20, 8, 20, 20, 9, 9, 9, 16])
    rows = []
    for i, g in enumerate(ev["extraction"]):
        n = G.row + 1 + i
        rows.append((g["id"], g["company"], g["rcept_no"], int(g["printed_page"]), g["statement"], g["label_in_filing"], SCOPE[g["scope"]],
                     g["period"], g["printed_value"], g["printed_unit"], int(g["value_won"]), g["system_value"],
                     f'=IF(L{n}=M{n},"일치","불일치")', "일치" if g["unit_ok"] else "불일치", "일치" if g["source_ok"] else "불일치", None))
    top, g1 = G.table(["번호", "회사", "접수번호", "쪽", "표", "공시 계정명", "범위", "기간", "인쇄된 값", "단위", "정답 (원)", "시스템 값 (원)",
                       "값", "단위", "쪽", "작성자 직접 확인"], rows, {10: NUM, 11: NUM}, inputs=(8, 10))
    g2 = g1 + len(rows) - 1
    for n in range(g1, g2 + 1):
        G.ws[f"Q{n}"].fill = PatternFill("solid", fgColor="FFF9DB")
    G.freeze(top, 2)

    O = Sheet(wb, "Gold_Other", "계산, 답변 보류, SEC 수치 선택", "정답 작성 방법은 표마다 표시", [6, 12, 38, 22, 20, 20, 12, 44])
    O.section("계산 정확도. 정답은 인쇄 값을 bc로 계산")
    rows = [(g["id"], g["company"], g["expression"], g["unit"], float(g["expected"]), g["system_value"],
             f'=IF(ABS(F{O.row + 1 + i}-G{O.row + 1 + i})<=0.0001,"일치","불일치")') for i, g in enumerate(ev["calculation"])]
    _, c1 = O.table(["번호", "회사", "계산", "단위", "정답", "시스템 값", "결과"], rows, {4: "#,##0.0000", 5: "#,##0.0000"}, inputs=(4,))
    c2 = c1 + len(rows) - 1
    O.section("답변 보류. 근거가 없으면 보류하고 있으면 답해야 정답")
    _, a1 = O.table(["번호", "회사", "질의 항목", "기간", "기대", "실제", "결과", "시스템 응답 또는 보류 사유"],
                    [(g["id"], g["company"], f'{g["metric"]} ({SCOPE[g["scope"]]})', g["period"], "답변" if g["answerable"] == "yes" else "보류",
                      "답변" if g["answered"] else "보류", "일치" if g["ok"] else "불일치", g["reply"]) for g in ev["abstention"]], {7: NUM}, wrap=(7,))
    a2 = a1 + len(ev["abstention"]) - 1
    O.section("Microsoft XBRL 관측치 선택. 관측치는 SEC API 값 일부를 옮긴 것, 정답은 10-K 표와 누적 역산")
    _, s1 = O.table(["번호", "항목", "정답 근거", "서식과 종료일", "정답 (USD)", "시스템 값 (USD)", "결과", "시스템이 표시한 기간"],
                    [(g["id"], g["metric"], g["basis"], f'{g["form"]} {g["end"]}', int(g["expected_usd"]), g["system_value"],
                      "일치" if g["ok"] else "불일치", g["system_period"]) for g in ev["sec"]], {4: NUM, 5: NUM}, inputs=(4,))
    s2 = s1 + len(ev["sec"]) - 1

    # 오류 삽입
    order = list(ev["summary"]["injection"])
    E = Sheet(wb, "Error_Injection", "의도적 오류 삽입", "공시와 일치한 셀의 사본 값에 오류를 하나씩 넣고 다시 비교. 실제 모델에서 발견된 오류가 아님", [24, 12, 12, 12, 14, 14, 60])
    desc = {"단위 1,000배": "천원을 원으로 잘못 읽은 경우", "단위 1/1,000": "원을 천원으로 잘못 읽은 경우", "부호 반전": "현금 유출 부호를 빠뜨린 경우",
            "기간 착오": "같은 계정의 다른 기간 값을 넣은 경우", "연결/별도 착오": "같은 기간의 다른 재무제표 범위 값을 넣은 경우. 한 건은 별도 자본잉여금이 연결의 다른 기간 값과 같아 기간 오류로 분류됨",
            "숫자 자리 바뀜": "이웃한 두 자리를 바꾼 경우. 원인은 분류하지 않음", "최소 단위 +1": "모델 단위로 1만큼 다른 경우. 천원 주석을 원 단위로 옮긴 셀은 허용 오차 안이라 찾지 못함"}
    logn = len(ev["injection"]) + 4
    rows = []
    for i, k in enumerate(order):
        n = E.row + 1 + i
        rows.append((k, f"=COUNTIFS(Injection_Log!$F$5:$F${logn},B{n})", f'=COUNTIFS(Injection_Log!$F$5:$F${logn},B{n},Injection_Log!$I$5:$I${logn},"탐지")',
                     f"=C{n}-D{n}", f"=D{n}/C{n}", None if ev["summary"]["injection"][k]["diagnosed"] is None else
                     f'=COUNTIFS(Injection_Log!$F$5:$F${logn},B{n},Injection_Log!$K$5:$K${logn},"맞음")/C{n}', desc[k]))
    _, e1 = E.table(["오류 유형", "삽입", "탐지", "미탐지", "탐지율", "원인 분류 정확도", "설명"], rows, {1: "#,##0", 2: "#,##0", 3: "#,##0;-#,##0;0", 4: "0.0%", 5: "0.0%"}, wrap=(6,))
    e2 = e1 + len(rows) - 1
    E.ws.cell(E.row, 2, "탐지율은 비교 규칙이 의도대로 작동하는지를 보여주는 값이며, 확인 불가 셀이나 검증 대상 밖 셀의 오류는 찾지 못한다.").font = font(color="6B6B6B")
    J = Sheet(wb, "Injection_Log", "오류 삽입 기록", "셀별 삽입 값과 판정", [11, 16, 30, 26, 16, 20, 20, 9, 34, 11])
    top, _ = J.table(["회사", "모델 셀", "항목", "기간", "오류 유형", "원래 값", "삽입 값", "판정", "진단", "원인 분류"],
                     [(x["company"], x["cell"], x["item"], x["period"], x["error_type"], x["original"], x["injected"], "탐지" if x["detected"] else "미탐지",
                       x["diagnosis"], {True: "맞음", False: "틀림", None: ""}[x["diagnosed"]]) for x in ev["injection"]], {5: "#,##0", 6: "#,##0.###"})
    J.freeze(top, 2)

    U = Sheet(wb, "Unit_Tests", "자동 테스트", "단위 테스트는 합성 데이터로 규칙을 확인. 공시 스냅샷 회귀는 정답셋 결과가 유지되는지 확인", [18, 28, 78, 10])
    top, u1 = U.table(["구분", "파일", "테스트", "결과"], tests)
    u2 = u1 + len(tests) - 1
    U.freeze(top, 0)

    P = Sheet(wb, "Rules", "처리 규칙", "검증에서 사용한 기간, 단위, 부호 기준", [22, 80, 60])
    P.table(["구분", "규칙", "이유"], [
        ("기간", "손익계산서의 3개월 열과 누적 열을 표 머리글로 구분. 연간은 350~380일", "분기보고서는 같은 계정에 3개월과 누적을 함께 적음"),
        ("현금흐름표", "분기보고서 현금흐름은 누적으로만 저장하고 3개월 조회는 보류", "3개월 현금흐름은 공시되지 않음"),
        ("4분기", "연간에서 1~9월 누적을 뺀 계산값으로 표시", "4분기 단독 실적은 정기보고서에 없음"),
        ("시점", "재무상태표는 종료일로만 저장", "기간 수치와 섞이지 않게 함"),
        ("연결과 별도", "2번 항목은 연결, 4번 항목은 별도로 저장. 한쪽이 없어도 다른 쪽 값을 주지 않음", "같은 계정명이 두 번 나옴"),
        ("단위", "표마다 적힌 단위로 원 환산. 단위를 찾지 못하면 중단", "본문은 원, 주석은 천원"),
        ("허용 오차", "모델 단위가 더 크면 그 단위의 절반, 천원 주석을 원으로 옮긴 셀은 1천원, 그 밖은 0", "반올림과 입력 오류를 구분"),
        ("부호", "공시 부호를 저장하고, 모델이 지출을 양수로 적는 셀만 반대 부호로 지정", "비츠로셀 모델은 CAPEX를 양수, 디와이파워 모델은 음수로 적음"),
        ("계정 연결", "허용 계정명 목록에 있고 하나로 정해질 때만 연결. 나머지는 미매핑", "유동과 비유동에 같은 계정명이 있음"),
        ("공란", "같은 표에 행이 있고 해당 기간만 빈 경우에 한해 합산에서 0으로 처리하고 기록", "누락과 0을 구분"),
        ("중복과 정정", "같은 수치가 여러 보고서에 있으면 최근 제출분을 쓰고 값이 다르면 재작성으로 기록", "이번 자료에서는 겹치는 94개 항목의 값이 모두 같았음"),
        ("문서 확인", "PDF 표지의 회사명과 기간 종료일이 목록과 다르면 중단", "다른 회사나 기간의 파일이 섞이는 것을 방지"),
    ], wrap=(1, 2))

    Q = Sheet(wb, "Sources", "출처", "접수번호는 재무모델 Sources 시트에서 옮김. PDF에는 접수번호가 인쇄되지 않아 DART 화면과의 재확인이 필요", [12, 34, 18, 13, 26, 62, 50])
    Q.section("검증에 사용한 공시")
    Q.table(["회사", "보고서", "접수번호", "제출일", "보고 기간", "원문", "비고"],
            [(f["company"], f["report"], f["rcept_no"], f["filed"], f'{f["period_start"]} ~ {f["period_end"]}',
              f'https://dart.fss.or.kr/dsaf001/main.do?rcpNo={f["rcept_no"]}', "작성자가 내려받은 PDF 원문 사용") for f in filings], links=(5,), wrap=(6,))
    Q.section("확인 불가 셀을 검증하려면 필요한 공시")
    Q.table(["회사", "보고서", "접수번호", "제출일", "해당 기간", "원문", "비고"], [
        ("디와이파워", "2022년 사업보고서", "20230315001395", "2023-03-15", "2021년, 2022년", "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20230315001395", "모델 Sources의 D3"),
        ("디와이파워", "2023년 사업보고서", "20240313001240", "2024-03-13", "2023년 상각비", "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20240313001240", "모델 Sources의 D4"),
        ("비츠로셀", "2023년 사업보고서", "", "", "2021년, 2022년, 2023년 상각비", "", "모델이 외부 데이터를 사용한 기간. 접수번호 미확인"),
        ("비츠로셀", "2024년~2026년 1분기와 반기보고서", "", "", "분기 단독 실적", "", "모델이 외부 데이터를 사용한 기간. 접수번호 미확인")], links=(5,), wrap=(6,))
    Q.section("Microsoft")
    Q.table(["회사", "자료", "식별 번호", "제출일", "기간", "원문", "비고"], [
        ("Microsoft", "FY2026 10-K", "0001193125-26-323660", "2026-07-29", "2025-07-01 ~ 2026-06-30", "https://www.sec.gov/Archives/edgar/data/0000789019/000119312526323660/msft-20260630.htm", "정답 S01~S04"),
        ("Microsoft", "XBRL companyconcept", "CIK 0000789019", "", "", "https://data.sec.gov/api/xbrl/companyconcept/CIK0000789019/us-gaap/OperatingIncomeLoss.json", "웹 조회로 일부 관측치만 옮김")], links=(5,), wrap=(6,))

    # 요약
    rng = lambda c: f"Reconciliation!${c}${first}:${c}${last}"
    S.section("1. 실제 공시와 모델 대조")
    n = S.row + 1
    rows = []
    for i, co in enumerate(ALL):
        k = n + i
        cnt = lambda s: f'=COUNTIFS({rng("C")},$B{k},{rng("O")},"{s}")'
        rows.append((co, cnt("일치"), cnt("반올림 일치"), cnt("불일치"), cnt("확인 불가"), cnt("입력 없음"), f"=SUM(C{k}:G{k})", None))
    k = n + len(rows)
    rows.append(("합계", *[f"=SUM({c}{n}:{c}{k - 1})" for c in "CDEFGH"], "불일치의 내용은 Findings"))
    S.table(["회사", "일치", "반올림 일치", "불일치", "확인 불가", "입력 없음", "대상 셀", "비고"], rows, {j: "#,##0" for j in range(1, 7)})
    m = S.row + 1
    S.table(["검증 범위", "대조한 셀", "입력 숫자 셀", "비율", "비고", "", "", ""],
            [(co, f"=SUM(C{n + i}:E{n + i})", input_count(co), f"=C{m + i}/D{m + i}", "Raw_Data에 직접 입력된 숫자 셀 대비", None, None, None) for i, co in enumerate(ALL)]
            + [("합계", f"=SUM(C{m}:C{m + 1})", f"=SUM(D{m}:D{m + 1})", f"=C{m + 2}/D{m + 2}", "나머지는 시장 데이터, 세부 주석 등 공시 본문 밖의 값", None, None, None)],
            {1: "#,##0", 2: "#,##0", 3: "0.0%"}, inputs=(2,))
    S.section("2. 평가 결과. 성격이 다른 시험이므로 합산하지 않음")
    ok = lambda sh, col, a, b, w: f'=COUNTIF({sh}!${col}${a}:${col}${b},"{w}")'
    n = S.row + 1
    data = [
        ("추출 정확도 (원문 정답)", len(ev["extraction"]), ok("Gold_Extraction", "N", g1, g2, "일치"), "값, 기간, 범위가 모두 맞아야 일치. 파서를 만들 때 쓴 공시와 같은 문서라 새 문서의 정확도는 아님"),
        ("  단위", len(ev["extraction"]), ok("Gold_Extraction", "O", g1, g2, "일치"), "원과 천원"),
        ("  출처 쪽수", len(ev["extraction"]), ok("Gold_Extraction", "P", g1, g2, "일치"), "PDF 하단 쪽수"),
        ("계산 정확도", len(ev["calculation"]), ok("Gold_Other", "H", c1, c2, "일치"), "증가율, 이익률, 4분기, 최근 12개월"),
        ("답변 보류와 답변", len(ev["abstention"]), ok("Gold_Other", "H", a1, a2, "일치"), "근거 없는 질의 12건, 근거 있는 질의 12건. LLM이 아닌 조회 도구의 응답"),
        ("Microsoft XBRL 선택", len(ev["sec"]), ok("Gold_Other", "H", s1, s2, "일치"), "연간 4건, 분기 4건"),
        ("공시 문서 내 산식", len(ids), ok("Identity_Checks", "L", i1, i2, "통과"), "불일치 2건은 같은 표의 같은 원인 (F1)"),
        ("오류 삽입, 유형 6종", f"=SUM(Error_Injection!C{e1}:C{e2 - 1})", f"=SUM(Error_Injection!D{e1}:D{e2 - 1})", "단위, 부호, 기간, 범위, 자리 바뀜"),
        ("오류 삽입, 최소 단위 +1", f"=Error_Injection!C{e2}", f"=Error_Injection!D{e2}", "미탐지는 허용 오차 1천원을 둔 상각비 등의 셀"),
        ("자동 테스트", len(tests), ok("Unit_Tests", "E", u1, u2, "통과"), "건너뜀 2건은 RAG 색인이 필요한 테스트"),
    ]
    S.table(["시험", "표본", "통과", "비율", "기준과 해석", "", "", ""],
            [(a, b, c, f"=D{n + i}/C{n + i}", d, None, None, None) for i, (a, b, c, d) in enumerate(data)],
            {1: "#,##0", 2: "#,##0", 3: "0.0%"})
    S.section("3. 확인하지 못한 것")
    for t in ["LLM이 작성하는 최종 답변과 RAG 검색 정확도는 평가하지 않음 (OpenAI API를 호출할 수 없는 환경)",
              "Open DART API는 응답 해석만 합성 예시로 시험. 실제 서버 호출은 인증키가 있는 환경에서 확인 필요",
              "정정공시 처리는 합성 예시로만 시험. 사용한 공시 4건 중 정정보고서는 없음",
              "정답 48건은 AI 도구가 페이지 이미지를 읽어 작성. 작성자의 직접 확인 전",
              "12월 결산 제조업 2개사만 확인. 금융업 양식과 다른 결산월은 지원하지 않음"]:
        S.ws.cell(S.row, 2, t).font = font()
        S.row += 1
    S.row += 1
    S.section("4. 표기")
    for t in ["파란 글씨는 직접 입력한 값, 초록 글씨는 다른 시트 참조, 검정은 계산값과 설명",
              "일치: 차이 0원 / 반올림 일치: 허용 오차 이내 / 불일치: 허용 오차 초과 / 확인 불가: 해당 기간 공시를 보유하지 않음",
              "Reconciliation의 상태는 수식으로 계산. Python 판정과의 불일치 수는 다음 칸"]:
        S.ws.cell(S.row, 2, t).font = font()
        S.row += 1
    expect = {s: py.count(s) for s in ("일치", "반올림 일치", "불일치")}
    S.ws.cell(S.row, 2, "Python 판정과 수식 판정의 건수 차이").font = font(bold=True)
    c = S.ws.cell(S.row, 3, "=" + "+".join(f'ABS(COUNTIF({rng("O")},"{s}")-{v})' for s, v in expect.items()))
    c.font, c.number_format = font(bold=True), "0"

    for ws in wb:
        ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    OUT.parent.mkdir(exist_ok=True)
    wb.save(OUT)
    print(OUT, {ws.title: ws.max_row for ws in wb})


if __name__ == "__main__":
    build()
