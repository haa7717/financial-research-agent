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