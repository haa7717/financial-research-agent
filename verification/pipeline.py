"""명령행 실행.

python -m verification.pipeline extract   공시 PDF와 모델에서 스냅샷을 다시 만든다 (원본 파일 필요)
python -m verification.pipeline verify    스냅샷으로 대조한다 (원본 파일 불필요)
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from . import model_reader
from .compare import MAPPING, MISMATCH, OK, Result, compare, identities
from .facts import FactStore
from .targets import ALL

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOTS = ROOT / "data" / "snapshots"
PRIVATE = ROOT / "data" / "private"


def load_store() -> FactStore:
    return FactStore.load(SNAPSHOTS / "dart_facts.json")


def extract_all() -> None:
    from .dart_pdf import FilingMeta, extract
    metas = [FilingMeta(**m) for m in json.loads((ROOT / "data/filings.json").read_text(encoding="utf-8"))["filings"]]
    missing = [m.file for m in metas if not (PRIVATE / "filings" / m.file).exists()]
    if missing:
        sys.exit(f"data/private/filings에 공시 PDF가 없음: {', '.join(missing)}. 접수번호는 data/filings.json 참고")
    facts = [f for m in metas for f in extract(PRIVATE / "filings" / m.file, m)]
    FactStore(facts).save(SNAPSHOTS / "dart_facts.json")
    print(f"공시 {len(metas)}건, 수치 {len(facts)}개 추출")
    for company, build in ALL.items():
        targets = build()
        path = PRIVATE / "models" / targets[0].workbook
        if not path.exists():
            print(f"모델 없음, 기존 스냅샷 유지: {path.name}")
            continue
        cells = model_reader.read_cells(path, targets)
        cells["_inputs"] = {"value": model_reader.count_inputs(path), "moved": []}
        model_reader.save(SNAPSHOTS / f"model_{company}.json", cells)


def verify(company: str, store: FactStore | None = None) -> list[Result]:
    store, targets = store or load_store(), ALL[company]()
    cells = model_reader.load(SNAPSHOTS / f"model_{company}.json")
    out = []
    for t in targets:
        cell = cells[f"{t.sheet}!{t.cell}"]
        if cell["moved"]:
            out.append(Result(t, MAPPING, cell["value"], note="; ".join(cell["moved"])))
        else:
            out.append(compare(store, t, cell["value"]))
    return out


def input_count(company: str) -> int:
    return model_reader.load(SNAPSHOTS / f"model_{company}.json")["_inputs"]["value"]


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "verify"
    if command == "extract":
        extract_all()
    store = load_store()
    for company in ALL:
        results = verify(company, store)
        counts = Counter(r.status for r in results)
        done = [r for r in results if r.status in OK or r.status == MISMATCH]
        print(f"\n[{company}] 대상 {len(results)}개, 대조 {len(done)}개, "
              + ", ".join(f"{k} {v}" for k, v in counts.items()))
        for r in results:
            if r.status == MISMATCH:
                print(f"  {r.target.cell:<6}{r.target.item} {r.target.period}: 모델 {r.model_won:,} / 공시 "
                      f"{r.filing_won:,} / 차이 {r.diff:,}원 / {r.diagnosis}")
    checks = identities(store)
    print(f"\n[공시 문서 내 산식] {len(checks)}건 중 불일치 {sum(not c.ok for c in checks)}건")
    for c in checks:
        if not c.ok:
            print(f"  {c.company} {c.rcept_no} {c.scope} {c.period} {c.rule}: 차이 {c.diff:,}원")


if __name__ == "__main__":
    main()
