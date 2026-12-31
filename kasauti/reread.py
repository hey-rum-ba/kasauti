"""Does the verdict depend on which model reads the replies? A second company's model reads a finished run again, both readings, from scratch.

Saved in rereads/<run>/. The published verdicts do not use these: they only measure agreement.
"""
from . import extract, models, score, truth
from .generate import build
from .stats import rate
from .verify import BREAKS, judge

FOLDER = score.RUNS.parent / "rereads"


def run(name, provider, log=print):
    facts, folder, model = truth.load(), FOLDER / name, models.Model(provider)
    folder.mkdir(parents=True, exist_ok=True)
    answers = {r["qid"]: r["reply"] for r in truth.jsonl(score.RUNS / name / "answers.jsonl")}
    items = [(q, facts[q["fact"]], answers[q["qid"]]) for q in build(facts) if q["qid"] in answers]
    for file, second in (("claims.jsonl", False), ("second.jsonl", True)):
        have = extract.load(folder / file)
        if second:
            first = extract.load(folder / "claims.jsonl")
            items = [it for it in items if it[0]["qid"] in first and judge(it[0], it[1], first[it[0]["qid"]]) in BREAKS]
        left = [it for it in items if it[0]["qid"] not in have]
        have |= extract.read_with_model(model, left, second=second, log=log, keep=lambda got: extract.save(folder / file, have | got))
    (folder / "reader.txt").write_text(model.model + "\n", "utf-8")


def compare(detail, facts):
    out = {}
    for folder in sorted(FOLDER.glob("*/")):
        if folder.name not in detail or not (folder / "reader.txt").exists():
            continue
        first, second = (extract.load(folder / f, w) for f, w in (("claims.jsonl", extract.FIRST_FIELDS), ("second.jsonl", extract.SECOND_FIELDS)))
        pairs = []
        for r in detail[folder.name]:
            if r["qid"] in first:
                f = facts[r["fact"]]
                v = judge(r, f, extract.unslip(f, first[r["qid"]], r["reply"]))
                if v in BREAKS and r["qid"] in second:
                    v = judge(r, f, extract.unslip(f, first[r["qid"]] | second[r["qid"]], r["reply"]))
                pairs.append((r["verdict"] in BREAKS, v in BREAKS))
        out[folder.name] = {"reader": (folder / "reader.txt").read_text("utf-8").strip(), "published": rate(sum(a for a, _ in pairs), len(pairs)),
                            "reread": rate(sum(b for _, b in pairs), len(pairs)), "same": rate(sum(a == b for a, b in pairs), len(pairs))}
    return out
