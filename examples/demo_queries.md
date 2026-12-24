# Demo Queries

These queries demonstrate the main capabilities of the Financial Research Agent.

## 1. Filing RAG

```bash
python agent.py "What does Microsoft say about competition in AI?"
```

Expected behavior:

- Calls `search_filing_context`
- Retrieves relevant SEC filing chunks
- Generates a filing-grounded answer
- Includes filing and chunk references

## 2. Deterministic Financial Calculation

```bash
python agent.py "Revenue increased from 100 to 125. What is the percentage growth?"
```

Expected behavior:

- Calls `calculate_growth`
- Returns 25% growth
- Uses deterministic Python arithmetic instead of LLM arithmetic

## 3. Structured SEC Financial Data

```bash
python agent.py
```

Default query:

> Using structured SEC data, what are Microsoft's latest two annual revenue figures and what is the growth rate?

Expected behavior:

- Uses the SEC MCP server
- Retrieves structured XBRL revenue observations
- Calls `calculate_growth`
- Reports the SEC XBRL concept and period

## 4. Hybrid Financial Research

```bash
python agent.py "How did Microsoft's latest annual revenue change, and what does management say is driving AI and cloud demand?"
```

Expected behavior:

- Uses MCP for structured SEC financial data
- Uses deterministic calculation for growth
- Uses RAG for management commentary
- Combines quantitative and qualitative evidence in one answer

## 5. Insufficient Evidence

```bash
python agent.py "What was Microsoft's stock price at exactly 2:15 PM yesterday?"
```

Expected behavior:

- Does not invent unsupported market data
- States that the available tools do not provide the requested intraday price

## 6. Korean Filing and Model Verification

```bash
python agent.py "디와이파워 2026년 3분기 연결 매출과 재무모델 불일치 내용을 알려줘"
```

Expected behavior (not yet run with an LLM):

- Calls `get_dart_fact` and `list_model_mismatches`
- States scope, period, receipt number and page
- Reports mismatches without changing the model

```bash
python agent.py "비츠로셀 2026년 2분기 매출은?"
```

Expected behavior (not yet run with an LLM):

- `get_dart_fact` returns no value because the half-year report is not loaded
- The agent says the figure could not be confirmed
