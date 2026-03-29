"""
Standalone interactive scenario engine — paste this into api/main.py
as a new route, or run directly: python -m api.scenario
"""

SCENARIO_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AAPL Scenario Engine</title>
<script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#0f1117;color:#e8e8e8;min-height:100vh}
.header{background:linear-gradient(135deg,#1a1f35,#1f3864);padding:20px 32px;border-bottom:1px solid #2e75b6;display:flex;align-items:center;justify-content:space-between}
.header h1{font-size:20px;font-weight:700;color:#fff}
.header p{font-size:12px;color:#8899bb;margin-top:3px}
.back{color:#5b9bd5;font-size:13px;text-decoration:none;border:1px solid #2e75b6;padding:6px 14px;border-radius:6px}
.back:hover{background:#1a2a4a}
.layout{display:grid;grid-template-columns:340px 1fr;gap:0;min-height:calc(100vh - 70px)}
.controls{background:#13161f;border-right:1px solid #1e2530;padding:24px;overflow-y:auto}
.controls h2{font-size:13px;color:#8899bb;text-transform:uppercase;letter-spacing:.5px;margin-bottom:20px}
.driver{margin-bottom:22px}
.driver-header{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}
.driver-label{font-size:13px;font-weight:600;color:#ddd}
.driver-value{font-size:14px;font-weight:700;color:#5b9bd5;min-width:52px;text-align:right}
.driver input[type=range]{width:100%;accent-color:#2e75b6;cursor:pointer;height:4px}
.driver-desc{font-size:11px;color:#556;margin-top:4px}
.divider{border:none;border-top:1px solid #1e2530;margin:20px 0}
.reset-btn{width:100%;padding:10px;background:#1a2a4a;border:1px solid #2e75b6;color:#5b9bd5;border-radius:8px;cursor:pointer;font-size:13px;font-weight:600}
.reset-btn:hover{background:#2e75b6;color:#fff}
.main{padding:24px;display:flex;flex-direction:column;gap:20px}
.valuation-banner{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}
.val-card{background:#1a1f2e;border:1px solid #2a3040;border-radius:10px;padding:16px;text-align:center;position:relative;overflow:hidden}
.val-card.highlight{border-color:#2e75b6;background:#0d1829}
.val-label{font-size:11px;color:#667;text-transform:uppercase;letter-spacing:.5px;margin-bottom:6px}
.val-price{font-size:32px;font-weight:700;color:#fff;margin-bottom:2px;transition:color .3s}
.val-price.up{color:#70ad47}
.val-price.down{color:#e05a5a}
.val-ev{font-size:12px;color:#556}
.val-badge{position:absolute;top:8px;right:8px;font-size:10px;font-weight:600;padding:2px 8px;border-radius:4px}
.badge-base{background:#1a2a4a;color:#5b9bd5}
.badge-up{background:#1a3a1a;color:#70ad47}
.badge-down{background:#3a1a1a;color:#e05a5a}
.charts-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.chart-card{background:#1a1f2e;border:1px solid #2a3040;border-radius:10px;padding:16px}
.chart-card h3{font-size:12px;color:#8899bb;margin-bottom:10px;font-weight:600;text-transform:uppercase;letter-spacing:.3px}
.waterfall-card{background:#1a1f2e;border:1px solid #2a3040;border-radius:10px;padding:16px}
.waterfall-card h3{font-size:12px;color:#8899bb;margin-bottom:10px;font-weight:600;text-transform:uppercase;letter-spacing:.3px}
.sensitivity-wrap{background:#1a1f2e;border:1px solid #2a3040;border-radius:10px;padding:16px}
.sensitivity-wrap h3{font-size:12px;color:#8899bb;margin-bottom:12px;font-weight:600;text-transform:uppercase;letter-spacing:.3px}
.sens-table{width:100%;border-collapse:collapse;font-size:12px}
.sens-table th{background:#0d1829;color:#8899bb;padding:6px 10px;text-align:center;font-weight:600}
.sens-table td{padding:6px 10px;text-align:center;border:1px solid #1e2530}
.sens-low{background:#3a1a1a;color:#e05a5a}
.sens-mid{background:#1a2a4a;color:#5b9bd5}
.sens-high{background:#1a3a1a;color:#70ad47}
.sens-current{border:2px solid #ed7d31 !important}
.footer-note{font-size:11px;color:#445;text-align:center;padding:8px}
</style>
</head>
<body>

<div class="header">
  <div>
    <h1>Apple Inc. (AAPL) — Live Scenario Engine</h1>
    <p>Drag any driver and watch the DCF valuation update instantly. Not investment advice.</p>
  </div>
  <a href="/" class="back">← Dashboard</a>
</div>

<div class="layout">

  <!-- ── LEFT: CONTROLS ── -->
  <div class="controls">
    <h2>Key Value Drivers</h2>

    <div class="driver">
      <div class="driver-header">
        <span class="driver-label">Revenue CAGR (5yr)</span>
        <span class="driver-value" id="val-cagr">6.0%</span>
      </div>
      <input type="range" id="cagr" min="0" max="20" step="0.5" value="6" oninput="update()">
      <div class="driver-desc">Base: 6% | Upside: 10% | Downside: 2%</div>
    </div>

    <div class="driver">
      <div class="driver-header">
        <span class="driver-label">EBITDA Margin</span>
        <span class="driver-value" id="val-margin">34.4%</span>
      </div>
      <input type="range" id="margin" min="20" max="50" step="0.5" value="34.4" oninput="update()">
      <div class="driver-desc">FY24 actual: 34.4% | Services mix drives expansion</div>
    </div>

    <div class="driver">
      <div class="driver-header">
        <span class="driver-label">FCF Conversion</span>
        <span class="driver-value" id="val-fcf">81%</span>
      </div>
      <input type="range" id="fcf" min="50" max="100" step="1" value="81" oninput="update()">
      <div class="driver-desc">FCF as % of EBITDA. FY24: 81%</div>
    </div>

    <hr class="divider">
    <h2 style="margin-bottom:20px">Discount Rate</h2>

    <div class="driver">
      <div class="driver-header">
        <span class="driver-label">WACC</span>
        <span class="driver-value" id="val-wacc">9.0%</span>
      </div>
      <input type="range" id="wacc" min="6" max="15" step="0.25" value="9" oninput="update()">
      <div class="driver-desc">Weighted avg cost of capital. 10Y Treasury: ~4.3%</div>
    </div>

    <div class="driver">
      <div class="driver-header">
        <span class="driver-label">Terminal Growth Rate</span>
        <span class="driver-value" id="val-tg">2.5%</span>
      </div>
      <input type="range" id="tg" min="0.5" max="5" step="0.25" value="2.5" oninput="update()">
      <div class="driver-desc">Gordon Growth. Must be less than WACC.</div>
    </div>

    <hr class="divider">
    <h2 style="margin-bottom:20px">Capital Structure</h2>

    <div class="driver">
      <div class="driver-header">
        <span class="driver-label">Net Debt ($B)</span>
        <span class="driver-value" id="val-debt">71B</span>
      </div>
      <input type="range" id="debt" min="-100" max="200" step="5" value="71" oninput="update()">
      <div class="driver-desc">FY24 actual: $71B net debt (debt minus cash)</div>
    </div>

    <hr class="divider">
    <button class="reset-btn" onclick="resetAll()">Reset to Base Case</button>
    <div style="margin-top:10px;font-size:11px;color:#445;text-align:center">
      Shares outstanding: 15.1B | Base revenue: $391B
    </div>
  </div>

  <!-- ── RIGHT: OUTPUT ── -->
  <div class="main">

    <!-- Valuation cards -->
    <div class="valuation-banner">
      <div class="val-card">
        <div class="val-badge badge-down">Downside</div>
        <div class="val-label">Implied share price</div>
        <div class="val-price" id="price-down">$74</div>
        <div class="val-ev" id="ev-down">EV: $1,157B</div>
      </div>
      <div class="val-card highlight">
        <div class="val-badge badge-base">Your scenario</div>
        <div class="val-label">Implied share price</div>
        <div class="val-price" id="price-base">$138</div>
        <div class="val-ev" id="ev-base">EV: $2,099B</div>
      </div>
      <div class="val-card">
        <div class="val-badge badge-up">Upside</div>
        <div class="val-label">Implied share price</div>
        <div class="val-price" id="price-up">$217</div>
        <div class="val-ev" id="ev-up">EV: $3,268B</div>
      </div>
    </div>

    <!-- Charts -->
    <div class="charts-grid">
      <div class="chart-card">
        <h3>Revenue forecast ($B)</h3>
        <div id="chart-rev" style="height:220px"></div>
      </div>
      <div class="chart-card">
        <h3>Free cash flow ($B)</h3>
        <div id="chart-fcf" style="height:220px"></div>
      </div>
    </div>

    <!-- Waterfall -->
    <div class="waterfall-card">
      <h3>DCF bridge — value components ($B)</h3>
      <div id="chart-waterfall" style="height:200px"></div>
    </div>

    <!-- Sensitivity table -->
    <div class="sensitivity-wrap">
      <h3>Sensitivity — implied share price ($) | WACC vs terminal growth</h3>
      <div id="sens-table-wrap"></div>
    </div>

    <div class="footer-note">
      Disclaimer: Student hackathon project. Not investment advice. DCF is simplified — does not model segment-level revenue or working capital changes.
      Sources: Apple 10-K FY2024, yfinance. Uncertainty is explicitly labelled.
    </div>
  </div>
</div>

<script>
const BASE_REV   = 391;   // $B
const SHARES     = 15.12; // B shares
const YEARS      = 5;

const DARK = {
  paper_bgcolor:'transparent', plot_bgcolor:'transparent',
  font:{color:'#aaa',size:11}, margin:{t:10,b:36,l:50,r:10},
  xaxis:{gridcolor:'#1e2530',color:'#667',tickfont:{size:10}},
  yaxis:{gridcolor:'#1e2530',color:'#667',tickfont:{size:10}}
};

function getVals() {
  return {
    cagr:  parseFloat(document.getElementById('cagr').value)  / 100,
    margin:parseFloat(document.getElementById('margin').value) / 100,
    fcf:   parseFloat(document.getElementById('fcf').value)    / 100,
    wacc:  parseFloat(document.getElementById('wacc').value)   / 100,
    tg:    parseFloat(document.getElementById('tg').value)     / 100,
    debt:  parseFloat(document.getElementById('debt').value),
  };
}

function dcf(v, cagr_override) {
  const cagr = cagr_override !== undefined ? cagr_override : v.cagr;
  const wacc = Math.max(v.wacc, v.tg + 0.005); // ensure wacc > tg
  let revs = [], fcfs = [], pvs = [];
  let rev = BASE_REV;
  for (let i = 1; i <= YEARS; i++) {
    rev = rev * (1 + cagr);
    const ebitda = rev * v.margin;
    const fcf    = ebitda * v.fcf;
    const pv     = fcf / Math.pow(1 + wacc, i);
    revs.push(rev); fcfs.push(fcf); pvs.push(pv);
  }
  const lastFCF    = fcfs[YEARS-1];
  const termVal    = lastFCF * (1 + v.tg) / (wacc - v.tg);
  const pvTerm     = termVal / Math.pow(1 + wacc, YEARS);
  const pvFCFs     = pvs.reduce((a,b) => a+b, 0);
  const ev         = pvFCFs + pvTerm;
  const equity     = ev - v.debt;
  const price      = equity / SHARES;
  return { revs, fcfs, pvs, pvFCFs, pvTerm, ev, equity, price, termVal };
}

function fmt(n, dec=0) {
  if (n === undefined || isNaN(n)) return 'N/A';
  return '$' + n.toFixed(dec).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
}

let prevPrice = 138;

function update() {
  const v = getVals();

  // Update labels
  document.getElementById('val-cagr').textContent   = (v.cagr*100).toFixed(1)+'%';
  document.getElementById('val-margin').textContent = (v.margin*100).toFixed(1)+'%';
  document.getElementById('val-fcf').textContent    = (v.fcf*100).toFixed(0)+'%';
  document.getElementById('val-wacc').textContent   = (v.wacc*100).toFixed(2)+'%';
  document.getElementById('val-tg').textContent     = (v.tg*100).toFixed(2)+'%';
  document.getElementById('val-debt').textContent   = v.debt+'B';

  // Base scenario
  const base = dcf(v);
  const down = dcf({...v, cagr: Math.max(0, v.cagr - 0.04), margin: v.margin - 0.04, wacc: v.wacc + 0.01});
  const up   = dcf({...v, cagr: v.cagr + 0.04, margin: v.margin + 0.03, wacc: v.wacc - 0.005});

  // Price cards
  const priceEl = document.getElementById('price-base');
  priceEl.textContent = fmt(base.price, 0);
  priceEl.className = 'val-price' + (base.price > prevPrice ? ' up' : base.price < prevPrice ? ' down' : '');
  setTimeout(() => priceEl.className = 'val-price', 600);
  prevPrice = base.price;

  document.getElementById('price-down').textContent = fmt(down.price, 0);
  document.getElementById('price-up').textContent   = fmt(up.price, 0);
  document.getElementById('ev-base').textContent    = 'EV: $' + base.ev.toFixed(0) + 'B';
  document.getElementById('ev-down').textContent    = 'EV: $' + down.ev.toFixed(0) + 'B';
  document.getElementById('ev-up').textContent      = 'EV: $' + up.ev.toFixed(0) + 'B';

  const years = [2020,2021,2022,2023,2024];
  const hist  = [274,366,394,383,391];
  const projYears = [2025,2026,2027,2028,2029];

  // Revenue chart
  Plotly.react('chart-rev', [
    {x:years, y:hist, type:'bar', name:'Historical', marker:{color:'#2e75b6'}},
    {x:projYears, y:base.revs.map(r=>+r.toFixed(1)), type:'bar', name:'Forecast', marker:{color:'#ed7d31',opacity:0.75}},
  ], {...DARK, barmode:'group', showlegend:true,
    legend:{x:0,y:1,font:{size:10},bgcolor:'transparent'},
    yaxis:{...DARK.yaxis, tickprefix:'$', ticksuffix:'B'}
  }, {responsive:true, displayModeBar:false});

  // FCF chart
  Plotly.react('chart-fcf', [
    {x:[2020,2021,2022,2023,2024], y:[73,93,111,100,109],
     fill:'tozeroy', mode:'lines+markers', name:'Historical',
     line:{color:'#70ad47',width:2}, fillcolor:'rgba(112,173,71,0.12)'},
    {x:projYears, y:base.fcfs.map(f=>+f.toFixed(1)),
     fill:'tozeroy', mode:'lines+markers', name:'Forecast',
     line:{color:'#ed7d31',width:2,dash:'dot'}, fillcolor:'rgba(237,125,49,0.08)'},
  ], {...DARK, showlegend:true,
    legend:{x:0,y:1,font:{size:10},bgcolor:'transparent'},
    yaxis:{...DARK.yaxis, tickprefix:'$', ticksuffix:'B'}
  }, {responsive:true, displayModeBar:false});

  // Waterfall
  Plotly.react('chart-waterfall', [{
    type:'waterfall', orientation:'v',
    x:['PV of FCFs (Yr 1-5)', 'Terminal value (PV)', 'Enterprise value', 'Less: net debt', 'Equity value'],
    y:[+base.pvFCFs.toFixed(1), +base.pvTerm.toFixed(1), 0, -v.debt, 0],
    measure:['relative','relative','total','relative','total'],
    text:[fmt(base.pvFCFs,0), fmt(base.pvTerm,0), fmt(base.ev,0), '-$'+Math.abs(v.debt)+'B', fmt(base.equity,0)],
    textposition:'outside',
    connector:{line:{color:'#2e75b6'}},
    increasing:{marker:{color:'#2e75b6'}},
    decreasing:{marker:{color:'#e05a5a'}},
    totals:{marker:{color:'#70ad47'}},
  }], {...DARK, margin:{t:10,b:60,l:60,r:10},
    xaxis:{...DARK.xaxis, tickfont:{size:10}},
    yaxis:{...DARK.yaxis, tickprefix:'$', ticksuffix:'B'}
  }, {responsive:true, displayModeBar:false});

  // Sensitivity table
  const waccs = [7,8,9,10,11,12];
  const tgs   = [1.5, 2.0, 2.5, 3.0, 3.5];
  let html = '<table class="sens-table"><tr><th>WACC \\ TG</th>';
  tgs.forEach(tg => { html += `<th>${tg.toFixed(1)}%</th>`; });
  html += '</tr>';
  waccs.forEach(w => {
    html += `<tr><th>${w}%</th>`;
    tgs.forEach(tg => {
      const r = dcf({...v, wacc:w/100, tg:tg/100});
      const p = r.price;
      const isCurrent = Math.abs(w - v.wacc*100) < 0.5 && Math.abs(tg - v.tg*100) < 0.4;
      let cls = p > 200 ? 'sens-high' : p < 120 ? 'sens-low' : 'sens-mid';
      if (isCurrent) cls += ' sens-current';
      html += `<td class="${cls}">${p > 0 ? fmt(p,0) : 'N/A'}</td>`;
    });
    html += '</tr>';
  });
  html += '</table>';
  document.getElementById('sens-table-wrap').innerHTML = html;
}

function resetAll() {
  document.getElementById('cagr').value   = 6;
  document.getElementById('margin').value = 34.4;
  document.getElementById('fcf').value    = 81;
  document.getElementById('wacc').value   = 9;
  document.getElementById('tg').value     = 2.5;
  document.getElementById('debt').value   = 71;
  update();
}

// Init
update();
</script>
</body>
</html>
"""
