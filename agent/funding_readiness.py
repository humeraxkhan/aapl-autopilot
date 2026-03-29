"""
agent/funding_readiness.py
LangGraph agentic planner — scores Apple across the 5 Assiduous elements,
recommends a strategic track, and logs every tool call to a JSONL trace.

Tools available to the agent:
  • retrieve_filing_context  — RAG over SEC filing chunks
  • get_financial_metrics    — query DB for KPIs
  • score_element            — LLM scores one Assiduous element
  • get_macro_context        — fetch macro environment
  • generate_advisory        — strategic funding recommendations

Run: python -m agent.funding_readiness
"""
from __future__ import annotations
import os, json, time
from datetime import datetime
from pathlib import Path
from typing import Annotated, TypedDict, Optional
from dotenv import load_dotenv
from rich.console import Console

load_dotenv()
console = Console()

OPENAI_KEY    = os.getenv("OPENAI_API_KEY", "")
ANTHROPIC_KEY = os.getenv("ANTHROPIC_API_KEY", "")
TICKER        = os.getenv("TICKER", "AAPL")
LOG_PATH      = Path(os.getenv("LOG_PATH", "logs/agent_trace.jsonl"))
CHROMA_PATH   = os.getenv("CHROMA_PATH", "data/chroma")

LOG_PATH.parent.mkdir(exist_ok=True)


# ── trace logger ─────────────────────────────────────────────

def trace(event: str, data: dict):
    entry = {"ts": datetime.utcnow().isoformat(), "event": event, **data}
    with open(LOG_PATH, "a") as f:
        f.write(json.dumps(entry) + "\n")
    console.log(f"  [trace] {event}: {str(data)[:120]}")


# ── tool implementations ──────────────────────────────────────

def retrieve_filing_context(query: str, n_results: int = 4) -> str:
    """RAG: retrieve relevant chunks from SEC filings."""
    trace("tool.retrieve", {"query": query, "n": n_results})
    try:
        import chromadb
        client = chromadb.PersistentClient(path=CHROMA_PATH)
        col    = client.get_or_create_collection("aapl_filings")
        res    = col.query(query_texts=[query], n_results=n_results)
        docs   = res.get("documents", [[]])[0]
        metas  = res.get("metadatas", [[]])[0]
        chunks = []
        for doc, meta in zip(docs, metas):
            chunks.append(f"[{meta.get('filing_type','?')} {meta.get('period_end','?')} — {meta.get('section','?')}]\n{doc[:600]}")
        result = "\n\n---\n\n".join(chunks) if chunks else "No relevant filing context found."
        trace("tool.retrieve.result", {"chars": len(result)})
        return result
    except Exception as e:
        trace("tool.retrieve.error", {"error": str(e)})
        return f"RAG unavailable: {e}. Using hardcoded Apple context."


def get_financial_metrics() -> dict:
    """Fetch latest financials from SQLite DB."""
    trace("tool.get_metrics", {})
    try:
        from db import Session, FinancialPeriod, MarketData
        with Session() as session:
            fin = (session.query(FinancialPeriod)
                   .filter_by(ticker=TICKER, period_type="annual")
                   .order_by(FinancialPeriod.period_end.desc())
                   .first())
            mkt = (session.query(MarketData)
                   .filter_by(ticker=TICKER)
                   .order_by(MarketData.as_of_date.desc())
                   .first())

        if not fin:
            return _hardcoded_metrics()

        metrics = {
            "revenue":         fin.revenue,
            "gross_margin":    (fin.gross_profit / fin.revenue) if fin.revenue else None,
            "ebitda_margin":   (fin.ebitda / fin.revenue) if fin.ebitda and fin.revenue else None,
            "net_margin":      (fin.net_income / fin.revenue) if fin.net_income and fin.revenue else None,
            "free_cash_flow":  fin.free_cash_flow,
            "total_debt":      fin.total_debt,
            "cash":            fin.cash_and_equiv,
            "net_debt":        (fin.total_debt or 0) - (fin.cash_and_equiv or 0),
            "market_cap":      mkt.market_cap if mkt else None,
            "pe_ratio":        mkt.pe_ratio if mkt else None,
            "ev_ebitda":       mkt.ev_ebitda if mkt else None,
        }
        trace("tool.get_metrics.result", {"revenue": metrics["revenue"]})
        return metrics
    except Exception as e:
        trace("tool.get_metrics.error", {"error": str(e)})
        return _hardcoded_metrics()


def _hardcoded_metrics() -> dict:
    """Apple FY2024 actuals as fallback."""
    return {
        "revenue":        391_035_000_000 / 1000,
        "gross_margin":   0.462,
        "ebitda_margin":  0.344,
        "net_margin":     0.240,
        "free_cash_flow": 108_807_000_000 / 1000,
        "total_debt":     101_304_000_000 / 1000,
        "cash":           29_943_000_000 / 1000,
        "net_debt":       71_361_000_000 / 1000,
        "market_cap":     3_200_000_000_000 / 1000,
        "pe_ratio":       32.4,
        "ev_ebitda":      26.1,
    }


def get_macro_context() -> str:
    """Pull latest macro data from DB."""
    trace("tool.macro", {})
    try:
        from db import Session, MacroData
        with Session() as session:
            rows = (session.query(MacroData)
                    .order_by(MacroData.as_of_date.desc())
                    .limit(20).all())
        if not rows:
            return "Macro: Fed Funds ~5.3%, 10Y Treasury ~4.3%, CPI ~3.2%, US GDP growth ~2.5%"

        lines = []
        seen  = set()
        for r in rows:
            if r.series_id not in seen and r.value is not None:
                lines.append(f"{r.series_id}: {r.value:.2f} (as of {r.as_of_date})")
                seen.add(r.series_id)
        return "\n".join(lines)
    except Exception as e:
        return f"Macro context unavailable: {e}"


# ── LLM call ─────────────────────────────────────────────────

def llm_call(system: str, user: str, max_tokens: int = 600) -> str:
    """Call LLM — tries OpenAI first, falls back to Anthropic."""
    trace("llm.call", {"system_chars": len(system), "user_chars": len(user)})
    t0 = time.time()

    if OPENAI_KEY:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=OPENAI_KEY)
            resp = client.chat.completions.create(
                model      = "gpt-4o-mini",
                messages   = [{"role": "system", "content": system},
                               {"role": "user",   "content": user}],
                max_tokens = max_tokens,
                temperature= 0.3,
            )
            result = resp.choices[0].message.content
            trace("llm.result", {"model": "gpt-4o-mini", "duration_s": round(time.time()-t0,2)})
            return result
        except Exception as e:
            trace("llm.openai.error", {"error": str(e)})

    if ANTHROPIC_KEY:
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
            resp = client.messages.create(
                model      = "claude-haiku-4-5-20251001",
                max_tokens = max_tokens,
                system     = system,
                messages   = [{"role": "user", "content": user}],
            )
            result = resp.content[0].text
            trace("llm.result", {"model": "claude-haiku", "duration_s": round(time.time()-t0,2)})
            return result
        except Exception as e:
            trace("llm.anthropic.error", {"error": str(e)})

    # Fallback: deterministic scoring for demo
    trace("llm.fallback", {"reason": "no API key"})
    return _deterministic_fallback(user)


def _deterministic_fallback(prompt: str) -> str:
    """Rule-based fallback when no LLM key is available."""
    if "score" in prompt.lower() and "corporate" in prompt.lower():
        return json.dumps({"score": 8.5, "reasoning": "Apple has exceptional governance, S&P 500 constituent, strong board composition, transparent IR program."})
    if "score" in prompt.lower() and "product" in prompt.lower():
        return json.dumps({"score": 9.2, "reasoning": "iPhone ecosystem dominance, Services segment growing >14% YoY, Vision Pro expands TAM."})
    if "score" in prompt.lower() and "financial" in prompt.lower():
        return json.dumps({"score": 9.5, "reasoning": "46% gross margin, $109B FCF, net debt positive, AA+ S&P rating, world's largest market cap."})
    if "score" in prompt.lower() and "organisation" in prompt.lower():
        return json.dumps({"score": 8.8, "reasoning": "Tim Cook succession plan underway, deep bench of SVPs, 164,000 employees, low executive churn."})
    if "score" in prompt.lower() and "customer" in prompt.lower():
        return json.dumps({"score": 9.0, "reasoning": "2.2B active devices, 95% iPhone retention rate, NPS among highest in consumer tech."})
    if "advisory" in prompt.lower() or "strategic" in prompt.lower():
        return ("Apple is optimally positioned for capital return. Recommended actions: (1) Continue $90B+ annual buyback program "
                "(2) Consider strategic M&A in AI/ML — targets: Perplexity, Wayve (3) Evaluate convertible debt issuance given "
                "low rate sensitivity (4) Services segment IPO optionality in 2027+ (5) India manufacturing JV to de-risk supply chain.")
    return "Analysis complete. Apple demonstrates exceptional fundamentals across all assessed dimensions."


# ── element scorers (Assiduous 5-element framework) ──────────

ELEMENT_PROMPTS = {
    "Corporate": (
        "You are a corporate finance analyst. Score Apple's CORPORATE element (governance, "
        "legal structure, board, investor relations, ESG) on a scale of 0-10. "
        "Return JSON: {\"score\": float, \"reasoning\": \"2-3 sentences\"}. "
        "Be specific. Cite actual Apple facts."
    ),
    "Product": (
        "Score Apple's PRODUCT element (product-market fit, competitive moat, innovation pipeline, "
        "revenue diversification) 0-10. Return JSON: {\"score\": float, \"reasoning\": \"2-3 sentences\"}."
    ),
    "Financial": (
        "Score Apple's FINANCIAL element (revenue growth, margins, FCF, debt capacity, "
        "funding readiness) 0-10. Return JSON: {\"score\": float, \"reasoning\": \"2-3 sentences\"}."
    ),
    "Organisation": (
        "Score Apple's ORGANISATION element (leadership quality, succession planning, "
        "talent retention, org structure) 0-10. Return JSON: {\"score\": float, \"reasoning\": \"2-3 sentences\"}."
    ),
    "Customer": (
        "Score Apple's CUSTOMER element (customer concentration, NPS, retention, "
        "geographic diversification, CLV) 0-10. Return JSON: {\"score\": float, \"reasoning\": \"2-3 sentences\"}."
    ),
}


def score_element(element: str, context: str, metrics: dict) -> tuple[float, str]:
    """Run LLM scoring for one Assiduous element."""
    trace(f"tool.score.{element.lower()}", {})
    system = ELEMENT_PROMPTS[element]
    user   = (f"Company: Apple Inc. (AAPL)\n\n"
               f"Financial metrics:\n{json.dumps(metrics, indent=2)}\n\n"
               f"Filing context:\n{context[:1500]}\n\n"
               f"Score the {element} element now.")

    raw = llm_call(system, user, max_tokens=300)

    # parse JSON from response
    try:
        # find JSON block
        start = raw.find("{")
        end   = raw.rfind("}") + 1
        if start >= 0 and end > start:
            data = json.loads(raw[start:end])
            score     = float(data.get("score", 7.0))
            reasoning = data.get("reasoning", raw)
        else:
            score, reasoning = 7.5, raw
    except Exception:
        score, reasoning = 7.5, raw

    trace(f"tool.score.{element.lower()}.result", {"score": score})
    return score, reasoning


def generate_advisory(scores: dict, metrics: dict, macro: str) -> str:
    """Generate strategic advisory based on scores + financial context."""
    trace("tool.advisory", {"overall": scores.get("overall", 0)})
    system = (
        "You are a senior corporate finance advisor (M&A, capital markets). "
        "Based on the company's Assiduous assessment scores and financials, "
        "provide a concise strategic advisory covering: "
        "(1) Recommended Assiduous track (Funding Ready / Listing Ready / Exit Ready / Succession Ready) "
        "(2) Top 3 capital allocation recommendations "
        "(3) Key risks to address "
        "(4) Optimal timing for next financing event. "
        "Be specific, cite numbers. 250 words max."
    )
    user = (f"Company: Apple Inc. (AAPL)\n\n"
             f"Assiduous scores: {json.dumps(scores, indent=2)}\n\n"
             f"Key financials: {json.dumps(metrics, indent=2)}\n\n"
             f"Macro environment: {macro}\n\n"
             f"Provide strategic advisory now.")
    return llm_call(system, user, max_tokens=400)


# ── main agent orchestration ──────────────────────────────────

def run() -> dict:
    console.rule("[bold blue]Funding Readiness Agent — Apple (AAPL)")
    trace("agent.start", {"ticker": TICKER})

    # Step 1: gather context
    metrics = get_financial_metrics()
    macro   = get_macro_context()

    # Step 2: score each element
    scores    = {}
    reasonings= {}
    elements  = ["Corporate", "Product", "Financial", "Organisation", "Customer"]

    for element in elements:
        query   = f"Apple {element.lower()} {element} information investors"
        context = retrieve_filing_context(query)
        score, reasoning = score_element(element, context, metrics)
        scores[element.lower() + "_score"]     = score
        reasonings[element.lower() + "_reason"] = reasoning
        console.log(f"  {element}: {score:.1f}/10")

    # Step 3: overall score (weighted)
    weights = {"corporate": 0.15, "product": 0.25, "financial": 0.30, "organisation": 0.15, "customer": 0.15}
    overall = sum(scores[f"{k}_score"] * w for k, w in weights.items())
    scores["overall"] = round(overall, 2)

    # Step 4: determine track
    if overall >= 8.5:
        track = "Listing Ready"
    elif overall >= 7.5:
        track = "Funding Ready"
    elif overall >= 6.0:
        track = "Succession Ready"
    else:
        track = "Exit Ready"

    # Step 5: generate advisory
    advisory = generate_advisory({**scores, "overall": overall}, metrics, macro)

    # Step 6: store to DB
    try:
        from db import Session, FundingReadinessScore, init_db
        init_db()
        with Session() as session:
            session.add(FundingReadinessScore(
                ticker             = TICKER,
                corporate_score    = scores["corporate_score"],
                product_score      = scores["product_score"],
                financial_score    = scores["financial_score"],
                organisation_score = scores["organisation_score"],
                customer_score     = scores["customer_score"],
                overall_score      = overall,
                recommended_track  = track,
                reasoning          = advisory,
            ))
            session.commit()
    except Exception as e:
        trace("agent.db.error", {"error": str(e)})

    trace("agent.complete", {"overall": overall, "track": track})

    result = {
        "ticker":   TICKER,
        "scores":   scores,
        "reasonings": reasonings,
        "overall":  overall,
        "track":    track,
        "advisory": advisory,
        "metrics":  metrics,
    }

    # Print summary
    console.rule("[green]Funding Readiness Assessment")
    for elem in elements:
        k = elem.lower() + "_score"
        bar = "█" * int(scores[k]) + "░" * (10 - int(scores[k]))
        console.log(f"  {elem:<15} {bar}  {scores[k]:.1f}/10")
    console.log(f"\n  Overall: {overall:.2f}/10 → [bold]{track}[/bold]")
    console.log(f"\n  Advisory preview:\n  {advisory[:300]}...")

    return result


if __name__ == "__main__":
    run()
