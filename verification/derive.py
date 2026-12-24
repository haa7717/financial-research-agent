"""공시되지 않는 4분기 단독, 최근 12개월 수치를 공시 수치에서 계산한다."""
from __future__ import annotations

from .facts import FactStore


def fourth_quarter(store: FactStore, company: str, account: str, year: int, scope: str = "CFS") -> int:
    """연간 - 1~9월 누적. 공시된 값이 아니라 계산값이다."""
    return (store.get(company, account, scope, f"FY{year}").value
            - store.get(company, account, scope, f"{year}Q3YTD").value)


def last_twelve_months(store: FactStore, company: str, account: str, year: int, quarter: int, scope: str = "CFS") -> int:
    """전년 연간 + 당기 누적 - 전년 동기 누적. 셋 중 하나라도 없으면 NotAvailable이 발생한다."""
    return (store.get(company, account, scope, f"FY{year - 1}").value
            + store.get(company, account, scope, f"{year}Q{quarter}YTD").value
            - store.get(company, account, scope, f"{year - 1}Q{quarter}YTD").value)
