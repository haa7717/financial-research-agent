"""DART 정기보고서 PDF에서 재무제표 본문과 비용의 성격별 분류 주석을 추출한다.

좌표 기반으로 열을 배정한다. 빈 칸이 있는 행에서 값이 옆 기간으로 밀리는 오류를 막기 위해서다.
LLM은 사용하지 않는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import pdfplumber

from .facts import (ANNUAL, CONSOLIDATED, INSTANT, QUARTER, SEPARATE, YTD, Fact,
                    classify_duration)
from .mapping import NOTE_ACCOUNTS, account_for, clean_label

UNITS = {"원": 1, "천원": 1_000, "백만원": 1_000_000, "억원": 100_000_000}
NUMBER = re.compile(r"^(?:-?\d{1,3}(?:,\d{3})*|\(\d{1,3}(?:,\d{3})*\)|-)$")
# 칸이 좁아 숫자가 두 줄로 나뉜 조각. 예: '(12,446,25' 다음 줄에 '7)'
BROKEN = re.compile(r"\d,\d")
STATEMENT = re.compile(r"^([24])-\d\.\s*(?:연결\s*)?(재무상태표|포괄손익계산서|손익계산서|자본변동표|현금흐름표)$")
STATEMENT_CODE = {"재무상태표": "BS", "포괄손익계산서": "IS", "손익계산서": "IS",
                  "현금흐름표": "CF", "자본변동표": "SCE"}
END = re.compile(r"^[35]\.\s*(?:연결)?재무제표\s*주석$")
INSTANT_HEADER = re.compile(r"^제\s*\d+\s*기.*?(\d{4})\.(\d{2})\.(\d{2})\s*현재$")
DURATION_HEADER = re.compile(
    r"^제\s*\d+\s*기.*?(\d{4})\.(\d{2})\.(\d{2})\s*부터\s*(\d{4})\.(\d{2})\.(\d{2})\s*까지$")
UNIT = re.compile(r"\(\s*단위\s*:\s*(백만원|천원|억원|원)")
FOOTER = re.compile(r"전자공시시스템.*Page\s*(\d+)")
NOTE = re.compile(r"^\d+\.\s*비용의 성격별 분류\s*\(연결\)$")
NEXT_NOTE = re.compile(r"^\d+\.\s*\S.*\(연결\)$")
GROUPS = {"유동자산", "비유동자산", "유동부채", "비유동부채"}


@dataclass(frozen=True)
class FilingMeta:
    """공시 한 건의 식별 정보. 접수번호와 제출일은 PDF에 없어 manifest에서 받는다."""
    company: str
    cover_name: str
    rcept_no: str
    filed: str
    report: str
    period_start: str
    period_end: str
    file: str = ""

    @property
    def url(self) -> str:
        return f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={self.rcept_no}"


class WrongFiling(ValueError):
    pass


@dataclass
class Line:
    text: str
    words: list[dict]


def page_lines(page) -> list[Line]:
    rows: list[list[dict]] = []
    for w in sorted(page.extract_words(), key=lambda w: (w["top"], w["x0"])):
        if rows and abs(rows[-1][0]["top"] - w["top"]) <= 2.5:
            rows[-1].append(w)
        else:
            rows.append([w])
    out = []
    for r in rows:
        r.sort(key=lambda w: w["x0"])
        out.append(Line(" ".join(w["text"] for w in r), r))
    return out


def parse_number(token: str) -> int:
    if token == "-":
        return 0
    negative = token.startswith("(") or token.startswith("-")
    n = int(re.sub(r"[(),\-]", "", token))
    return -n if negative else n


def split_row(line: Line) -> tuple[str, list[dict]]:
    """행을 계정명과 오른쪽 숫자들로 나눈다."""
    words, numbers = list(line.words), []
    while words and NUMBER.match(words[-1]["text"]):
        numbers.insert(0, words.pop())
    return " ".join(w["text"] for w in words), numbers


def column_edges(rows: list[list[dict]], n: int) -> list[float]:
    full = [r for r in rows if len(r) == n]
    return [median(r[i]["x1"] for r in full) for i in range(n)] if full else []


def drop_broken(rows: list[tuple]) -> list[tuple]:
    """숫자가 줄바꿈으로 나뉜 행은 이어 붙이지 않고 버린다. (계정명, 숫자, ...) 형태를 받는다.

    앞 조각('135,979,19')이 있는 줄 다음에는 같은 행의 나머지 값과 뒤 조각('1', '7)')이 이어진다.
    """
    bad: set[int] = set()
    for k, r in enumerate(rows):
        if BROKEN.search(r[0]):
            bad |= {k, k + 1}
            tail = rows[k + 2][1] if k + 2 < len(rows) else []
            if tail and all(len(w["text"].strip("()-")) < 3 for w in tail):
                bad.add(k + 2)
        elif re.search(r"(?:^|\s)\d+\)$", r[0]):
            bad |= {k - 1, k}
    return [r for k, r in enumerate(rows) if k not in bad]


def blank_columns(label_words: list[dict], numbers: list[dict], edges: list[float], tol: float = 12) -> list[int]:
    """값이 없는 열 가운데 공란으로 확정할 수 있는 열.

    모든 숫자가 열에 배정됐고, 계정명 쪽에 해석하지 못한 숫자가 없으며, 그 열 자리에 다른 글자가 없어야 한다.
    """
    if not numbers or not edges or len(numbers) >= len(edges):
        return []
    filled = assign(numbers, edges, tol)
    if len(filled) != len(numbers) or any(re.search(r"\d,\d", w["text"]) for w in label_words):
        return []
    return [i for i in range(len(edges)) if i not in filled
            and not any(abs(w["x1"] - edges[i]) <= tol for w in label_words)]


def assign(numbers: list[dict], edges: list[float], tol: float = 12) -> dict[int, str]:
    if len(numbers) == len(edges):
        return {i: w["text"] for i, w in enumerate(numbers)}
    out = {}
    for w in numbers:
        i = min(range(len(edges)), key=lambda k: abs(edges[k] - w["x1"]))
        if abs(edges[i] - w["x1"]) <= tol:
            out[i] = w["text"]
    return out


def iso(y, m, d) -> str:
    return f"{y}-{m}-{d}"


def check_cover(texts: list[str], meta: FilingMeta) -> None:
    """다른 회사나 다른 기간의 PDF가 섞이는 것을 막는다."""
    joined = re.sub(r"\s+", "", "".join(texts))
    if re.sub(r"\s+", "", meta.cover_name) not in joined:
        raise WrongFiling(f"표지에서 회사명 '{meta.cover_name}'을 찾을 수 없음")
    y, m, d = meta.period_end.split("-")
    if f"{y}년{m}월{d}일" not in joined:
        raise WrongFiling(f"표지에서 보고 기간 종료일 {meta.period_end}을 찾을 수 없음")


class _Table:
    def __init__(self, statement: str, scope: str):
        self.statement, self.scope = statement, scope
        self.periods: list[tuple[str | None, str]] = []
        self.unit = None
        self.split_3m = False
        self.rows: list[tuple[str, list[dict], int, int | None]] = []

    def columns(self) -> list[tuple[str, str | None, str]]:
        cols = []
        for start, end in self.periods:
            if start is None:
                cols.append((INSTANT, None, end))
            elif self.split_3m:
                m = int(end[5:7]) - 2
                cols.append((QUARTER, f"{end[:4]}-{m:02d}-01", end))
                cols.append((YTD, start, end))
            else:
                cols.append((classify_duration(start, end), start, end))
        return cols


def extract(pdf_path: Path, meta: FilingMeta) -> list[Fact]:
    tables: list[_Table] = []
    note_rows: list[tuple[str, Line, int, int | None]] = []
    current: _Table | None = None
    in_note = False
    with pdfplumber.open(pdf_path) as pdf:
        lines_by_page = []
        for page in pdf.pages:
            lines_by_page.append(page_lines(page))
            page.close()
    check_cover([l.text for p in lines_by_page[:5] for l in p], meta)

    for page_no, lines in enumerate(lines_by_page, 1):
        footer = next((m for l in lines if (m := FOOTER.search(l.text))), None)
        if footer is None:          # 목차에는 바닥글이 없다
            continue
        printed = int(footer.group(1))
        for line in lines:
            text = line.text.strip()
            if FOOTER.search(text):
                continue
            if m := STATEMENT.match(text):
                current = _Table(STATEMENT_CODE[m.group(2)], CONSOLIDATED if m.group(1) == "2" else SEPARATE)
                tables.append(current)
                in_note = False
                continue
            if END.match(text) or re.match(r"^[24]-\d\.", text):   # 주석 시작, 이익잉여금처분계산서 등
                current = None
                continue
            if NOTE.match(text):
                in_note, current = True, None
                continue
            if in_note and NEXT_NOTE.match(text):
                in_note = False
            if in_note:
                note_rows.append((text, line, page_no, printed))
                continue
            if current is None:
                continue
            if m := INSTANT_HEADER.match(text):
                current.periods.append((None, iso(*m.groups())))
            elif m := DURATION_HEADER.match(text):
                if m.group(2) + m.group(3) != "0101":
                    raise ValueError(f"{meta.rcept_no}: 1월 1일에 시작하지 않는 회계기간은 지원하지 않음")
                current.periods.append((iso(*m.groups()[:3]), iso(*m.groups()[3:])))
            elif (m := UNIT.search(text)) and current.unit is None:
                current.unit = m.group(1)
            elif "3개월" in text and "누적" in text:
                current.split_3m = True
            else:
                label, numbers = split_row(line)
                if label or numbers:
                    current.rows.append((label, numbers, page_no, printed, line.words[:len(line.words) - len(numbers)]))

    facts = [f for t in tables if t.statement != "SCE" for f in _table_facts(t, meta)]
    return facts + _note_facts(note_rows, meta)


def _table_facts(table: _Table, meta: FilingMeta) -> list[Fact]:
    if not table.periods or table.unit is None:
        raise ValueError(f"{meta.rcept_no} {table.statement} {table.scope}: 기간 또는 단위를 찾지 못함")
    cols = table.columns()
    edges = column_edges([r[1] for r in table.rows], len(cols))
    factor, group, facts = UNITS[table.unit], "", []
    rows = drop_broken(table.rows)
    for k, (label, numbers, page_no, printed, label_words) in enumerate(rows):
        if numbers and not label:        # 계정명이 두 줄로 나뉘고 숫자가 가운데 줄에 있는 경우
            before = rows[k - 1] if k else ("", [1])
            after = rows[k + 1] if k + 1 < len(rows) else ("", [1])
            label = ("" if before[1] else before[0]) + ("" if after[1] else after[0])
        clean = clean_label(label)
        if clean in GROUPS:
            group = clean
        elif clean in {"자산총계", "부채총계", "자본"} or clean.startswith("자본총계"):
            group = ""
        if not clean or not numbers or "단위" in label:      # 주당이익은 금액이 아니므로 제외
            continue
        code = account_for(meta.company, table.statement, group, clean)
        for i, token in assign(numbers, edges).items():
            ptype, start, end = cols[i]
            facts.append(Fact(meta.company, code, clean, group, table.statement, table.scope, ptype,
                              start, end, parse_number(token) * factor, token, table.unit,
                              meta.rcept_no, meta.filed, page_no, printed))
        for i in blank_columns(label_words, numbers, edges):
            ptype, start, end = cols[i]
            facts.append(Fact(meta.company, code, clean, group, table.statement, table.scope, ptype,
                              start, end, 0, "", table.unit, meta.rcept_no, meta.filed, page_no, printed))
    return facts


def _note_facts(rows, meta: FilingMeta) -> list[Fact]:
    """주석에서는 빈 칸을 공란으로 확정하지 않는다. 분기보고서는 4열(당기 3개월, 누적, 전기 3개월, 누적), 사업보고서는 당기와 전기 표가 따로 있다."""
    if not rows:
        return []
    unit = next((m.group(1) for t, *_ in rows if (m := UNIT.search(t))), None)
    if unit is None:
        raise ValueError(f"{meta.rcept_no} 비용의 성격별 분류: 단위를 찾지 못함")
    end, prior_end = meta.period_end, f"{int(meta.period_end[:4]) - 1}{meta.period_end[4:]}"
    interim = any("3개월" in t for t, *_ in rows)
    split = [(*split_row(l), t, p, pp) for t, l, p, pp in rows]
    kept = drop_broken(split)
    rows = [(t, None, p, pp) for *_, t, p, pp in kept]
    parsed = [((label, numbers), p, pp) for label, numbers, _, p, pp in kept]
    n = 4 if interim else 1
    edges = column_edges([x[0][1] for x in parsed], n)
    out, year_end, pending = [], end, ""
    for (text, *_), ((label, numbers), page_no, printed) in zip(rows, parsed):
        if not interim and re.match(r"^(당기|전기)\s*\(단위", text):
            year_end = end if text.startswith("당기") else prior_end
        if not numbers or UNIT.search(text):
            pending = label
            continue
        clean = clean_label(label)
        if clean.startswith("성격별비용합계") and clean != "성격별비용합계":   # 병합 셀 제목이 같은 줄에 붙은 경우
            clean = clean.removeprefix("성격별비용합계")
        code = NOTE_ACCOUNTS.get(clean, "")
        if not clean:                     # 계정명이 두 줄로 나뉘고 숫자가 가운데 줄에 있는 경우
            clean = clean_label(pending)
            code = next((c for k, c in NOTE_ACCOUNTS.items() if clean and k.startswith(clean)), "")
        for i, token in assign(numbers, edges).items():
            if interim:
                e = end if i < 2 else prior_end
                ptype = QUARTER if i % 2 == 0 else YTD
                start = f"{e[:4]}-{int(e[5:7]) - 2:02d}-01" if ptype == QUARTER else f"{e[:4]}-01-01"
            else:
                e, ptype, start = year_end, ANNUAL, f"{year_end[:4]}-01-01"
            out.append(Fact(meta.company, code, clean, "", "NOTE", CONSOLIDATED, ptype, start, e,
                            parse_number(token) * UNITS[unit], token, unit, meta.rcept_no,
                            meta.filed, page_no, printed))
    return out
