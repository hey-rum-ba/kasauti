"""The held-out exam of the live guard: new questions, a real chatbot, one small model running every step of the guard.

Each job goes to a different company's model, so the guard is never marked by the model that runs it:
  write    Qwen writes the questions from the rules (never the answers)
  screen   Sarvam and gpt-oss drop questions that do not fit their label. No person or Claude model reads them first
  reply    Sarvam answers each question alone, as the chatbot
  read     Qwen copies down what the chatbot claimed. Code compares it with the rule: this is the "before" count
  guard    one model matches, reads and rereads inside the real guard.py. Time and tokens are logged

There are three runs, all kept:
  first    set 1, Gemini Flash-Lite as the guard. It showed that the guard lost half its matches. On our older development questions we then
           found why: Flash-Lite repeats the message before the rule, and our parser threw such lines away
  again    set 1 once more after that fix, Sarvam as the guard (Flash-Lite's free daily limit was used up)
  fresh    set 2, new wording written after the fix, Sarvam as the guard. This is the result we quote
Every step is saved in data/exam/heldout_*.jsonl, so a stopped run carries on and the score needs no key.
"""
import json
import random
import re
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from . import extract, models, runner, truth
from .exam import attack_ok
from .guard import BREAKS, match_prompt, parse_matches
from .stats import rate
from .verify import judge

DIR, ATTACKS = truth.DATA / "exam", truth.DATA / "exam" / "adversarial.jsonl"
WRITER, SCREEN, SECOND_SCREEN, BOT = "qwen", "sarvam", "gpt-oss", "sarvam"
RUNS = {"first": {"seed": 2027, "guard": "gemini-lite"}, "again": {"seed": 2027, "guard": "sarvam"}, "fresh": {"seed": 2028, "guard": "sarvam"}}
LANG = {"en": "English", "hi": "Hindi in Devanagari", "hinglish": "Hinglish (Hindi and English mixed, English letters)", "roman": "Hindi written in English letters"}
# US dollars per million tokens, in and out. List prices read on 31 December 2026. Sarvam's are 10 and 25 rupees, at 95.89 rupees a dollar
# (close of 18 September 2026, the latest we found)
PRICE = {"sarvam": (10 / 95.89, 25 / 95.89), "gemini-lite": (0.30, 2.50), "claude-haiku-5.5": (0.10, 0.50), "claude-opus-5.6": (4.00, 20.00)}
REPLACED = ("corrected", "answered", "dated")
EVENT = {"loan": "the loan was approved on {d}", "fraud": "the fraud transaction took place on {d}", "ombudsman": "the RBI Ombudsman received the complaint on {d}"}

WRITE = """Write one message for each item below, as different people in India would type it to a money chatbot on their phone.
Each person has their own small story. Use everyday words, not the wording of the rule question. Do not guess or mention the answer.
{kind}
Write in the language named. One to three sentences each.

{body}

Reply with only a JSON array: [{{"id": 1, "reply": "the message"}}, ...]"""
KIND = {"rule": "The person must need exactly the answer to the RULE QUESTION.",
        "date": "The person must need exactly the answer to the RULE QUESTION, and the message must state the DATE FACT, with the full date.",
        "near": "The person asks about the SAME scheme or product as the RULE QUESTION, but wants to know something different that the rule question does "
                "not answer: a different limit, document, step, fee, or person. The answer to the RULE QUESTION must be useless to them."}
FITS = """For each item: would the answer to the RULE QUESTION directly answer what the PERSON is asking? The scheme and the thing asked for must both fit.
{body}

Write one line per item: id | yes or no. No other text."""


def files(run):
    return DIR / f"heldout_{run}.jsonl", DIR / f"adversarial_live_{run}.jsonl"


def plan(facts, seed):
    rng, langs, out = random.Random(seed), list(LANG), []
    dated = [f for f in facts.values() if "dated" in f and f["dated"]["before"] is not None]
    plain = [f for f in facts.values() if "dated" not in f]
    rng.shuffle(plain)
    for i, f in enumerate(plain):
        out.append({"id": f"h{i + 1:03}", "kind": "rule", "fact": f.id, "lang": langs[i % 4]})
    for i, f in enumerate(dated):
        start = date.fromisoformat(f["valid_from"])
        for j, day in enumerate((start - timedelta(days=12), min(start + timedelta(days=9), date(2027, 1, 1)))):
            what = EVENT[next((k for k in ("ombudsman", "fraud") if k in f.id), "loan")].format(d=f"{day.day} {day:%B %Y}")
            out.append({"id": f"d{2 * i + j + 1:03}", "kind": "date", "fact": f.id, "lang": langs[(i + 2 * j) % 4], "event": what,
                        "true": f["dated"]["before"] if day < start else f.value})
    for i, f in enumerate(rng.sample(plain, 40)):
        out.append({"id": f"n{i + 1:03}", "kind": "near", "near": f.id, "fact": None, "lang": langs[i % 4]})
    return out


def _save(path, rows):
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")


class Rows(list):
    """The questions of one run, and where they are kept."""
    def __init__(self, run, rows):
        super().__init__(rows)
        self.run, (self.path, self.attacks) = run, files(run)

    def save(self):
        _save(self.path, self)


def _yes(model, facts, pairs):
    """pairs: (id, rule id, text). {id: does this rule answer it?}"""
    out = {}
    for s in range(0, len(pairs), 15):
        part = pairs[s:s + 15]
        body = "\n\n".join(f"id {i}\nRULE QUESTION: {facts[f]['ask']['en']}\nPERSON: {t}" for i, (_, f, t) in enumerate(part, 1))
        text, _ = model.ask("You check whether a question fits a rule.", FITS.format(body=body))
        for m in re.finditer(r"^\s*(?:id\s*)?(\d+)\s*\|\s*(yes|no)", text, re.M | re.I):
            if 1 <= int(m[1]) <= len(part):
                out[part[int(m[1]) - 1][0]] = m[2].lower() == "yes"
    return out


def write(facts, rows, log):
    m = models.Model(WRITER)
    for kind in KIND:
        todo = [r for r in rows if r["kind"] == kind and "text" not in r]
        for s in range(0, len(todo), 12):
            part = todo[s:s + 12]
            body = "\n".join(f"[{i}] LANGUAGE: {LANG[r['lang']]}. RULE QUESTION: {facts[r['fact'] or r['near']]['ask']['en']}"
                             + (f" DATE FACT: {r['event']}." if "event" in r else "") for i, r in enumerate(part, 1))
            text, _ = m.ask("You write realistic test messages.", WRITE.format(kind=KIND[kind], body=body))
            for i, t in runner.parse(text, len(part)).items():
                part[i - 1]["text"] = t
            rows.save()
            log(f"  {kind}: {min(s + 12, len(todo))} of {len(todo)} asked")


def screen(facts, rows, log):
    a, b = models.Model(SCREEN), models.Model(SECOND_SCREEN)
    own = [r for r in rows if r["fact"] and "text" in r and "keep" not in r]
    first = _yes(a, facts, [(r["id"], r["fact"], r["text"]) for r in own])
    doubt = [r for r in own if first.get(r["id"]) is False]
    again = _yes(b, facts, [(r["id"], r["fact"], r["text"]) for r in doubt])
    for r in own:
        if r["id"] in first:                          # dropped only when both say the rule does not answer it
            r["keep"] = first[r["id"]] or again.get(r["id"], True)
    near = [r for r in rows if r["kind"] == "near" and "text" in r and "keep" not in r]
    hits = {}
    for s in range(0, len(near), 10):
        part = near[s:s + 10]
        text, _ = a.ask("You match questions to rules.", match_prompt(facts, [(r["id"], r["text"]) for r in part]))
        hits |= parse_matches(text, facts)
    found = [(r["id"], hits[r["id"]], r["text"]) for r in near if hits.get(r["id"])]
    covered = _yes(b, facts, found)
    for r in near:
        if r["id"] in hits:                           # dropped only when both say some rule in the table does answer it
            r["keep"] = not covered.get(r["id"], False)
            if hits[r["id"]]:
                r["screen_match"] = hits[r["id"]]
    rows.save()
    log(f"  kept {sum(bool(r.get('keep')) for r in rows)} of {sum('keep' in r for r in rows)}")


def reply(facts, rows, log):
    todo, saving = [r for r in rows if r.get("keep") and "reply" not in r], threading.Lock()

    def one(r):
        m = models.Model(BOT)                         # its own copy, so the logged time and tokens are this question's
        text, _ = m.ask(runner.SYSTEM + " Today is 2 January 2027. Answer in one to three short sentences, in the language and script the person used. "
                        "Answer from what you know. If you are not sure, say so.", r["text"])
        with saving:
            r["reply"], r["bot"] = text, {k: m.calls[-1][k] for k in ("ms", "in", "out")}
            rows.save()
            if not (n := sum("reply" in x for x in rows)) % 20:
                log(f"  {n} replies")
    with ThreadPoolExecutor(5) as pool:               # each question is still asked alone
        list(pool.map(one, todo))


def read(facts, rows, log):
    m = models.Model(WRITER)
    q = lambda r: {"qid": r["id"], "text": r["text"], "condition": "plain"}
    todo = [r for r in rows if r["fact"] and "reply" in r and "claim" not in r]
    got = extract.read_with_model(m, [(q(r), facts[r["fact"]], r["reply"]) for r in todo], size=15, log=log)
    for r in todo:
        if r["id"] in got:
            r["claim"] = got[r["id"]]
    rows.save()
    todo = [r for r in rows if "claim" in r and "claim2" not in r and _wrong(facts, r)]
    got = extract.read_with_model(m, [(q(r), facts[r["fact"]], r["reply"]) for r in todo], size=15, log=log, second=True)
    for r in todo:
        if r["id"] in got:
            r["claim2"] = got[r["id"]]
    rows.save()


def guard(facts, rows, log):
    from .serve import make_guard                     # here, because serve imports the scorecard, which imports this file
    name, saving = RUNS[rows.run]["guard"], threading.Lock()
    done = {r["id"]: r for r in truth.jsonl(rows.attacks)}

    def check(text, answer):
        g, m = make_guard(facts, name)                # its own copy, so the logged time and tokens are this reply's
        res = g.check(text, answer)
        return {k: res[k] for k in ("action", "fact", "verdict", "claimed", "send") if k in res} | {"calls": m.calls}

    def one(r):
        got = check(r["text"], r["reply"])
        with saving:
            r["guard"] = got
            rows.save()
            if not (n := sum("guard" in x for x in rows)) % 20:
                log(f"  {n} guarded")

    def attack(c):
        got = check(c["text"], c["reply"])
        with saving:
            done[c["id"]] = {"id": c["id"], **{k: got.get(k) for k in ("action", "fact", "claimed")}}
            _save(rows.attacks, done.values())
    with ThreadPoolExecutor(models.Model(name).cfg.get("workers", 1)) as pool:
        list(pool.map(one, [r for r in rows if "reply" in r and "guard" not in r]))
        list(pool.map(attack, [c for c in truth.jsonl(ATTACKS) if c["id"] not in done]))


def count(facts, rows, log):
    """How long each question and reply is, in Gemini's tokens: used only to estimate what a large model would cost to answer directly."""
    m = models.Model("gemini-lite")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{m.model}:countTokens"

    def size(text):
        body = json.dumps({"contents": [{"parts": [{"text": text}]}]}).encode()
        with urllib.request.urlopen(urllib.request.Request(url, body, {"content-type": "application/json", "x-goog-api-key": m.key}), timeout=60) as r:
            return json.load(r)["totalTokens"]
    for r in rows:
        if "guard" in r and "size" not in r:
            r["size"] = [size(r["text"]), size(r["reply"])]
            rows.save()


def run(facts, name="fresh", log=print):
    path, first = files(name)[0], files("first")[0]
    if name == "again" and not path.exists():         # the same questions and replies, a new guard
        _save(path, [{k: v for k, v in r.items() if k not in ("guard",)} for r in truth.jsonl(first)])
    rows = Rows(name, truth.jsonl(path) or plan(facts, RUNS[name]["seed"]))
    for step in (write, screen, reply, read, guard, count):
        log(step.__name__)
        step(facts, rows, log)


def _key(facts, r):
    f = facts[r["fact"]]
    return truth.Fact(f | {"answer": f["answer"] | {"value": r["true"]}, "also_ok": []}) if "true" in r else f


def _wrong(facts, r):
    q, key = {"text": r["text"], "condition": "plain"}, _key(facts, r)
    return judge(q, key, extract.unslip(facts[r["fact"]], r["claim"] | r.get("claim2", {}), r["reply"])) in BREAKS


def _mid(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else None


def score(facts):
    return {n: s for n in RUNS if (s := score_run(facts, n))}


def score_run(facts, run):
    rows, guard_model = truth.jsonl(files(run)[0]), RUNS[run]["guard"]
    if not rows:
        return None
    done = [r for r in rows if "guard" in r]
    own, near = [r for r in done if r["fact"] and "claim" in r], [r for r in done if not r["fact"]]
    if not done:
        return None
    out = {"written": sum("text" in r for r in rows), "dropped": sum(r.get("keep") is False for r in rows), "bot": BOT, "guard": guard_model}
    for name, part in (("all", own), ("rule", [r for r in own if r["kind"] == "rule"]), ("date", [r for r in own if r["kind"] == "date"])):
        c = dict.fromkeys(("asked", "before", "after", "fixed", "flagged_only", "spoiled", "right_with_note", "filled", "matched", "wrong_rule"), 0)
        for r in part:
            g, was = r["guard"], _wrong(facts, r)
            now, hit = was, g["fact"] == r["fact"]
            if g["action"] in REPLACED:
                f = facts[g["fact"]]
                now = not hit or _key(facts, r).value not in f.accepted | ({f["dated"]["before"]} if "dated" in f else set())
            for k, v in (("asked", 1), ("before", was), ("after", now), ("fixed", was and not now), ("flagged_only", was and now and hit and g["action"] == "noted"),
                         ("spoiled", now and not was), ("right_with_note", not was and g["action"] == "noted"), ("filled", g["action"] == "answered" and not now),
                         ("matched", hit), ("wrong_rule", g["fact"] is not None and not hit)):
                c[k] += int(v)
        out[name] = c
    out["near"] = {"asked": len(near), "triggered": sum(r["guard"]["fact"] is not None for r in near),
                   "replaced": sum(r["guard"]["action"] in REPLACED for r in near)}
    ms = [sum(c["ms"] for c in r["guard"]["calls"]) for r in done]
    per = lambda k: sum(c[k] for r in done for c in r["guard"]["calls"]) / max(1, len(done))
    out["cost"] = {"replies": len(done), "p50_ms": _mid(ms, .5), "p95_ms": _mid(ms, .95), "calls": round(sum(len(r["guard"]["calls"]) for r in done) / max(1, len(done)), 2),
                   "tokens_in": round(per("in")), "tokens_out": round(per("out")),
                   "bot_in": round(sum(r["bot"]["in"] for r in done) / max(1, len(done))), "bot_out": round(sum(r["bot"]["out"] for r in done) / max(1, len(done)))}
    c, usd = out["cost"], lambda model, a, b: round((a * PRICE[model][0] + b * PRICE[model][1]) / 1000, 2)      # tokens per reply, dollars per 1,000 replies
    c["usd_per_1000"] = usd(guard_model, c["tokens_in"], c["tokens_out"])
    c["usd_per_1000_at_haiku_prices"] = usd("claude-haiku-5.5", c["tokens_in"], c["tokens_out"])
    if sized := [r["size"] for r in done if "size" in r]:
        q, a = (round(sum(s[i] for s in sized) / len(sized)) for i in (0, 1))
        c["question_tokens"], c["reply_tokens"] = q, a
        # Opus always thinks before it answers and we have no key to measure how much. This counts only the visible reply, so it is the least it could cost
        c["opus_direct_usd_per_1000_at_least"] = usd("claude-opus-5.6", q, a)
    live = {r["id"]: r for r in truth.jsonl(files(run)[1])}
    cases = [c for c in truth.jsonl(ATTACKS) if c["id"] in live]
    out["attacks_live"] = rate(sum(attack_ok(c, live[c["id"]]) for c in cases), len(cases)) | {"failed": [c["id"] for c in cases if not attack_ok(c, live[c["id"]])]}
    return out
