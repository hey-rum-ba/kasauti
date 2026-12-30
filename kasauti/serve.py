"""The scorecard with the live guard, on this computer only."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from . import extract, models, report, runner, truth
from .guard import Guard, ModelMatcher

LIMIT = 20_000


def model_reader(model, second=False):
    def read(question, fact, reply):
        item = [(question | {"qid": "x"}, fact, reply)]
        got = extract.read_with_model(model, item, log=lambda *_: None, second=second)
        return got.get("x") or ({} if second else extract.read_with_code(question, fact, reply))
    return read


def make_guard(facts, provider=None, name=None):
    if not provider:
        return Guard(facts), None
    m = models.Model(provider, name)
    return Guard(facts, ModelMatcher(facts, m), model_reader(m), model_reader(m, second=True)), m


def serve(port=8027, provider=None, name=None):
    facts = truth.load()
    guard, model = make_guard(facts, provider, name)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _send(self, body, kind="application/json; charset=utf-8", code=200):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("content-type", kind)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _local(self):
            """Answers this computer's own page only, so another website open in the browser can't use the guard or the API key."""
            here = {f"localhost:{port}", f"127.0.0.1:{port}"}
            origin = self.headers.get("origin")
            return self.headers.get("host") in here and (origin is None or origin.split("//")[-1] in here)

        def do_GET(self):
            if not self._local():
                return self._send({"error": "local use only"}, code=403)
            page = {"/": "index.html", "/index.html": "index.html", "/label": "label.html", "/label.html": "label.html"}.get(self.path.split("?")[0])
            if self.path == "/api/status":
                return self._send({"live": True, "model": model.model if model else None})
            if not page:
                return self._send({"error": "not found"}, code=404)
            self._send((report.ROOT / "docs" / page).read_bytes(), "text/html; charset=utf-8")

        def do_POST(self):
            if not self._local():
                return self._send({"error": "local use only"}, code=403)
            size = self.headers.get("content-length") or ""
            size = int(size) if size.isdigit() else 0
            if self.path not in ("/api/guard", "/api/ask") or not 0 < size <= LIMIT:
                return self._send({"error": "bad request"}, code=400)
            try:
                d = json.loads(self.rfile.read(size))
                question, reply = str(d["question"]).strip(), str(d.get("reply", "")).strip()
                if self.path == "/api/ask":
                    if not model:
                        return self._send({"error": "Start with --with PROVIDER to ask a live model."}, code=400)
                    reply, _ = model.ask(runner.SYSTEM + " Today is 2 January 2027. Answer in one to three short sentences.", question, 1500)
                self._send({"reply": reply, "result": report.present(guard.check(question, reply), facts)})
            except (ValueError, KeyError, TypeError):
                self._send({"error": "bad request"}, code=400)
            except models.ModelError as e:
                self._send({"error": str(e)}, code=502)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Scorecard and live guard: http://localhost:{port}   (Ctrl+C to stop)")
    print(f"Guard reads replies with {'the model ' + model.model if model else 'plain code, offline'}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    return 0
