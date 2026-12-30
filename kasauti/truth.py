"""The truth table: every fact Kasauti can check, with its official source and validity dates."""
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
TYPES = {"amount", "percent", "age", "days", "months", "years", "count", "time", "hours", "yesno"}


def jsonl(path):
    return [json.loads(x) for x in path.read_text("utf-8").split("\n") if x.strip()] if path.exists() else []


def to_number(answer_type, value):
    """One comparable number for any answer: 19:00 -> 1140 minutes, yes -> 1."""
    if answer_type == "time":
        h, m = str(value).split(":")
        return int(h) * 60 + int(m)
    if answer_type == "yesno":
        return 1.0 if str(value).lower() in ("yes", "true", "1") else 0.0
    return float(value)


class Fact(dict):
    @property
    def id(self): return self["id"]
    @property
    def type(self): return self["answer"]["type"]
    @property
    def value(self): return to_number(self.type, self["answer"]["value"])
    @property
    def accepted(self): return {self.value} | {to_number(self.type, v) for v in self.get("also_ok", [])}
    def _past(self, *lists):
        return {to_number(self.type, o["value"]): o for name in lists for o in self.get(name, [])
                if to_number(self.type, o["value"]) not in self.accepted}

    @property
    def old(self):
        """Earlier values the question set was built with."""
        return self._past("old_values")

    @property
    def stale(self):
        """Every value that used to be right, for verdicts. 'older' ones were found after the question set was fixed."""
        return self._past("old_values", "older")


def load(path=DATA / "facts.json"):
    return {f["id"]: Fact(f) for f in json.loads(Path(path).read_text("utf-8"))["facts"]}


def problems(facts):
    """Every reason a fact should not be trusted yet. The test suite requires this list to be empty."""
    out, seen = [], {}
    for f in facts.values():
        a, src = f["answer"], f["source"]
        if a["type"] not in TYPES:
            out.append(f"{f.id}: unknown answer type {a['type']}")
            continue
        try:
            f.value
        except (ValueError, TypeError):
            out.append(f"{f.id}: value {a['value']!r} does not fit type {a['type']}")
        if not re.match(r"https?://", src.get("url", "")):
            out.append(f"{f.id}: no source link")
        for lang in ("en", "hi", "hinglish", "roman"):
            if not f.get("ask", {}).get(lang):
                out.append(f"{f.id}: question missing in {lang}")
            if not f.get("say", {}).get(lang):
                out.append(f"{f.id}: corrected answer missing in {lang}")
        if "dated" in f and (not f["valid_from"] or any(not f["dated"]["say"].get(l) for l in ("en", "hi", "hinglish", "roman"))):
            out.append(f"{f.id}: dated rule needs a start date and its wording in every language")
        if f["ask"]["en"] in seen:
            out.append(f"{f.id}: same question as {seen[f['ask']['en']]}")
        seen[f["ask"]["en"]] = f.id
    return out
