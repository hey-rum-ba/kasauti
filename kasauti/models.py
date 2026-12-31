"""One small client for every provider in models.json. Standard library only."""
import http.client
import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "models.json"


class ModelError(RuntimeError):
    pass

_CLOCKS = {}


class Model:
    def __init__(self, name, model=None):
        cfg = json.loads(CONFIG.read_text("utf-8"))
        if name not in cfg:
            raise ModelError(f"Unknown provider '{name}'. Choose from: {', '.join(cfg)}")
        self.cfg, self.name = cfg[name], name
        self.model = model or self.cfg["model"]
        if self.model.startswith("SET_"):
            raise ModelError(f"'{name}' needs a model name: add --model")
        env = self.cfg["key"]
        self.key = os.environ.get(env, "") if env else ""
        if env and not self.key:
            raise ModelError(f"Set the {env} environment variable first")
        self.gap = 60 / self.cfg["per_minute"]
        self.clock = _CLOCKS.setdefault((self.cfg["url"], self.model), {"turn": threading.Lock(), "last": 0.0})      # shared, so copies of one model keep to one limit
        self.calls = []                               # one entry per answered request: time taken and tokens, without the wait for rate limits

    def ask(self, system, user, max_tokens=None, tries=6):
        max_tokens = min(max_tokens or 10**6, self.cfg.get("max_tokens", 12000))
        anthropic = "anthropic.com" in self.cfg["url"]
        head = {"content-type": "application/json", "user-agent": "kasauti/1.0"}
        if anthropic:
            head |= {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
            body = {"model": self.model, "max_tokens": max_tokens, "system": system,
                    "messages": [{"role": "user", "content": user}]}
        else:
            if self.key:
                head["authorization"] = f"Bearer {self.key}"
            body = {"model": self.model, "max_tokens": max_tokens,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        body |= self.cfg["extra"]
        for n in range(tries):
            with self.clock["turn"]:                  # one at a time through here, so threads keep to the plan's rate too
                wait = self.clock["last"] + self.gap - time.time()
                if wait > 0:
                    time.sleep(wait)
                sent = self.clock["last"] = time.time()
            req = urllib.request.Request(self.cfg["url"], json.dumps(body).encode(), head)
            try:
                with urllib.request.urlopen(req, timeout=240) as r:
                    d = json.load(r)
            except urllib.error.HTTPError as e:
                text = e.read().decode("utf-8", "replace")[:400]
                if e.code in (429, 500, 502, 503, 529) and n < tries - 1:
                    time.sleep(min(90, float(e.headers.get("retry-after") or 0) or 5 * 2 ** n))
                    continue
                raise ModelError(f"{self.name} answered {e.code}: {text}") from None
            except (OSError, http.client.HTTPException, ValueError) as e:      # no network, dropped connection, or a reply that is not JSON
                if n < tries - 1:
                    time.sleep(5 * 2 ** n)
                    continue
                raise ModelError(f"Could not reach {self.name}: {e}") from None
            try:
                if anthropic:
                    text = "".join(b.get("text", "") for b in d.get("content", []))
                else:
                    text = d["choices"][0]["message"].get("content") or ""
            except (KeyError, IndexError, TypeError, AttributeError):
                text = ""
            u = d.get("usage") or {}
            into = u.get("prompt_tokens", u.get("input_tokens", 0)) or 0
            self.calls.append({"ms": round(1000 * (time.time() - sent)), "in": into,
                               "out": max(u.get("completion_tokens") or 0, u.get("output_tokens") or 0, (u.get("total_tokens") or 0) - into), "said": text[:300]})
            if text.strip():
                return text, d.get("model", self.model)
            time.sleep(min(30, 2 ** n))
        raise ModelError(f"{self.name} kept returning empty replies")
