"""
ingest/sec_edgar.py
Pull Apple financials from SEC EDGAR — no API key required.
Stores structured data in SQLite + raw text chunks in ChromaDB for RAG.
Run: python -m ingest.sec_edgar
"""
from __future__ import annotations
import os, re, time, json, hashlib
from datetime import date, datetime
from typing import Optional
import requests
from bs4 import BeautifulSoup
from rich.console import Console
from dotenv import load_dotenv

load_dotenv()
console = Console()

TICKER      = os.getenv("TICKER", "AAPL")
CIK         = "0000320193"          # Apple's EDGAR CIK — static
HEADERS     = {"User-Agent": "aapl-autopilot research@example.com"}  # EDGAR requires this
DB_PATH     = os.getenv("DB_PATH", "data/aapl.db")
CHROMA_PATH = os.getenv("CHROMA_PATH", "data/chroma")
CHUNK_SIZE  = 800                   # chars per RAG chunk


# ── helpers ─────────────────────────────────────────────────

def _get(url: str, delay: float = 0.5) -> requests.Response:
    """Polite GET with rate-limit delay (EDGAR fair-use)."""
    time.sleep(delay)
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r


def _chunk_text(text: str, size: int = CHUNK_SIZE) -> list[str]:
    """Split text into overlapping chunks for RAG."""
    words = text.split()
    chunks, i = [], 0
    while i < len(words):
        chunk = " ".join(words[i:i+size])
        chunks.append(chunk)
        i += size - 80          # 80-word overlap
    return [c for c in chunks if len(c.strip()) > 100]


def _make_chroma_id(ticker: str, filing_type: str, period: str, idx: int) -> str:
    raw = f"{ticker}-{filing_type}-{period}-{idx}"
    return hashlib.md5(raw.encode()).hexdigest()


# ── EDGAR fetch ──────────────────────────────────────────────

def fetch_filing_list(form_type: str = "10-K", count: int = 5) -> list[dict]:
    """Return list of recent filings metadata from EDGAR full-text search API."""
    url = (
        f"https://efts.sec.gov/LATEST/search-index?q=%22{CIK}%22"
        f"&dateRange=custom&startdt=2019-01-01"
        f"&forms={form_type}&hits.hits._source=period_of_report,file_date,accession_no"
    )
    # Use the submissions endpoint instead — more reliable
    url = f"https://data.sec.gov/submissions/CIK{CIK}.json"
    data = _get(url).json()

    filings = []
    recent = data.get("filings", {}).get("recent", {})
    forms       = recent.get("form", [])
    dates       = recent.get("filingDate", [])
    accessions  = recent.get("accessionNumber", [])
    periods     = recent.get("reportDate", [])

    for i, form in enumerate(forms):
        if form == form_type and len(filings) < count:
            filings.append({
                "form_type":  form,
                "filing_date": dates[i],
                "accession":  accessions[i].replace("-", ""),
                "period_end": periods[i],
            })
    console.log(f"[edgar] found {len(filings)} {form_type} filings")
    return filings


def fetch_filing_text(accession: str) -> dict[str, str]:
    """
    Download the primary document for a filing and extract key sections.
    Returns dict of section_name → text.
    """
    acc_fmt = f"{accession[:10]}/{accession[10:12]}/{accession[12:]}"
    index_url = f"https://www.sec.gov/Archives/edgar/data/{CIK.lstrip('0')}/{accession}/{accession}-index.htm"

    # Get filing index to find the primary document
    try:
        idx_resp = _get(index_url)
        soup = BeautifulSoup(idx_resp.text, "lxml")
        # find the .htm document link
        doc_link = None
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if href.endswith(".htm") and "index" not in href.lower():
                doc_link = f"https://www.sec.gov{href}"
                break
        if not doc_link:
            return {}
    except Exception as e:
        console.log(f"[edgar] index fetch failed: {e}")
        return {}

    try:
        doc_resp = _get(doc_link, delay=1.0)
        soup = BeautifulSoup(doc_resp.text, "lxml")
        full_text = soup.get_text(separator=" ", strip=True)
    except Exception as e:
        console.log(f"[edgar] doc fetch failed: {e}")
        return {}

    # Extract key sections by keyword proximity
    sections = {}
    section_markers = {
        "MD&A": ["management.*discussion", "results of operations"],
        "Risk Factors": ["risk factors"],
        "Business": ["item 1\\.", "our business", "overview"],
        "Liquidity": ["liquidity and capital resources"],
        "Segment": ["segment information", "reportable segment"],
    }

    for sec_name, patterns in section_markers.items():
        for pat in patterns:
            match = re.search(pat, full_text, re.IGNORECASE)
            if match:
                start = match.start()
                excerpt = full_text[start:start + 8000]
                sections[sec_name] = excerpt
                break

    if not sections:
        # fallback: store first 12k chars as "General"
        sections["General"] = full_text[:12000]

    return sections


# ── parse financials from yfinance (backup for EDGAR numbers) ─

def ingest_financials_to_db(filing: dict):
    """Store filing metadata — actual numbers come from yfinance ingester."""
    from db import Session, FilingChunk, init_db
    init_db()

    period_str = filing.get("period_end", "")
    try:
        period_date = date.fromisoformat(period_str) if period_str else date.today()
    except ValueError:
        period_date = date.today()

    sections = fetch_filing_text(filing["accession"])
    if not sections:
        console.log(f"[edgar] no text extracted for {filing['accession']}")
        return 0

    chunks_saved = 0
    with Session() as session:
        for sec_name, text in sections.items():
            chunks = _chunk_text(text)
            for idx, chunk in enumerate(chunks):
                chroma_id = _make_chroma_id(TICKER, filing["form_type"], period_str, idx)
                # check idempotency
                exists = session.query(FilingChunk).filter_by(chroma_id=chroma_id).first()
                if exists:
                    continue
                obj = FilingChunk(
                    ticker      = TICKER,
                    filing_type = filing["form_type"],
                    period_end  = period_date,
                    section     = sec_name,
                    chunk_text  = chunk,
                    chroma_id   = chroma_id,
                )
                session.add(obj)
                chunks_saved += 1
        session.commit()

    console.log(f"[edgar] saved {chunks_saved} chunks for {filing['form_type']} {period_str}")
    return chunks_saved


def build_chroma_index():
    """Push all FilingChunk rows into ChromaDB for RAG."""
    try:
        import chromadb
    except ImportError:
        console.log("[chroma] chromadb not installed — skipping vector index")
        return

    from db import Session, FilingChunk
    client = chromadb.PersistentClient(path=CHROMA_PATH)
    collection = client.get_or_create_collection("aapl_filings")

    with Session() as session:
        chunks = session.query(FilingChunk).filter_by(ticker=TICKER).all()
        if not chunks:
            console.log("[chroma] no chunks to index")
            return

        ids, docs, metas = [], [], []
        for c in chunks:
            ids.append(c.chroma_id)
            docs.append(c.chunk_text)
            metas.append({
                "filing_type": c.filing_type,
                "section":     c.section,
                "period_end":  str(c.period_end),
            })

        # upsert in batches of 100
        for i in range(0, len(ids), 100):
            collection.upsert(
                ids       = ids[i:i+100],
                documents = docs[i:i+100],
                metadatas = metas[i:i+100],
            )

    console.log(f"[chroma] indexed {len(ids)} chunks → {CHROMA_PATH}")


# ── main ─────────────────────────────────────────────────────

def run():
    console.rule("[bold blue]SEC EDGAR ingestion — Apple (AAPL)")

    total_chunks = 0
    for form in ["10-K", "10-Q"]:
        filings = fetch_filing_list(form_type=form, count=5 if form == "10-K" else 8)
        for filing in filings:
            console.log(f"  → processing {form} period={filing['period_end']}")
            n = ingest_financials_to_db(filing)
            total_chunks += n

    console.log(f"[edgar] total chunks saved: {total_chunks}")
    console.log("[chroma] building vector index...")
    build_chroma_index()
    console.rule("[green]EDGAR ingestion complete")


if __name__ == "__main__":
    run()
