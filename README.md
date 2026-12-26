# AI Trading Camera

Android-friendly camera interface for inspecting a Pocket Option chart. This is an **analysis-only prototype**: it never places trades, logs into Pocket Option, or promises profitable signals.

## Current scope

- Rear-camera preview in a mobile browser.
- Capture one frame per second while analysis is enabled.
- Send frames to the local HTTP server.
- Validate upload framing, image type, and configured size.
- Return `WAIT` until chart/candle recognition is implemented and validated. No fabricated OHLC, entry price, confidence, or CALL/PUT signal.

## Run in Termux (recommended)

The standard-library server avoids FastAPI, Uvicorn, `python-multipart`, Rust builds, and third-party Python packages:

```bash
pkg update -y
pkg install python git -y
git clone https://github.com/XSODIA2112/AI-Trading-Camera.git
cd AI-Trading-Camera
python -m backend.stdlib_server
```

Open http://127.0.0.1:8000 in the same phone. Grant camera permission and keep Termux running. Stop the server with Ctrl+C.

The server binds to `127.0.0.1` by default. Keep it on localhost unless you understand the network exposure implications.

## Optional FastAPI server

For environments where the dependencies install successfully, the original FastAPI application remains available:

```bash
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The FastAPI dependency set is optional; it is not needed for the recommended Termux run path.

## Use

1. Open the page and grant camera permission.
2. Select **Start camera**.
3. Select **Start analysis** to send one frame each second.
4. The current prototype reports `WAIT`; inspect the reason shown on screen.

## Important limitations

A camera image is not a market data feed. Perspective, glare, chart scaling, overlays, and OTC price behavior can make candle extraction unreliable. The camera pipeline does not yet extract candle OHLC from images. The technical-analysis module can calculate SMA20, EMA12/26, RSI14, MACD(12,26,9), and ATR14 when it receives at least 35 validated OHLC candles from a trusted source; these calculations are not currently populated by camera images. The standard-library server validates image signatures but does not decode image pixels. The signal engine remains fail-safe and returns WAIT. Do not use its output as trading advice.

No Forex feed is treated as Pocket Option OTC data. No broker login, account credentials, or automatic trading are used.

## Project layout

- `backend/`: HTTP API, image checks, chart/technical-analysis placeholders, conservative signal engine, and dependency-free Termux server.
- `frontend/`: responsive camera interface.
- `tests/`: unit and HTTP API tests.

## Tests

Run the standard-library test suite without installing dependencies:

```bash
python -m unittest discover -s tests -v
```
