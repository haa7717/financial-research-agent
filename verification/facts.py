"""공시에서 추출한 수치 한 건(Fact)과 조회 규칙.

조회는 회사, 계정, 재무제표 범위, 기간이 모두 일치할 때만 값을 돌려준다.
하나라도 맞지 않으면 비슷한 값을 대신 주지 않고 사유와 함께 보류한다.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

INSTANT, QUARTER, YTD, ANNUAL = "instant", "quarter", "ytd", "annual"
CONSOLIDATED, SEPARATE = "CFS", "OFS"  # Open DART fs_div 값과 같은 표기


@dataclass(frozen=True)
class Fact:
    company: str
    account: str          # 표준 계정 코드. 매핑되지 않은 행은 빈 문자열
    label: str            # 공시 원문의 계정명
    group: str            # 유동자산, 비유동부채 등 상위 구분
    statement: str        # BS, IS, CF, NOTE
    scope: str            # CFS 또는 OFS
    period_type: str
    start: str | None
    end: str
    value: int            # 원 단위로 환산한 값
    raw: str              # 공시에 인쇄된 문자열
    unit: str             # 공시 표의 단위
    rcept_no: str
    filed: str
    pdf_page: int | None
    printed_page: int | None

    @property
    def is_blank(self) -> bool:
        """표에 행은 있고 이 기간의 칸만 비어 있음을 파서가 확인한 기록. 0이 인쇄된 경우와 다르다."""
        return self.raw == ""

    @property
    def period(self) -> str:
        return period_key(self.period_type, self.end)

    @property
    def url(self) -> str:
        return f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={self.rcept_no}"


def period_key(period_type: str, end: str) -> str:
    """예: 2026Q3, 2026Q3YTD, FY2025, 2026-09-30. 12월 결산 기업만 지원한다."""
    d = date.fromisoformat(end)
    if period_type == INSTANT:
        return end
    if period_type == ANNUAL:
        return f"FY{d.year}"
    q = f"{d.year}Q{(d.month - 1) // 3 + 1}"
    return q if period_type == QUARTER else q + "YTD"


def classify_duration(start: str, end: str, three_month_column: bool | None = None) -> str:
    """보고 기간의 일수로 분기, 누적, 연간을 구분한다."""
    days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    if three_month_column:
        return QUARTER
    if 350 <= days <= 380:
        return ANNUAL
    if 80 <= days <= 100 and three_month_column is None:
        return QUARTER
    if days < 350:
        return YTD
    raise ValueError(f"지원하지 않는 기간: {start}~{end}")


class NotAvailable(LookupError):
    """근거가 없어 답을 보류할 때 사용한다."""


class FactStore:
    def __init__(self, facts: list[Fact]):
        self.facts = facts
        self._index: dict[tuple, list[Fact]] = {}
        self._blanks: dict[tuple, list[Fact]] = {}
        for f in facts:
            if f.account:
                (self._blanks if f.is_blank else self._index).setdefault((f.company, f.account, f.scope, f.period), []).append(f)

    def find(self, company: str, account: str, scope: str, period: str) -> list[Fact]:
        """같은 수치가 여러 보고서에 있으면 최근 제출 순으로 돌려준다."""
        return sorted(self._index.get((company, account, scope, period), []),
                      key=lambda f: (f.filed, f.rcept_no), reverse=True)

    def blank(self, company: str, account: str, scope: str, period: str) -> Fact | None:
        """해당 칸이 공란이라는 원문 근거. 추출하지 못한 경우에는 None이다."""
        hits = self._blanks.get((company, account, scope, period), [])
        return max(hits, key=lambda f: (f.filed, f.rcept_no)) if hits else None

    def get(self, company: str, account: str, scope: str, period: str) -> Fact:
        hits = self.find(company, account, scope, period)
        if hits:
            return hits[0]
        if b := self.blank(company, account, scope, period):
            raise NotAvailable(f"공시 표의 {period} 칸이 공란 (p.{b.printed_page})")
        if company not in {f.company for f in self.facts}:
            reason = f"'{company}' 공시가 자료에 없음"
        elif not any(k[0] == company and k[1] == account for k in self._index):
            reason = f"'{account}' 계정이 {company} 공시에서 추출되지 않음"
        elif not any(k[:3] == (company, account, scope) for k in self._index):
            reason = f"{'연결' if scope == CONSOLIDATED else '별도'} 기준 수치가 없음"
        else:
            reason = f"{period} 기간의 수치가 보유한 공시에 없음"
        raise NotAvailable(reason)

    def restatements(self) -> list[tuple[Fact, Fact]]:
        """같은 계정과 기간인데 보고서마다 값이 다른 경우(재작성 또는 정정)."""
        out = []
        for hits in self._index.values():
            hits = sorted(hits, key=lambda f: (f.filed, f.rcept_no), reverse=True)
            out += [(hits[0], h) for h in hits[1:] if h.value != hits[0].value]
        return out

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = [json.dumps(asdict(f), ensure_ascii=False) for f in self.facts]
        path.write_text("[\n" + ",\n".join(rows) + "\n]\n", encoding="utf-8")

    @classmethod
    def load(cls, *paths: Path) -> "FactStore":
        facts = []
        for p in paths:
            facts += [Fact(**r) for r in json.loads(Path(p).read_text(encoding="utf-8"))]
        return cls(facts)
