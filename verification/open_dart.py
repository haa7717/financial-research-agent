"""Open DART API 클라이언트. PDF가 없는 기간과 기업을 같은 Fact 구조로 불러온다.

환경변수 OPEN_DART_API_KEY가 필요하다. 응답 해석은 테스트하지만 실제 서버 호출은
인증키가 있는 환경에서 따로 확인해야 한다.
"""
from __future__ import annotations

import os
import re

import requests

from .facts import ANNUAL, INSTANT, QUARTER, YTD, Fact, NotAvailable

BASE = "https://opendart.fss.or.kr/api"
REPORT_CODES = {"11013": "1분기보고서", "11012": "반기보고서", "11014": "3분기보고서", "11011": "사업보고서"}
QUARTER_END = {"11013": "03-31", "11012": "06-30", "11014": "09-30", "11011": "12-31"}
AMENDED = re.compile(r"^\[(기재정정|첨부정정|첨부추가|변경등록|연장결정|발행조건확정|정정명령부과|정정제출요구)\]")


class OpenDartError(RuntimeError):
    pass


def _get(endpoint: str, **params) -> dict:
    key = os.getenv("OPEN_DART_API_KEY")
    if not key:
        raise OpenDartError("OPEN_DART_API_KEY 환경변수가 없음. https://opendart.fss.or.kr 에서 발급")
    try:
        response = requests.get(f"{BASE}/{endpoint}.json", params={"crtfc_key": key, **params}, timeout=30)
        response.raise_for_status()
    except requests.RequestException as e:
        raise OpenDartError(f"Open DART 호출 실패: {type(e).__name__}") from None  # 오류 문구에 인증키가 남지 않게 한다
    return check_status(response.json())


def check_status(body: dict) -> dict:
    status = body.get("status")
    if status == "013":
        raise NotAvailable("Open DART에 조회된 자료가 없음")
    if status != "000":
        raise OpenDartError(f"Open DART 오류 {status}: {body.get('message')}")
    return body


def fetch_filings(corp_code: str, begin: str, end: str) -> list[dict]:
    """정기공시 목록. last_reprt_at=N으로 정정 전 원본까지 모두 받는다."""
    rows, page = [], 1
    while True:
        body = _get("list", corp_code=corp_code, bgn_de=begin, end_de=end, pblntf_ty="A",
                    last_reprt_at="N", page_no=page, page_count=100)
        rows += body["list"]
        if page >= int(body["total_page"]):
            return rows
        page += 1


def effective_filings(rows: list[dict]) -> list[dict]:
    """같은 보고서가 여러 번 제출된 경우 가장 늦은 접수번호만 남기고 이전 번호를 기록한다."""
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        name = AMENDED.sub("", r["report_nm"].strip()).strip()
        groups.setdefault((r["corp_code"], name), []).append(r)
    out = []
    for (_, name), items in groups.items():
        items.sort(key=lambda r: r["rcept_no"])
        out.append({**items[-1], "base_report": name, "is_amended": len(items) > 1 or bool(AMENDED.match(items[-1]["report_nm"])),
                    "superseded": [i["rcept_no"] for i in items[:-1]]})
    return sorted(out, key=lambda r: r["rcept_no"], reverse=True)


def fetch_statements(company: str, corp_code: str, year: int, report_code: str, scope: str, filed: str = "") -> list[Fact]:
    body = _get("fnlttSinglAcntAll", corp_code=corp_code, bsns_year=year, reprt_code=report_code, fs_div=scope)
    return parse_statements(company, body, year, report_code, scope, filed)


def _won(text: str | None) -> int | None:
    text = (text or "").replace(",", "").strip()
    return int(text) if re.fullmatch(r"-?\d+", text) else None


def parse_statements(company: str, body: dict, year: int, report_code: str, scope: str, filed: str = "") -> list[Fact]:
    """전체 재무제표 응답을 Fact로 바꾼다.

    분기와 반기보고서의 손익계산서는 thstrm_amount가 3개월, thstrm_add_amount가 누적이다.
    현금흐름표는 thstrm_amount가 누적이다. 같은 필드라도 표에 따라 기간이 다르므로 여기서 구분한다.
    """
    end = f"{year}-{QUARTER_END[report_code]}"
    annual, first_quarter = report_code == "11011", report_code == "11013"
    q_start = f"{year}-{int(end[5:7]) - 2:02d}-01"
    y_start = f"{year}-01-01"
    out = []
    for row in body["list"]:
        st = {"BS": "BS", "IS": "IS", "CIS": "IS", "CF": "CF"}.get(row["sj_div"])
        if st is None:
            continue
        if st == "BS":
            values = [(INSTANT, None, row.get("thstrm_amount"))]
        elif annual:
            values = [(ANNUAL, y_start, row.get("thstrm_amount"))]
        elif st == "CF":
            values = [(YTD, y_start, row.get("thstrm_amount"))]
        else:
            values = [(QUARTER, q_start, row.get("thstrm_amount"))]
            add = row.get("thstrm_add_amount")
            values.append((YTD, y_start, add if add not in (None, "") else (row.get("thstrm_amount") if first_quarter else None)))
        account = row.get("account_id", "")
        for ptype, start, raw in values:
            value = _won(raw)
            if value is None:           # 빈 값은 0으로 바꾸지 않는다
                continue
            out.append(Fact(company, "" if account.startswith("-") else account, row["account_nm"], "", st, scope,
                            ptype, start, end, value, raw, "원", row["rcept_no"], filed, None, None))
    return out
