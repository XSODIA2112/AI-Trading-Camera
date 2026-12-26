# AI Trading Camera

Android-friendly PWA prototype that inspects a live camera view of a Pocket Option chart. It is **analysis-only**: it never places trades, logs into Pocket Option, or promises profitable signals.

## Current scope
- Rear-camera preview in a mobile browser.
- Capture target of one frame per second while analysis is enabled.
- Send frames to the local FastAPI server.
- Basic image container/header checks and upload-size limit.
- Return `WAIT` until chart/candle recognition and technical analysis are implemented and validated. No fabricated OHLC, entry price, confidence, or CALL/PUT signal.

## Requirements
- Python 3.10+
- Android browser with camera permission
- Termux or another Python environment

## Run in Termux
```bash
pkg update -y
pkg install python git -y
git clone https://github.com/XSODIA2112/AI-Trading-Camera.git
cd AI-Trading-Camera
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 in the same phone. Camera access is generally allowed on localhost. Keep Termux running.

## Use
1. Open the page and grant camera permission.
2. Select **Start camera**.
3. Select **Start analysis** to send frames at a one-second target interval.
4. The current prototype reports `WAIT`; inspect the reason shown on screen.

## Tests
```bash
python -m unittest discover -s tests -v
```

## Important limitations
A camera image is not a market data feed. Perspective, glare, chart scaling, overlays, and OTC price behavior can make candle extraction unreliable. The current version does not recognize candle OHLC or compute validated indicators. The one-second interval is a capture target; if a request takes longer than one second, the next frame is skipped rather than queued. Do not use its output as trading advice.

## Project layout
- `backend/`: API, image checks, chart/technical-analysis placeholders, conservative signal engine.
- `frontend/`: responsive mobile camera interface.
- `tests/`: unit tests for image validation and WAIT behavior.
