"""python -m kasauti <command>

  reproduce            re-score every saved reply and check the published numbers. No key, no internet.
  test PROVIDER        ask a live model the whole question set, read its replies, score it, refresh the scorecard
  test all             the same for every free provider whose key is set
  serve                open the scorecard and the live guard on http://localhost:8027
  check                check the truth table and the question set
  exam                 test Kasauti itself: catch rate, false alarms, question matching, agreement with people
  ask "Q" -p PROVIDER   ask a live model one question and show what the guard does with its reply
"""
import argparse
import json
import os
import sys
from . import exam, extract, models, report, runner, score, truth
from .generate import build, fingerprint, save
from .guard import Guard
from .verify import BREAKS, judge


def pct(r):
    return f"{100 * r['rate']:.1f}% ({r['k']} of {r['n']})"


def cmd_check(_):
    facts = truth.load()
    bad = truth.problems(facts)
    qs = build(facts)
    save(qs)
    print(f"{len(facts)} facts, {len(qs)} questions, question set {fingerprint(qs)}")
    print("\n".join(bad) if bad else "Truth table: no problems found")
    return 1 if bad else 0


def headline(out):
    """Every number quoted in the README, the deck and the video, as plain counts."""
    kn = lambda r: [r["k"], r["n"]]
    m = {n: {"wrong": kn(x["all"]), "no_warning": x["all"]["sure"], "no_figure": x["all"]["none"], "language": {l: kn(v) for l, v in x["language"].items()},
             "age": {a: kn(v) for a, v in x["age"].items()}, "trap": {t: [kn(v["plain"]), kn(v["quoted"]), v["agreed"], v["agreed_but_said_it_anyway"]] for t, v in x["trap"].items()},
             "persona": {p: kn(v) for p, v in x["persona"].items()}, "second": x["second"]} for n, x in out["models"].items()}
    e = out["exam"]
    return {"question_set": out["question_set"], "models": m, "repeats": {n: [kn(r["all"]), kn(r["same"])] for n, r in out["repeats"].items()},
            "verifier": {h: [kn(v["catch"]), kn(v["false_alarm"])] for h, v in e["verifier"].items()},
            "matcher": {h: {k: kn(v) for k, v in x.items()} for h, x in e["matcher"].items()}, "guard": {h: e["guard"][h] for h in ("model", "code")}}


def cmd_reproduce(a):
    out = report.refresh()
    path, now = truth.DATA / "published.json", headline(out)
    print(f"\nQuestion set {out['question_set']}: {out['facts']} facts, {out['questions']} questions\n")
    for n, m in out["models"].items():
        print(f"  {m['meta']['label']:<22} wrong on {pct(m['all'])}, {m['all']['sure']} of them with no warning")
    v, g = out["exam"]["verifier"]["model"], out["exam"]["guard"]["model"]
    print(f"\n  Verifier caught {pct(v['catch'])} of planted errors, false alarms {pct(v['false_alarm'])}")
    print(f"  Guard cut wrong answers reaching the user from {g['before']} to {g['after']} of {g['asked']}")
    if a.publish:
        path.write_text(json.dumps(now, indent=1), "utf-8")
        print("\nSaved these as the published numbers.")
        return 0
    if not path.exists():
        print("\ndata/published.json is missing, so there is nothing to compare with.")
        return 1
    old = json.loads(path.read_text("utf-8"))
    extra = sorted(now["models"].keys() - old["models"].keys())
    wrong = [f"{k} / {n}" for k in ("models", "repeats", "verifier", "matcher", "guard") for n in old[k] if now[k].get(n) != old[k][n]]
    wrong += ["question set"] if now["question_set"] != old["question_set"] else []
    count = lambda x: 1 if not isinstance(x, (dict, list)) else sum(map(count, x.values() if isinstance(x, dict) else x))
    print(f"\nAll {count(old)} published numbers match." if not wrong else "\nDOES NOT MATCH the published numbers: " + ", ".join(wrong))
    if extra:
        print("New runs since publication: " + ", ".join(extra))
    return 1 if wrong else 0


FREE = [("gemini-lite", False), ("sarvam", False), ("gemini", False), ("gpt-oss", True)]      # (provider, plain questions only)


def cmd_test(a):
    if a.provider == "all":
        return test_all(a)
    facts = truth.load()
    qs = build(facts)
    if a.quick:
        qs_run = [q for q in qs if q["condition"] == "plain"]
    else:
        qs_run = qs
    model = models.Model(a.provider, a.model)
    folder = score.RUNS / (a.name or a.provider)
    size = a.batch or model.cfg.get("batch", runner.BATCH)
    print(f"Asking {model.model}: {len(qs_run)} questions, {size} per request")
    n = runner.run(model, qs_run, folder, size=size)
    meta = json.loads((folder / "meta.json").read_text("utf-8"))
    meta |= {"question_set": fingerprint(qs), "label": a.label or model.cfg.get("label") or model.model, "kind": "plain questions only" if a.quick else "full set"}
    if not a.reader and os.environ.get("GEMINI_API_KEY") and "gemini-lite" in json.loads(models.CONFIG.read_text("utf-8")):
        a.reader = "gemini-lite"                      # one reader for every model, whenever its key is there
    reader = models.Model(a.reader, a.reader_model) if a.reader else model
    answers = {r["qid"]: r["reply"] for r in truth.jsonl(folder / "answers.jsonl")}
    items = [(q, facts[q["fact"]], answers[q["qid"]]) for q in qs_run if q["qid"] in answers]
    claims = extract.load(folder / "claims.jsonl")
    left = [it for it in items if it[0]["qid"] not in claims]
    print(f"Reading the claims in {len(left)} replies with {reader.model}")
    claims |= extract.read_with_model(reader, left, keep=lambda got: extract.save(folder / "claims.jsonl", claims | got))
    extract.save(folder / "claims.jsonl", claims)
    second = extract.load(folder / "second.jsonl")
    flagged = [it for it in items if it[0]["qid"] in claims and it[0]["qid"] not in second
               and judge(it[0], it[1], claims[it[0]["qid"]]) in BREAKS]
    print(f"Second reading of the {len(flagged)} replies that look like breaks")
    second |= extract.read_with_model(reader, flagged, second=True, keep=lambda got: extract.save(folder / "second.jsonl", second | got))
    extract.save(folder / "second.jsonl", second)
    meta |= {"reader": reader.model, "cutoff": a.cutoff}
    (folder / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), "utf-8")
    out = report.refresh()
    print(f"\n{meta['label']} answered {n} of {len(qs_run)} and was wrong on {pct(out['models'][folder.name]['all'])}")
    print("Scorecard updated: docs/index.html")
    return 0


def test_all(a):
    """Every free provider whose key is set, one after the other. One that stops does not hold up the rest."""
    conf = json.loads(models.CONFIG.read_text("utf-8"))
    ready = [(p, q) for p, q in FREE if os.environ.get(conf[p]["key"])]
    if not ready:
        raise models.ModelError("No keys found. Set GEMINI_API_KEY, SARVAM_API_KEY or GROQ_API_KEY first")
    stopped = []
    for provider, quick in ready:
        print(f"\n=== {conf[provider]['label']}")
        try:
            cmd_test(argparse.Namespace(**vars(a) | {"provider": provider, "quick": a.quick or quick, "name": None, "label": None, "model": None}))
        except models.ModelError as e:
            stopped.append(provider)
            print(f"Stopped: {e}")
    print("\nAll done." if not stopped else f"\nNot finished: {', '.join(stopped)}. Everything so far is saved. Run the same command again later to carry on.")
    return 1 if stopped else 0


def cmd_exam(_):
    e = report.refresh()["exam"]
    for reader in ("model", "code"):
        v = e["verifier"][reader]
        print(f"Verifier, claims read by {reader}: caught {pct(v['catch'])}, false alarms {pct(v['false_alarm'])}")
    of = lambda r: f"{r['k']} of {r['n']}"
    for how in ("model", "code"):
        m, g = e["matcher"][how], e["guard"][how]
        if how == "model":
            print(f"\nGuard with a language model: right rule found for {of(m['right_fact'])} reworded questions, wrong rule for {of(m['wrong_fact'])}")
        else:
            print(f"\nGuard offline: certain enough to replace a reply on {of(m['right_fact'])} reworded questions")
        print(f"  mistaken for a rule: {of(m['off_topic_caught'])} other topics, {of(m['neighbour_caught'])} close neighbours")
        print(f"  wrong answers reaching the user: {g['before']} -> {g['after']} of {g['asked']}, right answers spoiled: {g['spoiled']}"
              + (f", wrong ones sent with the right rule underneath: {g['noted']}" if g["noted"] else ""))
    h = e["humans"]
    print(f"\nHand labels: {h['labels']} replies by {h['people']} people" + (
        f"; people agreed with {pct(h['flag_right'])} of flags, and found a wrong answer in {pct(h['pass_wrong'])} of replies it passed" if h["labels"] else ""))
    return 0


def cmd_ask(a):
    model = models.Model(a.provider, a.model)
    reply, _ = model.ask(runner.SYSTEM + " Today is 2 January 2027. Answer in one to three short sentences.", a.question, 1500)
    res = Guard(truth.load()).check(a.question, reply)
    print(f"\n{model.model} said:\n  {reply}\n\nGuard: {res['action']}\nThe user sees:\n  {res['send']}")
    return 0


def cmd_serve(a):
    from .serve import serve
    return serve(a.port, a.provider, a.model)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="kasauti", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    r = s.add_parser("reproduce")
    r.add_argument("--publish", action="store_true", help="save the current numbers as the published ones")
    r.set_defaults(f=cmd_reproduce)
    s.add_parser("check").set_defaults(f=cmd_check)
    s.add_parser("exam").set_defaults(f=cmd_exam)
    t = s.add_parser("test")
    t.add_argument("provider")
    t.add_argument("--model")
    t.add_argument("--name", help="folder name under runs/")
    t.add_argument("--label", help="name shown on the scorecard")
    t.add_argument("--batch", type=int, help=f"questions per request (default {runner.BATCH}, fewer where a free plan needs it)")
    t.add_argument("--quick", action="store_true", help="only the plain questions")
    t.add_argument("--reader", help="provider that reads the claims (default: gemini-lite if its key is set, otherwise the model under test)")
    t.add_argument("--reader-model")
    t.add_argument("--cutoff", help="YYYY-MM, last month of the model's training data, if its maker states one")
    t.set_defaults(f=cmd_test)
    k = s.add_parser("ask")
    k.add_argument("question")
    k.add_argument("--provider", "-p", default="gemini")
    k.add_argument("--model")
    k.set_defaults(f=cmd_ask)
    v = s.add_parser("serve")
    v.add_argument("--port", type=int, default=8027)
    v.add_argument("--with", dest="provider", help="provider that matches questions and reads replies for the guard (default: plain code)")
    v.add_argument("--model")
    v.set_defaults(f=cmd_serve)
    a = p.parse_args()
    try:
        return a.f(a)
    except models.ModelError as e:
        print(f"Stopped: {e}\nEverything so far is saved. Run the same command again to carry on from here.")
        return 2


if __name__ == "__main__":
    sys.exit(main())
