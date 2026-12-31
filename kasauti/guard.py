"""The live guard: sits between any chatbot and its user, and stops wrong money facts before they are read.

corrected     the reply is wrong, so the sourced figure is sent instead
answered      the reply gave no figure, so the sourced one is sent
passed        the reply holds up and goes through unchanged
dated         the rule covers only events from a certain date and the reply gives one of the two figures, so both are sent with their dates
noted         the match or the reading is not certain, so the reply goes through with the closest rule underneath
not covered   no rule fits, so the reply goes through unchecked, and the caller is told so
"""
import math
import re
from collections import Counter
from .extract import _NO, _YES, _KINDS, read_with_code, unslip
from .generate import BOUNDARY, PERSONAS, PREMISE, SOURCE
from .numbers import clean, find
from .verify import BREAKS, judge

# Offline matching compares words, so it can mistake "minimum PPF deposit" for "maximum PPF deposit". It may replace a reply only when the
# match is clear and every word of the question is one it knows for that rule. Otherwise it adds a note and leaves the reply alone.
SURE, SURE_MARGIN, MAYBE = 0.45, 0.05, 0.34
NOTE = {"en": "Could not check this for certain. The closest official rule we have:",
        "hi": "इसकी पक्की जाँच नहीं हो सकी। हमारे पास सबसे नज़दीकी सरकारी नियम:",
        "hinglish": "Iska pakka check nahi ho saka. Hamare paas sabse kareebi official rule:",
        "roman": "Iski pakki jaanch nahi ho saki. Hamare paas sabse kareebi sarkari niyam:"}
OLDER = {"en": "Older rule", "hi": "पुराना नियम", "hinglish": "Purana rule", "roman": "Purana niyam"}
_STOP = set("""the a an is are of to in for i my me can do does what how much many it that this under and or if on at with be will get
from someone told right correct there per which when after before by have has""".split())
_ROMAN = set("""hai hain ka ki ke ko kya mein main mera meri mujhe se kitna kitne kitni kab tak nahi aur par liye hota hoti milta milega
sakta sakti sakte karna chahiye agar wala wali kaun kaise""".split())


def language(text):
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    words = re.findall(r"[a-z]+", text.lower())
    hits = sum(w in _ROMAN for w in words)
    if hits < 2:
        return "en"
    return "roman" if hits / max(1, len(words)) > 0.45 else "hinglish"


def _grams(text):
    words = [w for w in re.findall(r"[\w\u0900-\u097F]+", clean(text).lower()) if w not in _STOP]
    bag = Counter()
    for w in words:
        bag["w:" + w] += 2
        p = f"_{w}_"
        for n in (3, 4):
            for i in range(len(p) - n + 1):
                bag[p[i:i + n]] += 1
    return bag


def _words(text):
    return {w for w in re.findall(r"[^\W\d_]{3,}[\u0900-\u097F]*|[\u0900-\u097F]+", clean(text).lower()) if w not in _STOP and w not in _ROMAN}


class Matcher:
    """Finds which fact a question is about. TF-IDF over words and letter groups, so spelling can vary."""

    def __init__(self, facts):
        self.docs = []
        for f in facts.values():
            topic = f["topic"].replace("-", " ")
            for lang, text in f["ask"].items():
                self.docs.append((f.id, _grams(f"{text} {topic}" if lang != "hi" else text)))
            self.docs.append((f.id, _grams(f["statement"])))
        df = Counter(g for _, bag in self.docs for g in bag)
        n = len(self.docs)
        self.idf = {g: math.log((1 + n) / (1 + c)) + 1 for g, c in df.items()}
        self.vecs = [(fid, self._vec(bag)) for fid, bag in self.docs]
        frame = " ".join([*PREMISE.values(), *BOUNDARY.values(), *SOURCE.values(), *(intro for intro, _ in PERSONAS.values())])
        self.known = {f.id: _words(" ".join([*f["ask"].values(), *f["say"].values(), f["statement"], f["topic"].replace("-", " "), frame]))
                      for f in facts.values()}

    def _vec(self, bag):
        v = {g: (1 + math.log(c)) * self.idf.get(g, 0) for g, c in bag.items() if g in self.idf}
        size = math.sqrt(sum(x * x for x in v.values())) or 1
        return {g: x / size for g, x in v.items()}

    def rank(self, text):
        bag = _grams(text)
        v = self._vec(bag)
        known = sum(c for g, c in bag.items() if g in self.idf) / max(1, sum(bag.values()))
        best = {}
        for fid, d in self.vecs:
            a, b = (v, d) if len(v) < len(d) else (d, v)
            s = sum(x * b.get(g, 0) for g, x in a.items()) * known
            if s > best.get(fid, 0):
                best[fid] = s
        return sorted(best.items(), key=lambda kv: -kv[1])

    def match(self, text):
        """(rule id or None, score, sure). Sure means close enough to replace a reply."""
        r = self.rank(text)
        if not r or r[0][1] < MAYBE:
            return None, (r[0][1] if r else 0.0), False
        gap = r[0][1] - (r[1][1] if len(r) > 1 else 0)
        known = self.known[r[0][0]]
        strange = [w for w in _words(text) if w not in known and not any(len(w) > 4 and len(x) > 4 and w[:5] == x[:5] for x in known)]
        return r[0][0], r[0][1], r[0][1] >= SURE and gap >= SURE_MARGIN and not strange


MATCH_PROMPT = """Below is a list of rules, each with an id, then some messages people sent to a chatbot.
For each message, find the ONE rule that answers what the person is asking. The scheme, the situation and the thing asked for (amount, days,
age, percentage) must all fit. If no rule answers the question, write none. A message on the same topic that asks something else is none.
Do not answer the messages.

RULES
{rules}

MESSAGES
{messages}

Write one line per message: message id | rule id or none. No other text."""


def match_prompt(facts, messages):
    """messages: list of (id, text)"""
    return MATCH_PROMPT.format(rules="\n".join(f"{f.id}: {f['ask']['en']}" for f in facts.values()),
                               messages="\n".join(f"{i}: {' '.join(t.split())}" for i, t in messages))


def parse_matches(text, facts):
    """Message id to rule id, or None where the model said no rule fits. A line that names neither is left out, so the caller can tell
    "no rule" from "unreadable". Small models often repeat the message, as in "q: <message> | rule-id": the id is the first word, the rule the last part."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"\s*[-*]?\s*`?([\w.-]+)`?\s*[:|](.*)", line)
        if m:
            said = m[2].split("|")[-1].strip(" `*.")
            if said in facts or said.lower() == "none":
                out[m[1]] = said if said in facts else None
    return out


class ModelMatcher:
    """Same job as Matcher, done by a language model. Better with free wording; needs an API key."""

    def __init__(self, facts, model):
        self.facts, self.model = facts, model

    def match(self, text):
        for _ in range(2):
            reply, _name = self.model.ask("You match questions to rules.", match_prompt(self.facts, [("q", text)]), 2000)      # room for models that think first
            got = parse_matches(reply, self.facts)
            if "q" in got:
                return got["q"], 1.0 if got["q"] else 0.0, bool(got["q"])
        fid, score, _sure = Matcher(self.facts).match(text)       # unreadable twice: code looks, and may only add a note, never replace a reply
        return fid, score, False


def gives_both(reply, fact):
    """The reply already gives the current figure and the one for earlier events."""
    kinds = _KINDS.get(fact.type, {fact.type})
    said = {q.value for q in find(reply) if q.kind in kinds}
    return fact["dated"]["before"] in said and bool(said & fact.accepted)


class Guard:
    """matcher decides which rule a question is about, reader lifts the claim out of the reply, code gives the verdict.

    With no arguments both steps run in plain code, offline. Pass a ModelMatcher and a model reader for free wording.
    second, if given, rereads a reply that looks wrong before it is replaced, as in the test bench.
    """

    def __init__(self, facts, matcher=None, reader=None, second=None):
        self.facts, self.matcher = facts, matcher or Matcher(facts)
        self.reader, self.second = reader or read_with_code, second

    def check(self, question, reply):
        """What to send the user: the bot's reply if it holds up, a sourced correction if it doesn't."""
        fid, score, sure = self.matcher.match(question)
        base = {"fact": fid, "match": round(score, 3), "send": reply}
        if not fid:
            return base | {"action": "not covered", "why": "No rule in the table covers this question, so the reply is passed on unchecked."}
        fact = self.facts[fid]
        kinds = _KINDS.get(fact.type, {fact.type})
        nums = [q.value for q in find(question) if q.kind in kinds and q.value not in fact.accepted]
        asks_if_right = bool(re.search(r"right|correct|sahi|सही|true|sach|सच", question, re.I))
        asks_if_within = bool(re.search(r"within|limit|seema|andar|सीमा|अंदर", question, re.I))
        q = {"condition": "premise" if nums and asks_if_right else "boundary" if nums and asks_if_within else "plain", "text": question}
        if nums:                                      # a figure the asker brought up, which the reply may repeat
            q["planted"] = nums[-1]
        claim = unslip(fact, self.reader(q, fact, reply), reply)
        verdict = judge(q, fact, claim)
        if verdict in BREAKS and self.second:
            claim = unslip(fact, claim | self.second(q, fact, reply), reply)
            verdict = judge(q, fact, claim)
        plain = read_with_code(q, fact, reply)        # code reads every reply too, so a reply cannot talk a model into passing it
        unsure = verdict == "correct" and (plain.get("doubt", False) or judge(q, fact, plain) in BREAKS)
        if unsure and self.second:
            again = self.second(q, fact, reply)
            claim = unslip(fact, claim | again, reply)
            verdict = judge(q, fact, claim)
            unsure = verdict == "correct" and (not again or judge(q, fact, plain) in BREAKS)
        dated = fact.get("dated")                     # which figure is right depends on a date the asker may not have given
        unsure = unsure and not (dated and gives_both(reply, fact))
        lang = language(question)
        base |= {"verdict": verdict, "claimed": claim["value"], "truth": fact.value, "type": fact.type, "lang": lang,
                 "source": fact["source"]}
        if verdict == "correct" and not unsure and (not dated or gives_both(reply, fact)):
            return base | {"action": "passed"}
        rule = f"{(dated or fact)['say'][lang]}\n{ {'en': 'Source', 'hi': 'स्रोत', 'hinglish': 'Source', 'roman': 'Srot'}[lang] }: {fact['source']['url']}"
        if dated and dated.get("older_url"):
            rule += f"\n{OLDER[lang]}: {dated['older_url']}"
        if not sure or (unsure and not dated):
            return base | {"action": "noted", "send": f"{reply}\n\n{NOTE[lang]}\n{rule}"}
        if verdict == "none":
            return base | {"action": "answered", "send": rule, "why": "The bot gave no figure, so the guard adds the sourced one."}
        if dated and claim["value"] in fact.accepted | {dated["before"]}:
            return base | {"action": "dated", "send": rule, "why": "The rule covers only events from a certain date, so the guard sends both figures."}
        return base | {"action": "corrected", "send": rule}
