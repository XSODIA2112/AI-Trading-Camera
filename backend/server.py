"""Small standard-library HTTP server for the Polymarket dashboard."""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from backend.analyzer import analyze_orderbook
from backend.backtesting import BacktestError, run_momentum_backtest
from backend.polymarket import get_book, get_price_history, list_markets

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "frontend"


class Handler(BaseHTTPRequestHandler):
    server_version = "PolymarketAnalyzer/1.0"

    def _send(self, status, body, content_type="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else (
            json.dumps(body, ensure_ascii=False).encode("utf-8")
            if content_type.startswith("application/json") else str(body).encode("utf-8")
        )
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        try:
            if parsed.path == "/api/health":
                return self._send(200, {"status": "ok", "trading_enabled": False})
            if parsed.path == "/api/markets":
                limit = int(params.get("limit", ["50"])[0])
                return self._send(200, {"markets": list_markets(limit)})
            if parsed.path == "/api/book":
                token_id = params.get("token_id", [""])[0]
                return self._send(200, get_book(token_id))
            if parsed.path == "/api/analyze":
                token_id = params.get("token_id", [""])[0]
                outcome = params.get("outcome", ["YES"])[0].upper()
                if outcome not in {"YES", "NO"}:
                    raise ValueError("outcome must be YES or NO")
                return self._send(200, analyze_orderbook(get_book(token_id), outcome=outcome))
            if parsed.path == "/api/backtest":
                token_id = params.get("token_id", [""])[0]
                start_ts = int(params.get("start_ts", ["0"])[0])
                end_ts = int(params.get("end_ts", ["0"])[0])
                fidelity = int(params.get("fidelity", ["60"])[0])
                history = get_price_history(token_id, start_ts, end_ts, fidelity)
                result = run_momentum_backtest(
                    history,
                    lookback=params.get("lookback", ["3"])[0],
                    threshold_pct=params.get("threshold_pct", ["2"])[0],
                    hold_bars=params.get("hold_bars", ["3"])[0],
                    stake_usd=params.get("stake_usd", ["10"])[0],
                    fee_bps=params.get("fee_bps", ["0"])[0],
                    slippage_bps=params.get("slippage_bps", ["10"])[0],
                )
                result["market"] = {"token_id": token_id, "outcome": params.get("outcome", [""])[0]}
                result["data"]["fidelity_minutes"] = fidelity
                result["data"]["requested_start_utc"] = __import__("datetime").datetime.fromtimestamp(start_ts, __import__("datetime").timezone.utc).isoformat()
                result["data"]["requested_end_utc"] = __import__("datetime").datetime.fromtimestamp(end_ts, __import__("datetime").timezone.utc).isoformat()
                result["data"]["requested_days"] = round((end_ts - start_ts) / 86400, 2)
                return self._send(200, result)
            if parsed.path in ("/", "/index.html"):
                return self._static("index.html", "text/html; charset=utf-8")
            if parsed.path == "/app.js":
                return self._static("app.js", "text/javascript; charset=utf-8")
            if parsed.path == "/styles.css":
                return self._static("styles.css", "text/css; charset=utf-8")
            return self._send(404, {"error": "Not found"})
        except (ValueError, BacktestError) as exc:
            return self._send(400, {"error": str(exc)})
        except Exception as exc:
            return self._send(502, {"error": str(exc)})

    def _static(self, filename, content_type):
        path = WEB / filename
        if not path.is_file():
            return self._send(404, {"error": "Frontend asset not found"})
        return self._send(200, path.read_bytes(), content_type)

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))


def main():
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Polymarket AI Analyzer running at http://{host}:{port}")
    print("Read-only mode: order placement is disabled.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
