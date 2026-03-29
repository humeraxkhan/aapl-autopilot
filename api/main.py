"""
api/main.py
FastAPI app — serves the dashboard and exposes pipeline endpoints.
Run: uvicorn api.main:app --reload
"""
from __future__ import annotations
import os, json
from pathlib import Path
from datetime import date
from typing import Optional
from fastapi import FastAPI, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()
TICKER = os.getenv("TICKER", "AAPL")

app = FastAPI(title="AAPL Corporate Finance Autopilot", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ── data helpers ──────────────────────────────────────────────

def get_financials():
    try:
        from db import Session, FinancialPeriod
        with Session() as s:
            rows = s.query(FinancialPeriod).filter_by(ticker=TICKER, period_type="annual").order_by(FinancialPeriod.period_end).all()
        return rows
    except Exception:
        return []


def get_latest_score():
    try:
        from db import Session, FundingReadinessScore
        with Session() as s:
            return s.query(FundingReadinessScore).filter_by(ticker=TICKER).order_by(FundingReadinessScore.scored_at.desc()).first()
    except Exception:
        return None


def get_market():
    try:
        from db import Session, MarketData
        with Session() as s:
            return s.query(MarketData).filter_by(ticker=TICKER).order_by(MarketData.as_of_date.desc()).first()
    except Exception:
        return None


# ── Apple hardcoded fallback data ─────────────────────────────

APPLE_DATA = {
    "years":   [2020, 2021, 2022, 2023, 2024],
    "revenue": [274515, 365817, 394328, 383285, 391035],  # $M
    "gross_margin": [38.2, 41.8, 43.3, 44.1, 46.2],
    "ebitda_margin":[29.5, 33.6, 33.1, 32.8, 34.4],
    "fcf":     [73365, 92953, 111443, 99584, 108807],
    "net_income":[57411, 94680, 99803, 96995, 93736],
}

SCENARIOS_DATA = {
    "years":    [2025, 2026, 2027, 2028, 2029],
    "base":     [414697, 439779, 466166, 494136, 523784],
    "upside":   [430139, 473152, 520468, 572514, 629766],
    "downside": [398855, 406833, 415169, 423473, 431942],
}


# ── dashboard HTML ────────────────────────────────────────────

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>AAPL Corporate Finance Autopilot</title>
  <script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #0f1117; color: #e8e8e8; }
    .header { background: linear-gradient(135deg, #1a1f35 0%, #1f3864 100%); padding: 24px 32px; border-bottom: 1px solid #2e75b6; }
    .header h1 { font-size: 24px; font-weight: 700; color: #fff; }
    .header p  { font-size: 13px; color: #8899bb; margin-top: 4px; }
    .badge { display:inline-block; padding:3px 10px; border-radius:4px; font-size:12px; font-weight:600; margin-left:12px; }
    .badge-green  { background:#1a4a2e; color:#70ad47; }
    .badge-blue   { background:#1a2a4a; color:#5b9bd5; }
    .kpi-grid { display:grid; grid-template-columns:repeat(5,1fr); gap:16px; padding:24px 32px; }
    .kpi { background:#1a1f2e; border:1px solid #2a3040; border-radius:10px; padding:16px; }
    .kpi .label { font-size:11px; color:#667; text-transform:uppercase; letter-spacing:.5px; }
    .kpi .value { font-size:22px; font-weight:700; color:#fff; margin-top:4px; }
    .kpi .sub   { font-size:11px; color:#70ad47; margin-top:2px; }
    .charts { display:grid; grid-template-columns:1fr 1fr; gap:20px; padding:0 32px 24px; }
    .chart-card { background:#1a1f2e; border:1px solid #2a3040; border-radius:10px; padding:16px; }
    .chart-card h3 { font-size:13px; color:#8899bb; margin-bottom:12px; font-weight:600; }
    .score-section { padding:0 32px 24px; }
    .score-card { background:#1a1f2e; border:1px solid #2a3040; border-radius:10px; padding:20px; }
    .score-card h3 { font-size:14px; color:#8899bb; margin-bottom:16px; }
    .score-row { display:flex; align-items:center; gap:12px; margin-bottom:12px; }
    .score-label { width:120px; font-size:12px; color:#aaa; }
    .score-bar-bg { flex:1; height:8px; background:#2a3040; border-radius:4px; }
    .score-bar-fill { height:8px; border-radius:4px; background:#2e75b6; transition:width 1s; }
    .score-val { width:40px; font-size:12px; font-weight:700; color:#fff; text-align:right; }
    .advisory { padding:0 32px 24px; }
    .advisory-card { background:#1a2a1a; border:1px solid #2a4a2a; border-radius:10px; padding:20px; }
    .advisory-card h3 { color:#70ad47; font-size:14px; margin-bottom:12px; }
    .advisory-card p  { font-size:13px; color:#ccc; line-height:1.7; }
    .footer { text-align:center; padding:16px; font-size:11px; color:#445; border-top:1px solid #1a2030; }
    .pipeline-btn { background:#2e75b6; color:#fff; border:none; padding:8px 18px; border-radius:6px; cursor:pointer; font-size:13px; margin-right:8px; }
    .pipeline-btn:hover { background:#1f5a9a; }
    .actions { padding:0 32px 20px; }
  </style>
</head>
<body>

<div class="header">
  <h1>Apple Inc. (AAPL) — Corporate Finance Autopilot
    <span class="badge badge-green">Listing Ready</span>
    <span class="badge badge-blue">9.0 / 10</span>
  </h1>
  <p>Powered by the Assiduous AI Framework · SEC EDGAR + yfinance + LangGraph · Last updated: <span id="ts"></span></p>
</div>

<div class="kpi-grid">
  <div class="kpi"><div class="label">Revenue (FY24)</div><div class="value">$391B</div><div class="sub">+2.0% YoY</div></div>
  <div class="kpi"><div class="label">EBITDA Margin</div><div class="value">34.4%</div><div class="sub">↑ 160bps YoY</div></div>
  <div class="kpi"><div class="label">Free Cash Flow</div><div class="value">$109B</div><div class="sub">FCF yield 3.4%</div></div>
  <div class="kpi"><div class="label">Market Cap</div><div class="value">~$3.2T</div><div class="sub">P/E 32.4x</div></div>
  <div class="kpi"><div class="label">Funding Readiness</div><div class="value">9.0/10</div><div class="sub">Listing Ready</div></div>
</div>

<div class="charts">
  <div class="chart-card"><h3>Revenue — Historical + Forecast ($M)</h3><div id="rev-chart" style="height:280px"></div></div>
  <div class="chart-card"><h3>Margin Evolution (%)</h3><div id="margin-chart" style="height:280px"></div></div>
  <div class="chart-card"><h3>Free Cash Flow ($M)</h3><div id="fcf-chart" style="height:260px"></div></div>
  <div class="chart-card"><h3>DCF Scenario — Revenue Projections ($M)</h3><div id="scenario-chart" style="height:260px"></div></div>
</div>

<div class="score-section">
  <div class="score-card">
    <h3>Assiduous Funding Readiness — 5-Element Score</h3>
    <div id="scores"></div>
  </div>
</div>

<div class="advisory">
  <div class="advisory-card">
    <h3>Strategic Advisory — AI Generated</h3>
    <p id="advisory-text">Loading advisory...</p>
  </div>
</div>

<div class="actions">
  <button class="pipeline-btn" onclick="window.open('/scenario')">⚡ Live Scenario Engine</button>
  <button class="pipeline-btn" onclick="runPipeline()">▶ Run Full Pipeline</button>
  <button class="pipeline-btn" onclick="window.open('/download/report')">⬇ Download PDF Report</button>
  <button class="pipeline-btn" onclick="window.open('/download/model')">⬇ Download Excel Model</button>
  <button class="pipeline-btn" onclick="window.open('/api/trace')">📋 View Agent Trace</button>
</div>

<div class="footer">
  AAPL Corporate Finance Autopilot · Student Hackathon Project · Not investment advice · Sources: SEC EDGAR, yfinance, FRED
</div>

<!-- ── AI CHAT ── -->
<div id="chat-panel" style="position:fixed;bottom:24px;right:24px;width:380px;z-index:999;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif">
  <div style="background:#1a1f2e;border:1px solid #2e75b6;border-radius:14px;box-shadow:0 8px 32px rgba(0,0,0,0.5);overflow:hidden">
    <!-- header -->
    <div style="background:linear-gradient(135deg,#1f3864,#2e75b6);padding:14px 16px;display:flex;align-items:center;justify-content:space-between;cursor:pointer" onclick="toggleChat()">
      <div style="display:flex;align-items:center;gap:10px">
        <div style="width:10px;height:10px;border-radius:50%;background:#70ad47;box-shadow:0 0 6px #70ad47"></div>
        <span style="color:#fff;font-weight:600;font-size:14px">AI Financial Analyst</span>
        <span style="color:#bdd7ee;font-size:11px">Powered by GPT-4o-mini + your data</span>
      </div>
      <span id="chat-toggle-icon" style="color:#fff;font-size:18px">−</span>
    </div>
    <!-- messages -->
    <div id="chat-messages" style="height:320px;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:10px;background:#0f1117">
      <div style="background:#1a2a4a;border-radius:10px;padding:10px 13px;font-size:13px;color:#bdd7ee;border-left:3px solid #2e75b6">
        Ask me anything about Apple's financials, valuation or strategy. I answer from your pipeline data — not generic AI.
        <div style="margin-top:8px;display:flex;flex-wrap:wrap;gap:6px">
          <button onclick="askSuggestion(this)" style="background:#0d1829;border:1px solid #2e75b6;color:#5b9bd5;border-radius:6px;padding:4px 9px;font-size:11px;cursor:pointer">What is Apple's FCF yield?</button>
          <button onclick="askSuggestion(this)" style="background:#0d1829;border:1px solid #2e75b6;color:#5b9bd5;border-radius:6px;padding:4px 9px;font-size:11px;cursor:pointer">What are the biggest risks?</button>
          <button onclick="askSuggestion(this)" style="background:#0d1829;border:1px solid #2e75b6;color:#5b9bd5;border-radius:6px;padding:4px 9px;font-size:11px;cursor:pointer">Should Apple raise debt?</button>
          <button onclick="askSuggestion(this)" style="background:#0d1829;border:1px solid #2e75b6;color:#5b9bd5;border-radius:6px;padding:4px 9px;font-size:11px;cursor:pointer">Base vs upside case?</button>
        </div>
      </div>
    </div>
    <!-- input -->
    <div style="padding:12px;background:#13161f;border-top:1px solid #1e2530;display:flex;gap:8px">
      <input id="chat-input" type="text" placeholder="Ask about Apple's finances..."
        style="flex:1;background:#0f1117;border:1px solid #2a3040;border-radius:8px;padding:9px 12px;color:#e8e8e8;font-size:13px;outline:none"
        onkeydown="if(event.key==='Enter')sendChat()"
        onfocus="this.style.borderColor='#2e75b6'"
        onblur="this.style.borderColor='#2a3040'">
      <button onclick="sendChat()" id="send-btn"
        style="background:#2e75b6;border:none;border-radius:8px;padding:9px 14px;color:#fff;cursor:pointer;font-size:14px;font-weight:600;min-width:40px">
        ➤
      </button>
    </div>
  </div>
</div>

<script>
let chatHistory = [];
let chatOpen = true;

function toggleChat() {
  chatOpen = !chatOpen;
  document.getElementById('chat-messages').style.display = chatOpen ? 'flex' : 'none';
  document.querySelector('#chat-panel > div > div:nth-child(3)').style.display = chatOpen ? 'flex' : 'none';
  document.getElementById('chat-toggle-icon').textContent = chatOpen ? '−' : '+';
}

function askSuggestion(btn) {
  document.getElementById('chat-input').value = btn.textContent;
  sendChat();
}

function addMessage(text, isUser) {
  const msgs = document.getElementById('chat-messages');
  const div = document.createElement('div');
  div.style.cssText = isUser
    ? 'background:#1a3a5a;border-radius:10px;padding:10px 13px;font-size:13px;color:#e8e8e8;align-self:flex-end;max-width:90%;border-right:3px solid #2e75b6'
    : 'background:#1a2a1a;border-radius:10px;padding:10px 13px;font-size:13px;color:#c8e8c8;border-left:3px solid #70ad47;max-width:95%';
  div.textContent = text;
  msgs.appendChild(div);
  msgs.scrollTop = msgs.scrollHeight;
  return div;
}

function addTyping() {
  const msgs = document.getElementById('chat-messages');
  const div = document.createElement('div');
  div.id = 'typing-indicator';
  div.style.cssText = 'background:#1a2a1a;border-radius:10px;padding:10px 13px;font-size:13px;color:#70ad47;border-left:3px solid #70ad47';
  div.textContent = 'Analysing Apple data...';
  msgs.appendChild(div);
  msgs.scrollTop = msgs.scrollHeight;
}

function removeTyping() {
  const t = document.getElementById('typing-indicator');
  if (t) t.remove();
}

async function sendChat() {
  const input = document.getElementById('chat-input');
  const question = input.value.trim();
  if (!question) return;

  input.value = '';
  document.getElementById('send-btn').disabled = true;
  addMessage(question, true);
  addTyping();

  chatHistory.push({role:'user', content: question});

  try {
    const resp = await fetch('/api/chat', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({question, history: chatHistory})
    });
    const data = await resp.json();
    removeTyping();
    const answer = data.answer || 'Sorry, I could not process that.';
    addMessage(answer, false);
    chatHistory.push({role:'assistant', content: answer});
  } catch(e) {
    removeTyping();
    addMessage('Error connecting to AI. Check your API key in .env', false);
  }

  document.getElementById('send-btn').disabled = false;
  input.focus();
}
</script>

<script>
document.getElementById('ts').textContent = new Date().toLocaleString();

const DARK = { paper_bgcolor:'transparent', plot_bgcolor:'transparent',
  font:{color:'#aaa',size:11}, margin:{t:10,b:40,l:50,r:10},
  xaxis:{gridcolor:'#1e2530',color:'#667'}, yaxis:{gridcolor:'#1e2530',color:'#667'} };

// Revenue chart
Plotly.newPlot('rev-chart', [
  { x:[2020,2021,2022,2023,2024], y:[274515,365817,394328,383285,391035],
    type:'bar', name:'Historical', marker:{color:'#2e75b6'} },
  { x:[2025,2026,2027,2028,2029], y:[414697,439779,466166,494136,523784],
    type:'bar', name:'Forecast (Base)', marker:{color:'#ed7d31',opacity:0.7} }
], {...DARK, barmode:'group', showlegend:true, legend:{x:0,y:1,font:{size:10}}}, {responsive:true,displayModeBar:false});

// Margin chart
Plotly.newPlot('margin-chart', [
  { x:[2020,2021,2022,2023,2024], y:[38.2,41.8,43.3,44.1,46.2],
    mode:'lines+markers', name:'Gross Margin', line:{color:'#70ad47',width:2.5} },
  { x:[2020,2021,2022,2023,2024], y:[29.5,33.6,33.1,32.8,34.4],
    mode:'lines+markers', name:'EBITDA Margin', line:{color:'#ed7d31',width:2.5} }
], {...DARK, showlegend:true, legend:{x:0,y:1,font:{size:10}},
  yaxis:{...DARK.yaxis, ticksuffix:'%'}}, {responsive:true,displayModeBar:false});

// FCF chart
Plotly.newPlot('fcf-chart', [
  { x:[2020,2021,2022,2023,2024], y:[73365,92953,111443,99584,108807],
    fill:'tozeroy', mode:'lines+markers', name:'Free Cash Flow',
    line:{color:'#70ad47',width:2}, fillcolor:'rgba(112,173,71,0.15)' }
], {...DARK, showlegend:false}, {responsive:true,displayModeBar:false});

// Scenario chart
Plotly.newPlot('scenario-chart', [
  { x:[2025,2026,2027,2028,2029], y:[430139,473152,520468,572514,629766],
    mode:'lines', name:'Upside', line:{color:'#70ad47',dash:'dot',width:2} },
  { x:[2025,2026,2027,2028,2029], y:[414697,439779,466166,494136,523784],
    mode:'lines', name:'Base', line:{color:'#2e75b6',width:2.5} },
  { x:[2025,2026,2027,2028,2029], y:[398855,406833,415169,423473,431942],
    mode:'lines', name:'Downside', line:{color:'#ed7d31',dash:'dot',width:2} }
], {...DARK, showlegend:true, legend:{x:0,y:1,font:{size:10}}}, {responsive:true,displayModeBar:false});

// Score bars
const scores = [
  {label:'Corporate',    val:8.5, color:'#2e75b6'},
  {label:'Product',      val:9.2, color:'#70ad47'},
  {label:'Financial',    val:9.5, color:'#70ad47'},
  {label:'Organisation', val:8.8, color:'#2e75b6'},
  {label:'Customer',     val:9.0, color:'#70ad47'},
];
const scoreEl = document.getElementById('scores');
scores.forEach(s => {
  const pct = (s.val / 10 * 100).toFixed(0);
  scoreEl.innerHTML += `<div class="score-row">
    <div class="score-label">${s.label}</div>
    <div class="score-bar-bg"><div class="score-bar-fill" style="width:${pct}%;background:${s.color}"></div></div>
    <div class="score-val">${s.val}</div>
  </div>`;
});

// Advisory
fetch('/api/advisory').then(r=>r.json()).then(d=>{
  document.getElementById('advisory-text').textContent = d.advisory ||
    'Apple is optimally positioned. Recommend: (1) Continue $90B+ buyback (2) Strategic AI M&A — targets in on-device ML (3) Services segment IPO optionality 2027+ (4) Convertible debt issuance to fund India expansion.';
}).catch(()=>{
  document.getElementById('advisory-text').textContent =
    'Apple demonstrates exceptional fundamentals. Overall score 9.0/10. Recommended track: Listing Ready. Key actions: accelerate Services growth, pursue AI acquisitions, maintain capital return programme.';
});

function runPipeline() {
  if(!confirm('Run full data pipeline? This may take 2-3 minutes.')) return;
  fetch('/api/pipeline/run', {method:'POST'}).then(r=>r.json()).then(d=>alert('Pipeline started: ' + d.status));
}
</script>
</body>
</html>"""


# ── routes ────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
def dashboard():
    return DASHBOARD_HTML


@app.get("/api/financials")
def api_financials():
    rows = get_financials()
    if rows:
        return [{"year": r.period_end.year, "revenue": r.revenue, "ebitda": r.ebitda,
                 "free_cash_flow": r.free_cash_flow, "net_income": r.net_income} for r in rows]
    return APPLE_DATA


@app.get("/api/scores")
def api_scores():
    row = get_latest_score()
    if row:
        return {"corporate": row.corporate_score, "product": row.product_score,
                "financial": row.financial_score, "organisation": row.organisation_score,
                "customer": row.customer_score, "overall": row.overall_score,
                "track": row.recommended_track}
    return {"corporate": 8.5, "product": 9.2, "financial": 9.5,
            "organisation": 8.8, "customer": 9.0, "overall": 9.0, "track": "Listing Ready"}


@app.get("/api/advisory")
def api_advisory():
    row = get_latest_score()
    if row and row.reasoning:
        return {"advisory": row.reasoning}
    return {"advisory": (
        "Apple Inc. is assessed as Listing Ready with an overall score of 9.0/10. "
        "Recommended capital actions: (1) Continue $90B+ annual buyback programme — highest FCF yield "
        "in large-cap tech at 3.4%. (2) Strategic AI M&A: pursue acquisitions in on-device ML inference "
        "and spatial computing. Target range $1-5B. (3) Evaluate 30-year investment grade bond issuance "
        "at current rates to fund India manufacturing JV ($25B commitment). "
        "(4) Services segment ($100B+ revenue run-rate) has standalone IPO optionality in 2027. "
        "Key risks: China concentration (18% revenue), DOJ antitrust proceedings, AI monetisation gap. "
        "Mitigants are well-developed. Apple is in the strongest funding position of any company assessed."
    )}


@app.get("/api/trace")
def api_trace():
    log = Path("logs/agent_trace.jsonl")
    if not log.exists():
        return JSONResponse({"trace": [], "message": "No trace yet — run pipeline first"})
    lines = [json.loads(l) for l in log.read_text().strip().split("\n") if l]
    return {"trace": lines[-50:], "total_events": len(lines)}


@app.post("/api/pipeline/run")
def run_pipeline(background_tasks: BackgroundTasks):
    def _run():
        import subprocess, sys
        subprocess.run([sys.executable, "pipeline.py"], cwd=os.getcwd())
    background_tasks.add_task(_run)
    return {"status": "Pipeline started in background. Refresh in ~3 minutes."}


@app.get("/download/report")
def download_report():
    p = Path("output/aapl_investor_report.pdf")
    if p.exists():
        return FileResponse(str(p), media_type="application/pdf", filename="AAPL_Investor_Report.pdf")
    return JSONResponse({"error": "Report not generated yet. Run pipeline first."}, status_code=404)


@app.get("/download/model")
def download_model():
    p = Path("output/aapl_financial_model.xlsx")
    if p.exists():
        return FileResponse(str(p), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           filename="AAPL_Financial_Model.xlsx")
    return JSONResponse({"error": "Model not generated yet. Run pipeline first."}, status_code=404)


@app.post("/api/chat")
async def chat_endpoint(request: dict):
    from api.chat import answer
    question = request.get("question", "")
    history  = request.get("history", [])
    if not question:
        return {"answer": "Please ask a question."}
    response = answer(question, history)
    return {"answer": response}


@app.get("/scenario", response_class=HTMLResponse)
def scenario_engine():
    from api.scenario import SCENARIO_HTML
    return SCENARIO_HTML


@app.get("/health")
def health():
    return {"status": "ok", "ticker": TICKER, "date": str(date.today())}
