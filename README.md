# Financial Research Agent

> **Latest report (Dec 2026):** [PDF, Korean](reports/Financial_Research_Agent_Note_KR_202612.pdf)  
> The code and results below are unchanged. The report adds further analysis of the same results.

A financial research agent that combines SEC filing RAG, deterministic financial calculations, and structured SEC XBRL data through MCP.

The project demonstrates how an LLM agent can select different evidence and tools depending on the research question:

- **RAG** for qualitative information in SEC 10-K and 10-Q filings
- **Function Calling** for deterministic financial calculations
- **MCP** for structured SEC company and XBRL financial data
- **Grounded synthesis** combining quantitative and qualitative evidence

The current demo uses Microsoft (`MSFT`) and its SEC filings.

## Demo

The hybrid research workflow combines structured SEC XBRL data, deterministic calculation, and semantic retrieval over SEC filings.

![Hybrid research demo](examples/hybrid_demo.png)

See [`examples/sample_output.md`](examples/sample_output.md) for an example research result.

---

## Why This Project?

Financial research questions often require different types of evidence.

A question such as:

> What risks does Microsoft identify regarding AI?

requires retrieval from unstructured filing text.

A question such as:

> What were Microsoft's latest two annual revenue figures?

is better answered using structured XBRL financial data.

A question such as:

> How did revenue change?

should use deterministic arithmetic rather than relying on an LLM to perform calculations.

This project separates these responsibilities instead of asking a single LLM prompt to handle everything.

---

## Architecture

```mermaid
flowchart TD
    A[User Question] --> B[Financial Research Agent]

    B --> C[Filing RAG Tool]
    B --> D[Financial Calculation Tools]
    B --> E[MCP Client]

    C --> F[SEC 10-K / 10-Q HTML]
    F --> G[HTML Parsing]
    G --> H[Chunking]
    H --> I[OpenAI Embeddings]
    I --> J[NumPy Cosine Similarity]
    J --> C

    D --> K[calculate_growth]
    D --> L[calculate_operating_margin]

    E --> M[SEC Financial Data MCP Server]
    M --> N[get_company_info]
    M --> O[get_recent_filings]
    M --> P[get_financial_fact]

    N --> Q[SEC EDGAR APIs]
    O --> Q
    P --> R[SEC XBRL API]

    C --> S[Grounded Research Answer]
    D --> S
    E --> S
```

---

## Core Capabilities

### 1. SEC Filing RAG

The project downloads recent SEC 10-K and 10-Q filings and converts the filing HTML into clean text.

The text is split into overlapping chunks and embedded using OpenAI embeddings.

For a user query:

1. The query is embedded.
2. Cosine similarity is calculated against the filing chunk embeddings.
3. The most relevant chunks are retrieved.
4. The agent uses the retrieved filing evidence to generate a grounded answer.

The MVP uses a small local NumPy vector index instead of an external vector database.

---

### 2. Function Calling

The agent can call deterministic Python functions when arithmetic is required.

Implemented functions include:

- `calculate_growth`
- `calculate_operating_margin`

For example:

```text
Revenue: 100 → 125
```

is handled by the calculation tool rather than by relying on the LLM to calculate the percentage change itself.

This separates:

- reasoning and synthesis → LLM
- deterministic arithmetic → Python

---

### 3. MCP Server

Structured SEC data is exposed through a separate MCP server.

Available MCP tools:

- `get_company_info`
- `get_recent_filings`
- `get_financial_fact`

The financial fact tool retrieves structured SEC XBRL observations for metrics including:

- revenue
- operating income
- net income
- operating cash flow
- assets

This separates the external financial-data connector from the agent implementation.

---

### 4. XBRL Period Validation

SEC XBRL observations can contain multiple values associated with different reporting periods.

The project explicitly validates the reporting duration before selecting financial observations.

For example:

- annual income-statement facts must cover approximately one fiscal year
- quarterly facts must cover approximately one quarter
- multi-quarter YTD observations are excluded from single-quarter requests
- balance-sheet assets are treated as instant facts

This reduces the risk of comparing financially inconsistent periods.

---

## Example Hybrid Query

```bash
python agent.py "How did Microsoft's latest annual revenue change, and what does management say is driving AI and cloud demand?"
```

The agent can combine three different mechanisms in a single research workflow:

```text
Structured SEC XBRL data
        ↓
Annual revenue observations
        ↓
calculate_growth
        ↓
Quantitative result

SEC filing RAG
        ↓
Management commentary
        ↓
Qualitative explanation

        ↓
Final research answer
```

In the current Microsoft demo, the agent retrieves structured annual revenue observations, calculates the year-over-year change, and combines the result with filing evidence about AI and cloud demand.

---

## Example Queries

### Filing RAG

```bash
python agent.py "What does Microsoft say about competition in AI?"
```

### Deterministic Calculation

```bash
python agent.py "Revenue increased from 100 to 125. What is the percentage growth?"
```

### Structured SEC Data

```bash
python agent.py
```

The default query asks for Microsoft's latest two annual revenue figures and their growth rate.

### Hybrid Research

```bash
python agent.py "How did Microsoft's latest annual revenue change, and what does management say is driving AI and cloud demand?"
```

### Insufficient Evidence

```bash
python agent.py "What was Microsoft's stock price at exactly 2:15 PM yesterday?"
```

The current system does not contain intraday market-price data and should not invent an answer.

More examples are available in [`examples/demo_queries.md`](examples/demo_queries.md).

---

## Repository Structure

```text
financial-research-agent/
│
├── agent.py
├── sec_client.py
├── download_filings.py
├── test_mcp_connection.py
│
├── rag/
│   ├── __init__.py
│   ├── prepare_documents.py
│   ├── build_embeddings.py
│   ├── retriever.py
│   ├── inspect_chunks.py
│   └── agent_tools.py
│
├── finance_tools/
│   ├── __init__.py
│   ├── calculations.py
│   └── agent_tools.py
│
├── mcp_server/
│   ├── __init__.py
│   └── server.py
│
├── tests/
│   ├── test_calculations.py
│   ├── test_xbrl_periods.py
│   └── test_rag_index.py
│
├── examples/
│   ├── demo_queries.md
│   └── sample_output.md
│
├── data/
│
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

Generated SEC documents, processed text, and embedding indexes are intentionally excluded from Git and can be reproduced locally.

---

## Setup

### 1. Clone the repository

```bash
git clone <repository-url>
cd financial-research-agent
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

Copy `.env.example` to `.env`.

```text
OPENAI_API_KEY=your_openai_api_key_here
SEC_USER_AGENT=financial-research-agent your_email@example.com
```

Do not commit `.env`.

The SEC requests use a descriptive User-Agent as required for automated access.

---

## Build the Local RAG Dataset

### 1. Download SEC filings

```bash
python download_filings.py
```

This downloads the latest Microsoft 10-K and 10-Q used by the demo.

### 2. Parse and chunk the filings

```bash
python rag/prepare_documents.py
```

This:

- parses SEC filing HTML
- removes unnecessary HTML and hidden metadata
- extracts readable filing text
- creates overlapping text chunks
- stores source metadata for traceability

### 3. Build the embedding index

```bash
python rag/build_embeddings.py
```

This creates embeddings for the filing chunks and saves a normalized NumPy embedding matrix.

---

## Run the Agent

```bash
python agent.py
```

Or provide a custom research question:

```bash
python agent.py "What does Microsoft say about competition in AI?"
```

---

## Test the MCP Connection

```bash
python test_mcp_connection.py
```

This verifies that the local MCP client can:

- connect to the SEC financial-data MCP server
- discover MCP tools
- retrieve company information
- retrieve structured XBRL financial observations

---

## Tests

Run all deterministic tests:

```bash
python -m pytest tests -q
```

The test suite covers:

- positive and negative growth calculations
- division-by-zero handling
- operating-margin calculations
- annual XBRL period selection
- quarterly XBRL period selection
- exclusion of YTD observations from single-quarter requests
- instant balance-sheet facts
- RAG chunk/index alignment
- embedding normalization

At the current project checkpoint:

```text
11 passed
```

Agent responses themselves are not tested through exact string matching because LLM wording is non-deterministic.

Instead, deterministic components are unit-tested while MCP and agent orchestration are validated through integration and smoke tests.

---

## Design Decisions

### Why SEC EDGAR?

SEC EDGAR provides both:

- unstructured filing documents
- structured XBRL financial data

This allows the project to demonstrate qualitative document retrieval and structured financial analysis using the same primary data source.

### Why Local NumPy Retrieval?

The MVP contains only a few hundred filing chunks.

Using a hosted vector database would add unnecessary infrastructure for this scale.

The project therefore uses:

```text
OpenAI embeddings
+
normalized NumPy vectors
+
cosine similarity
```

For a production-scale corpus, the retrieval layer could be replaced with a persistent vector database or managed retrieval service.

### Why Separate RAG and XBRL?

Narrative questions and numerical questions have different optimal data sources.

```text
Management explanation / risk / strategy
→ filing RAG

Reported financial values
→ SEC XBRL through MCP

Derived arithmetic
→ deterministic Python functions
```

This reduces dependence on the LLM for tasks that can be handled more reliably by structured data or deterministic code.

### Why MCP?

The SEC structured-data connector is implemented as a separate MCP server rather than being embedded directly inside the agent.

This demonstrates separation between:

- agent reasoning
- application-owned functions
- external data/tool interfaces

It also makes the financial-data layer easier to replace or extend independently.

---

## Limitations

This is a portfolio MVP rather than a production financial research platform.

Current limitations include:

- the demo workflow is centered on Microsoft
- only a small set of XBRL metrics is mapped
- filing parsing uses simple HTML-to-text preprocessing
- retrieval uses basic embedding similarity without reranking
- no real-time or intraday market data is available
- no valuation model or investment recommendation engine is included
- no multi-company retrieval index is maintained
- XBRL concepts can vary across issuers
- LLM synthesis can still produce interpretation errors even when source retrieval is correct
- source references identify filing chunks rather than exact rendered filing page numbers

Financial data returned by the agent should therefore be independently verified before use in real investment decisions.

---

## Future Improvements

Potential extensions include:

- generalized multi-company ingestion
- issuer-specific XBRL concept mapping
- hybrid keyword + semantic retrieval
- reranking
- richer citation metadata
- market-data integration
- automated RAG evaluation
- structured agent output
- persistent vector storage
- web UI
- deployment and observability

These are intentionally excluded from the MVP to keep the project focused on the core architecture.

---

## Tech Stack

- Python
- OpenAI Agents SDK
- OpenAI Embeddings
- Model Context Protocol (MCP)
- SEC EDGAR APIs
- SEC XBRL APIs
- BeautifulSoup
- NumPy
- Requests
- pytest

---

## Disclaimer

This project is for educational and portfolio purposes only.

It is not investment advice, and the generated output should not be treated as a substitute for independent financial research or verification.