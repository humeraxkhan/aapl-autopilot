"""
tests/test_pipeline.py
Smoke tests — verify each layer works end-to-end.
Run: pytest tests/ -v
"""
import pytest
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DB_PATH", "data/test_aapl.db")
os.environ.setdefault("CHROMA_PATH", "data/test_chroma")


def test_db_init():
    from db import init_db
    init_db()  # should not raise


def test_pydantic_financial_period():
    from db import FinancialPeriodIn
    from datetime import date
    fp = FinancialPeriodIn(
        ticker="AAPL", period_end=date(2024, 9, 30),
        period_type="annual", revenue=391035000, net_income=93736000,
    )
    assert fp.ticker == "AAPL"
    assert fp.period_type == "annual"


def test_pydantic_rejects_bad_period_type():
    from db import FinancialPeriodIn
    from pydantic import ValidationError
    from datetime import date
    with pytest.raises(ValidationError):
        FinancialPeriodIn(ticker="AAPL", period_end=date(2024,9,30), period_type="weekly")


def test_financial_model_runs():
    from model.financial_model import (
        _hardcoded_apple_financials, build_projection, dcf_valuation, SCENARIOS
    )
    hist = _hardcoded_apple_financials()
    assert len(hist) == 5
    proj = build_projection(hist, SCENARIOS["base"])
    assert len(proj) == 5
    net_debt = 71_361_000_000 / 1000
    shares   = 15_115_823
    val = dcf_valuation(proj, SCENARIOS["base"], net_debt, shares)
    assert val["enterprise_value"] > 0
    assert val["implied_price"] is not None
    assert val["implied_price"] > 50  # sanity check


def test_sensitivity_table():
    from model.financial_model import (
        _hardcoded_apple_financials, sensitivity_table
    )
    hist = _hardcoded_apple_financials()
    sens = sensitivity_table(hist, 71_361_000, 15_115_823)
    assert not sens.empty
    assert sens.shape[0] == 6  # 6 WACC rows
    assert sens.shape[1] == 5  # 5 TG cols


def test_agent_metrics_fallback():
    """Agent should return metrics even without DB."""
    from agent.funding_readiness import _hardcoded_metrics
    metrics = _hardcoded_metrics()
    assert metrics["gross_margin"] > 0
    assert metrics["pe_ratio"] > 0


def test_scenario_assumptions():
    from model.financial_model import SCENARIOS
    for key, sc in SCENARIOS.items():
        assert 0 < sc["wacc"] < 1
        assert 0 < sc["terminal_growth"] < sc["wacc"]  # Gordon Growth requires tg < wacc
        assert 0 < sc["gross_margin"] < 1


def test_pipeline_log_structure():
    """Pipeline log entries should have required fields."""
    import json
    from pathlib import Path
    log = Path("logs/pipeline.jsonl")
    if not log.exists():
        pytest.skip("Pipeline not yet run")
    for line in log.read_text().strip().split("\n"):
        entry = json.loads(line)
        assert "ts" in entry
        assert "step" in entry
        assert "status" in entry
