"""평가 실행: python -m evaluation.run

실제 공시 검증(정답 대조)과 의도적 오류 삽입을 나누어 집계한다. 단위 테스트는 pytest로 따로 실행한다.
LLM 답변은 평가 대상이 아니다.
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

from finance_tools.calculations import calculate_growth, calculate_operating_margin
from mcp_server.dart_server import ACCOUNTS, get_dart_fact
from mcp_server.xbrl import select_observations
from verification.compare import MISMATCH, OK, compare, identities, resolve
from verification.derive import fourth_quarter, last_twelve_months
from verification.facts import NotAvailable
from verification.pipeline import input_count, load_store, verify
from verification.targets import ALL, CFO, COGS, OP, REV

HERE = Path(__file__).parent


def rows(name: str) -> list[dict]:
    with open(HERE / "gold" / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def extraction(store) -> list[dict]:
    """값, 기간, 단위, 접수번호, 쪽수를 각각 채점한다."""
    out = []
    for g in rows("extraction.csv"):
        hit = next((f for f in store.find(g["company"], g["account"], g["scope"], g["period"])
                    if f.rcept_no == g["rcept_no"]), None)
        out.append({**g, "system_value": hit and hit.value,
                    "value_ok": bool(hit) and hit.value == int(g["value_won"]),
                    "period_ok": bool(hit) and hit.period == g["period"],
                    "unit_ok": bool(hit) and hit.unit == g["printed_unit"],
                    "source_ok": bool(hit) and hit.printed_page == int(g["printed_page"])})
    return out


def calculation(store) -> list[dict]:
    get = lambda co, a, p: store.get(co, a, "CFS", p).value
    V, D = "비츠로셀", "디와이파워"
    system = {
        "C01": lambda: calculate_growth(get(V, REV, "2026Q3YTD"), get(V, REV, "2025Q3YTD"))["percent_change"],
        "C02": lambda: calculate_operating_margin(get(V, OP, "2026Q3"), get(V, REV, "2026Q3"))["operating_margin_percent"],
        "C03": lambda: fourth_quarter(store, V, COGS, 2025),
        "C04": lambda: fourth_quarter(store, V, REV, 2025),
        "C05": lambda: last_twelve_months(store, V, REV, 2026, 3),
        "C06": lambda: last_twelve_months(store, V, CFO, 2026, 3),
        "C07": lambda: calculate_growth(get(D, REV, "2026Q3YTD"), get(D, REV, "2025Q3YTD"))["percent_change"],
        "C08": lambda: calculate_operating_margin(get(D, OP, "2026Q3YTD"), get(D, REV, "2026Q3YTD"))["operating_margin_percent"],
        "C09": lambda: calculate_growth(get(D, OP, "FY2025"), get(D, OP, "FY2024"))["percent_change"],
        "C10": lambda: last_twelve_months(store, D, REV, 2026, 3),
        "C11": lambda: last_twelve_months(store, D, OP, 2026, 3),
        "C12": lambda: fourth_quarter(store, D, REV, 2025),
    }
    out = []
    for g in rows("calculation.csv"):
        value = system[g["id"]]()
        tol = 0.0001 if g["unit"] == "%" else 0
        out.append({**g, "system_value": value, "ok": abs(value - float(g["expected"])) <= tol})
    return out


def abstention() -> list[dict]:
    """MCP 도구가 근거 없는 요청을 보류하고, 근거가 있으면 답하는지 확인한다."""
    out = []
    for g in rows("abstention.csv"):
        reply = json.loads(get_dart_fact(g["company"], g["metric"], g["period"], g["scope"]))
        answered = "error" not in reply
        out.append({**g, "answered": answered, "reply": reply.get("value_krw") if answered else reply.get("reason", reply["error"]),
                    "ok": answered == (g["answerable"] == "yes")})
    return out


def sec() -> list[dict]:
    data = json.loads((HERE / "sec_observations.json").read_text(encoding="utf-8"))
    out = []
    for g in rows("sec.csv"):
        picked = select_observations(data[g["metric"]], g["metric"], g["form"], 10)
        hits = [o for o in picked if o["end"] == g["end"]]
        ok = len(hits) == 1 and hits[0]["value"] == int(g["expected_usd"]) and g["end"] in hits[0]["period"]
        out.append({**g, "system_value": hits[0]["value"] if hits else None,
                    "system_period": hits[0]["period"] if hits else None, "ok": ok})
    return out


def _swap_digits(value: int) -> int | None:
    """가장 앞에서 서로 다른 이웃 두 자리를 맞바꾼다."""
    s = str(abs(value))
    for i in range(len(s) - 1):
        if s[i] != s[i + 1] and not (i == 0 and s[1] == "0"):
            return int(s[:i] + s[i + 1] + s[i] + s[i + 2:]) * (1 if value >= 0 else -1)
    return None


def injection(store) -> list[dict]:
    """공시와 일치하는 셀에만 오류를 넣는다. 넣어도 값이 같아지는 경우는 표본에서 뺀다."""
    out = []
    for company in ALL:
        for r in verify(company, store):
            if r.status not in OK or not r.model_raw:
                continue
            t, v = r.target, r.model_raw
            cases = {"단위 1,000배": (v * 1000, "단위"), "단위 1/1,000": (v / 1000, "단위"), "부호 반전": (-v, "부호")}
            if "=" not in t.period:
                for name, periods, scope, want in (
                        ("기간 착오", sorted({f.period for f in store.facts if f.company == company} - {t.period}), None, "기간"),
                        ("연결/별도 착오", [t.period], "OFS" if t.scope == "CFS" else "CFS", "범위")):
                    for p in periods:
                        try:
                            cases[name] = (round(resolve(store, t, p, scope)[0] / t.unit), want)
                            break
                        except NotAvailable:
                            continue
            cases["숫자 자리 바뀜"] = (_swap_digits(round(v)), "")
            cases["최소 단위 +1"] = (v + 1, "")
            for name, (bad, want) in cases.items():
                if bad is None or bad == v:
                    continue
                got = compare(store, t, bad)
                out.append({"company": company, "cell": f"{t.sheet}!{t.cell}", "item": t.item, "period": t.period,
                            "error_type": name, "original": v, "injected": bad, "detected": got.status == MISMATCH,
                            "diagnosis": got.diagnosis, "expected_diagnosis": want,
                            "diagnosed": (want in got.diagnosis.split(" ")[0]) if want else None})
    return out


def run() -> dict:
    store = load_store()
    result = {"extraction": extraction(store), "calculation": calculation(store), "abstention": abstention(), "sec": sec(),
              "injection": injection(store)}
    e = result["extraction"]
    summary = {"extraction": {"n": len(e), **{k: sum(x[k] for x in e) for k in ("value_ok", "period_ok", "unit_ok", "source_ok")}}}
    for name in ("calculation", "sec"):
        summary[name] = {"n": len(result[name]), "ok": sum(x["ok"] for x in result[name])}
    no = [x for x in result["abstention"] if x["answerable"] == "no"]
    yes = [x for x in result["abstention"] if x["answerable"] == "yes"]
    summary["abstention"] = {"unanswerable": len(no), "withheld": sum(x["ok"] for x in no),
                             "answerable": len(yes), "answered": sum(x["ok"] for x in yes)}
    by = defaultdict(list)
    for x in result["injection"]:
        by[x["error_type"]].append(x)
    summary["injection"] = {k: {"n": len(v), "detected": sum(x["detected"] for x in v),
                                "diagnosed": None if v[0]["diagnosed"] is None else sum(x["diagnosed"] for x in v)}
                            for k, v in by.items()}
    summary["model"] = {}
    for company in ALL:
        rs = verify(company, store)
        c = defaultdict(int)
        for r in rs:
            c[r.status] += 1
        summary["model"][company] = {"targets": len(rs), "numeric_inputs": input_count(company),
                                     "compared": sum(r.filing_won is not None for r in rs), **c}
    ids = identities(store)
    summary["identities"] = {"n": len(ids), "failed": sum(not i.ok for i in ids)}
    result["summary"] = summary
    return result


def main() -> None:
    result = run()
    (HERE / "results.json").write_text(json.dumps(result["summary"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    failed = [("추출", x["id"]) for x in result["extraction"] if not (x["value_ok"] and x["source_ok"] and x["unit_ok"])]
    failed += [(k, x["id"], x.get("reply") or x.get("system_value")) for k in ("calculation", "abstention", "sec") for x in result[k] if not x["ok"]]
    print("정답과 다른 항목:", failed or "없음")


if __name__ == "__main__":
    main()
