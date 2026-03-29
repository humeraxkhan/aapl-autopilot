"""
pipeline.py — master pipeline runner
Runs: ingest → validate → store → index
Every step is logged to logs/pipeline.jsonl for traceability.
Run: python pipeline.py
"""
from __future__ import annotations
import json, time, traceback
from datetime import datetime
from pathlib import Path
from rich.console import Console

console = Console()
LOG_FILE = Path("logs/pipeline.jsonl")


def log_step(step: str, status: str, detail: str = "", duration_s: float = 0.0):
    LOG_FILE.parent.mkdir(exist_ok=True)
    entry = {
        "ts":         datetime.utcnow().isoformat(),
        "step":       step,
        "status":     status,
        "detail":     detail,
        "duration_s": round(duration_s, 2),
    }
    with open(LOG_FILE, "a") as f:
        f.write(json.dumps(entry) + "\n")
    icon = "✓" if status == "ok" else "✗"
    console.log(f"  [{icon}] {step}: {detail} ({duration_s:.1f}s)")


def run_step(name: str, fn):
    console.rule(f"[bold]{name}")
    t0 = time.time()
    try:
        fn()
        log_step(name, "ok", "completed", time.time() - t0)
    except Exception as e:
        tb = traceback.format_exc()
        log_step(name, "error", str(e), time.time() - t0)
        console.print_exception()
        console.log(f"[yellow]⚠ {name} failed — continuing pipeline")


def main():
    console.rule("[bold magenta]AAPL Autopilot — Full Pipeline")
    start = time.time()

    # Step 1: init DB
    run_step("db.init", lambda: __import__("db").init_db())

    # Step 2: market data (fast, no rate limits)
    from ingest.market_data import run as run_market
    run_step("ingest.market_data", run_market)

    # Step 3: macro data
    from ingest.macro import run as run_macro
    run_step("ingest.macro", run_macro)

    # Step 4: SEC EDGAR (slow — be patient)
    from ingest.sec_edgar import run as run_edgar
    run_step("ingest.sec_edgar", run_edgar)

    # Step 5: financial model
    from model.financial_model import run as run_model
    run_step("model.financial_model", run_model)

    # Step 6: AI scoring
    from agent.funding_readiness import run as run_scoring
    run_step("agent.funding_readiness", run_scoring)

    # Step 7: generate outputs
    from output.report import run as run_report
    run_step("output.report", run_report)

    total = time.time() - start
    console.rule(f"[bold green]Pipeline complete in {total:.1f}s")
    console.log(f"Trace log → {LOG_FILE}")


if __name__ == "__main__":
    main()
