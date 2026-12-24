"""명령행 실행.

python -m verification.pipeline extract   공시 PDF와 모델에서 스냅샷을 다시 만든다 (원본 파일 필요)
python -m verification.pipeline verify    스냅샷으로 대조한다 (원본 파일 불필요)
"""
from __future__ import annotations

import hashlib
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


def content_hash(path: Path) -> str:
    """줄바꿈과 공백에 영향받지 않도록 JSON 내용으로 계산한 해시."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_manifest(metas) -> None:
    """스냅샷이 어떤 원본에서 나왔는지 기록한다. 원본 PDF와 모델은 해시만 남긴다."""
    models = {co: PRIVATE / "models" / build()[0].workbook for co, build in ALL.items()}
    path = SNAPSHOTS / "manifest.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    manifest = {
        "filings": [{"company": m.company, "report": m.report, "rcept_no": m.rcept_no, "file": m.file,
                     "sha256": file_hash(PRIVATE / "filings" / m.file)} for m in metas],
        "models": {co: {"file": p.name, "sha256": file_hash(p)} if p.exists() else old.get("models", {}).get(co)
                   for co, p in models.items()},
        "snapshots": {p.name: content_hash(p) for p in sorted(SNAPSHOTS.glob("*.json")) if p.name != "manifest.json"},
    }
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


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
    write_manifest(metas)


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
