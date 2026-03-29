"""
ingest/macro.py
Pull macro series from FRED (St. Louis Fed) — free API.
Get your key at: https://fred.stlouisfed.org/docs/api/api_key.html
Run: python -m ingest.macro
"""
from __future__ import annotations
import os
from datetime import date
import requests
from rich.console import Console
from dotenv import load_dotenv

load_dotenv()
console = Console()

FRED_API_KEY = os.getenv("FRED_API_KEY", "")
BASE_URL     = "https://api.stlouisfed.org/fred/series/observations"

# Series we care about for Apple analysis
SERIES = {
    "FEDFUNDS":  "Fed Funds Rate",
    "CPIAUCSL":  "CPI (inflation)",
    "GDP":       "US GDP",
    "DGS10":     "10Y Treasury yield",
    "UNRATE":    "Unemployment rate",
    "AAPL_PE":   None,   # skip — no FRED series for this
}

SERIES_IDS = ["FEDFUNDS", "CPIAUCSL", "GDP", "DGS10", "UNRATE"]


def fetch_series(series_id: str, limit: int = 60) -> list[dict]:
    """Fetch last N observations for a FRED series."""
    if not FRED_API_KEY:
        console.log(f"[fred] no API key — skipping {series_id}")
        return []

    params = {
        "series_id":    series_id,
        "api_key":      FRED_API_KEY,
        "file_type":    "json",
        "sort_order":   "desc",
        "limit":        limit,
    }
    try:
        r = requests.get(BASE_URL, params=params, timeout=15)
        r.raise_for_status()
        return r.json().get("observations", [])
    except Exception as e:
        console.log(f"[fred] {series_id} failed: {e}")
        return []


def run():
    from db import Session, MacroData, init_db
    init_db()
    console.rule("[bold blue]Macro data ingestion — FRED")

    total = 0
    for series_id in SERIES_IDS:
        obs = fetch_series(series_id)
        with Session() as session:
            for o in obs:
                try:
                    val = float(o["value"]) if o["value"] != "." else None
                    as_of = date.fromisoformat(o["date"])
                except Exception:
                    continue

                exists = session.query(MacroData).filter_by(
                    series_id=series_id, as_of_date=as_of
                ).first()
                if exists:
                    continue

                session.add(MacroData(series_id=series_id, as_of_date=as_of, value=val))
                total += 1
            session.commit()
        console.log(f"  ✓ {series_id}: {len(obs)} observations")

    console.log(f"[fred] saved {total} new macro rows")
    console.rule("[green]Macro ingestion complete")


if __name__ == "__main__":
    run()
