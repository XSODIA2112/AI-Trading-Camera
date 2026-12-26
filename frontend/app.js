const video = document.querySelector("#video");
const canvas = document.querySelector("#canvas");
const placeholder = document.querySelector("#cameraPlaceholder");
const startCamera = document.querySelector("#startCamera");
const stopCamera = document.querySelector("#stopCamera");
const toggleAnalysis = document.querySelector("#toggleAnalysis");
const statusText = document.querySelector("#status");
const details = document.querySelector("#details");
const lastFrame = document.querySelector("#lastFrame");
const decision = document.querySelector(".decision");

let stream = null;
let timer = null;
let busy = false;

function setStatus(message) {
  statusText.textContent = message;
}

async function openCamera() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    setStatus("Camera API is unavailable. Open this app on localhost or HTTPS in a supported browser.");
    return;
  }

  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: {
        facingMode: { ideal: "environment" },
        width: { ideal: 1280 },
        height: { ideal: 720 }
      }
    });
    video.srcObject = stream;
    await video.play();
    placeholder.hidden = true;
    startCamera.disabled = true;
    stopCamera.disabled = false;
    toggleAnalysis.disabled = false;
    setStatus("Camera ready. Start analysis to send one frame per second.");
  } catch (error) {
    if (stream) stream.getTracks().forEach(track => track.stop());
    stream = null;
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
  decision.textContent = "WAIT";
  setStatus("Camera stopped.");
}

async function sendFrame() {
  if (busy || !stream || video.readyState < 2) return;
  busy = true;

  try {
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    if (!canvas.width || !canvas.height) {
      throw new Error("Camera frame is not ready yet.");
    }

    const context = canvas.getContext("2d");
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", 0.82));
    if (!blob) throw new Error("Could not capture a camera frame.");

    const body = new FormData();
    body.append("frame", blob, "camera.jpg");
    const response = await fetch("/api/analyze", { method: "POST", body });
    const result = await response.json();

    if (!response.ok) {
      throw new Error(result.detail || "Analysis request failed.");
    }

    decision.textContent = result.decision || "WAIT";
    setStatus(result.reason || "Frame received.");
    details.textContent = "Entry: unavailable · Duration: unavailable · Confidence: unavailable";
    lastFrame.textContent = "Last frame: " + new Date().toLocaleTimeString();
  } catch (error) {
    // Never leave an old decision on screen after a failed request.
    decision.textContent = "WAIT";
    setStatus("Analysis error: " + error.message);
  } finally {
    busy = false;
  }
}

function startAnalysis() {
  if (timer || !stream) return;
  toggleAnalysis.textContent = "Stop analysis";
  setStatus("Analysis running — capture target: one frame per second.");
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
window.addEventListener("beforeunload", closeCamera);
