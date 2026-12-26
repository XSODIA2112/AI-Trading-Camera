# AI Trading Camera

Android-friendly camera interface for inspecting a Pocket Option chart. This is an **analysis-only prototype**: it never places trades, logs into Pocket Option, or promises profitable signals.

## Current scope

- Rear-camera preview in a mobile browser.
- Capture one frame per second while analysis is enabled.
- Send frames to the local HTTP server.
- Validate upload framing, image type, and configured size.
- Optional OpenCV-based chart-region detection from repeated horizontal grid lines and independent vertical structure, with conservative fail-closed behavior.
- Optional Pillow-based detection of colored candle-like pixel regions inside a supported ROI. The API exposes normalized body/wick geometry for inspection; it does not claim calibrated OHLC prices.
- Separate optional Tesseract Price Axis OCR prototype: caller-supplied axis crop, three high-confidence monotonic labels, and linear-scale validation are required. It is not yet connected to live analysis and never creates OHLC.
- Standard spot-FX candle retrieval through Twelve Data when an API key is configured. Results are explicitly labelled `FOREX_STANDARD`, never OTC.
- SMA20, EMA12/26, RSI14, MACD(12,26,9), and ATR14 on validated provider OHLC data.
- Return `WAIT` for camera screenshots until price-axis calibration and reliable OHLC extraction are implemented. No fabricated entry price, confidence, or CALL/PUT signal.

## Run in Termux (recommended)

The standard-library server avoids FastAPI, Uvicorn, `python-multipart`, Rust builds, and third-party Python packages:

```bash
pkg update -y
pkg install python git -y
git clone https://github.com/XSODIA2112/AI-Trading-Camera.git
cd AI-Trading-Camera
# Optional: enable standard Forex data using your own Twelve Data API key.
export TWELVE_DATA_API_KEY="YOUR_API_KEY"
python -m backend.stdlib_server
```

If you do not have a Twelve Data API key, omit the `export` line; camera upload will still work. Open http://127.0.0.1:8000 in the same phone. Grant camera permission and keep Termux running. Stop the server with Ctrl+C.

Do not paste your API key into GitHub source files, screenshots, or this chat. Without the key, camera upload remains available but the Forex data endpoint returns a clear configuration error.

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

## Screenshot layout calibration

The API first attempts OpenCV image-content detection: it looks for at least five long, reasonably spaced horizontal grid lines plus independent vertical boundary structure. It rejects ambiguous geometry instead of guessing. If OpenCV cannot produce a sufficiently confident region, the API falls back to the supplied dimension-calibrated Pocket Option profiles. These are conservative estimates, not universal layout detection. Two photographed 1280x720 samples now show that identical image dimensions can contain different screen framing and chart bounds. The 1280x720 profile is therefore assigned confidence 0.30; the chart-focused 1500x952 profile is 0.45. Both are below the 0.50 pixel-inspection threshold, so the API reports the estimated region but deliberately skips candle-pixel inspection and returns WAIT. The supplied 1920x1080 desktop profile is 0.55 and may be inspected inside its estimated ROI only. These confidence values are engineering gates, not statistically validated probabilities.

The two camera samples are evidence that resolution-only ROI selection is insufficient; neither establishes reliable perspective correction or a reusable camera-photo calibration. Other camera angles, framing, zoom levels, browser scaling, display sizes, and resolutions remain unsupported until chart bounds can be detected from image content and validated across samples. Do not interpret an accepted image upload as proof that its chart layout is supported.

A supplied 23-second Pocket Option camera video was also reviewed. Its encoded frames are portrait (720x1280) but the visible monitor/chart is landscape and requires a 90-degree orientation normalization before analysis. The camera framing is broadly stable through the clip, but the monitor is not fully contained in every frame, so its complete outer quadrilateral cannot be reliably calibrated from this clip alone. Treat this as an orientation/temporal test sample, not evidence of validated perspective correction or OHLC extraction. The uploaded video is not committed to the repository.

A second, longer Pocket Option camera video was reviewed: 720x1280, approximately 16.62 FPS, 551 frames, and 33.15 seconds. Its landscape display is recorded sideways and should be normalized by a 90-degree counter-clockwise rotation before analysis. Sampled frames show candle/chart changes while the camera framing remains broadly stable; the monitor is photographed at an oblique angle. This is useful as an orientation and temporal-tracking test sample, but perspective correction, stable screen-boundary detection, and OHLC extraction are not yet validated. The uploaded video itself is not committed to the repository.

A further user-supplied clip was reviewed: 1280x720 encoded frames, approximately 16.65 FPS, 688 frames, and 41.31 seconds. Sampled frames show a stable camera position with visible chart activity, but the monitor/chart is captured sideways within the frame and the price-axis text is too small/soft with glare for dependable OCR. The user confirmed that both the candle interval and trade expiry are 5 seconds; this is user-provided configuration, not independently inferred from the video. This clip is suitable as a manual orientation/temporal test sample only. It does not validate perspective correction, price-axis calibration, OHLC extraction, or signal generation. The video is not committed to the repository.

## Offline 5-second video temporal inspection

A standalone helper, `backend/video_temporal.py`, samples a video at a caller-selected cadence inside a caller-supplied chart ROI after optional rotation. It groups observations into configured candle-interval windows and prefers decoder-reported frame timestamps, falling back to frame-index/FPS timestamps when the decoder does not expose a usable position. It reports failed sample reads. For adjacent frames it retains the raw pixel-change metric and additionally attempts best-effort global ECC motion alignment, reporting a separate motion-compensated change metric and whether alignment succeeded. Alignment is experimental and may fail; it is not proof that camera movement has been fully removed. The helper deliberately does not label candle boundaries or infer OHLC. It is not connected to either HTTP analysis endpoint; MP4 upload/processing remains unsupported by the live API.

The latest 41.31-second user clip was inspected offline after a 90-degree counter-clockwise rotation. A manually selected chart-plot ROI (x=245, y=170, width=650, height=365 in the oriented 1280x720 frame) was sampled every second: 42 frames total. The configured 5-second interval yields eight complete 5-second windows plus a final partial window. Across adjacent one-second samples, the mean fraction of ROI pixels whose grayscale difference reached the helper's 18/255 threshold was approximately 14.2%. This is a raw visual-change measure; camera movement, chart overlays, grid/background, flicker, and moving price markers can contribute. It is not evidence that a new candle formed every five seconds and does not independently verify the user's configured interval or trade expiry.

The user-confirmed 5-second candle interval and 5-second trade expiry remain separate settings. The helper returns `candle_interval_confirmed=false`, `ohlc_available=false`, and `signal_available=false` by design. Its tests use synthetic video frames to validate time-window sampling, ROI validation, orientation, and fail-closed behavior. The uploaded user video is not committed to the repository.

## Price Axis OCR prototype\n\n`backend/price_axis_ocr.py` is a standalone optional adapter for a caller-supplied price-axis crop. It applies EXIF orientation, enlarges and sharpens the crop, accepts numeric labels above a configurable OCR-confidence threshold, requires at least three monotonic ticks, and validates the linear pixel-to-price scale. Missing dependencies, out-of-bounds crops, low-confidence labels, ambiguous number formats, and inconsistent scales fail closed.\n\nIt is deliberately not connected to `/api/analyze`: automatic axis-crop localization and validation against labeled real-device images are still required. Install the Python wrapper with `python -m pip install -r requirements-ocr.txt` and install the Tesseract executable separately through the OS package manager. This stage calibrates pixel coordinates only; it does not create OHLC or trading signals.\n\n## Perspective correction prototype

A separate OpenCV helper (`backend/perspective.py`) now experiments with detecting a clear landscape quadrilateral and applying a perspective transform. It is covered by synthetic tilted-panel and blank-image tests, but it is deliberately **not connected to live camera analysis** yet. Real-device samples with labeled monitor corners are required before enabling it; false perspective transforms could distort chart geometry.

## Important limitations

A camera image is not a market data feed. Perspective, glare, chart scaling, overlays, and OTC price behavior can make candle extraction unreliable. The optional OpenCV region detector identifies candidate plot boundaries from grid and line structure; it is not a trained model and its confidence values are engineering gates, not statistically validated probabilities. The Pillow candle detector then identifies colored candle-like regions and their normalized pixel geometry inside the accepted ROI. Neither component produces calibrated OHLC from a screenshot. The standalone Price Axis OCR prototype can calibrate pixel-to-price coordinates only when supplied a validated axis crop; it is not yet integrated into camera analysis and does not recover candle OHLC. Camera-derived pixel coordinates are never passed to market indicators. Install the optional vision dependencies with `python -m pip install -r requirements-vision.txt`. Without them, camera upload and the HTTP API still work, but image-content and pixel inspection are unavailable.

The Twelve Data adapter retrieves standard spot-FX OHLC candles when `TWELVE_DATA_API_KEY` is configured in the server environment. Example: `GET /api/market/candles?symbol=EUR%2FUSD&interval=1min&outputsize=100`. Twelve Data requires an API key; plan entitlements, symbol coverage, quotas, and real-time/delayed status are controlled by the provider. The app labels this feed `FOREX_STANDARD`. It is not Pocket Option OTC data; use the separate OTCharts adapter below for Pocket Option OTC quotes.

### Pocket Option OTC data through OTCharts

The optional OTCharts adapter uses `OTCHARTS_API_KEY` on the server and the dedicated `otc` venue. For example, `GET /api/otc/candles?symbol=EURUSD_otc&tf=60&limit=100` retrieves broker-generated Pocket Option OTC candles. `GET /api/otc/symbols` lists the current OTC catalogue. The adapter validates OHLC and timestamps, preserves the provider's Unix timestamps, exposes gap metadata, and disables indicator calculation whenever the provider reports missing bars. Only symbols ending in `_otc` are accepted; there is no fallback to Twelve Data or the real Forex market.

Configure the key only in the server environment:

```bash
export OTCHARTS_API_KEY="YOUR_OTCHARTS_KEY"
```

OTCharts plan access, book selection, symbol availability, request quotas, and streaming entitlements are controlled by OTCharts. The Pocket Option OTC book is broker-generated synthetic OTC data, not the institutional Forex feed. Its timestamps must be aligned carefully before joining them to other feeds; the provider documentation describes Pocket Option broker time as UTC+2. Do not compare OTC and standard-Forex candles as if they were the same market. The API key must never be committed to GitHub or sent to the browser.

The technical-analysis module calculates SMA20, EMA12/26, RSI14, MACD(12,26,9), and ATR14 from at least 35 validated provider candles. The signal engine remains fail-safe and returns WAIT. Do not use its output as trading advice.

No Forex feed is treated as Pocket Option OTC data. No broker login, account credentials, or automatic trading are used.

## Project layout

- `backend/`: HTTP API, image validation, optional visual chart detector, offline video temporal-inspection helper, standard-FX provider adapter, technical indicators, conservative signal engine, and dependency-free Termux server.
- `frontend/`: responsive camera interface.
- `tests/`: unit and HTTP API tests.

## Tests

Run the full CI test suite (including chart-pixel tests) after installing the optional vision dependency:

```bash
python -m pip install -r requirements-vision.txt
python -m unittest discover -s tests -v
```

The dependency-free HTTP server can still be run without the optional vision dependencies; OpenCV chart-region and chart-pixel tests require the packages in `requirements-vision.txt`.
