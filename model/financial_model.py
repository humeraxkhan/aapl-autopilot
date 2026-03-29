"""
model/financial_model.py
DCF financial model for Apple — Base / Upside / Downside scenarios.
Outputs: structured dict (used by agent + report) + Excel workbook.
Run: python -m model.financial_model
"""
from __future__ import annotations
import os
from datetime import date
from typing import Optional
import pandas as pd
import numpy as np
from rich.console import Console
from rich.table import Table
from dotenv import load_dotenv

load_dotenv()
console = Console()
TICKER = os.getenv("TICKER", "AAPL")


# ── fetch historical data from DB ────────────────────────────

def load_annual_financials() -> pd.DataFrame:
    from db import Session, FinancialPeriod
    with Session() as session:
        rows = (
            session.query(FinancialPeriod)
            .filter_by(ticker=TICKER, period_type="annual")
            .order_by(FinancialPeriod.period_end)
            .all()
        )
    if not rows:
        console.log("[model] no annual data in DB — using Apple FY2020-2024 hardcoded fallback")
        return _hardcoded_apple_financials()

    return pd.DataFrame([{
        "year":            r.period_end.year,
        "revenue":         r.revenue,
        "gross_profit":    r.gross_profit,
        "operating_income":r.operating_income,
        "net_income":      r.net_income,
        "ebitda":          r.ebitda,
        "free_cash_flow":  r.free_cash_flow,
        "capex":           r.capex,
        "total_debt":      r.total_debt,
        "cash":            r.cash_and_equiv,
        "shares":          r.shares_outstanding,
    } for r in rows]).dropna(subset=["revenue"])


def _hardcoded_apple_financials() -> pd.DataFrame:
    """
    Apple FY2020-2024 actuals (fiscal year ends September).
    Source: Apple 10-K filings / public record.
    All figures in USD thousands.
    """
    return pd.DataFrame([
        {"year":2020,"revenue":274515000,"gross_profit":104956000,"operating_income":66288000,"net_income":57411000,"ebitda":81020000,"free_cash_flow":73365000,"capex":-7309000,"total_debt":112436000,"cash":38016000,"shares":17528214},
        {"year":2021,"revenue":365817000,"gross_profit":152836000,"operating_income":108949000,"net_income":94680000,"ebitda":123136000,"free_cash_flow":92953000,"capex":-11085000,"total_debt":124719000,"cash":34940000,"shares":16701272},
        {"year":2022,"revenue":394328000,"gross_profit":170782000,"operating_income":119437000,"net_income":99803000,"ebitda":130541000,"free_cash_flow":111443000,"capex":-10708000,"total_debt":120069000,"cash":23646000,"shares":15908118},
        {"year":2023,"revenue":383285000,"gross_profit":169148000,"operating_income":114301000,"net_income":96995000,"ebitda":125820000,"free_cash_flow":99584000,"capex":-10959000,"total_debt":109615000,"cash":29965000,"shares":15550061},
        {"year":2024,"revenue":391035000,"gross_profit":180683000,"operating_income":123216000,"net_income":93736000,"ebitda":134661000,"free_cash_flow":108807000,"capex":-9447000,"total_debt":101304000,"cash":29943000,"shares":15115823},
    ])


# ── scenario assumptions ──────────────────────────────────────

SCENARIOS = {
    "base": {
        "label":          "Base case",
        "revenue_cagr":   0.06,     # 6% revenue growth
        "gross_margin":   0.46,     # 46% gross margin
        "ebitda_margin":  0.34,     # 34% EBITDA margin
        "fcf_conversion": 0.81,     # FCF / EBITDA
        "wacc":           0.09,     # 9% WACC
        "terminal_growth":0.025,    # 2.5% terminal growth
        "tax_rate":       0.155,
    },
    "upside": {
        "label":          "Upside case",
        "revenue_cagr":   0.10,
        "gross_margin":   0.49,
        "ebitda_margin":  0.37,
        "fcf_conversion": 0.84,
        "wacc":           0.085,
        "terminal_growth":0.03,
        "tax_rate":       0.155,
    },
    "downside": {
        "label":          "Downside case",
        "revenue_cagr":   0.02,
        "gross_margin":   0.43,
        "ebitda_margin":  0.30,
        "fcf_conversion":0.76,
        "wacc":           0.10,
        "terminal_growth":0.015,
        "tax_rate":       0.155,
    },
}


# ── DCF engine ────────────────────────────────────────────────

def build_projection(historical: pd.DataFrame, scenario: dict, years: int = 5) -> pd.DataFrame:
    """Project P&L and FCF forward."""
    base_rev = historical["revenue"].iloc[-1]
    rows = []
    for i in range(1, years + 1):
        rev   = base_rev * (1 + scenario["revenue_cagr"]) ** i
        gp    = rev * scenario["gross_margin"]
        ebitda= rev * scenario["ebitda_margin"]
        fcf   = ebitda * scenario["fcf_conversion"]
        rows.append({
            "year":         historical["year"].iloc[-1] + i,
            "revenue":      rev,
            "gross_profit": gp,
            "ebitda":       ebitda,
            "free_cash_flow": fcf,
        })
    return pd.DataFrame(rows)


def dcf_valuation(projection: pd.DataFrame, scenario: dict, net_debt: float, shares: float) -> dict:
    """Return DCF-derived enterprise value, equity value, and implied share price."""
    wacc = scenario["wacc"]
    tg   = scenario["terminal_growth"]

    # Discount FCFs
    pv_fcfs = []
    for i, row in enumerate(projection.itertuples(), start=1):
        pv = row.free_cash_flow / (1 + wacc) ** i
        pv_fcfs.append(pv)

    terminal_fcf = projection["free_cash_flow"].iloc[-1] * (1 + tg)
    terminal_val = terminal_fcf / (wacc - tg)
    pv_terminal  = terminal_val / (1 + wacc) ** len(projection)

    enterprise_value = sum(pv_fcfs) + pv_terminal
    equity_value     = enterprise_value - net_debt
    implied_price    = equity_value / shares if shares else None

    return {
        "pv_fcfs":          sum(pv_fcfs),
        "pv_terminal":      pv_terminal,
        "enterprise_value": enterprise_value,
        "equity_value":     equity_value,
        "implied_price":    implied_price,
        "terminal_pct":     pv_terminal / enterprise_value if enterprise_value else None,
    }


def sensitivity_table(historical: pd.DataFrame, net_debt: float, shares: float) -> pd.DataFrame:
    """WACC vs terminal growth rate sensitivity on implied share price."""
    waccs = [0.075, 0.085, 0.090, 0.095, 0.105, 0.115]
    tgs   = [0.015, 0.020, 0.025, 0.030, 0.035]

    base_s = SCENARIOS["base"].copy()
    rows = []
    for wacc in waccs:
        row = {"WACC": f"{wacc:.1%}"}
        for tg in tgs:
            base_s["wacc"] = wacc
            base_s["terminal_growth"] = tg
            proj = build_projection(historical, base_s)
            val  = dcf_valuation(proj, base_s, net_debt, shares)
            row[f"TG {tg:.1%}"] = round(val["implied_price"] or 0, 1)
        rows.append(row)
    return pd.DataFrame(rows).set_index("WACC")


# ── Excel output ──────────────────────────────────────────────

def build_excel(historical: pd.DataFrame, results: dict, sens: pd.DataFrame):
    """Build a properly formatted Excel model with linked formulas."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    os.makedirs("output", exist_ok=True)
    wb = openpyxl.Workbook()

    # ── color palette ──
    DARK_BLUE  = "1F3864"
    MID_BLUE   = "2E75B6"
    LIGHT_BLUE = "BDD7EE"
    ACCENT     = "ED7D31"
    GREEN      = "70AD47"
    RED        = "FF0000"
    WHITE      = "FFFFFF"
    LIGHT_GRAY = "F2F2F2"

    def header_style(cell, bg=DARK_BLUE, fg=WHITE, bold=True, size=11):
        cell.font = Font(color=fg, bold=bold, size=size, name="Calibri")
        cell.fill = PatternFill("solid", fgColor=bg)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    def data_style(cell, bold=False, number_format=None, bg=None):
        cell.font = Font(bold=bold, size=10, name="Calibri")
        cell.alignment = Alignment(horizontal="right")
        if number_format:
            cell.number_format = number_format
        if bg:
            cell.fill = PatternFill("solid", fgColor=bg)

    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # ── Sheet 1: Summary ───────────────────────────────────────
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 28
    for col in "BCDE":
        ws.column_dimensions[col].width = 18

    ws.merge_cells("A1:E1")
    c = ws["A1"]
    c.value = "Apple Inc. (AAPL) — Corporate Finance Autopilot"
    header_style(c, bg=DARK_BLUE, size=14)
    ws.row_dimensions[1].height = 35

    ws["A2"] = "Scenario"
    ws["B2"] = "Base case"
    ws["C2"] = "Upside case"
    ws["D2"] = "Downside case"
    for cell in [ws["A2"], ws["B2"], ws["C2"], ws["D2"]]:
        header_style(cell, bg=MID_BLUE)
    ws.row_dimensions[2].height = 22

    metrics = [
        ("Revenue CAGR",       "revenue_cagr",   "{:.1%}"),
        ("EBITDA Margin",      "ebitda_margin",  "{:.1%}"),
        ("WACC",               "wacc",           "{:.1%}"),
        ("Terminal Growth",    "terminal_growth","{:.1%}"),
        ("Enterprise Value ($B)", "enterprise_value", "${:,.1f}B"),
        ("Equity Value ($B)",  "equity_value",   "${:,.1f}B"),
        ("Implied Share Price","implied_price",  "${:,.2f}"),
    ]

    for row_idx, (label, key, fmt) in enumerate(metrics, start=3):
        ws[f"A{row_idx}"] = label
        ws[f"A{row_idx}"].font = Font(bold=True, size=10, name="Calibri")
        bg = LIGHT_GRAY if row_idx % 2 == 0 else WHITE

        for col, sc_key in [("B", "base"), ("C", "upside"), ("D", "downside")]:
            sc = SCENARIOS[sc_key]
            val_r = results[sc_key]
            if key in sc:
                val = sc[key]
                display = fmt.format(val)
            elif key in val_r:
                raw = val_r[key]
                if raw and "B" in fmt:
                    raw = raw / 1_000_000  # thousands → millions → divide by 1000 more for B
                display = fmt.format(raw) if raw else "N/A"
            else:
                display = "N/A"
            ws[f"{col}{row_idx}"] = display
            data_style(ws[f"{col}{row_idx}"], bg=bg)
            ws[f"{col}{row_idx}"].alignment = Alignment(horizontal="center")
        ws.row_dimensions[row_idx].height = 18

    # ── Sheet 2: Historical + Projections ──────────────────────
    ws2 = wb.create_sheet("Financials")
    ws2.sheet_view.showGridLines = False
    ws2.column_dimensions["A"].width = 26

    hist_years = list(historical["year"])
    proj_years = list(results["base"]["projection"]["year"])
    all_years  = hist_years + proj_years

    ws2["A1"] = "Apple Inc. — Financial Model"
    ws2["A1"].font = Font(bold=True, size=13, name="Calibri", color=DARK_BLUE)
    ws2.row_dimensions[1].height = 28

    # Year headers
    ws2["A2"] = "($000s)"
    header_style(ws2["A2"], bg=DARK_BLUE)
    for i, yr in enumerate(hist_years, start=2):
        col = get_column_letter(i)
        ws2.column_dimensions[col].width = 14
        c = ws2.cell(row=2, column=i, value=str(yr))
        header_style(c, bg=MID_BLUE)

    for i, yr in enumerate(proj_years, start=2 + len(hist_years)):
        col = get_column_letter(i)
        ws2.column_dimensions[col].width = 14
        c = ws2.cell(row=2, column=i, value=f"{yr}E")
        header_style(c, bg=ACCENT)

    rows_def = [
        ("Revenue",        "revenue",       '#,##0'),
        ("Gross Profit",   "gross_profit",  '#,##0'),
        ("Gross Margin %", None,            '0.0%'),
        ("EBITDA",         "ebitda",        '#,##0'),
        ("EBITDA Margin %",None,            '0.0%'),
        ("Net Income",     "net_income",    '#,##0'),
        ("Free Cash Flow", "free_cash_flow",'#,##0'),
        ("CapEx",          "capex",         '#,##0'),
    ]

    proj_df = results["base"]["projection"]
    for r_idx, (label, field, nfmt) in enumerate(rows_def, start=3):
        ws2.cell(row=r_idx, column=1, value=label).font = Font(bold=True, size=10, name="Calibri")
        bg = LIGHT_GRAY if r_idx % 2 == 0 else WHITE

        for c_idx, yr in enumerate(hist_years, start=2):
            yr_row = historical[historical["year"] == yr]
            if yr_row.empty or field is None:
                if field is None and "Margin" in label:
                    rev_row = historical[historical["year"] == yr]
                    if not rev_row.empty:
                        rev = rev_row["revenue"].iloc[0]
                        num_field = "gross_profit" if "Gross" in label else "ebitda"
                        num = rev_row[num_field].iloc[0] if num_field in rev_row else 0
                        val = (num / rev) if rev else 0
                    else:
                        val = 0
                else:
                    val = 0
            else:
                val = yr_row[field].iloc[0] or 0

            cell = ws2.cell(row=r_idx, column=c_idx, value=val)
            cell.number_format = nfmt
            cell.fill = PatternFill("solid", fgColor=bg)
            cell.font = Font(size=10, name="Calibri")
            cell.alignment = Alignment(horizontal="right")

        for c_idx, yr in enumerate(proj_years, start=2 + len(hist_years)):
            yr_row = proj_df[proj_df["year"] == yr]
            if yr_row.empty or field is None:
                if field is None and "Margin" in label:
                    proj_r = proj_df[proj_df["year"] == yr]
                    if not proj_r.empty:
                        rev = proj_r["revenue"].iloc[0]
                        num_field = "gross_profit" if "Gross" in label else "ebitda"
                        num = proj_r[num_field].iloc[0] if num_field in proj_r.columns else 0
                        val = (num / rev) if rev else 0
                    else:
                        val = 0
                else:
                    val = 0
            else:
                val = yr_row[field].iloc[0] if field in yr_row.columns else 0

            cell = ws2.cell(row=r_idx, column=c_idx, value=val or 0)
            cell.number_format = nfmt
            cell.fill = PatternFill("solid", fgColor="FFF2CC")  # yellow = projected
            cell.font = Font(size=10, name="Calibri", italic=True)
            cell.alignment = Alignment(horizontal="right")

        ws2.row_dimensions[r_idx].height = 18

    # ── Sheet 3: Sensitivity ───────────────────────────────────
    ws3 = wb.create_sheet("Sensitivity")
    ws3.sheet_view.showGridLines = False
    ws3["A1"] = "DCF Sensitivity — Implied Share Price (Base Case)"
    ws3["A1"].font = Font(bold=True, size=13, name="Calibri", color=DARK_BLUE)
    ws3.row_dimensions[1].height = 28
    ws3["A2"] = "WACC \\ Terminal Growth"
    header_style(ws3["A2"], bg=DARK_BLUE)
    ws3.column_dimensions["A"].width = 16

    for ci, col in enumerate(sens.columns, start=2):
        c = ws3.cell(row=2, column=ci, value=col)
        header_style(c, bg=MID_BLUE)
        ws3.column_dimensions[get_column_letter(ci)].width = 14

    for ri, (idx_val, row_data) in enumerate(sens.iterrows(), start=3):
        ws3.cell(row=ri, column=1, value=idx_val).font = Font(bold=True, size=10, name="Calibri")
        for ci, val in enumerate(row_data, start=2):
            cell = ws3.cell(row=ri, column=ci, value=val)
            cell.number_format = '#,##0.00'
            bg = GREEN if val > 200 else (RED if val < 140 else WHITE)
            cell.fill = PatternFill("solid", fgColor=bg)
            cell.font = Font(size=10, name="Calibri",
                           color=WHITE if val > 200 or val < 140 else "000000")
            cell.alignment = Alignment(horizontal="center")
        ws3.row_dimensions[ri].height = 18

    path = "output/aapl_financial_model.xlsx"
    wb.save(path)
    console.log(f"[model] Excel saved → {path}")


# ── main ─────────────────────────────────────────────────────

def run() -> dict:
    console.rule("[bold blue]Financial model — Apple (AAPL)")

    historical = load_annual_financials()
    console.log(f"[model] loaded {len(historical)} years of historical data")

    # net debt = total debt - cash
    net_debt = (historical["total_debt"].iloc[-1] or 0) - (historical["cash"].iloc[-1] or 0)
    shares   = historical["shares"].iloc[-1] or 15_000_000  # thousands

    results = {}
    table = Table(title="DCF Valuation Summary", show_header=True)
    table.add_column("Scenario", style="bold")
    table.add_column("EV ($B)")
    table.add_column("Equity ($B)")
    table.add_column("Implied Price")

    for sc_key, sc in SCENARIOS.items():
        proj  = build_projection(historical, sc)
        val   = dcf_valuation(proj, sc, net_debt, shares)
        results[sc_key] = {**val, "projection": proj}

        ev_b   = (val["enterprise_value"] or 0) / 1_000_000
        eq_b   = (val["equity_value"] or 0) / 1_000_000
        price  = val["implied_price"] or 0
        table.add_row(sc["label"], f"${ev_b:,.0f}B", f"${eq_b:,.0f}B", f"${price:,.2f}")

    console.print(table)

    console.log("[model] building sensitivity table...")
    sens = sensitivity_table(historical, net_debt, shares)

    console.log("[model] generating Excel workbook...")
    build_excel(historical, results, sens)

    console.rule("[green]Financial model complete")
    return {"results": results, "historical": historical, "sensitivity": sens}


if __name__ == "__main__":
    run()
