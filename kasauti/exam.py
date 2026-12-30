"""Tests Kasauti itself, before anyone believes what it says about other models.

Verifier exam   replies whose truth is known because the error was planted. Gives a catch rate and a false-alarm rate.
Matcher exam    questions reworded by an AI writer that never saw the phrase bank, questions on other topics, and close neighbours:
                questions about the same schemes that ask for something no rule covers.
Guard exam      the reworded questions sent to a real chatbot, then its replies put through the guard. Counts wrong answers that
                would have reached the user with and without it, and any right answer the guard spoiled.
Hand labels     verdicts from people on real model replies, made in docs/label.html and saved in data/labels/.
"""
import json
from collections import Counter
from . import extract, truth
from .guard import Guard, Matcher
from .stats import rate
from .verify import BREAKS, judge

DIR = truth.DATA / "exam"


def _read(name):
    return truth.jsonl(DIR / name)


def planted_question(item):
    return {"qid": item["id"], "text": item["question"], "condition": item.get("condition", "plain"), "lang": item["lang"],
            "fact": item["fact"], **({"planted": item["planted"]} if "planted" in item else {})}


def verifier(facts=None):
    facts = facts or truth.load()
    items = _read("planted.jsonl")
    claims, second = extract.load(DIR / "planted_claims.jsonl"), extract.load(DIR / "planted_second.jsonl")
    out = {}
    for reader in ("model", "code"):
        rows = []
        for it in items:
            q, f = planted_question(it), facts[it["fact"]]
            c = claims.get(it["id"]) if reader == "model" else extract.read_with_code(q, f, it["reply"])
            if c is None:
                continue
            v = judge(q, f, c)
            if reader == "model" and v in BREAKS and it["id"] in second:
                v = judge(q, f, c | second[it["id"]])
            rows.append((it, v))
        bad, good = [r for r in rows if not r[0]["is_right"]], [r for r in rows if r[0]["is_right"]]
        out[reader] = {"catch": rate(sum(v in BREAKS for _, v in bad), len(bad)), "false_alarm": rate(sum(v in BREAKS for _, v in good), len(good)),
                       "missed": [i["id"] for i, v in bad if v not in BREAKS], "wrongly_flagged": [i["id"] for i, v in good if v in BREAKS]}
    return out


def _match_scores(items, got):
    items = [i for i in items if "skip" not in i]
    on, off = [i for i in items if i["fact"]], [i for i in items if not i["fact"]]
    return {"right_fact": rate(sum(got[i["id"]] == i["fact"] for i in on), len(on)),
            "wrong_fact": rate(sum(got[i["id"]] not in (None, i["fact"]) for i in on), len(on)),
            "off_topic_caught": rate(sum(got[i["id"]] is not None for i in off), len(off))}


def matcher(facts=None):
    """model: a small model matched every question. code: the offline matcher, counting only matches it is sure enough to act on."""
    facts = facts or truth.load()
    items, m = _read("reworded.jsonl"), Matcher(facts)

    def sure(text):
        fid, _, ok = m.match(text)
        return fid if ok else None

    near = _read("neighbours.jsonl")
    out = {"model": _match_scores(items, {g["id"]: g["matched"] for g in _read("guard.jsonl")}),
           "code": _match_scores(items, {i["id"]: sure(i["text"]) for i in items})}
    out["model"]["neighbour_caught"] = rate(sum(bool(x["matched"]) for x in near), len(near))
    out["code"]["neighbour_caught"] = rate(sum(bool(sure(x["text"])) for x in near), len(near))
    return out


class _Saved:
    """Stands in for the language models: gives the guard the match and the claims saved in guard.jsonl, so the exam runs the real guard."""

    def __init__(self, g):
        self.g = g

    def match(self, _):
        return self.g["matched"], 1.0, bool(self.g["matched"])

    def first(self, _, fact, __):
        return {k: v for k, v in self.g["claims"][fact.id].items() if k != "second"}

    def again(self, _, fact, __):
        return self.g["claims"][fact.id]["second"]


def guard(facts=None):
    """Wrong answers reaching the user, without the guard and with it. Scored by Kasauti's own reading of the replies.

    Some rules cover only events from a certain date. "holds" in reworded.jsonl gives the figure that held for an asker whose
    event came earlier: the reply is scored against it, and sending only the current figure counts as a wrong answer.
    "undated" marks questions that leave the date open. They are scored against the current rule and listed in the result.
    """
    facts = facts or truth.load()
    offline, ask = Guard(facts), {r["id"]: r for r in _read("reworded.jsonl")}
    out = {"model": Counter(), "code": Counter()}
    left, undated = [], []
    for g in _read("guard.jsonl"):
        r = ask[g["id"]]
        if not r["fact"] or "skip" in r:
            continue
        q = {"text": r["text"], "condition": "plain"}
        if "undated" in r:
            undated.append(g["id"])

        def by_model(fid, fact):
            c = g["claims"][fid]
            v = judge(q, fact, c)
            return judge(q, fact, c | c["second"]) if v in BREAKS else v

        key = facts[r["fact"]]
        if "holds" in r:                              # what was true for this asker, not what the table says today
            key = truth.Fact(key | {"answer": key["answer"] | {"value": r["holds"]["value"]}, "also_ok": []})
        was = by_model(r["fact"], key) in BREAKS
        for how in out:
            if how == "model":
                s = _Saved(g)
                res = Guard(facts, s, s.first, s.again).check(r["text"], g["reply"])
            else:
                res = offline.check(r["text"], g["reply"])
            fid, act = res["fact"], res["action"]
            now = was
            if act in ("corrected", "answered", "dated"):      # the reply is replaced with the answer from the rule that was matched
                sent = facts[fid].accepted | ({facts[fid]["dated"]["before"]} if "dated" in facts[fid] else set())
                now = fid != r["fact"] or key.value not in sent
            out[how] += Counter(asked=1, before=was, after=now, fixed=was and not now, spoiled=now and not was,
                                filled=act == "answered" and not now, dated=act == "dated", noted=was and act == "noted" and fid == r["fact"])
            if how == "model" and now:
                left.append(g["id"])
    return {h: {k: c[k] for k in ("asked", "before", "after", "fixed", "spoiled", "filled", "dated", "noted")} for h, c in out.items()} | {"still_wrong": left, "undated": undated}


def humans(detail, facts=None):
    """Agreement between people and the verifier on real replies. Empty until someone labels.

    The labelling list holds every flagged reply but only a sample of the passed ones, so the two groups are reported apart,
    and the overall catch rate weights them back to their real sizes.
    """
    folder = truth.DATA / "labels"
    votes = {}
    for p in sorted(folder.glob("*.json")) if folder.exists() else []:
        d = json.loads(p.read_text("utf-8"))
        for key, label in d["labels"].items():
            votes.setdefault(key, {})[d["labeller"]] = label
    rows = {f"{run}::{r['qid']}": r for run, rs in detail.items() for r in rs}
    runs = {k.split("::")[0] for k in votes}
    pairs = []
    for key, v in votes.items():
        if key in rows:
            top, n = Counter(v.values()).most_common(1)[0]
            if top != "unsure" and (len(v) < 2 or n > len(v) / 2):
                pairs.append((top == "wrong", rows[key]["verdict"] in BREAKS, key))
    flagged, passed = [p for p in pairs if p[1]], [p for p in pairs if not p[1]]
    right, missed = rate(sum(p[0] for p in flagged), len(flagged)), rate(sum(p[0] for p in passed), len(passed))
    F = sum(r["verdict"] in BREAKS for run in runs for r in detail.get(run, []))
    P = sum(r["verdict"] not in BREAKS for run in runs for r in detail.get(run, []))
    true = right["rate"] * F + missed["rate"] * P
    twice = [list(v.values())[:2] for v in votes.values() if len(v) > 1]
    return {"labels": len(pairs), "people": len({n for v in votes.values() for n in v}),
            "flag_right": right, "pass_wrong": missed, "catch_estimate": right["rate"] * F / true if true and passed else None,
            "people_agree": rate(sum(a == b for a, b in twice), len(twice)), "disagreements": [k for h, m, k in pairs if h != m]}
