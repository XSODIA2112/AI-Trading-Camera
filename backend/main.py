from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .camera import inspect_image
from .chart_detection import detect_chart
from .technical_analysis import analyze_candles
from .signal_engine import make_signal
from .security import MAX_IMAGE_BYTES

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"

app = FastAPI(title="AI Trading Camera", version="0.1.0")
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


@app.get("/")
def home():
    return FileResponse(FRONTEND / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "mode": "analysis-only", "decision": "WAIT"}


@app.post("/api/analyze")
async def analyze(frame: UploadFile = File(...)):
    content_type = (frame.content_type or "").lower()
    allowed_types = {"image/jpeg", "image/png", "image/webp"}
    if content_type not in allowed_types:
        raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, or WebP camera frame.")

    data = await frame.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds the configured size limit.")

    check = inspect_image(data, MAX_IMAGE_BYTES)
    if not check.valid:
        raise HTTPException(status_code=400, detail=check.reason)

    expected_format = content_type.split("/", 1)[1]
    if expected_format != check.image_format:
        raise HTTPException(status_code=415, detail="Image content does not match its declared content type.")

    chart = detect_chart(data)
    technical = analyze_candles(chart.get("candles", []))
    signal = make_signal(chart, technical)

    return {
        "decision": signal["decision"],
        "entry": signal["entry"],
        "duration": signal["duration"],
        "confidence": signal["confidence"],
        "reason": signal["reason"],
        "image": {
            "format": check.image_format,
            "width": check.width,
            "height": check.height,
            "message": check.reason,
        },
    }
