const video = document.querySelector("#video");
const canvas = document.querySelector("#canvas");
const placeholder = document.querySelector("#cameraPlaceholder");
const startCamera = document.querySelector("#startCamera");
const stopCamera = document.querySelector("#stopCamera");
const toggleAnalysis = document.querySelector("#toggleAnalysis");
const statusText = document.querySelector("#status");
const details = document.querySelector("#details");
const indicatorsText = document.querySelector("#indicators");
const chartStatus = document.querySelector("#chartStatus");
const perspectiveStatus = document.querySelector("#perspectiveStatus");
const priceAxisStatus = document.querySelector("#priceAxisStatus");
const ohlcStatus = document.querySelector("#ohlcStatus");
const lastFrame = document.querySelector("#lastFrame");
const marketSymbol = document.querySelector("#marketSymbol");
const marketInterval = document.querySelector("#marketInterval");
const loadMarket = document.querySelector("#loadMarket");
const marketStatus = document.querySelector("#marketStatus");
const marketIndicators = document.querySelector("#marketIndicators");
const otcSymbol = document.querySelector("#otcSymbol");
const otcTimeframe = document.querySelector("#otcTimeframe");
const loadOtc = document.querySelector("#loadOtc");
const loadOtcSymbols = document.querySelector("#loadOtcSymbols");
const otcStatus = document.querySelector("#otcStatus");
const otcSymbols = document.querySelector("#otcSymbols");
const otcIndicators = document.querySelector("#otcIndicators");

let stream = null;
let timer = null;
let busy = false;

function setStatus(message) { statusText.textContent = message; }

async function openCamera() {
  try {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      throw new Error("Camera access requires HTTPS or localhost. Open http://127.0.0.1:8000 on this phone.");
    }
    stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } }
    });
    video.srcObject = stream;
    placeholder.hidden = true;
    startCamera.disabled = true;
    stopCamera.disabled = false;
    toggleAnalysis.disabled = false;
    setStatus("Camera ready. Start analysis to send one frame per second.");
  } catch (error) {
    setStatus("Could not open camera: " + error.message);
  }
}

function closeCamera() {
  stopAnalysis();
  if (stream) stream.getTracks().forEach(track => track.stop());
  stream = null;
  video.srcObject = null;
  placeholder.hidden = false;
  startCamera.disabled = false;
  stopCamera.disabled = true;
  toggleAnalysis.disabled = true;
  setStatus("Camera stopped.");
}

async function sendFrame() {
  if (busy || !stream || video.readyState < 2) return;
  busy = true;
  try {
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext("2d");
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", 0.82));
    if (!blob) throw new Error("Could not capture a camera frame.");
    const body = new FormData();
    body.append("frame", blob, "camera.jpg");
    const response = await fetch("/api/analyze", { method: "POST", body });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Analysis request failed.");
    document.querySelector(".decision").textContent = result.decision;
    setStatus(result.reason || "Frame received.");
    details.textContent = "Entry: unavailable · Duration: unavailable · Confidence: unavailable";
    const chart = result.chart || {};
    chartStatus.textContent = chart.detected
      ? "Visual chart regions: " + (chart.count || 0) + " candidate candles. " + (chart.reason || "")
      : "Chart inspection: " + (chart.reason || "No chart regions detected.");
    const region = chart.region || {};
    perspectiveStatus.textContent = "Perspective correction: not applied (experimental helper remains outside the live pipeline).";
    priceAxisStatus.textContent = "Price-axis OCR: " + (chart.price_levels_available
      ? "price levels reported by the detector."
      : "unavailable — OCR is not connected to live camera analysis.");
    ohlcStatus.textContent = chart.ohlc_available
      ? "OHLC validation: reported available by the analysis response."
      : "OHLC validation: unavailable — no calibrated screenshot OHLC is produced.";
    if (Number.isFinite(region.confidence)) {
      chartStatus.textContent += " ROI confidence gate: " + region.confidence +
        " (" + (region.method || "unknown method") + ").";
    }
    const values = result.indicators || {};
    const names = Object.keys(values);
    indicatorsText.textContent = names.length
      ? "Indicators: " + names.map(name => name.toUpperCase() + " " + values[name]).join(" · ")
      : "Indicators unavailable — no validated candles were extracted from this frame.";
    lastFrame.textContent = "Last frame: " + new Date().toLocaleTimeString();
  } catch (error) {
    setStatus("Analysis error: " + error.message);
  } finally {
    busy = false;
  }
}

async function loadForexMarket() {
  loadMarket.disabled = true;
  marketStatus.textContent = "Loading standard Forex candles...";
  try {
    const params = new URLSearchParams({
      symbol: marketSymbol.value,
      interval: marketInterval.value,
      outputsize: "100"
    });
    const response = await fetch("/api/market/candles?" + params.toString());
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Market data request failed.");
    if (result.market_type !== "FOREX_STANDARD" || result.otc !== false) {
      throw new Error("Provider market type could not be verified. Data rejected.");
    }
    marketStatus.textContent = result.source + " · " + result.symbol + " · " +
      result.interval + " · " + result.count + " candles · STANDARD FOREX (NOT OTC)";
    const values = result.indicators || {};
    const names = Object.keys(values);
    marketIndicators.textContent = names.length
      ? "Indicators: " + names.map(name => name.toUpperCase() + " " + values[name]).join(" · ")
      : result.analysis_reason || "Not enough validated candles for indicators.";
  } catch (error) {
    marketStatus.textContent = "Market data unavailable: " + error.message;
    marketIndicators.textContent = "No market indicators loaded.";
  } finally {
    loadMarket.disabled = false;
  }
}

async function loadOtcMarket() {
  loadOtc.disabled = true;
  otcStatus.textContent = "Loading Pocket Option OTC candles...";
  try {
    const params = new URLSearchParams({
      symbol: otcSymbol.value.trim(),
      tf: otcTimeframe.value,
      limit: "100"
    });
    const response = await fetch("/api/otc/candles?" + params.toString());
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "OTC data request failed.");
    if (result.market_type !== "POCKET_OPTION_OTC" || result.otc !== true || result.venue !== "otc") {
      throw new Error("Provider did not verify the Pocket Option OTC feed. Data rejected.");
    }
    otcStatus.textContent = result.source + " · " + result.symbol + " · " +
      result.timeframe_seconds + "s · " + result.count + " candles · POCKET OPTION OTC" +
      (result.continuous ? "" : " · DATA GAPS — INDICATORS DISABLED");
    const values = result.indicators || {};
    const names = Object.keys(values);
    otcIndicators.textContent = names.length
      ? "Indicators: " + names.map(name => name.toUpperCase() + " " + values[name]).join(" · ")
      : result.analysis_reason || "No indicators available.";
  } catch (error) {
    otcStatus.textContent = "OTC data unavailable: " + error.message;
    otcIndicators.textContent = "No OTC indicators loaded. Decision remains WAIT.";
  } finally {
    loadOtc.disabled = false;
  }
}

async function checkOtcSymbols() {
  loadOtcSymbols.disabled = true;
  otcSymbols.textContent = "Checking OTCharts OTC catalogue...";
  try {
    const response = await fetch("/api/otc/symbols");
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Symbol catalogue unavailable.");
    if (result.market_type !== "POCKET_OPTION_OTC" || result.venue !== "otc") {
      throw new Error("Unexpected market catalogue; rejected.");
    }
    otcSymbols.textContent = result.symbols.map(item =>
      item.symbol + (item.open === false ? " (closed)" : item.open === true ? " (open)" : "") +
      (item.payout == null ? "" : " · payout " + item.payout + "%")
    ).join(" · ") || "No OTC symbols returned.";
  } catch (error) {
    otcSymbols.textContent = "OTC catalogue unavailable: " + error.message;
  } finally {
    loadOtcSymbols.disabled = false;
  }
}

function startAnalysis() {
  if (timer) return;
  toggleAnalysis.textContent = "Stop analysis";
  setStatus("Analysis running — one frame per second.");
  sendFrame();
  timer = setInterval(sendFrame, 1000);
}
function stopAnalysis() {
  if (timer) clearInterval(timer);
  timer = null;
  toggleAnalysis.textContent = "Start analysis";
}

startCamera.addEventListener("click", openCamera);
stopCamera.addEventListener("click", closeCamera);
toggleAnalysis.addEventListener("click", () => timer ? stopAnalysis() : startAnalysis());
loadMarket.addEventListener("click", loadForexMarket);
window.addEventListener("beforeunload", closeCamera);

loadOtc.addEventListener("click", loadOtcMarket);
loadOtcSymbols.addEventListener("click", checkOtcSymbols);
