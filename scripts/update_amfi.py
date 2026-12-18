<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Fund Finder (Internal)</title>
<style>
  :root { --ink:#1b2333; --muted:#6a7387; --line:#e1e5ee; --bg:#f4f6fa; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; background:var(--bg); color:var(--ink); }
  header { background:#12203a; color:#fff; padding:16px 22px; }
  header h1 { margin:0; font-size:19px; }
  header p { margin:4px 0 0; font-size:12.5px; opacity:.8; }
  main { max-width:1100px; margin:0 auto; padding:18px; }
  .panel { background:#fff; border:1px solid var(--line); border-radius:12px; padding:14px 16px; margin-bottom:14px; }
  .controls { display:grid; grid-template-columns:2fr 1fr 1fr; gap:10px; margin-bottom:12px; }
  @media (max-width:760px){ .controls { grid-template-columns:1fr; } }
  input, select { width:100%; padding:8px 10px; border:1px solid var(--line); border-radius:7px; font:inherit; font-size:14px; }
  table { width:100%; border-collapse:collapse; font-size:13.5px; }
  th, td { text-align:left; padding:7px 6px; border-bottom:1px solid var(--line); }
  th { color:var(--muted); font-size:11.5px; text-transform:uppercase; letter-spacing:.04em; }
  td.num, th.num { text-align:right; white-space:nowrap; }
  tr.pick { cursor:pointer; }
  tr.pick:hover { background:#f4f8ff; }
  .muted { color:var(--muted); font-size:12.5px; }
  .big { font-size:20px; font-weight:650; }
  .grid3 { display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin-top:10px; }
  .box { border:1px solid var(--line); border-radius:9px; padding:10px; text-align:center; }
  .wrap { max-height:62vh; overflow:auto; }
</style>
</head>
<body>
<header>
  <h1>Fund Finder</h1>
  <p>Every mutual fund scheme. Click a fund to see its 1, 3 and 5 year returns. Reference data for advisers, not a recommendation.</p>
</header>
<main>
  <div class="panel" id="detail">
    <div class="muted">Click any fund in the list below to see its 1, 3 and 5 year returns.</div>
  </div>
  <div class="panel">
    <div class="controls">
      <input id="q" type="search" placeholder="Search scheme name, AMC or ISIN">
      <select id="cat"><option value="">All categories</option></select>
      <select id="sort">
        <option value="name">Sort: name</option>
        <option value="nav">Sort: NAV (high first)</option>
        <option value="r3">Sort: 3y return (high first)</option>
        <option value="r5">Sort: 5y return (high first)</option>
      </select>
    </div>
    <div class="muted" id="status">Loading data...</div>
    <div class="wrap">
      <table>
        <thead><tr><th>Scheme</th><th>AMC</th><th class="num">NAV</th></tr></thead>
        <tbody id="rows"></tbody>
      </table>
    </div>
  </div>
</main>
<script>
let all = [];
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pctTxt = v => (v === null || v === undefined) ? "n/a" : v.toFixed(2) + "%";

function render() {
  const q = $("q").value.trim().toLowerCase();
  const cat = $("cat").value;
  const sort = $("sort").value;
  let list = all.filter(s =>
    (!cat || s.category === cat) &&
    (!q || (s.name + " " + s.amc + " " + s.isin + " " + s.code).toLowerCase().includes(q)));
  if (sort === "name") list.sort((a, b) => a.name.localeCompare(b.name));
  else if (sort === "nav") list.sort((a, b) => b.nav - a.nav);
  else list.sort((a, b) => (b[sort] ?? -Infinity) - (a[sort] ?? -Infinity));
  const shown = list.slice(0, 500);
  $("rows").innerHTML = shown.map(s => `<tr class="pick" data-code="${esc(s.code)}">
      <td>${esc(s.name)}</td><td class="muted">${esc(s.amc)}</td>
      <td class="num">${s.nav.toFixed(2)}</td></tr>`).join("");
  $("status").textContent = `${list.length} schemes match${list.length > shown.length ? " (showing first 500, refine the search)" : ""}.`;
}

function showFund(code) {
  const s = all.find(x => x.code === code);
  if (!s) return;
  $("detail").innerHTML = `
    <div class="big">${esc(s.name)}</div>
    <div class="muted">${esc(s.amc)} · ${esc(s.category)} · NAV ${s.nav.toFixed(2)} on ${esc(s.navDate)}</div>
    <div class="grid3">
      <div class="box"><div class="muted">1 year</div><div class="big">${pctTxt(s.r1)}</div></div>
      <div class="box"><div class="muted">3 years (CAGR)</div><div class="big">${pctTxt(s.r3)}</div></div>
      <div class="box"><div class="muted">5 years (CAGR)</div><div class="big">${pctTxt(s.r5)}</div></div>
    </div>
    <p class="muted">Calculated from the fund's full NAV history. n/a means the fund did not exist on that date. Past returns do not predict future returns.</p>`;
}

$("rows").addEventListener("click", e => {
  const tr = e.target.closest("tr[data-code]");
  if (tr) showFund(tr.dataset.code);
});

fetch("data/schemes.json", { cache: "no-store" })
  .then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
  .then(d => {
    all = d.schemes;
    const cats = [...new Set(all.map(s => s.category).filter(Boolean))].sort();
    $("cat").insertAdjacentHTML("beforeend", cats.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join(""));
    $("status").textContent = `NAV date ${d.navDate}. Returns calculated ${d.generated}.`;
    render();
  })
  .catch(e => { $("status").textContent = "Could not load data/schemes.json (" + e.message + ")."; });

["q", "cat", "sort"].forEach(id => $(id).addEventListener("input", render));
</script>
</body>
</html>
