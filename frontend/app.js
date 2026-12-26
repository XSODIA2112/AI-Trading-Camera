const marketsEl = document.querySelector("#markets");
const detailEl = document.querySelector("#detail");
const searchEl = document.querySelector("#search");
const countEl = document.querySelector("#market-count");
const connectionEl = document.querySelector("#connection");
let markets = [];

function fmt(value) {
  const n = Number(value);
  return Number.isFinite(n) ? n.toLocaleString(undefined, {maximumFractionDigits: 2}) : "—";
}
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
async function api(path) {
  const response = await fetch(path);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "Request failed");
  return payload;
}
function renderMarkets() {
  const query = searchEl.value.trim().toLowerCase();
  const filtered = markets.filter(m => m.question.toLowerCase().includes(query));
  countEl.textContent = filtered.length + " markets";
  marketsEl.innerHTML = filtered.map(m => {
    const yes = m.tokens.find(t => t.outcome.toLowerCase() === "yes");
    const no = m.tokens.find(t => t.outcome.toLowerCase() === "no");
    return `<article class="market">
      <div class="market-head"><span class="tag">ACTIVE</span><span class="muted">24h volume: $${fmt(m.volume_24h)}</span></div>
      <h3>${escapeHtml(m.question)}</h3>
      <div class="outcomes">
        <button class="outcome yes" data-token="${escapeHtml(yes?.token_id || "")}" data-market="${escapeHtml(m.id)}">YES <b>${yes?.price != null ? (Number(yes.price)*100).toFixed(1)+"¢" : "—"}</b></button>
        <button class="outcome no" data-token="${escapeHtml(no?.token_id || "")}" data-market="${escapeHtml(m.id)}">NO <b>${no?.price != null ? (Number(no.price)*100).toFixed(1)+"¢" : "—"}</b></button>
      </div>
      <div class="market-foot"><span>Liquidity: $${fmt(m.liquidity)}</span><button class="analyze" data-token="${escapeHtml(yes?.token_id || "")}" data-question="${escapeHtml(m.question)}">Analyze YES book →</button></div>
    </article>`;
  }).join("") || '<div class="empty">No markets match this search.</div>';
}
async function loadMarkets() {
  marketsEl.innerHTML = '<div class="empty">Loading markets…</div>';
  try {
    const data = await api("/api/markets?limit=80");
    markets = data.markets || [];
    connectionEl.textContent = "Connected to public API";
    renderMarkets();
  } catch (error) {
    connectionEl.textContent = "API unavailable";
    marketsEl.innerHTML = '<div class="empty error">' + escapeHtml(error.message) + "</div>";
  }
}
async function analyze(tokenId, question) {
  if (!tokenId) { detailEl.classList.remove("hidden"); detailEl.textContent = "No outcome token ID is available for this market."; return; }
  detailEl.classList.remove("hidden");
  detailEl.innerHTML = '<p class="muted">Analyzing order book…</p>';
  try {
    const result = await api("/api/analyze?token_id=" + encodeURIComponent(tokenId));
    detailEl.innerHTML = `<div class="detail-head"><div><p class="eyebrow">ORDER BOOK ANALYSIS</p><h2>${escapeHtml(question)}</h2></div><span class="decision ${result.decision.toLowerCase()}">${escapeHtml(result.decision)}</span></div>
      <p class="muted">${escapeHtml(result.reason)}</p>
      <div class="metrics">
        <div><small>Best bid</small><b>${fmt(result.best_bid)}</b></div>
        <div><small>Best ask</small><b>${fmt(result.best_ask)}</b></div>
        <div><small>Midpoint</small><b>${fmt(result.midpoint)}</b></div>
        <div><small>Spread</small><b>${fmt(result.spread)}</b></div>
        <div><small>Bid depth (top 5)</small><b>${fmt(result.bid_depth_top5)}</b></div>
        <div><small>Ask depth (top 5)</small><b>${fmt(result.ask_depth_top5)}</b></div>
        <div><small>Bid imbalance</small><b>${result.bid_imbalance == null ? "—" : (result.bid_imbalance*100).toFixed(1)+"%"}</b></div>
      </div>
      <p class="fine">Model: ${escapeHtml(result.model || "not available")}. Snapshot only; liquidity can change immediately.</p>`;
    detailEl.scrollIntoView({behavior:"smooth", block:"start"});
  } catch (error) {
    detailEl.innerHTML = '<p class="error">' + escapeHtml(error.message) + "</p>";
  }
}
marketsEl.addEventListener("click", event => {
  const button = event.target.closest("button[data-token]");
  if (!button) return;
  if (button.classList.contains("analyze")) analyze(button.dataset.token, button.dataset.question);
  else analyze(button.dataset.token, button.closest(".market").querySelector("h3").textContent + " — " + (button.classList.contains("yes") ? "YES" : "NO"));
});
searchEl.addEventListener("input", renderMarkets);
document.querySelector("#refresh").addEventListener("click", loadMarkets);
loadMarkets();
