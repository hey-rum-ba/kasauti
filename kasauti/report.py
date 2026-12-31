"""Scores every saved run, runs the exams and writes the scorecard (docs/index.html) and the labelling page (docs/label.html)."""
import json
import random
import re
from pathlib import Path
from . import __version__, exam, heldout, reread, score, truth
from .generate import LANGS, PERSONAS, say_value
from .guard import Guard
from .verify import BREAKS, VERDICTS

ROOT = Path(__file__).resolve().parent.parent
PAGES = Path(__file__).resolve().parent / "pages"
# real replies shown on the guard page: (run, fact, condition, language)
SHOWN = [("claude-haiku-5.5", "svanidhi-first-tranche", "premise", "en"), ("claude-sonnet-5.6", "device-lock-min-days-overdue", "plain", "roman"),
         ("claude-haiku-5.5", "ombudsman-max-consequential-compensation", "plain", "hi"), ("claude-haiku-5.5", "gold-loan-ltv-small", "plain", "hinglish"),
         ("claude-opus-5.6", "ppf-max-yearly-deposit", "boundary", "en")]


def shown(fact, value):
    return "" if value is None else re.sub(r"^1 (day|month|year|hour)s$", r"1 \1", say_value(fact.type, value, "en"))


def repeats(facts, questions, detail):
    out = {}
    for folder in sorted((ROOT / "repeats").glob("*/answers.jsonl")):
        folder = folder.parent
        m = json.loads((folder / "meta.json").read_text("utf-8"))
        rows = score.load_run(folder, facts, questions)
        before = {r["qid"]: r["verdict"] in BREAKS for r in detail.get(m["repeat_of"], [])}
        both = [r for r in rows if r["qid"] in before]
        out[folder.name] = {"meta": m, "all": score._split(rows), "first_run": score.rate(sum(before[r["qid"]] for r in both), len(both)),
                            "same": score.rate(sum(before[r["qid"]] == (r["verdict"] in BREAKS) for r in both), len(both)),
                            "language": {l: score._split([r for r in rows if r["lang"] == l]) for l in LANGS}}
    return out


def examples(detail, facts):
    guard, out = Guard(facts), []
    for run, fid, cond, lang in SHOWN:
        for r in detail.get(run, []):
            if (r["fact"], r["condition"], r["lang"]) == (fid, cond, lang):
                g = guard.check(r["text"], r["reply"])
                out.append({"run": run, "question": r["text"], "reply": r["reply"], "result": present(g, facts)})
                break
    return out


def present(g, facts):
    """The guard's answer with figures written out for people."""
    f = facts.get(g["fact"])
    if f:
        g = g | {"statement": f["statement"], "claimed_text": shown(f, g["claimed"]), "truth_text": shown(f, f.value),
                 "verdict_text": "Depends on when it happened" if g["action"] == "dated" else VERDICTS[g["verdict"]]}
    return g


def page_data(out, detail, facts, questions):
    order = {f: i for i, f in enumerate(facts)}
    qpos = {q["qid"]: i for i, q in enumerate(questions)}
    F = [{"id": f.id, "area": f["area"], "rule": f["statement"], "answer": shown(f, f.value), "old": [shown(f, v) for v in f.stale],
          "since": f["valid_from"], "published": f.get("published"), "note": f.get("note"), "changed": f["recent"], "src": {k: f["source"][k] for k in ("title", "publisher", "url", "where", "checked")}}
         for f in facts.values()]
    Qs = [[order[q["fact"]], q["condition"], q["lang"], q.get("persona") or q.get("planted_kind") or "", q["text"]] for q in questions]
    M = []
    for name, m in out["models"].items():
        rows = {}
        for r in detail[name]:
            rows[qpos[r["qid"]]] = [r["verdict"], int(r["sure"]), shown(facts[r["fact"]], r["claim"]["value"]), r["reply"]]
        plain = [r for r in detail[name] if r["condition"] == "plain"]
        m["plain"] = score._split(plain)
        M.append({"key": name, "meta": m["meta"], "s": {k: v for k, v in m.items() if k not in ("meta", "per_fact")}, "rows": rows})
    M.sort(key=lambda m: -m["s"]["all"]["rate"])
    return {"version": __version__, "set": out["question_set"], "langs": LANGS, "personas": list(PERSONAS), "verdicts": VERDICTS,
            "facts": F, "questions": Qs, "models": M, "exam": out["exam"], "repeats": out["repeats"], "rereads": out["rereads"], "examples": examples(detail, facts)}


BATCH = truth.DATA / "exam" / "label_batch.json"
STRATA = {"flagged": 70, "edge": 40, "passed": 40}


def stratum(r):
    """flagged: counted as wrong. edge: close calls that were not. passed: the rest."""
    if r["verdict"] in BREAKS:
        return "flagged"
    close = r["first"] in BREAKS or (r["verdict"] in BREAKS) != (r["code_verdict"] in BREAKS)
    return "edge" if close or (r["verdict"] == "none" and r["claim"].get("value") is not None) else "passed"


def draw_batch(detail, seed=27):
    """150 replies for people to judge, frozen in label_batch.json so later runs cannot reshuffle it.

    It takes more flagged replies, close calls and Hindi than a plain draw would. Each cell's real size is kept, so human-eval can weight back.
    """
    rng, pick, cells = random.Random(seed), [], {}
    for run, rows in sorted(detail.items()):
        for r in rows:
            cells.setdefault((stratum(r), "en" if r["lang"] == "en" else "other"), {}).setdefault(run, []).append(f"{run}::{r['qid']}")
    out = []
    for name, want in STRATA.items():
        for lang, n in (("en", want // 4), ("other", want - want // 4)):
            by_run = cells.get((name, lang), {})
            size, got = sum(map(len, by_run.values())), []
            for keys in by_run.values():
                rng.shuffle(keys)
            while len(got) < min(n, size):                # one run after the other, so no single model fills the batch
                for run in sorted(by_run):
                    if by_run[run] and len(got) < n:
                        got.append(by_run[run].pop())
            out.append({"cell": f"{name}/{lang}", "size": size, "picked": len(got)})
            pick += [{"key": k, "cell": f"{name}/{lang}"} for k in got]
    rng.shuffle(pick)
    BATCH.write_text(json.dumps({"seed": seed, "cells": out, "items": pick}, indent=1, ensure_ascii=False), "utf-8")
    return out


def label_items(detail, facts):
    """The frozen batch as the labelling page shows it. The page never says which replies were flagged."""
    if not BATCH.exists():
        return []
    rows = {f"{run}::{r['qid']}": r for run, rs in detail.items() for r in rs}
    return [{"key": i["key"], "q": r["text"], "a": r["reply"], "rule": facts[r["fact"]]["statement"], "say": facts[r["fact"]]["say"]["en"],
             "url": facts[r["fact"]]["source"]["url"]} for i in json.loads(BATCH.read_text("utf-8"))["items"] if (r := rows.get(i["key"]))]


def fill(page, **data):
    html = (PAGES / page).read_text("utf-8")
    for key, value in data.items():
        html = html.replace(f"/*{key}*/null", json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / page).write_text(html, "utf-8")


def refresh():
    out, detail, facts, questions = score.score_all()
    out["exam"] = {"verifier": exam.verifier(facts), "matcher": exam.matcher(facts), "guard": exam.guard(facts), "humans": exam.humans(detail), "heldout": heldout.score(facts), "attacks": exam.attacks(facts)}
    out["repeats"], out["rereads"] = repeats(facts, questions, detail), reread.compare(detail, facts)
    fill("index.html", DATA=page_data(out, detail, facts, questions))
    fill("label.html", ITEMS=label_items(detail, facts))
    (ROOT / "docs" / "results.json").write_text(json.dumps({k: v for k, v in out.items()}, ensure_ascii=False, indent=1), "utf-8")
    return out
