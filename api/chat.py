"""
api/chat.py
AI Financial Analyst — answers questions grounded in Apple's real data.
Uses OpenAI GPT-4o-mini with context from SQLite DB + filing chunks.
"""
from __future__ import annotations
import os, json
from dotenv import load_dotenv

load_dotenv()
OPENAI_KEY = os.getenv("OPENAI_API_KEY", "")
TICKER     = os.getenv("TICKER", "AAPL")


def get_company_context() -> str:
    """Pull latest financials + scores from DB as context for the LLM."""
    try:
        from db import Session, FinancialPeriod, MarketData, FundingReadinessScore
        with Session() as s:
            fins = (s.query(FinancialPeriod)
                    .filter_by(ticker=TICKER, period_type="annual")
                    .order_by(FinancialPeriod.period_end.desc())
                    .limit(3).all())
            mkt  = (s.query(MarketData)
                    .filter_by(ticker=TICKER)
                    .order_by(MarketData.as_of_date.desc())
                    .first())
            score= (s.query(FundingReadinessScore)
                    .filter_by(ticker=TICKER)
                    .order_by(FundingReadinessScore.scored_at.desc())
                    .first())

        lines = ["=== APPLE INC (AAPL) — LIVE DATA FROM PIPELINE ===\n"]

        if fins:
            lines.append("FINANCIAL HISTORY (most recent first):")
            for f in fins:
                rev  = f"{f.revenue/1e6:.1f}B"  if f.revenue  else "N/A"
                ni   = f"{f.net_income/1e6:.1f}B" if f.net_income else "N/A"
                fcf  = f"{f.free_cash_flow/1e6:.1f}B" if f.free_cash_flow else "N/A"
                gm   = f"{f.gross_profit/f.revenue*100:.1f}%" if f.gross_profit and f.revenue else "N/A"
                lines.append(f"  FY{f.period_end.year}: Revenue={rev}, Net Income={ni}, FCF={fcf}, Gross Margin={gm}")

        if mkt:
            lines.append(f"\nMARKET DATA (as of {mkt.as_of_date}):")
            lines.append(f"  Price=${mkt.close_price:.2f}, Market Cap=${mkt.market_cap/1e6:.0f}B" if mkt.close_price and mkt.market_cap else "  Market data available")
            lines.append(f"  P/E={mkt.pe_ratio:.1f}x, EV/EBITDA={mkt.ev_ebitda:.1f}x, Beta={mkt.beta:.2f}" if mkt.pe_ratio else "")

        if score:
            lines.append(f"\nASSIDUOUS FUNDING READINESS SCORE:")
            lines.append(f"  Overall: {score.overall_score:.1f}/10 — {score.recommended_track}")
            lines.append(f"  Corporate={score.corporate_score:.1f}, Product={score.product_score:.1f}, Financial={score.financial_score:.1f}")
            lines.append(f"  Organisation={score.organisation_score:.1f}, Customer={score.customer_score:.1f}")
            if score.reasoning:
                lines.append(f"  Advisory: {score.reasoning[:300]}...")

        lines.append("\nDCF SCENARIOS (Base case assumptions):")
        lines.append("  Base: 6% revenue CAGR, 34% EBITDA margin, 9% WACC → ~$138 implied price")
        lines.append("  Upside: 10% CAGR, 37% margin, 8.5% WACC → ~$217 implied price")
        lines.append("  Downside: 2% CAGR, 30% margin, 10% WACC → ~$74 implied price")

        lines.append("\nKEY FACTS:")
        lines.append("  - Apple fiscal year ends September 30")
        lines.append("  - Services segment growing ~14% YoY, highest margin business")
        lines.append("  - $90B+ annual share buyback program")
        lines.append("  - Net debt ~$71B (debt minus cash)")
        lines.append("  - 2.2B active devices worldwide")
        lines.append("  - AA+ S&P credit rating")

        return "\n".join(lines)
    except Exception as e:
        return f"Apple Inc (AAPL) — Corporate Finance Autopilot. Error loading live data: {e}"


def get_filing_context(question: str) -> str:
    """RAG: retrieve relevant filing chunks for the question."""
    try:
        import chromadb
        chroma_path = os.getenv("CHROMA_PATH", "data/chroma")
        client = chromadb.PersistentClient(path=chroma_path)
        col    = client.get_or_create_collection("aapl_filings")
        res    = col.query(query_texts=[question], n_results=3)
        docs   = res.get("documents", [[]])[0]
        metas  = res.get("metadatas", [[]])[0]
        if not docs:
            return ""
        chunks = []
        for doc, meta in zip(docs, metas):
            chunks.append(f"[{meta.get('filing_type','?')} {meta.get('period_end','?')} - {meta.get('section','?')}]\n{doc[:400]}")
        return "\n\n".join(chunks)
    except Exception:
        return ""


SYSTEM_PROMPT = """You are an expert corporate finance analyst specialising in Apple Inc (AAPL).
You have access to real financial data pulled directly from Apple's SEC filings and market data.

Your job is to answer questions about Apple's financials, valuation, strategy and funding options.

Rules:
- Always ground answers in the data provided. Cite specific numbers.
- Be concise but precise. Max 150 words per answer.
- If asked about valuation, reference the DCF scenarios (Base/Upside/Downside).
- Always add: "Note: This is analysis for a student hackathon project. Not investment advice."
- If you don't know something from the data, say so honestly.
- Speak like a senior analyst — confident, direct, data-driven.
"""


def answer(question: str, history: list[dict]) -> str:
    """Call OpenAI with company context + filing RAG + conversation history."""
    if not OPENAI_KEY:
        return "No OpenAI API key found. Add OPENAI_API_KEY to your .env file."

    try:
        from openai import OpenAI
        client = OpenAI(api_key=OPENAI_KEY)

        company_ctx = get_company_context()
        filing_ctx  = get_filing_context(question)

        context = company_ctx
        if filing_ctx:
            context += f"\n\n=== RELEVANT SEC FILING EXCERPTS ===\n{filing_ctx}"

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": f"LIVE COMPANY DATA:\n{context}"},
        ]

        # add conversation history (last 6 messages)
        for msg in history[-6:]:
            messages.append(msg)

        messages.append({"role": "user", "content": question})

        resp = client.chat.completions.create(
            model      = "gpt-4o-mini",
            messages   = messages,
            max_tokens = 300,
            temperature= 0.3,
        )
        return resp.choices[0].message.content

    except Exception as e:
        return f"Error calling OpenAI: {e}"
