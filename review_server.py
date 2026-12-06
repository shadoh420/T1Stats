"""Serves the duplicate-name review page and saves your answers (T1DemoStuff PLAN.md, "Duplicate names").

Run review.py first (it writes candidates.json), then:  python -I review_server.py  and open http://127.0.0.1:8765/
Each answer is appended as one line to decisions.jsonl, which review.py applies on its next run. Local only: it binds
127.0.0.1 and refuses a POST from any other page.

Usage: python -I review_server.py [--port 8765] [--candidates candidates.json] [--decisions decisions.jsonl]
"""
import argparse, datetime, http.server, json
from pathlib import Path

here = Path(__file__).resolve().parent

def handler(candidates, decisions):
    class Review(http.server.BaseHTTPRequestHandler):
        def send(self, code, body, kind="application/json; charset=utf-8"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(data)

        def do_GET(self):
            if self.path == "/": self.send(200, (here / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/candidates.json": self.send(200, candidates.read_bytes())
            elif self.path == "/decisions.jsonl":  # answers since candidates.json was built, so the page can skip them
                self.send(200, decisions.read_bytes() if decisions.exists() else b"", "text/plain; charset=utf-8")
            else: self.send(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/decide": return self.send(404, {"error": "not found"})
            if self.headers.get("Origin") != f"http://{self.headers.get('Host')}": return self.send(403, {"error": "other origin"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                people = body["people"]
                if not (isinstance(people, list) and people and all(isinstance(p, list) and p and all(isinstance(n, str) for n in p) for p in people)):
                    raise ValueError("people must be a list of lists of names")
                unsure = body.get("unsure", [])  # names left undecided, kept so the page knows they were seen
                if not (isinstance(unsure, list) and all(isinstance(n, str) for n in unsure)):
                    raise ValueError("unsure must be a list of names")
            except (ValueError, KeyError, TypeError) as e:
                return self.send(400, {"error": str(e)})
            line = {"people": people, "unsure": unsure, "by": str(body.get("by", "")), "note": str(body.get("note", "")),
                    "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
            with open(decisions, "a", encoding="utf-8") as f: f.write(json.dumps(line, ensure_ascii=False) + "\n")
            self.send(200, {"ok": True})

        def log_message(self, *args): pass
    return Review

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--candidates", default=str(here / "candidates.json"))
    ap.add_argument("--decisions", default=str(here / "decisions.jsonl"))
    a = ap.parse_args()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), handler(Path(a.candidates), Path(a.decisions)))
    print(f"review page: http://127.0.0.1:{a.port}/  (answers go to {a.decisions})", flush=True)
    server.serve_forever()

if __name__ == "__main__":
    main()
