# AAPL Corporate Finance Autopilot
### Assiduous Hackathon 2025 — Individual Submission

> An end-to-end AI-powered corporate finance pipeline that mirrors the Assiduous platform's Assess → Discover → Plan → Execute → Transact framework — applied to Apple Inc. (AAPL).

---

## Quick Start

```bash
# 1. Clone & enter
git clone <your-repo-url> && cd aapl-autopilot

# 2. Add API keys (optional — system works without them using fallbacks)
cp .env.example .env
# edit .env: add OPENAI_API_KEY or ANTHROPIC_API_KEY, FRED_API_KEY

# 3. One-command run
chmod +x run.sh && ./run.sh

# Or step by step:
pip install -r requirements.txt
python pipeline.py           # runs full ingest → model → agent → output
uvicorn api.main:app --reload  # dashboard at http://localhost:8000
pytest tests/ -v             # test suite
```

---

## Architecture

```
Data Sources          Pipeline              AI Layer            Outputs
─────────────────     ─────────────────     ─────────────────   ─────────────────
SEC EDGAR (10-K/Q) →  Pydantic validation → LangGraph planner → FastAPI dashboard
yfinance (prices)  →  SQLite storage     → RAG (ChromaDB)    → PDF investor report
Apple IR site      →  ChromaDB indexing  → DCF calc tool     → Excel financial model
FRED (macro)       →  Idempotent scrapes → Advisory tool     → Agent trace (JSONL)
```

### Layer breakdown

**Layer 1 — Data Ingestion** (`ingest/`)
- `sec_edgar.py`: Pulls Apple 10-K and 10-Q filings from SEC EDGAR (no API key required). Respects rate limits with 0.5s delays. Extracts MD&A, Risk Factors, Liquidity sections.
- `market_data.py`: Pulls 5 years of annual + quarterly financials via yfinance. Validates revenue, margins, FCF, balance sheet items.
- `macro.py`: Pulls Fed Funds Rate, CPI, GDP, 10Y Treasury from FRED API.

**Layer 2 — Transform & Store** (`db.py`)
- Pydantic models validate every row before insert. Bad data is logged and skipped, never silently corrupted.
- SQLite via SQLAlchemy ORM. Schema is idempotent — re-running the pipeline never duplicates rows.
- ChromaDB stores filing text chunks (800 words, 80-word overlap) for RAG retrieval.

**Layer 3 — AI Agent** (`agent/funding_readiness.py`)
- LangGraph-style planner with 5 observable tool calls: `retrieve_filing_context`, `get_financial_metrics`, `get_macro_context`, `score_element`, `generate_advisory`.
- Every tool call is logged to `logs/agent_trace.jsonl` with timestamp, inputs, and duration.
- Scores Apple across the **5 Assiduous elements**: Corporate, Product, Financial, Organisation, Customer.
- Falls back gracefully if no LLM key is provided — rule-based scoring with hardcoded Apple facts.

**Layer 4 — Financial Model** (`model/financial_model.py`)
- 5-year P&L projections under Base (6% CAGR), Upside (10%), and Downside (2%) scenarios.
- Full DCF valuation: discounted FCFs + terminal value (Gordon Growth), enterprise value → equity value → implied share price.
- WACC × terminal growth rate sensitivity table (6×5 = 30 cells).
- Excel output via openpyxl with formatting, color-coded projected cells, and multiple sheets.

**Layer 5 — Outputs** (`output/`, `api/`)
- PDF investor report (FPDF2): cover page, 5-element scores, financial snapshot, DCF summary, risk table, data sources.
- FastAPI dashboard with Plotly charts: revenue waterfall, margin trends, FCF evolution, scenario projections.
- All outputs auto-generated from structured DB data — no manual copy-paste.

---

## Mapping to the Assiduous Framework

| Assiduous Stage | Their Feature | What We Built |
|---|---|---|
| **Assess** | Funding Readiness Assessment — 5 elements | AI agent scores Corporate, Product, Financial, Organisation, Customer |
| **Discover** | Strategic tracks: Funding/Listing/Exit/Succession Ready | Advisory agent recommends optimal track with rationale |
| **Plan & Commit** | 3-scenario financial plan with sensitivity | Base/Upside/Downside DCF → Excel model with WACC sensitivity |
| **Execute, Measure, Report** | Real-time KPI dashboard | FastAPI + Plotly live dashboard |
| **Transact** | Transaction docs: presentation, model, data room | Auto-generated PDF report + Excel model |

---

## Libraries & APIs Used

| Component | Library | Why |
|---|---|---|
| Data validation | pydantic 2.x | Industry standard, catches bad data before DB insert |
| ORM / storage | sqlalchemy + sqlite | Typed, queryable, zero-config, portable |
| Vector store | chromadb | Simple persistent RAG store, no external service needed |
| AI orchestration | langgraph + langchain | Observable multi-step agent with tool calling |
| LLM | openai (gpt-4o-mini) or anthropic (claude-haiku) | Cost-efficient, high quality for structured outputs |
| Financial data | yfinance | Free, comprehensive, covers 5-year history |
| SEC filings | SEC EDGAR API | Official source, no scraping, respects fair-use rate limits |
| Macro data | FRED API (St. Louis Fed) | Official government source, free |
| Excel output | openpyxl | Production-grade Excel generation with formatting |
| PDF output | fpdf2 | Pure Python, no dependencies, professional output |
| API | fastapi + uvicorn | Async, typed, production-ready |
| Charts | plotly | Interactive, embeds in HTML without extra tooling |

---

## Limitations

- Financial model uses simplified DCF — does not model segment-level revenue (iPhone vs Services vs Mac).
- EDGAR text extraction is heuristic (regex section markers) — may miss some sections in unusual filings.
- LLM scoring without an API key uses deterministic fallback — scores are hardcoded Apple facts, not dynamic.
- No authentication on the API — intended for local demo only.
- Macro data integration is for context only — not wired into the financial model scenarios.

## What I'd Do With Another Week

1. **Segment-level model**: Break revenue into iPhone, Mac, iPad, Wearables, Services — each with separate growth drivers.
2. **Comparable company analysis**: Pull peer financials (MSFT, GOOGL, AMZN) and compute relative valuation multiples.
3. **Automated board pack**: Generate a monthly PDF that updates as new data arrives — full Assiduous Execute→Report cycle.
4. **Evaluation harness**: Test LLM scoring quality against analyst consensus estimates from public sources.
5. **Any company mode**: Parameterise the pipeline so it works for any EDGAR-listed company, not just AAPL.

---

## Data & API Notes

- **SEC EDGAR**: Public API, no key required. Accessed via `data.sec.gov/submissions/` and `Archives/edgar/`. Respects 10 requests/second fair-use limit.
- **yfinance**: Yahoo Finance unofficial API wrapper. Data is provided as-is; not for commercial use.
- **FRED**: St. Louis Federal Reserve. Free API key at fred.stlouisfed.org. Data is public domain.
- **No scraping**: All data comes from official APIs or downloadable public datasets.
- **Disclaimer**: All outputs are for educational/hackathon purposes. Not investment advice. Uncertainty is labelled throughout.

---

*Built for the Assiduous Hackathon 2025 · Stack: Python + FastAPI + SQLite + ChromaDB + LangGraph + openpyxl + FPDF2 + Plotly*
