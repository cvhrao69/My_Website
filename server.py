#!/usr/bin/env python3
"""
Personal Dashboard Server
- Serves static files from the current directory
- Proxies /api/quote?symbols=... to Yahoo Finance (no CORS issues)
"""

import http.server
import json
import os
import urllib.request
import urllib.parse
import urllib.error

PORT = 8080
YAHOO_URL = "https://query1.finance.yahoo.com/v7/finance/quote"
SECTION_ORDER_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "section_order.json")

class DashboardHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/api/quote"):
            self.handle_quote()
        elif self.path == "/api/section-order":
            self.handle_get_section_order()
        else:
            super().do_GET()

    def do_POST(self):
        if self.path == "/api/section-order":
            self.handle_post_section_order()
        else:
            self.send_error(404)

    def handle_get_section_order(self):
        try:
            with open(SECTION_ORDER_FILE, "r") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data.encode())
        except FileNotFoundError:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(b"null")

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
            self.wfile.write(json.dumps({"ok": True}).encode())
        except Exception as e:
            self.send_error(400, str(e))

    def handle_quote(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        symbols = params.get("symbols", [""])[0]

        if not symbols:
            self.send_error(400, "Missing symbols parameter")
            return

        url = f"{YAHOO_URL}?symbols={urllib.parse.quote(symbols)}"
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (compatible; Dashboard/1.0)"
        })

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = resp.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data)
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
                payload = json.dumps({"quoteResponse": {"result": results}})
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(payload.encode())
            except Exception as e:
                self.send_response(502)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
        except Exception as e:
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

    def log_message(self, format, *args):
        # Quieter logging
        pass

if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    server = http.server.HTTPServer(("", PORT), DashboardHandler)
    print(f"Dashboard running at http://localhost:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()
