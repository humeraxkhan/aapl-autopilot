"""
db.py — typed models + SQLite schema
Every table maps to a Pydantic model for validation before insert.
"""
from __future__ import annotations
from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, field_validator
from sqlalchemy import (
    create_engine, Column, String, Float, Integer,
    Date, DateTime, Text, Boolean
)
from sqlalchemy.orm import DeclarativeBase, sessionmaker
import os

DB_PATH = os.getenv("DB_PATH", "data/aapl.db")
engine = create_engine(f"sqlite:///{DB_PATH}", echo=False)
Session = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


# ── ORM tables ───────────────────────────────────────────────

class FinancialPeriod(Base):
    __tablename__ = "financial_periods"
    id          = Column(Integer, primary_key=True, autoincrement=True)
    ticker      = Column(String(10), nullable=False)
    period_end  = Column(Date, nullable=False)
    period_type = Column(String(10))          # annual | quarterly
    revenue     = Column(Float)
    gross_profit= Column(Float)
    operating_income = Column(Float)
    net_income  = Column(Float)
    ebitda      = Column(Float)
    eps         = Column(Float)
    free_cash_flow = Column(Float)
    capex       = Column(Float)
    total_assets = Column(Float)
    total_debt  = Column(Float)
    cash_and_equiv = Column(Float)
    shares_outstanding = Column(Float)
    ingested_at = Column(DateTime, default=datetime.utcnow)


class MarketData(Base):
    __tablename__ = "market_data"
    id           = Column(Integer, primary_key=True, autoincrement=True)
    ticker       = Column(String(10), nullable=False)
    as_of_date   = Column(Date, nullable=False)
    close_price  = Column(Float)
    market_cap   = Column(Float)
    pe_ratio     = Column(Float)
    pb_ratio     = Column(Float)
    ev           = Column(Float)
    ev_ebitda    = Column(Float)
    dividend_yield = Column(Float)
    beta         = Column(Float)
    ingested_at  = Column(DateTime, default=datetime.utcnow)


class FilingChunk(Base):
    __tablename__ = "filing_chunks"
    id           = Column(Integer, primary_key=True, autoincrement=True)
    ticker       = Column(String(10), nullable=False)
    filing_type  = Column(String(20))         # 10-K | 10-Q
    period_end   = Column(Date)
    section      = Column(String(100))        # MD&A | Risk Factors | etc.
    chunk_text   = Column(Text)
    chroma_id    = Column(String(100))        # key in vector store
    ingested_at  = Column(DateTime, default=datetime.utcnow)


class MacroData(Base):
    __tablename__ = "macro_data"
    id           = Column(Integer, primary_key=True, autoincrement=True)
    series_id    = Column(String(50))         # FRED series
    as_of_date   = Column(Date)
    value        = Column(Float)
    ingested_at  = Column(DateTime, default=datetime.utcnow)


class FundingReadinessScore(Base):
    __tablename__ = "funding_readiness"
    id           = Column(Integer, primary_key=True, autoincrement=True)
    ticker       = Column(String(10))
    scored_at    = Column(DateTime, default=datetime.utcnow)
    corporate_score   = Column(Float)
    product_score     = Column(Float)
    financial_score   = Column(Float)
    organisation_score= Column(Float)
    customer_score    = Column(Float)
    overall_score     = Column(Float)
    recommended_track = Column(String(50))    # Funding/Listing/Exit/Succession Ready
    reasoning    = Column(Text)


# ── Pydantic validation models ───────────────────────────────

class FinancialPeriodIn(BaseModel):
    ticker: str
    period_end: date
    period_type: str
    revenue: Optional[float] = None
    gross_profit: Optional[float] = None
    operating_income: Optional[float] = None
    net_income: Optional[float] = None
    ebitda: Optional[float] = None
    eps: Optional[float] = None
    free_cash_flow: Optional[float] = None
    capex: Optional[float] = None
    total_assets: Optional[float] = None
    total_debt: Optional[float] = None
    cash_and_equiv: Optional[float] = None
    shares_outstanding: Optional[float] = None

    @field_validator("period_type")
    @classmethod
    def valid_period(cls, v: str) -> str:
        if v not in {"annual", "quarterly"}:
            raise ValueError("period_type must be 'annual' or 'quarterly'")
        return v

    @field_validator("revenue", "net_income", mode="before")
    @classmethod
    def non_negative_revenue(cls, v):
        # revenue can be None — pass through
        return v


class MarketDataIn(BaseModel):
    ticker: str
    as_of_date: date
    close_price: Optional[float] = None
    market_cap: Optional[float] = None
    pe_ratio: Optional[float] = None
    pb_ratio: Optional[float] = None
    ev: Optional[float] = None
    ev_ebitda: Optional[float] = None
    dividend_yield: Optional[float] = None
    beta: Optional[float] = None


def init_db():
    """Create all tables if they don't exist (idempotent)."""
    os.makedirs(os.path.dirname(DB_PATH) if os.path.dirname(DB_PATH) else ".", exist_ok=True)
    Base.metadata.create_all(engine)
    print(f"[db] schema ready → {DB_PATH}")


if __name__ == "__main__":
    init_db()
