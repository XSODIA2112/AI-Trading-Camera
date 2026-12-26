from pathlib import Path
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .market_provider import MarketProviderError, fetch_forex_candles
from .market_data import MarketDataError
from .otc_provider import OTCProviderError, fetch_otc_candles, fetch_otc_symbols

from .camera import inspect_image
from .chart_detection import detect_chart, skip_chart_detection
from .chart_region import MIN_ROI_CONFIDENCE, detect_chart_region
from .chart_region_cv import detect_chart_region_from_image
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

@app.get("/api/market/candles")
def market_candles(symbol: str = "EUR/USD", interval: str = "1min", outputsize: int = 100):
    try:
        return fetch_forex_candles(symbol, interval, outputsize)
    except MarketDataError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MarketProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/otc/symbols")
def otc_symbols():
    try:
        return fetch_otc_symbols()
    except OTCProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/otc/candles")
def otc_candles(symbol: str = "EURUSD_otc", tf: int = 60, limit: int = 100):
    try:
        return fetch_otc_candles(symbol, tf, limit)
    except MarketDataError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OTCProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/health")
def health():
    return {"status": "ok", "mode": "analysis-only", "decision": "WAIT"}

@app.post("/api/analyze")
async def analyze(frame: UploadFile = File(...)):
    content_type = (frame.content_type or "").lower()
    if content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, or WebP camera frame.")
    data = await frame.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds the configured size limit.")
    check = inspect_image(data, MAX_IMAGE_BYTES)
    if not check.valid:
        raise HTTPException(status_code=400, detail=check.reason)

    if isinstance(check.width, int) and isinstance(check.height, int):
        content_region = detect_chart_region_from_image(data)
        chart_region = (content_region if content_region.get("confidence", 0.0) >= MIN_ROI_CONFIDENCE
                        else detect_chart_region(check.width, check.height))
    else:
        chart_region = {
            "detected": False,
            "region": None,
            "method": "image_dimensions_unavailable",
            "confidence": 0.0,
            "reason": "Image dimensions are unavailable; chart region was not guessed.",
            "ohlc_available": False,
        }
    )
    # Skip pixel inspection when the estimated chart ROI is not trustworthy.
    if (not chart_region.get("region")
            or chart_region.get("confidence", 0.0) < MIN_ROI_CONFIDENCE):
        chart = skip_chart_detection(
            "Chart ROI confidence is below the minimum required for pixel inspection.",
            {"width": check.width, "height": check.height},
        )
    else:
        chart = detect_chart(
            data,
            roi=chart_region.get("region"),
            require_roi=True,
        )
    technical = analyze_candles(chart.get("candles", []))
    signal = make_signal(chart, technical)
    return {
        "decision": signal["decision"],
        "entry": signal["entry"],
        "duration": signal["duration"],
        "confidence": signal["confidence"],
        "indicators": technical.get("indicators", {}),
        "chart": {
            "detected": chart.get("detected", False),
            "count": chart.get("count", 0),
            "visual_candles": chart.get("visual_candles", []),
            "coordinate_system": chart.get("coordinate_system", "normalized_exif_oriented_image"),
            "price_levels_available": chart.get("price_levels_available", False),
            "ohlc_available": chart.get("ohlc_available", False),
            "roi_applied": chart.get("roi_applied", False),
            "region": chart_region,
            "reason": chart.get("reason", "Chart inspection unavailable."),
        },
        "reason": signal["reason"],
        "image": {
            "format": check.image_format,
            "width": check.width,
            "height": check.height,
            "message": check.reason
        }
    }
