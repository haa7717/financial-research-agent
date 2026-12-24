"""재무모델에서 검증 대상 셀만 읽는다. 모델 파일에는 쓰지 않는다."""
from __future__ import annotations

import json
from pathlib import Path

import openpyxl

from .targets import Target


def read_cells(path: Path, targets: list[Target]) -> dict[str, dict]:
    """{시트!셀: {value, anchors_ok}} 형태로 돌려준다."""
    wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
    out = {}
    for t in targets:
        ws = wb[t.sheet]
        moved = [f"{c}: '{want}' 예상, '{ws[c].value}' 확인" for c, want in t.anchors
                 if want and str(ws[c].value).strip() != want]
        values = [ws[c].value for c in t.cells]
        value = sum(values) if all(isinstance(v, (int, float)) for v in values) else next(
            (v for v in values if not isinstance(v, (int, float))), None)
        out[f"{t.sheet}!{t.cell}"] = {"value": value, "moved": moved}
    return out


def count_inputs(path: Path, sheet: str = "Raw_Data") -> int:
    """직접 입력된 숫자 셀의 수. 검증 범위(coverage)의 분모로 쓴다."""
    ws = openpyxl.load_workbook(path)[sheet]
    return sum(isinstance(c.value, (int, float)) and not isinstance(c.value, bool) for row in ws.iter_rows() for c in row)


def save(path: Path, cells: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cells, ensure_ascii=False, indent=0), encoding="utf-8")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
