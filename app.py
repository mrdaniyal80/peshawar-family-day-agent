"""Peshawar Family Day Agent — BuildSprint 2026, Category 4.
Stdlib-only HTTP server (no Flask needed). Listens on PORT for Cloud Run.
Gemini is called server-side via Vertex AI Agent Platform with ADC when
GOOGLE_CLOUD_PROJECT is set; no API key anywhere in code.
"""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import agent

ROOT = Path(__file__).parent
TEST_REQUEST = {
    "adults": 3, "children": 2, "grandparent": True, "budget": 8000,
    "interests": ["history", "kids", "traditional"],
    "message": "Family of five, Rs 8,000, two young children, dada cannot walk far",
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = (ROOT / "static" / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/health":
            self.send_json({
                "status": "ok",
                "gemini_configured": bool(os.environ.get("GOOGLE_CLOUD_PROJECT")),
                "places": len(agent.PLACES),
            })
        elif self.path == "/api/test":
            result = agent.plan_day(dict(TEST_REQUEST))
            chosen = result["plans"][0 if result["recommended"] == "A" else 1]
            replanned = agent.replan({
                "family": result["family"], "budget": result["budget"],
                "plan": chosen, "done_count": 2,
                "interests": TEST_REQUEST["interests"],
            })
            self.send_json({"plan_result": result, "replan_result": replanned})
        else:
            self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        try:
            req = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self.send_json({"error": "invalid JSON"}, 400)
        try:
            if self.path == "/api/plan":
                self.send_json(agent.plan_day(req))
            elif self.path == "/api/replan":
                self.send_json(agent.replan(req))
            else:
                self.send_json({"error": "not found"}, 404)
        except Exception as exc:
            self.send_json({"error": f"{type(exc).__name__}: {exc}"}, 500)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"Peshawar Family Day Agent listening on :{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
