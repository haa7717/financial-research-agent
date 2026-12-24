# Sample Output

> Recorded in August 2026, before the DART extension. It has not been re-run on the current version.

## Hybrid Research Query

### Question

How did Microsoft's latest annual revenue change, and what does management say is driving AI and cloud demand?

### Tool Behavior

The agent combines:

1. SEC XBRL structured financial data through MCP
2. Deterministic growth calculation
3. Semantic retrieval over SEC filings

### Example Result

Microsoft's latest annual revenue increased from approximately $281.7 billion to $331.8 billion, an increase of approximately $50.1 billion or 17.8%.

The structured figures are retrieved from the SEC XBRL concept:

`RevenueFromContractWithCustomerExcludingAssessedTax`

Management commentary retrieved from the company's SEC filings indicates that AI and cloud demand is associated with factors including Azure demand, increasing adoption of AI services and Microsoft 365 Copilot, and continued investment in AI infrastructure and computing capacity.

Actual output wording may vary between model runs.

## Model Verification (no LLM)

Output of `python -m verification.pipeline verify` on 2026-12-24, shortened:

```text
[디와이파워] 대상 359개, 대조 267개, 확인 불가 88, 일치 264, 불일치 3, 입력 없음 4
  G64   기타비유동자산 2025-12-31: 모델 5,212,738,140 / 공시 5,213,038,140 / 차이 -300,000원 / 원인 미분류
  H69   기타부채 2026-09-30: 모델 26,680,478,650 / 공시 53,456,570,762 / 차이 -26,776,092,112원 / 공시 표 산식 불일치 (모델은 자산총계 - 자본총계 기준, 단수 차이 168원)
  H70   부채총계 2026-09-30: 모델 73,489,105,577 / 공시 100,265,197,689 / 차이 -26,776,092,112원 / 공시 표 산식 불일치 (모델은 자산총계 - 자본총계 기준, 단수 차이 168원)

[공시 문서 내 산식] 136건 중 불일치 2건
  디와이파워 20261112000504 CFS 2026-09-30 자산총계 = 부채총계 + 자본총계: 차이 -26,776,092,280원
  디와이파워 20261112000504 CFS 2026-09-30 자산총계 = 자본과부채총계: 차이 -26,776,092,280원
```
