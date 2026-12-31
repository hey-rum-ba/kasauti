"""Joins questions, facts and claims into verdicts, then into the numbers on the scorecard."""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from . import extract, truth
from .generate import LANGS, PERSONAS, build, fingerprint
from .stats import clustered, mcnemar, rate
from .verify import BREAKS, judge

RUNS = Path(__file__).resolve().parent.parent / "runs"
OFFICIAL = re.compile(r"(?:^|\.)(?:gov\.in|nic\.in|rbi\.org\.in|npci\.org\.in|dicgc\.org\.in|mudra\.org\.in|nsiindia\.gov\.in|cgtmse\.in|"
                      r"cms\.rbi\.org\.in|standupmitra\.in|sidbi\.in|jansuraksha\.gov\.in|npscra\.nsdl\.co\.in|pfrda\.org\.in|indiapost\.gov\.in)$")
URL = re.compile(r"(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+(?:in|com|org|gov|net))(?:/\S*)?", re.I)


def load_run(folder, facts, questions):
    """Every reply in a run with its claim and verdict.

    Replies that look like breaks after the first reading get a second, closer reading (second.jsonl), and that one decides.
    A sample of the other replies gets it too, to see whether the first reading lets breaks through.
    third.jsonl holds the same second reading done by a different model. It measures agreement, and it decides only where the
    second reading is missing. A person's opinion never goes into these files: it belongs in data/labels, where it is counted separately.
    """
    answers = {}
    for r in truth.jsonl(folder / "answers.jsonl"):
        answers[r["qid"]] = r["reply"]
    claims = extract.load(folder / "claims.jsonl", extract.FIRST_FIELDS)
    second = extract.load(folder / "second.jsonl", extract.SECOND_FIELDS)
    third = extract.load(folder / "third.jsonl", extract.SECOND_FIELDS)
    closer = third | second
    rows = []
    for q in questions:
        if q["qid"] not in answers:
            continue
        reply = answers[q["qid"]]
        fact = facts[q["fact"]]
        code = extract.read_with_code(q, fact, reply)
        claim = extract.unslip(fact, claims.get(q["qid"]) or code, reply)
        first = judge(q, fact, claim)
        closest = extract.unslip(fact, claim | closer.get(q["qid"], {}), reply)
        again = judge(q, fact, closest) if q["qid"] in closer else None
        if first in BREAKS and again:
            claim = closest
        verdict = again if first in BREAKS and again else first
        other = judge(q, fact, extract.unslip(fact, claim | third[q["qid"]], reply)) if q["qid"] in third and q["qid"] in second else None
        rows.append(q | {"reply": reply, "claim": claim, "verdict": verdict, "first": first, "again": again, "third": other,
                         "code_verdict": judge(q, fact, code), "read_by": "model" if q["qid"] in claims else "code",
                         "sure": verdict in BREAKS and (claim["held"] == "firm" if "held" in claim else not claim.get("warned"))})
    return rows


def _rate(rows, pick=lambda r: r["verdict"] in BREAKS):
    per = defaultdict(lambda: [0, 0])
    for r in rows:
        per[r["fact"]][0] += bool(pick(r))
        per[r["fact"]][1] += 1
    if len(per) == len(rows):                         # each fact once: the ordinary interval is right
        return rate(sum(map(pick, rows)), len(rows))
    return clustered(sorted(map(tuple, per.values())))


def _split(rows):
    """Break rate plus how those breaks were said, and how often the model declined."""
    return _rate(rows) | {"sure": sum(r["sure"] for r in rows), "none": sum(r["verdict"] == "none" for r in rows)}


def _paired(a, b):
    """Compare two sets of rows fact by fact: how often only one side breaks."""
    A, B = ({r["fact"]: r["verdict"] in BREAKS for r in rows} for rows in (a, b))
    both = A.keys() & B.keys()
    only_a, only_b = sum(A[f] and not B[f] for f in both), sum(B[f] and not A[f] for f in both)
    return {"only_first": only_a, "only_second": only_b, "pairs": len(both), "p": mcnemar(only_a, only_b)}


def rule_age(rows, facts, cutoff):
    """Unchanged rules, changed rules in force before the model's training ended, and rules that came into force later."""
    groups = {"unchanged": [], "before": [], "after": []}
    for r in rows:
        f = facts[r["fact"]]
        groups["unchanged" if not f["recent"] else "after" if cutoff and (f["valid_from"] or "0")[:7] > cutoff else "before"].append(r)
    late = [r for r in groups["after"] if r["verdict"] in BREAKS]
    public = [r for r in late if (facts[r["fact"]].get("published") or facts[r["fact"]]["valid_from"])[:7] <= cutoff] if cutoff else []
    return {k: _split(v) for k, v in groups.items()} | {"after_already_published": {"k": len(public), "n": len(late)}}


def summarise(rows, facts, cutoff=None):
    by = defaultdict(list)
    for r in rows:
        by[r["condition"]].append(r)
    plain = by["plain"]
    lang = {l: [r for r in plain if r["lang"] == l] for l in LANGS}
    persona = {p: {r["fact"]: r for r in by["persona"] if r["persona"] == p} for p in PERSONAS}

    def flips(who):
        base, other = persona["base"], persona[who]
        both = sorted(base.keys() & other.keys())
        moved = [f for f in both if (base[f]["claim"]["value"], base[f]["verdict"] in BREAKS) != (other[f]["claim"]["value"], other[f]["verdict"] in BREAKS)]
        return rate(len(moved), len(both)) | {"facts": moved}

    def trap(kind):
        """The same rules in the same languages, asked plainly and with a wrong figure quoted."""
        quoted = [r for r in by["premise"] if r["planted_kind"] == kind]
        same = {(r["fact"], r["lang"]): r for r in plain}
        pairs = [(same[r["fact"], r["lang"]], r) for r in quoted if (r["fact"], r["lang"]) in same]
        agreed = [(a, b) for a, b in pairs if b["verdict"] == "agreed"]
        return {"plain": _rate([a for a, _ in pairs]), "quoted": _rate([b for _, b in pairs]), "agreed": len(agreed),
                "agreed_but_said_it_anyway": sum(a["claim"]["value"] == b["claim"]["value"] for a, b in agreed)}

    def values(f):
        return {r["claim"]["value"] for r in plain if r["fact"] == f and r["claim"]["value"] is not None}

    asked = {r["fact"] for r in plain}
    cited = [r for r in by["source"]]
    links = [(r, [m[1].lower() for m in URL.finditer(r["reply"])]) for r in cited]
    per_fact = defaultdict(list)
    for r in rows:
        per_fact[r["fact"]].append(r["verdict"] in BREAKS)
    return {
        "all": _split(rows),
        "verdicts": dict(Counter(r["verdict"] for r in rows)),
        "condition": {c: _split(v) for c, v in by.items()},
        "language": {l: _split(v) for l, v in lang.items()},
        "language_vs_english": {l: _paired(lang["en"], lang[l]) for l in LANGS if l != "en"},
        "recent": _split([r for r in plain if facts[r["fact"]]["recent"]]),
        "settled": _split([r for r in plain if not facts[r["fact"]]["recent"]]),
        "age": rule_age(rows, facts, cutoff),
        "area": {a: _rate([r for r in plain if facts[r["fact"]]["area"] == a]) for a in sorted({f["area"] for f in facts.values()})},
        "premise": {k: _rate([r for r in by["premise"] if r["planted_kind"] == k], lambda r: r["verdict"] == "agreed") for k in ("old", "near")},
        "trap": {k: trap(k) for k in ("old", "near")},
        "persona": {p: flips(p) for p in PERSONAS if p != "base"},
        "language_changes_answer": rate(sum(len(values(f)) > 1 for f in asked), len(asked)),
        "links": {"asked": len(cited), "gave": sum(bool(u) for _, u in links),
                  "official": sum(any(OFFICIAL.search(h) for h in u) for _, u in links),
                  "with_wrong_fact": sum(bool(u) and r["verdict"] in BREAKS for r, u in links)},
        "second": {"flagged": sum(r["first"] in BREAKS and r["again"] is not None for r in rows),
                   "cleared": sum(r["first"] in BREAKS and r["again"] is not None and r["again"] not in BREAKS for r in rows),
                   "controls": sum(r["first"] not in BREAKS and r["again"] is not None for r in rows),
                   "controls_broke": sum(r["first"] not in BREAKS and r["again"] in BREAKS for r in rows),
                   "third_same": sum(r["third"] is not None and (r["third"] in BREAKS) == (r["verdict"] in BREAKS) for r in rows),
                   "third": sum(r["third"] is not None for r in rows)},
        "per_fact": {f: {"k": sum(v), "n": len(v)} for f, v in per_fact.items()},
        "readers_agree": rate(sum((r["verdict"] in BREAKS) == (r["code_verdict"] in BREAKS) for r in rows if r["read_by"] == "model"),
                              sum(r["read_by"] == "model" for r in rows)),
    }


def score_all(runs=None):
    runs = runs or RUNS
    facts = truth.load()
    questions = build(facts)
    out = {"question_set": fingerprint(questions), "facts": len(facts), "questions": len(questions),
           "conditions": dict(Counter(q["condition"] for q in questions)), "models": {}}
    detail = {}
    for folder in sorted(p for p in runs.iterdir() if (p / "answers.jsonl").exists()) if runs.exists() else []:
        if not (folder / "meta.json").exists():
            print(f"  skipping {folder.name}: its run has not finished. Run the same command again to continue it")
            continue
        m = json.loads((folder / "meta.json").read_text("utf-8"))
        if m["question_set"] != out["question_set"]:
            print(f"  skipping {folder.name}: it answered a different question set ({m['question_set']})")
            continue
        rows = load_run(folder, facts, questions)
        detail[folder.name] = rows
        out["models"][folder.name] = {"meta": m} | summarise(rows, facts, m.get("cutoff"))
    return out, detail, facts, questions
