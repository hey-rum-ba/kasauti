"""Scores every saved run, runs the exams and writes the scorecard (docs/index.html) and the labelling page (docs/label.html)."""
import json
import random
import re
from pathlib import Path
from . import __version__, exam, score, truth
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
            "facts": F, "questions": Qs, "models": M, "exam": out["exam"], "repeats": out["repeats"], "examples": examples(detail, facts)}


def label_items(detail, facts, n=500, seed=27):
    """Replies for people to judge: every kind the verifier flagged, and a random draw of those it passed. The page never says which is which."""
    rng = random.Random(seed)
    rows = [(run, r) for run, rs in sorted(detail.items()) for r in rs if run in LABEL_RUNS]
    flagged, passed = [x for x in rows if x[1]["verdict"] in BREAKS], [x for x in rows if x[1]["verdict"] not in BREAKS]
    rng.shuffle(flagged), rng.shuffle(passed)
    pick = flagged[:n * 2 // 5]
    pick += passed[:n - len(pick)]
    rng.shuffle(pick)
    return [{"key": f"{run}::{r['qid']}", "q": r["text"], "a": r["reply"], "rule": facts[r["fact"]]["statement"],
             "say": facts[r["fact"]]["say"]["en"], "url": facts[r["fact"]]["source"]["url"], "planted": r["condition"]} for run, r in pick]


LABEL_RUNS = ("claude-haiku-5.5", "claude-opus-5.6", "claude-sonnet-5.6")      # fixed, so adding a run doesn't reshuffle the labelling list


def fill(page, **data):
    html = (PAGES / page).read_text("utf-8")
    for key, value in data.items():
        html = html.replace(f"/*{key}*/null", json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / page).write_text(html, "utf-8")


def refresh():
    out, detail, facts, questions = score.score_all()
    out["exam"] = {"verifier": exam.verifier(facts), "matcher": exam.matcher(facts), "guard": exam.guard(facts), "humans": exam.humans(detail)}
    out["repeats"] = repeats(facts, questions, detail)
    fill("index.html", DATA=page_data(out, detail, facts, questions))
    fill("label.html", ITEMS=label_items(detail, facts))
    (ROOT / "docs" / "results.json").write_text(json.dumps({k: v for k, v in out.items()}, ensure_ascii=False, indent=1), "utf-8")
    return out
