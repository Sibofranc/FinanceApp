// Dashboard: loads the signed-in user's data and renders it.
// MVC: have your controller return JSON at GET /api/dashboard for the current user only.
(() => {
  const $ = id => document.getElementById(id);
  const money = n => (n < 0 ? "-$" : "$") + Math.abs(Math.round(n)).toLocaleString("en-US");
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // Demo data, used only when the API isn't available yet. Remove once your endpoint exists.
  const DEMO = {
    name: "Alex", period: "December 2026",
    netWorth: 48200, lastMonthNetWorth: 46900,
    income: 4800, spent: 3650, monthlySurplus: 1150,
    budget: [
      { category: "Housing", limit: 1500, spent: 1500 },
      { category: "Groceries", limit: 500, spent: 430 },
      { category: "Transport", limit: 250, spent: 290 },
      { category: "Dining out", limit: 300, spent: 190 },
      { category: "Fun", limit: 200, spent: 90 }
    ],
    // Economic inputs from your own service; each scenario adjusts return, inflation and income
    factors: [
      { name: "Policy interest rate", value: "4.25%", note: "Raises savings yield" },
      { name: "Inflation (annual)", value: "3.1%", note: "Reduces buying power" },
      { name: "Market outlook", value: "Neutral", note: "Base-case 5% return" }
    ],
    scenarios: [
      { id: "base", label: "Current conditions", ret: 5, inf: 3.1, income: 0 },
      { id: "high", label: "Rates stay high", ret: 4.2, inf: 2.4, income: 0 },
      { id: "slow", label: "Slowdown", ret: 2, inf: 2, income: -0.15 }
    ]
  };

  async function load() {
    try {
      const res = await fetch("/api/dashboard", { credentials: "same-origin", headers: { Accept: "application/json" } });
      if (res.status === 401) { location.href = "/login?returnUrl=/dashboard"; return null; }
      if (!res.ok) throw new Error(res.status);
      return await res.json();
    } catch (e) {
      console.warn("Using demo data:", e);
      return DEMO;
    }
  }

  function project(d, sc, years = 10) {
    const m = sc.ret / 100 / 12, save = d.monthlySurplus + d.income * sc.income;
    let bal = d.netWorth; const pts = [bal];
    for (let mo = 1; mo <= years * 12; mo++) {
      bal = bal * (1 + m) + Math.max(save, 0);
      if (mo % 12 === 0) pts.push(bal / Math.pow(1 + sc.inf / 100, mo / 12));
    }
    return pts; // in today's dollars
  }

  function drawChart(d, active) {
    const W = 560, H = 260, pl = 54, pr = 12, pt = 14, pb = 28;
    const base = project(d, d.scenarios[0]), cur = project(d, active);
    const max = Math.max(...base, ...cur) * 1.05, min = Math.min(d.netWorth, ...cur) * 0.9;
    const X = i => pl + (i / 10) * (W - pl - pr);
    const Y = v => H - pb - ((v - min) / (max - min)) * (H - pt - pb);
    const line = s => s.map((v, i) => (i ? "L" : "M") + X(i).toFixed(1) + " " + Y(v).toFixed(1)).join(" ");
    let g = "";
    for (let i = 0; i <= 4; i++) {
      const v = min + ((max - min) * i) / 4;
      g += `<line x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="#e6ecf0"/><text x="${pl - 8}" y="${Y(v) + 4}" font-size="11" text-anchor="end" fill="#5b6b7e">$${Math.round(v / 1000)}k</text>`;
    }
    for (let y = 0; y <= 10; y += 2) g += `<text x="${X(y)}" y="${H - 8}" font-size="11" text-anchor="middle" fill="#5b6b7e">${y === 0 ? "Now" : y + "y"}</text>`;
    if (active.id !== d.scenarios[0].id) g += `<path d="${line(base)}" fill="none" stroke="#9fb0bf" stroke-width="2" stroke-dasharray="5 4"/>`;
    g += `<path d="${line(cur)}" fill="none" stroke="#0b7f86" stroke-width="3"/>`;
    $("chart").innerHTML = g;
    const diff = cur[10] - base[10];
    $("proj-sub").textContent = `In 10 years: ${money(cur[10])} in today's dollars` +
      (active.id === d.scenarios[0].id ? "." : ` (${diff >= 0 ? "+" : ""}${money(diff)} vs. current conditions).`);
  }

  function render(d) {
    $("greeting").textContent = `Welcome back, ${d.name}`;
    $("period").textContent = d.period;
    const delta = d.netWorth - d.lastMonthNetWorth, rate = Math.round((d.monthlySurplus / d.income) * 100);
    const five = project(d, d.scenarios[0], 5)[5];
    $("strip").innerHTML = [
      ["Net worth", money(d.netWorth), `<span class="${delta >= 0 ? "up" : "down"}">${delta >= 0 ? "+" : ""}${money(delta)} this month</span>`],
      ["Left to save this month", money(d.income - d.spent), `${money(d.spent)} spent of ${money(d.income)}`],
      ["Savings rate", rate + "%", "of monthly income"],
      ["Projected in 5 years", money(five), "today's dollars"]
    ].map(([k, v, s]) => `<div><div class="k">${k}</div><div class="v">${v}</div><div class="d">${s}</div></div>`).join("");

    $("budget").innerHTML = d.budget.length ? d.budget.map(b => {
      const pct = Math.min(100, Math.round((b.spent / b.limit) * 100));
      const cls = b.spent > b.limit ? "over" : pct >= 85 ? "near" : "";
      const note = b.spent > b.limit ? `${money(b.spent - b.limit)} over` : `${money(b.limit - b.spent)} left`;
      return `<div class="bar ${cls}"><div class="row"><span>${esc(b.category)}</span><span>${note}</span></div><div class="track"><div class="fill" style="width:${pct}%"></div></div></div>`;
    }).join("") : `<p class="empty">No budget yet. <a href="/budget">Set your first category limit.</a></p>`;

    $("eco-sub").textContent = "Pick a scenario above to see how these could change your outlook.";
    $("factors").innerHTML = d.factors.map(f => `<li><span>${esc(f.name)}<small>${esc(f.note)}</small></span><strong>${esc(f.value)}</strong></li>`).join("");

    let active = d.scenarios[0];
    $("tabs").innerHTML = d.scenarios.map(s => `<button type="button" data-id="${esc(s.id)}" aria-pressed="${s.id === active.id}">${esc(s.label)}</button>`).join("");
    $("tabs").addEventListener("click", e => {
      const btn = e.target.closest("button"); if (!btn) return;
      active = d.scenarios.find(s => s.id === btn.dataset.id);
      $("tabs").querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b === btn));
      drawChart(d, active);
    });
    drawChart(d, active);
  }

    window.addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
  load().then(d => d && render(d));
})();
