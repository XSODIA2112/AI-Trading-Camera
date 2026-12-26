"""Dependency-free HTTP server for running the camera prototype in Termux.

This server preserves the browser API routes without FastAPI, Uvicorn, or
python-multipart. Screenshot analysis uses the same conservative chart ROI
policy as the FastAPI application and fails closed for unsupported layouts.
"""
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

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
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_MULTIPART_OVERHEAD = 64 * 1024


def _analyze_image(image_data: bytes, image_type: str) -> dict:
    if image_type.lower() not in ALLOWED_IMAGE_TYPES:
        raise ValueError("Upload a JPEG, PNG, or WebP camera frame.")
    check = inspect_image(image_data, MAX_IMAGE_BYTES)
    if not check.valid:
        raise ValueError(check.reason)

    if isinstance(check.width, int) and isinstance(check.height, int):
        content_region = detect_chart_region_from_image(image_data)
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

    # Skip pixel inspection when the estimated chart ROI is not trustworthy.
    if (not chart_region.get("region")
            or chart_region.get("confidence", 0.0) < MIN_ROI_CONFIDENCE):
        chart = skip_chart_detection(
            "Chart ROI confidence is below the minimum required for pixel inspection.",
            {"width": check.width, "height": check.height},
        )
    else:
        chart = detect_chart(
            image_data,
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
            "message": check.reason,
        },
    }


def _extract_frame(content_type: str, body: bytes) -> tuple[bytes, str]:
    try:
        header = (
            b"Content-Type: "
            + content_type.encode("ascii")
            + b"\r\nMIME-Version: 1.0\r\n\r\n"
        )
    except UnicodeEncodeError as exc:
        raise ValueError("Invalid multipart Content-Type header.") from exc

    message = BytesParser(policy=default).parsebytes(header + body)
    if message.get_content_type().lower() != "multipart/form-data" or not message.is_multipart():
        raise ValueError("Expected multipart/form-data upload.")

    frames = []
    for part in message.iter_parts():
        field_name = part.get_param("name", header="content-disposition")
        if field_name == "frame":
            frames.append(part)

    if len(frames) != 1:
        raise ValueError("Upload exactly one image using the 'frame' field.")

    frame = frames[0]
    image_type = frame.get_content_type().lower()
    image_data = frame.get_payload(decode=True) or b""
    return image_data, image_type


class CameraRequestHandler(BaseHTTPRequestHandler):
    server_version = "AITradingCamera/0.1"

    def _send_bytes(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def _serve_file(self, path: Path) -> None:
        frontend_root = FRONTEND.resolve()
        try:
            resolved = path.resolve()
            resolved.relative_to(frontend_root)
        except (OSError, ValueError):
            self._send_json(404, {"detail": "Not found."})
            return
        if not resolved.is_file():
            self._send_json(404, {"detail": "Not found."})
            return
        content_type = mimetypes.guess_type(str(resolved))[0] or "application/octet-stream"
        self._send_bytes(200, resolved.read_bytes(), content_type)

    def do_GET(self) -> None:
        request_path = unquote(urlsplit(self.path).path)
        if request_path == "/":
            self._serve_file(FRONTEND / "index.html")
            return
        if request_path == "/api/market/candles":
            query = parse_qs(urlsplit(self.path).query)
            symbol = query.get("symbol", ["EUR/USD"])[0]
            interval = query.get("interval", ["1min"])[0]
            try:
                outputsize = int(query.get("outputsize", ["100"])[0])
                result = fetch_forex_candles(symbol, interval, outputsize)
            except (ValueError, MarketDataError) as exc:
                self._send_json(400, {"detail": str(exc)})
                return
            except MarketProviderError as exc:
                self._send_json(503, {"detail": str(exc)})
                return
            self._send_json(200, result)
            return
        if request_path == "/api/otc/symbols":
            try:
                self._send_json(200, fetch_otc_symbols())
            except OTCProviderError as exc:
                self._send_json(503, {"detail": str(exc)})
            return
        if request_path == "/api/otc/candles":
            query = parse_qs(urlsplit(self.path).query)
            symbol = query.get("symbol", ["EURUSD_otc"])[0]
            try:
                tf = int(query.get("tf", ["60"])[0])
                limit = int(query.get("limit", ["100"])[0])
                result = fetch_otc_candles(symbol, tf, limit)
            except (ValueError, MarketDataError) as exc:
                self._send_json(400, {"detail": str(exc)})
                return
            except OTCProviderError as exc:
                self._send_json(503, {"detail": str(exc)})
                return
            self._send_json(200, result)
            return
        if request_path == "/api/health":
            self._send_json(200, {
                "status": "ok",
                "mode": "analysis-only",
                "decision": "WAIT",
            })
            return
        if request_path.startswith("/static/"):
            relative = request_path[len("/static/"):]
            self._serve_file(FRONTEND / relative)
            return
        self._send_json(404, {"detail": "Not found."})

    def do_POST(self) -> None:
        request_path = urlsplit(self.path).path
        if request_path != "/api/analyze":
            self._send_json(404, {"detail": "Not found."})
            return
        if self.headers.get("Transfer-Encoding"):
            self._send_json(400, {"detail": "Chunked uploads are not supported."})
            return

        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(411, {"detail": "A valid Content-Length header is required."})
            return
        if content_length <= 0:
            self._send_json(400, {"detail": "Empty request body."})
            return
        if content_length > MAX_IMAGE_BYTES + MAX_MULTIPART_OVERHEAD:
            self._send_json(413, {"detail": "Image upload exceeds the configured size limit."})
            return

        content_type = self.headers.get("Content-Type", "")
        if not content_type.lower().startswith("multipart/form-data"):
            self._send_json(415, {"detail": "Expected multipart/form-data with a 'frame' field."})
            return

        body = self.rfile.read(content_length)
        if len(body) != content_length:
            self._send_json(400, {"detail": "Incomplete upload body."})
            return

        try:
            image_data, image_type = _extract_frame(content_type, body)
            if len(image_data) > MAX_IMAGE_BYTES:
                self._send_json(413, {"detail": "Image exceeds the configured size limit."})
                return
            if image_type not in ALLOWED_IMAGE_TYPES:
                self._send_json(415, {"detail": "Upload a JPEG, PNG, or WebP camera frame."})
                return
            result = _analyze_image(image_data, image_type)
        except ValueError as exc:
            self._send_json(400, {"detail": str(exc)})
            return

        self._send_json(200, result)


class CameraHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def create_server(host: str = "127.0.0.1", port: int = 8000) -> CameraHTTPServer:
    return CameraHTTPServer((host, port), CameraRequestHandler)


def main() -> None:
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    server = create_server(host, port)
    print(f"AI Trading Camera listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping AI Trading Camera.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
