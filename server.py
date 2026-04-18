#!/usr/bin/env python3
"""
Personal Dashboard Server
- Serves static files from the current directory
- Proxies /api/quote?symbols=... to Yahoo Finance (no CORS issues)
"""

import http.server
import json
import os
import socket
import subprocess
import threading
import time
import urllib.request
import urllib.parse
import urllib.error

PORT = 8080
YAHOO_URL = "https://query1.finance.yahoo.com/v7/finance/quote"

# Whitelist of local apps that can be launched from the dashboard.
# Each value is the argv list passed to subprocess.Popen.
LAUNCH_APPS = {
    "stock_calc": ["bash", "/Personal/AI/AI_Applications/Stock_Calc_V35.sh"],
}
SECTION_ORDER_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "section_order.json")
QUOTE_CACHE_TTL_SECONDS = 5
QUOTE_CACHE = {}
QUOTE_CACHE_LOCK = threading.Lock()
QUOTE_FETCH_LOCKS = {}
QUOTE_FETCH_LOCKS_GUARD = threading.Lock()

class DashboardHandler(http.server.SimpleHTTPRequestHandler):
    def get_quote_fetch_lock(self, symbols):
        with QUOTE_FETCH_LOCKS_GUARD:
            lock = QUOTE_FETCH_LOCKS.get(symbols)
            if lock is None:
                lock = threading.Lock()
                QUOTE_FETCH_LOCKS[symbols] = lock
            return lock

    def get_cached_quote(self, symbols):
        now = time.time()
        with QUOTE_CACHE_LOCK:
            entry = QUOTE_CACHE.get(symbols)
            if not entry:
                return None
            ts, payload = entry
            if now - ts > QUOTE_CACHE_TTL_SECONDS:
                del QUOTE_CACHE[symbols]
                return None
            return payload

    def set_cached_quote(self, symbols, payload):
        with QUOTE_CACHE_LOCK:
            QUOTE_CACHE[symbols] = (time.time(), payload)

    def do_GET(self):
        try:
            if self.path.startswith("/api/quote"):
                self.handle_quote()
            elif self.path == "/api/section-order":
                self.handle_get_section_order()
            else:
                super().do_GET()
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, socket.timeout):
            # Client disconnected while receiving response; safe to ignore.
            pass

    def do_POST(self):
        if self.path == "/api/section-order":
            self.handle_post_section_order()
        elif self.path == "/api/launch":
            self.handle_launch()
        elif self.path == "/api/track":
            self.handle_track()
        else:
            self.send_error(404)

    def end_headers(self):
        path = urllib.parse.urlparse(self.path).path
        if path.startswith("/images/"):
            self.send_header("Cache-Control", "public, max-age=604800, immutable")
        elif path.endswith(".json") and not path.startswith("/api/"):
            self.send_header("Cache-Control", "public, max-age=300")
        elif path == "/" or path.endswith(".html"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def handle_track(self):
        """Log which icon was clicked and by which IP."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body)
            label = data.get("label", "unknown")
            href = data.get("href", "")
            client_ip = self.client_address[0] if self.client_address else "unknown"
            print(f"[{self.log_date_time_string()}] CLICK  {client_ip}  →  {label}  ({href})")
            self.send_response(204)
            self.end_headers()
        except Exception:
            self.send_response(204)
            self.end_headers()

    def handle_launch(self):
        """Launch a whitelisted local desktop application."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body)
            app_key = data.get("app", "")
            cmd = LAUNCH_APPS.get(app_key)
            if not cmd:
                self.send_error(400, "Unknown app")
                return
            subprocess.Popen(
                cmd,
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.write_response_body(json.dumps({"ok": True}).encode())
        except Exception as e:
            self.send_error(400, str(e))

    def handle_get_section_order(self):
        try:
            with open(SECTION_ORDER_FILE, "r") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.write_response_body(data.encode())
        except FileNotFoundError:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.write_response_body(b"null")

    def handle_post_section_order(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            order = json.loads(body)
            if not isinstance(order, list) or not all(isinstance(s, str) for s in order):
                self.send_error(400, "Expected JSON array of strings")
                return
            with open(SECTION_ORDER_FILE, "w") as f:
                json.dump(order, f)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.write_response_body(json.dumps({"ok": True}).encode())
        except Exception as e:
            self.send_error(400, str(e))

    def handle_quote(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        symbols = params.get("symbols", [""])[0]

        if not symbols:
            self.send_error(400, "Missing symbols parameter")
            return

        cached_payload = self.get_cached_quote(symbols)
        if cached_payload is not None:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.write_response_body(cached_payload)
            return

        fetch_lock = self.get_quote_fetch_lock(symbols)
        with fetch_lock:
            cached_payload = self.get_cached_quote(symbols)
            if cached_payload is not None:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.write_response_body(cached_payload)
                return

            url = f"{YAHOO_URL}?symbols={urllib.parse.quote(symbols)}"
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (compatible; Dashboard/1.0)"
            })

            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = resp.read()
                self.set_cached_quote(symbols, data)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.write_response_body(data)
            except urllib.error.HTTPError:
                # v7 blocked — try v8 chart API as fallback (one symbol at a time)
                try:
                    results = []
                    for sym in symbols.split(","):
                        sym = sym.strip()
                        chart_url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?interval=1d&range=1d"
                        chart_req = urllib.request.Request(chart_url, headers={
                            "User-Agent": "Mozilla/5.0 (compatible; Dashboard/1.0)"
                        })
                        with urllib.request.urlopen(chart_req, timeout=10) as r:
                            chart = json.loads(r.read())
                        res = chart["chart"]["result"][0]
                        meta = res["meta"]
                        prev_close = meta.get("chartPreviousClose", meta.get("previousClose", 0))
                        price = meta.get("regularMarketPrice", 0)
                        change = price - prev_close
                        change_pct = (change / prev_close * 100) if prev_close else 0
                        results.append({
                            "symbol": meta.get("symbol", sym),
                            "regularMarketPrice": price,
                            "regularMarketChange": change,
                            "regularMarketChangePercent": change_pct,
                            "regularMarketTime": meta.get("regularMarketTime", 0),
                        })
                    payload = json.dumps({"quoteResponse": {"result": results}}).encode()
                    self.set_cached_quote(symbols, payload)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.end_headers()
                    self.write_response_body(payload)
                except Exception as e:
                    self.send_response(502)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.write_response_body(json.dumps({"error": str(e)}).encode())
            except Exception as e:
                self.send_response(502)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.write_response_body(json.dumps({"error": str(e)}).encode())

    def write_response_body(self, payload):
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, socket.timeout):
            # Browser closed connection before body finished sending.
            pass

    def log_message(self, format, *args):
        # Keep concise request logs while showing the source IP for LAN debugging.
        client_ip = self.client_address[0] if self.client_address else "unknown"
        message = format % args
        print(f"[{self.log_date_time_string()}] {client_ip} - {message}")

if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), DashboardHandler)
    print(f"Dashboard running at http://localhost:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()
