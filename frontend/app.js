const marketsEl = document.querySelector("#markets");
const detailEl = document.querySelector("#detail");
const searchEl = document.querySelector("#search");
const countEl = document.querySelector("#market-count");
const connectionEl = document.querySelector("#connection");
let markets = [];
let marketSocket = null;
let heartbeatTimer = null;
let reconnectTimer = null;
let reconnectDelay = 1000;
const livePrices = new Map();

function fmt(value) {
  const n = Number(value);
  return Number.isFinite(n) ? n.toLocaleString(undefined, {maximumFractionDigits: 2}) : "—";
}
function cents(value) {
  const n = Number(value);
  return Number.isFinite(n) ? (n * 100).toFixed(1) + "¢" : "—";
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
function displayPrice(token) {
  return livePrices.has(token) ? cents(livePrices.get(token)) : "—";
}
function renderMarkets() {
  const query = searchEl.value.trim().toLowerCase();
  const filtered = markets.filter(m => m.question.toLowerCase().includes(query));
  countEl.textContent = filtered.length + " markets";
  marketsEl.innerHTML = filtered.map(m => {
    const yes = m.tokens.find(t => t.outcome.toLowerCase() === "yes");
    const no = m.tokens.find(t => t.outcome.toLowerCase() === "no");
    const yesPrice = yes?.token_id && livePrices.has(yes.token_id) ? displayPrice(yes.token_id) : cents(yes?.price);
    const noPrice = no?.token_id && livePrices.has(no.token_id) ? displayPrice(no.token_id) : cents(no?.price);
    return `<article class="market">
      <div class="market-head"><span class="tag">ACTIVE</span><span class="muted">24h volume: $${fmt(m.volume_24h)}</span></div>
      <h3>${escapeHtml(m.question)}</h3>
      <div class="outcomes">
        <button class="outcome yes" data-token="${escapeHtml(yes?.token_id || "")}" data-market="${escapeHtml(m.id)}">YES <b>${yesPrice}</b></button>
        <button class="outcome no" data-token="${escapeHtml(no?.token_id || "")}" data-market="${escapeHtml(m.id)}">NO <b>${noPrice}</b></button>
      </div>
      <div class="market-foot"><span>Liquidity: $${fmt(m.liquidity)}</span><button class="analyze" data-token="${escapeHtml(yes?.token_id || "")}" data-question="${escapeHtml(m.question)}">Analyze YES book →</button></div>
    </article>`;
  }).join("") || '<div class="empty">No markets match this search.</div>';
}
function allTokenIds() {
  return [...new Set(markets.flatMap(m => m.tokens.map(t => t.token_id).filter(Boolean)))];
}
function stopMarketSocket() {
  clearInterval(heartbeatTimer);
  clearTimeout(reconnectTimer);
  heartbeatTimer = null;
  reconnectTimer = null;
  if (marketSocket) {
    marketSocket.onclose = null;
    marketSocket.close();
    marketSocket = null;
  }
}
function connectMarketSocket() {
  stopMarketSocket();
  const assets = allTokenIds();
  if (!assets.length) return;
  try {
    marketSocket = new WebSocket("wss://ws-subscriptions-clob.polymarket.com/ws/market");
  } catch {
    connectionEl.textContent = "Live feed unavailable · snapshot mode";
    scheduleReconnect();
    return;
  }
  marketSocket.onopen = () => {
    reconnectDelay = 1000;
    connectionEl.textContent = "API connected · live feed connected";
    marketSocket.send(JSON.stringify({assets_ids: assets, type: "market"}));
    heartbeatTimer = setInterval(() => {
      if (marketSocket?.readyState === WebSocket.OPEN) marketSocket.send("PING");
    }, 10000);
  };
  marketSocket.onmessage = event => {
    if (event.data === "PONG") return;
    try {
      const payload = JSON.parse(event.data);
      (Array.isArray(payload) ? payload : [payload]).forEach(handleMarketEvent);
    } catch {
      // Ignore malformed frames; the next valid snapshot/update can recover the display.
    }
  };
  marketSocket.onerror = () => {
    connectionEl.textContent = "Live feed reconnecting…";
  };
  marketSocket.onclose = () => {
    clearInterval(heartbeatTimer);
    heartbeatTimer = null;
    connectionEl.textContent = "API connected · live feed reconnecting…";
    scheduleReconnect();
  };
}
function scheduleReconnect() {
  clearTimeout(reconnectTimer);
  reconnectTimer = setTimeout(connectMarketSocket, reconnectDelay);
  reconnectDelay = Math.min(reconnectDelay * 2, 30000);
}
function setLivePrice(assetId, price) {
  const value = Number(price);
  if (!assetId || !Number.isFinite(value) || value < 0 || value > 1) return;
  livePrices.set(assetId, value);
  const market = markets.find(m => m.tokens.some(t => t.token_id === assetId));
  if (!market) return;
  const outcome = market.tokens.find(t => t.token_id === assetId);
  const button = [...marketsEl.querySelectorAll("button[data-token]")].find(el => el.dataset.token === assetId);
  if (button) button.querySelector("b").textContent = cents(value);
}
function handleMarketEvent(message) {
  if (!message || typeof message !== "object") return;
  if (message.event_type === "book") {
    const bids = (message.bids || []).map(x => Number(x.price)).filter(Number.isFinite);
    const asks = (message.asks || []).map(x => Number(x.price)).filter(Number.isFinite);
    if (bids.length && asks.length) setLivePrice(message.asset_id, (Math.max(...bids) + Math.min(...asks)) / 2);
  } else if (message.event_type === "best_bid_ask") {
    const bid = Number(message.best_bid);
    const ask = Number(message.best_ask);
    if (Number.isFinite(bid) && Number.isFinite(ask)) setLivePrice(message.asset_id, (bid + ask) / 2);
  } else if (message.event_type === "last_trade_price") {
    setLivePrice(message.asset_id, message.price);
  } else if (message.event_type === "price_change") {
    (message.price_changes || []).forEach(change => {
      const bid = Number(change.best_bid);
      const ask = Number(change.best_ask);
      if (Number.isFinite(bid) && Number.isFinite(ask) && ask >= bid) {
        setLivePrice(change.asset_id, (bid + ask) / 2);
      }
    });
  }
}
async function loadMarkets() {
  marketsEl.innerHTML = '<div class="empty">Loading markets…</div>';
  try {
    const data = await api("/api/markets?limit=80");
    markets = data.markets || [];
    connectionEl.textContent = "Connected to public API · starting live feed…";
    renderMarkets();
    connectMarketSocket();
  } catch (error) {
    connectionEl.textContent = "API unavailable";
    marketsEl.innerHTML = '<div class="empty error">' + escapeHtml(error.message) + "</div>";
  }
}
async function analyze(tokenId, question, outcome = "YES") {
  if (!tokenId) { detailEl.classList.remove("hidden"); detailEl.textContent = "No outcome token ID is available for this market."; return; }
  detailEl.classList.remove("hidden");
  detailEl.innerHTML = '<p class="muted">Analyzing order book…</p>';
  try {
    const result = await api("/api/analyze?token_id=" + encodeURIComponent(tokenId) + "&outcome=" + encodeURIComponent(outcome));
    detailEl.innerHTML = `<div class="detail-head"><div><p class="eyebrow">ORDER BOOK ANALYSIS · ${escapeHtml(outcome)} TOKEN</p><h2>${escapeHtml(question)}</h2></div><span class="decision ${result.decision.toLowerCase()}">${escapeHtml(result.decision)}</span></div>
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
  else { const outcome = button.classList.contains("yes") ? "YES" : "NO"; analyze(button.dataset.token, button.closest(".market").querySelector("h3").textContent + " — " + outcome, outcome); }
});
searchEl.addEventListener("input", renderMarkets);
document.querySelector("#refresh").addEventListener("click", loadMarkets);
window.addEventListener("beforeunload", stopMarketSocket);
loadMarkets();
