"""파서 개발에 쓰지 않은 공시(파크시스템스 2026년 3분기)로 추출을 시험한다.

    python -m evaluation.holdout            저장된 추출 자료를 채점
    python -m evaluation.holdout extract    data/private/holdout의 PDF에서 다시 추출

정답은 파서 출력을 보기 전에 페이지 이미지에서 읽어 고정했다. 첫 시험은 파서를 고치지 않은 상태(fd3aa80)로 했고
결과를 evaluation/history에 보존했다. 이 문서에 맞춰 계정명을 추가하지는 않았다.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

from verification.dart_pdf import FilingMeta, extract
from verification.facts import FactStore

HERE = Path(__file__).parent
ROOT = HERE.parent
SNAPSHOT = HERE / "holdout_facts.json"
LINKED, RAW_ONLY, MISSING, WRONG = "추출과 계정 연결", "추출만 됨", "추출 못함", "틀린 값"
META = FilingMeta("파크시스템스", "파크시스템스", "미확인", "2026-11-13", "2026년 3분기 분기보고서",
                  "2026-01-01", "2026-09-30", "parksystems_2026q3.pdf")


def grade(facts) -> list[dict]:
    out = []
    with open(HERE / "gold" / "holdout.csv", encoding="utf-8") as f:
        for g in csv.DictReader(f):
            want, page = int(g["value_won"]), int(g["printed_page"])
            same = [x for x in facts if x.scope == g["scope"] and x.period == g["period"] and not x.is_blank]
            linked = [x for x in same if x.account == g["account"]]
            if linked:
                ok = all(x.value == want and x.unit == g["printed_unit"] and x.printed_page == page for x in linked)
                result = LINKED if ok else WRONG
            else:
                result = RAW_ONLY if any(x.value == want and x.printed_page == page for x in same) else MISSING
            out.append({"id": g["id"], "result": result})
    return out


def main() -> None:
    if sys.argv[1:] == ["extract"]:
        FactStore(extract(ROOT / "data/private/holdout" / META.file, META)).save(SNAPSHOT)
    rows = grade(FactStore.load(SNAPSHOT).facts)
    for r in rows:
        print(r["id"], r["result"])
    print(dict(Counter(r["result"] for r in rows)))


if __name__ == "__main__":
    main()
