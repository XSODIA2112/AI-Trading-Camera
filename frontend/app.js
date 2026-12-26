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
const lastFrame = document.querySelector("#lastFrame");
const marketSymbol = document.querySelector("#marketSymbol");
const marketInterval = document.querySelector("#marketInterval");
const loadMarket = document.querySelector("#loadMarket");
const marketStatus = document.querySelector("#marketStatus");
const marketIndicators = document.querySelector("#marketIndicators");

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
