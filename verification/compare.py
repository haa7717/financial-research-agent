"""모델 입력값과 공시 수치의 비교, 불일치 원인 진단, 문서 내 산식 점검. 모두 정수 연산이다."""
from __future__ import annotations

from dataclasses import dataclass, field

from .facts import Fact, FactStore, NotAvailable
from .targets import ASSETS, COGS, EQ, EQL, GP, LIAB, NI, OP, PBT, REV, SGA, TAX, UNIT_NAME, Target

MATCH, ROUNDED, MISMATCH = "일치", "반올림 일치", "불일치"
UNVERIFIABLE, MAPPING, EMPTY = "확인 불가", "매핑 확인", "입력 없음"
OK = {MATCH, ROUNDED}
SOURCE_UNIT = {"원": 1, "천원": 1_000, "백만원": 1_000_000, "억원": 100_000_000}


@dataclass
class Result:
    target: Target
    status: str
    model_raw: float | None = None
    model_won: int | None = None
    filing_won: int | None = None
    diff: int | None = None
    tolerance: int = 0
    diagnosis: str = ""
    note: str = ""
    facts: list[Fact] = field(default_factory=list)


def resolve(store: FactStore, t: Target, period: str | None = None, scope: str | None = None):
    """대상 셀에 대응하는 공시 수치를 구한다. 'A=B-C' 기간은 B에서 C를 뺀다."""
    period, scope = period or t.period, scope or t.scope
    if "=" in period:
        full, less = period.split("=")[1].split("-", 1)
        a, fa, na = resolve(store, t, full, scope)
        b, fb, nb = resolve(store, t, less, scope)
        return a - b, fa + fb, f"{full}에서 {less} 차감"
    total, used, notes = 0, [], []
    for sign, account, *flag in t.terms:
        try:
            f = store.get(t.company, account, scope, period)
        except NotAvailable:
            # 파서가 그 계정의 행과 빈 칸을 함께 확인한 경우만 0으로 본다. 추출 누락이면 확인 불가로 남긴다.
            blank = store.blank(t.company, account, scope, period) if flag else None
            if blank is None:
                raise
            notes.append(f"{blank.label} 공란을 0으로 처리 (p.{blank.printed_page})")
            used.append(blank)
            continue
        total += sign * f.value
        used.append(f)
    if len(t.terms) > 1:
        notes.insert(0, "공시 계정 합산")
    return total * t.sign, used, ", ".join(dict.fromkeys(notes))


def tolerance(t: Target, facts: list[Fact]) -> int:
    """허용 오차.

    모델 단위가 공시보다 크면 반올림 몫인 단위의 절반, 공시 주석이 모델보다 큰 단위(천원)면
    주석 간 단수 차이 1단위를 허용한다. 단위가 같으면 0이다.
    """
    source = max((SOURCE_UNIT[f.unit] for f in facts), default=1)
    if t.unit > source:
        return t.unit // 2 * len(t.cells)
    return source if t.unit < source else 0


def compare(store: FactStore, t: Target, value) -> Result:
    if value is None or isinstance(value, str):
        return Result(t, EMPTY, note=str(value or ""))
    won = round(value * t.unit)
    try:
        filing, facts, note = resolve(store, t)
    except NotAvailable as e:
        return Result(t, UNVERIFIABLE, value, won, note=str(e))
    diff, tol = won - filing, tolerance(t, facts)
    if diff == 0:
        status = MATCH
    elif abs(diff) <= tol:
        status = ROUNDED
    else:
        status = MISMATCH
    r = Result(t, status, value, won, filing, diff, tol, "", note, facts)
    if status == MISMATCH:
        r.diagnosis = diagnose(store, t, won, filing, tol)
    return r


def diagnose(store: FactStore, t: Target, won: int, filing: int, tol: int) -> str:
    """알려진 오류 유형과 맞는지 순서대로 확인한다. 맞는 유형이 없으면 추정하지 않는다."""
    def near(a, b, slack=tol):
        return b != 0 and abs(a - b) <= slack

    if near(won, -filing):
        return "부호"
    for exp in (3, 6, 8, 5, 2):
        f = 10 ** exp
        if near(won, filing * f, tol * f) or (filing and abs(won * f - filing) <= max(tol * f, f)):
            return f"단위 (10^{exp}배)"
    if len(t.cells) == 1 and "=" not in t.period:
        periods = {f.period for f in store.facts if f.company == t.company and f.scope == t.scope}
        for p in sorted(periods - {t.period}):
            try:
                if near(won, resolve(store, t, p)[0]):
                    return f"기간 ({p} 수치)"
            except NotAvailable:
                pass
        other = "OFS" if t.scope == "CFS" else "CFS"
        try:
            if near(won, resolve(store, t, None, other)[0]):
                return f"범위 ({'별도' if other == 'OFS' else '연결'} 수치)"
        except NotAvailable:
            pass
        for f in store.facts:
            if (f.company, f.scope, f.period) == (t.company, t.scope, t.period) and near(won, f.value * t.sign):
                return f"계정 ({f.label} 수치)"
        if any(a == LIAB for _, a, *_ in t.terms):
            try:
                a, e, l = (store.get(t.company, x, t.scope, t.period).value for x in (ASSETS, EQ, LIAB))
                gap = won - filing - (a - e - l) * t.sign
                if a - e != l and abs(gap) <= 1_000:       # 주석이 천원 단위라 단수 차이를 허용
                    return f"공시 표 산식 불일치 (모델은 자산총계 - 자본총계 기준, 단수 차이 {gap:,}원)"
            except NotAvailable:
                pass
        # 외부 데이터가 다른 계정을 합산한 경우. 후보가 하나일 때만 표시한다.
        names = {f.label for f in store.facts
                 if (f.company, f.scope, f.period) == (t.company, t.scope, t.period) and f.statement == "BS"
                 and f.value and near(won, (filing + f.value) * t.sign)}
        if len(names) == 1:
            return f"계정 범위 ({names.pop()} 합산)"
    return "원인 미분류"


@dataclass
class IdentityResult:
    company: str
    rcept_no: str
    scope: str
    period: str
    rule: str
    left: int
    right: int
    tolerance: int
    facts: list[Fact]

    @property
    def diff(self) -> int:
        return self.left - self.right

    @property
    def ok(self) -> bool:
        return abs(self.diff) <= self.tolerance


RULES = [
    ("자산총계 = 부채총계 + 자본총계", [(1, ASSETS)], [(1, LIAB), (1, EQ)]),
    ("자산총계 = 자본과부채총계", [(1, ASSETS)], [(1, EQL)]),
    ("매출총이익 = 매출액 - 매출원가", [(1, GP)], [(1, REV), (-1, COGS)]),
    ("영업이익 = 매출총이익 - 판매비와관리비", [(1, OP)], [(1, GP), (-1, SGA)]),
    ("당기순이익 = 세전이익 - 법인세비용", [(1, NI)], [(1, PBT), (-1, TAX)]),
    ("성격별 비용 합계 = 매출원가 + 판매비와관리비", [(1, "note_Total")], [(1, COGS), (1, SGA)]),
]


def identities(store: FactStore) -> list[IdentityResult]:
    """공시 문서 안에서 합계와 산식이 맞는지 보고서별로 확인한다."""
    by: dict[tuple, dict[str, Fact]] = {}
    for f in store.facts:
        if f.account and not f.is_blank:
            by.setdefault((f.company, f.rcept_no, f.scope, f.period), {})[f.account] = f
    out = []
    for key, facts in sorted(by.items()):
        for name, left, right in RULES:
            if all(a in facts for _, a in left + right):
                used = [facts[a] for _, a in left + right]
                out.append(IdentityResult(*key, name, sum(s * facts[a].value for s, a in left),
                                          sum(s * facts[a].value for s, a in right),
                                          # 천원으로 반올림된 12개 항목의 합계이므로 최대 단수 차이는 6천원
                                          6_000 if name.startswith("성격별") else 0,
                                          used))
    return out


def unit_label(t: Target) -> str:
    return UNIT_NAME[t.unit]
