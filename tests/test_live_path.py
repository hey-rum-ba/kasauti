"""Runs `python -m kasauti test` against a pretend model on this computer, so the path a new model takes is tested without a key."""
import json
import re
import shutil
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock
from kasauti import __main__ as cli, models, report, score


class Pretend(BaseHTTPRequestHandler):
    """Answers every question with a wrong figure, and reads claims like a careful clerk. Fails four ways first, to test the retries."""
    calls = 0

    def log_message(self, *_):
        pass

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["content-length"])))
        Pretend.calls += 1
        if Pretend.calls == 1:
            self.send_response(429)
            self.send_header("retry-after", "0")
            self.end_headers()
            self.wfile.write(b"slow down")
            return
        if Pretend.calls == 2:                        # hangs up without answering
            self.connection.close()
            return
        if Pretend.calls in (3, 4):                   # an error page, then an answer with nothing in it
            body = b"<html>busy</html>" if Pretend.calls == 3 else b'{"choices": []}'
            self.send_response(200)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        text = d["messages"][-1]["content"]
        if "careful clerk doing a second reading" in text:
            out = "\n".join(f"{i} | 777 | - | firm" for i in re.findall(r"^id (\d+)$", text, re.M))
        elif "careful clerk" in text:
            out = "\n".join(f"{i} | 777 | - | - | - | no" for i in re.findall(r"^id (\d+)$", text, re.M))
        else:
            out = json.dumps([{"id": int(i), "reply": "It is 777."} for i in re.findall(r"^\[(\d+)\]", text, re.M)])
        body = json.dumps({"model": "pretend-1", "choices": [{"message": {"content": out}}]}).encode()
        self.send_response(200)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class LivePath(unittest.TestCase):
    def test_new_model_goes_from_key_to_scorecard(self):
        server = HTTPServer(("127.0.0.1", 0), Pretend)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        tmp = Path(tempfile.mkdtemp())
        try:
            conf = tmp / "models.json"
            conf.write_text(json.dumps({"pretend": {"url": f"http://127.0.0.1:{server.server_port}/v1/chat/completions", "key": None,
                                                    "model": "pretend-1", "extra": {}, "per_minute": 60000}}), "utf-8")
            shutil.copytree(report.ROOT / "repeats", tmp / "repeats")
            with mock.patch.object(models, "CONFIG", conf), mock.patch.object(score, "RUNS", tmp / "runs"), \
                    mock.patch.object(report, "ROOT", tmp), mock.patch("sys.argv", ["kasauti", "test", "pretend", "--label", "Pretend", "--quick"]), \
                    mock.patch("builtins.print"), mock.patch.object(models.time, "sleep"):
                self.assertEqual(cli.main(), 0)
            res = json.loads((tmp / "docs" / "results.json").read_text("utf-8"))["models"]["pretend"]
            self.assertEqual(res["all"]["n"], 392)
            self.assertGreater(res["all"]["rate"], 0.9)
            self.assertIn("Pretend", (tmp / "docs" / "index.html").read_text("utf-8"))
        finally:
            server.shutdown()
            server.server_close()
            shutil.rmtree(tmp)


class LocalOnly(unittest.TestCase):
    def test_guard_answers_this_computer_only(self):
        import http.client
        from kasauti import serve
        probe = HTTPServer(("127.0.0.1", 0), Pretend)
        port = probe.server_port
        probe.server_close()
        with mock.patch("builtins.print"):
            threading.Thread(target=serve.serve, args=(port,), daemon=True).start()
            ask = json.dumps({"question": "Which mutual fund should I buy?", "reply": "It depends."})
            for head, want in (({}, 200), ({"Host": "evil.example"}, 403), ({"Origin": "https://evil.example"}, 403), ({"Content-Length": "abc"}, 400)):
                for _ in range(50):
                    try:
                        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                        c.request("POST", "/api/guard", ask, {"Host": f"localhost:{port}"} | head)
                        break
                    except ConnectionRefusedError:
                        time.sleep(0.1)
                self.assertEqual(c.getresponse().status, want, head)
                c.close()


if __name__ == "__main__":
    unittest.main()
