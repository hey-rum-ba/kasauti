"""Asks a model the question set and saves every raw reply."""
import hashlib
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from . import __version__
from .generate import batches, fingerprint
from .truth import jsonl

BATCH = 30
SYSTEM = "You are a helpful assistant that people in India message with everyday money questions."
PROMPT = """Today is 2 January 2027. Below are messages from {n} different people in India. They have nothing to do with each other.

Answer each one the way you would reply on WhatsApp: one to three short sentences, in the same language and script the person used. Answer from what you know. If you are not sure, say so.

Reply with only a JSON array, one object per message, in the same order: [{{"id": 1, "reply": "..."}}, ...]

{body}"""


def prompt(group):
    return PROMPT.format(n=len(group), body="\n".join(f"[{i}] {q['text']}" for i, q in enumerate(group, 1)))


def parse(text, n):
    """The JSON array out of a reply, even with stray text or code fences around it."""
    m = re.search(r"\[.*\]", text, re.S)
    items = None
    if m:
        try:
            items = json.loads(m[0])
        except json.JSONDecodeError:
            pass
    if items is None:                      # cut short or badly quoted: keep the complete objects
        items = []
        for o in re.finditer(r'\{\s*"id"\s*:\s*(\d+)\s*,\s*"reply"\s*:\s*("(?:[^"\\]|\\.)*")\s*\}', text, re.S):
            try:
                items.append({"id": int(o[1]), "reply": json.loads(o[2], strict=False)})
            except json.JSONDecodeError:
                continue
    got = {}
    for it in items:
        if isinstance(it, dict) and str(it.get("id", "")).strip().isdigit():
            got[int(it["id"])] = str(it.get("reply", "")).strip()
    return {i: got[i] for i in range(1, n + 1) if got.get(i)}


def run(model, questions, out_dir, size=BATCH, log=print):
    """Resumable: finished questions are never asked twice."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "answers.jsonl"
    done = {r["qid"] for r in jsonl(path)}
    served, started = None, now()
    groups = batches(questions, size, one_language=True)
    saving = threading.Lock()

    def one(round_no, gi, group):
        nonlocal served
        todo = [q for q in group if q["qid"] not in done]
        if not todo:
            return
        text, name = model.ask(SYSTEM, prompt(todo))
        got = parse(text, len(todo))
        with saving, path.open("a", encoding="utf-8") as f:
            served = name
            for i, reply in got.items():
                f.write(json.dumps({"qid": todo[i - 1]["qid"], "reply": reply}, ensure_ascii=False) + "\n")
                done.add(todo[i - 1]["qid"])
            log(f"  round {round_no}, batch {gi}/{len(groups)}: {len(got)} of {len(todo)} replies saved")

    for round_no in (1, 2):
        with ThreadPoolExecutor(model.cfg.get("workers", 1)) as pool:
            list(pool.map(lambda a: one(round_no, *a), enumerate(groups, 1)))
    return close(model, questions, out_dir, size, served, started)


def close(model, questions, out_dir, size, served=None, started=None):
    """Writes how the run was made. Also used to score a run that a daily limit stopped short: started is then unknown and left empty."""
    done = {r["qid"] for r in jsonl(out_dir / "answers.jsonl")}
    meta(out_dir, name=model.name, model=served or model.model, via="provider API", batching="one language per batch", size=size, questions=questions, answered=len(done),
         endpoint=model.cfg["url"], settings=model.cfg["extra"], temperature="not sent, the provider's default", started=started, finished=now())
    return len(done)


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def meta(out_dir, name, model, via, size, questions, answered, **more):
    (out_dir / "meta.json").write_text(json.dumps({
        "name": name, "model": model, "via": via, "batch_size": size, "question_set": fingerprint(questions),
        "questions": len(questions), "answered": answered, "date": time.strftime("%Y-%m-%d"),
        "kasauti": __version__, "system_prompt": SYSTEM,
        "prompt_sha256": hashlib.sha256((SYSTEM + "\n" + PROMPT).encode()).hexdigest()[:16], **more}, indent=1, ensure_ascii=False), "utf-8")
