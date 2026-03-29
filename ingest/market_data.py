"""
ingest/market_data.py
Pull Apple financial statements + market data via yfinance.
Validates with Pydantic, stores in SQLite. Fully idempotent.
Run: python -m ingest.market_data
"""
from __future__ import annotations
import os
from datetime import date, datetime
from typing import Optional
import pandas as pd
from rich.console import Console
from dotenv import load_dotenv

load_dotenv()
console = Console()
TICKER = os.getenv("TICKER", "AAPL")


def _safe_float(val) -> Optional[float]:
    try:
        f = float(val)
        return None if pd.isna(f) else f
    except (TypeError, ValueError):
        return None


def ingest_financials():
    """Pull annual + quarterly income statement, balance sheet, cash flow."""
    import yfinance as yf
    from db import Session, FinancialPeriod, FinancialPeriodIn, init_db

    init_db()
    console.log(f"[yfinance] fetching financials for {TICKER}...")
    stock = yf.Ticker(TICKER)

    for period_type, income, balance, cashflow in [
        ("annual",    stock.financials,         stock.balance_sheet,         stock.cashflow),
        ("quarterly", stock.quarterly_financials, stock.quarterly_balance_sheet, stock.quarterly_cashflow),
    ]:
        if income is None or income.empty:
            console.log(f"[yfinance] no {period_type} income data")
            continue

        for col in income.columns:
            try:
                period_end = col.date() if hasattr(col, "date") else date.fromisoformat(str(col)[:10])
            except Exception:
                continue

            def get(df, *keys):
                for k in keys:
                    try:
                        matches = [i for i in df.index if k.lower() in i.lower()]
                        if matches:
                            return _safe_float(df.loc[matches[0], col])
                    except Exception:
                        pass
                return None

            revenue          = get(income,   "Total Revenue", "Revenue")
            gross_profit     = get(income,   "Gross Profit")
            operating_income = get(income,   "Operating Income", "EBIT")
            net_income       = get(income,   "Net Income")
            eps              = get(income,   "Diluted EPS", "Basic EPS")
            capex            = get(cashflow, "Capital Expenditure", "Purchase Of Property")
            fcf_raw          = get(cashflow, "Free Cash Flow")
            op_cf            = get(cashflow, "Operating Cash Flow", "Cash Flow From Operations")
            free_cash_flow   = fcf_raw or (
                (op_cf or 0) + (capex or 0)  # capex is negative in yfinance
            )
            total_assets     = get(balance,  "Total Assets")
            total_debt       = get(balance,  "Total Debt", "Long Term Debt")
            cash             = get(balance,  "Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments")
            shares           = get(balance,  "Ordinary Shares Number", "Share Issued")

            # EBITDA approximation
            dep = get(cashflow, "Depreciation Amortization Depletion", "Depreciation")
            ebitda = (operating_income or 0) + (dep or 0) if operating_income else None

            try:
                validated = FinancialPeriodIn(
                    ticker          = TICKER,
                    period_end      = period_end,
                    period_type     = period_type,
                    revenue         = revenue,
                    gross_profit    = gross_profit,
                    operating_income= operating_income,
                    net_income      = net_income,
                    ebitda          = ebitda,
                    eps             = eps,
                    free_cash_flow  = free_cash_flow,
                    capex           = capex,
                    total_assets    = total_assets,
                    total_debt      = total_debt,
                    cash_and_equiv  = cash,
                    shares_outstanding = shares,
                )
            except Exception as e:
                console.log(f"[validation] {period_type} {period_end}: {e}")
                continue

            with Session() as session:
                exists = session.query(FinancialPeriod).filter_by(
                    ticker=TICKER, period_end=period_end, period_type=period_type
                ).first()
                if exists:
                    continue
                session.add(FinancialPeriod(**validated.model_dump()))
                session.commit()
                console.log(f"  ✓ {period_type} {period_end} | rev={revenue:,.0f}" if revenue else f"  ✓ {period_type} {period_end}")


def ingest_market_data():
    """Pull current market snapshot."""
    import yfinance as yf
    from db import Session, MarketData, MarketDataIn, init_db

    init_db()
    console.log(f"[yfinance] fetching market data for {TICKER}...")
    stock = yf.Ticker(TICKER)
    info  = stock.info
    today = date.today()

    try:
        mkt = MarketDataIn(
            ticker        = TICKER,
            as_of_date    = today,
            close_price   = _safe_float(info.get("currentPrice") or info.get("regularMarketPrice")),
            market_cap    = _safe_float(info.get("marketCap")),
            pe_ratio      = _safe_float(info.get("trailingPE")),
            pb_ratio      = _safe_float(info.get("priceToBook")),
            ev            = _safe_float(info.get("enterpriseValue")),
            ev_ebitda     = _safe_float(info.get("enterpriseToEbitda")),
            dividend_yield= _safe_float(info.get("dividendYield")),
            beta          = _safe_float(info.get("beta")),
        )
    except Exception as e:
        console.log(f"[validation] market data: {e}")
        return

    with Session() as session:
        exists = session.query(MarketData).filter_by(ticker=TICKER, as_of_date=today).first()
        if not exists:
            session.add(MarketData(**mkt.model_dump()))
            session.commit()
            console.log(f"  ✓ market data {today} | price={mkt.close_price} mktcap={mkt.market_cap:,.0f}" if mkt.market_cap else f"  ✓ market data {today}")


def run():
    console.rule("[bold blue]Market data ingestion — Apple (AAPL)")
    ingest_financials()
    ingest_market_data()
    console.rule("[green]Market data ingestion complete")


if __name__ == "__main__":
    run()
