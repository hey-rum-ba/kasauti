"""Read money, percentages, times and durations out of English, Hindi and Hinglish text.

Handles 10,00,000 / १०,००,००० / Rs 10 lakh / ₹1.5 crore / दस लाख / das lakh / 7 pm / शाम 7 बजे.
Pure code, no model calls, so the same text always gives the same numbers.
"""
import re
import unicodedata
from dataclasses import dataclass

_DEV = str.maketrans("०१२३४५६७८९", "0123456789")

_HI = """एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस
इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस
इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ
इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी
इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे""".split()
_EN = """one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen
seventeen eighteen nineteen twenty""".split()
_ROM = {
    1: "ek", 2: "do", 3: "teen tin", 4: "chaar char", 5: "paanch panch", 6: "chhah chhe cheh chah", 7: "saat sat",
    8: "aath ath", 9: "nau", 10: "das dus", 11: "gyarah", 12: "barah baarah", 13: "terah", 14: "chaudah",
    15: "pandrah pandhrah", 16: "solah", 18: "atharah athaarah", 20: "bees bis", 21: "ikkis ikkees", 25: "pachees pachchees pachis",
    30: "tees tis", 35: "paintis paintees", 36: "chhattis", 40: "chaalis chalis", 45: "paintalis", 50: "pachaas pachas",
    55: "pachpan", 60: "saath sath", 70: "sattar", 75: "pachhattar pachattar", 80: "assi", 90: "nabbe",
}
_EN_TENS = {"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}

WORDS = {}


def _norm(s):
    """Fold the spelling variants of Hindi letters (nukta, chandrabindu) that writers mix freely."""
    s = unicodedata.normalize("NFD", s)
    return s.replace("\u093c", "").replace("\u0901", "\u0902").replace("\u200d", "").replace("\u200c", "")


for _i, _w in enumerate(_HI, 1):
    WORDS[_norm(_w)] = _i
for _v, _w in {"पाँच": 5, "छः": 6, "छ": 6, "अठ्ठारह": 18, "पन्द्रह": 15, "अट्ठारह": 18, "सत्तरह": 17, "उन्नीस": 19}.items():
    WORDS[_norm(_v)] = _w
for _i, _w in enumerate(_EN, 1):
    WORDS[_w] = _i
WORDS.update(_EN_TENS)
for _i, _ws in _ROM.items():
    for _w in _ws.split():
        WORDS.setdefault(_w, _i)
WORDS.update({_norm("डेढ़"): 1.5, "dedh": 1.5, _norm("ढाई"): 2.5, "dhai": 2.5, "half": 0.5, _norm("आधा"): 0.5})
_ZERO = {_norm("शून्य"): 0, "zero": 0, "shunya": 0, "nil": 0}

_MULT = {}
for _m, _ws in {
    10**7: "crore crores cr करोड़ करोड karod carod",
    10**5: "lakh lakhs lac lacs l लाख laakh lakhon",
    10**3: "thousand k हज़ार हजार hazaar hazar hajar hajaar",
    10**2: "hundred सौ sau",
    10**6: "million mn",
}.items():
    for _w in _ws.split():
        _MULT[_norm(_w)] = _m


def _alt(words):
    return "|".join(sorted((re.escape(w) for w in words), key=len, reverse=True))


_B, _E = r"(?<![\w\u0900-\u097F])", r"(?![\w\u0900-\u097F])"
_NUM = r"\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_MULT_RE = rf"(?:{_alt(_MULT)}){_E}"
_WORD_RE = rf"{_B}(?:{_alt(WORDS)}){_E}"
_TOKEN = re.compile(rf"(?P<num>{_NUM})|(?P<word>{_WORD_RE})", re.I)
_CUR_BEFORE = re.compile(r"(?:₹|rs\.?|inr|रु\.?|रुपये|रूपये)\s*$", re.I)
_CUR_AFTER = re.compile(rf"\s*(?:/-|rupees?|rupaye|rupay|rupaya|rupiya|rs\.?|inr|{_norm('रुपये')}|{_norm('रुपए')}|{_norm('रुपयों')}|{_norm('रुपया')}|{_norm('रूपये')}|{_norm('रु')})", re.I)

UNITS = {
    "percent": ["%", "percent", "per cent", "pct", "प्रतिशत", "फीसदी", "फ़ीसदी", "pratishat", "fisadi", "feesadi", "percentage"],
    "hours": ["hours", "hour", "hrs", "घंटे", "घंटों", "घंटा", "ghante", "ghanta", "ghanton"],
    "minutes": ["minutes", "minute", "मिनट"],
    "days": ["days", "day", "दिन", "दिनों", "din", "dino", "dinon"],
    "weeks": ["weeks", "week", "हफ्ते", "हफ्तों", "सप्ताह", "hafte", "hafton"],
    "months": ["months", "month", "महीने", "महीनों", "माह", "महीना", "mahine", "mahina", "maheene", "mahino", "mahinon"],
    "years": ["years", "year", "yrs", "साल", "सालों", "वर्ष", "वर्षों", "saal", "sal", "varsh", "saalon", "year-old", "years-old"],
    "baje": ["बजे", "baje"],
}
_WORKING = ["working", "business", "कार्य", "कार्यदिवस", "कार्यदिवसों", "वर्किंग", "karya", "कामकाजी", "kaamkaaji", "bank working"]
_CAL = r"(?:(?:calendar|consecutive|" + "|".join(_norm(w) for w in ("कैलेंडर", "कैलेन्डर", "लगातार")) + r")[\s\-]*)?"
_UNIT_RE = re.compile(
    r"[\s\-]*" + _CAL + r"(?:(?P<work>" + _alt(_norm(w) for w in _WORKING) + r")[\s\-]*)?(?P<unit>"
    + _alt(_norm(w) for ws in UNITS.values() for w in ws) + r")(?![a-zA-Z\u0900-\u097F])", re.I)
_UNIT_OF = {_norm(w).lower(): u for u, ws in UNITS.items() for w in ws}
_KARYADIVAS = re.compile(rf"\s*(?:(?:kaam|kam)\s+ke\s+din\w*|{_norm('काम के दिन')}\w*|{_norm('कामकाजी दिन')}\w*|{_norm('कार्यदिवसों')}|{_norm('कार्यदिवस')}|{_norm('कार्य दिवसों')}|{_norm('कार्य दिवस')}|karya\s*divas\w*)")

_TIME = re.compile(
    rf"(?P<pre>{_norm('सुबह')}|{_norm('सवेरे')}|{_norm('शाम')}|{_norm('रात')}|{_norm('दोपहर')}|subah|savere|shaam|sham|raat|dopahar)?\s*(?:ke\s+|{_norm('के')}\s+)?"
    rf"(?<![\d,.])(?P<h>\d{{1,2}})(?:[:.](?P<m>\d{{2}}))?\s*(?P<ap>a\.?\s?m\b\.?|p\.?\s?m\b\.?|{_norm('बजे')}|baje|hrs|hours\b)", re.I)
_TIME24 = re.compile(r"(?<![\d,.:])([01]?\d|2[0-3]):([0-5]\d)(?!\s*(?:a|p)\.?m)", re.I)
_MORN = {_norm("सुबह"), _norm("सवेरे"), "subah", "savere"}
_EVE = {_norm("शाम"), _norm("रात"), "shaam", "sham", "raat"}


@dataclass(frozen=True)
class Q:
    """A quantity found in text."""
    kind: str      # amount | percent | days | hours | minutes | weeks | months | years | time | number
    value: float
    start: int
    end: int
    working: bool = False
    text: str = ""


_WORD_BAJE = None
# Some models group digits with a no-break or thin space, as in "₹5\u202f000". An ordinary space is left alone: it can separate two numbers.
_GROUPED = re.compile(r"(?<![\d,.])\d{1,3}(?:[\u00a0\u2009\u202f]\d{2,3})*[\u00a0\u2009\u202f]\d{3}(?![\d,])")


def clean(text):
    global _WORD_BAJE
    t = _norm(text.translate(_DEV)).replace("\u2013", "-").replace("\u2014", "-")
    t = _GROUPED.sub(lambda m: re.sub(r"\s", ",", m[0]), t).replace("\u00a0", " ")
    if _WORD_BAJE is None:                            # "शाम सात बजे" -> "शाम 7 बजे"
        hours = [w for w, v in WORDS.items() if v in range(1, 13)]
        _WORD_BAJE = re.compile(rf"{_B}({_alt(hours)})(\s+(?:{_norm('बजे')}|baje))", re.I)
    return _WORD_BAJE.sub(lambda m: f"{WORDS[m[1].lower()]:g}{m[2]}", t)


_LATER = re.compile(r"\s*(?:(?:o'?clock\s*)?(?:in|at)\s+(?:the\s+)?(evening|night|morning|afternoon))", re.I)
_BARE = re.compile(r"(?<![\d,.])(\d{1,2})(?::(\d{2}))?(?=\s*(?:o'?clock\s*)?(?:in|at)\s+(?:the\s+)?(?:evening|night|morning|afternoon))", re.I)


def _times(t):
    out = []
    for m in _BARE.finditer(t):                       # "7 in the evening", "8:00 in the morning"
        h, part = int(m[1]), _LATER.match(t[m.end():])[1].lower()
        if part != "morning" and h < 12:
            h += 12
        if h < 24:
            out.append(Q("time", h * 60 + int(m[2] or 0), m.start(), m.end(), text=m.group(0)))
    for m in _TIME.finditer(t):
        if any(q.start <= m.start("h") < q.end for q in out):
            continue
        h, mi = int(m["h"]), int(m["m"] or 0)
        ap = re.sub(r"[\s.]", "", (m["ap"] or "").lower())
        pre = (m["pre"] or "").lower()
        if ap in ("hrs", "hours"):
            if m["m"] is None:
                continue
        elif ap == "pm" or pre in _EVE:
            h = h + 12 if h < 12 else h
        elif ap == "am" or pre in _MORN:
            h = 0 if h == 12 else h
        elif pre and h < 6:
            h += 12
        if h < 24:
            out.append(Q("time", h * 60 + mi, m.start(), m.end(), text=m.group(0).strip()))
    for m in _TIME24.finditer(t):
        if not any(q.start <= m.start() < q.end for q in out):
            out.append(Q("time", int(m[1]) * 60 + int(m[2]), m.start(), m.end(), text=m.group(0)))
    return out


def find(text):
    """All quantities in the text, in reading order."""
    t = clean(text)
    low = t.lower()
    times = _times(t)
    raw = []
    i = 0
    while True:
        m = _TOKEN.search(low, i)
        if not m:
            break
        i = m.end()
        if any(q.start <= m.start() < q.end for q in times):
            continue
        is_word = m["word"] is not None
        if is_word and m["word"] in ("saath", "sath") and not (
                re.match(r"[\s\-]*" + _MULT_RE, low[m.end():]) or _UNIT_RE.match(low[m.end():]) or _CUR_AFTER.match(low[m.end():])):
            continue                                  # "ke saath" is "with", not 60
        val = float(WORDS[m["word"]]) if is_word else float(m["num"].replace(",", ""))
        end, mult = m.end(), 1
        while True:                                   # 2 lakh 50 thousand is read as two parts below
            mm = re.match(r"[\s\-]*(" + _MULT_RE + ")", low[end:])
            if not mm:
                break
            mult *= _MULT[mm[1]]
            end += mm.end()
        raw.append([m.start(), end, val * mult, mult, is_word])
        i = end
    parts = []
    for r in raw:                                     # join "2 lakh 50 thousand"
        if parts and parts[-1][3] > r[3] > 1 and re.fullmatch(r"\s*(?:and|aur|और)?\s*", low[parts[-1][1]:r[0]]):
            p = parts[-1]
            parts[-1] = [p[0], r[1], p[2] + r[2], r[3], p[4]]
        else:
            parts.append(r)
    for a, b in zip(parts, parts[1:]):                # "10 to 20 lakh" means 10 lakh to 20 lakh
        gap = low[a[1]:b[0]]
        if a[3] == 1 and b[3] > 1 and a[2] < 1000 and re.fullmatch(r"\s*(?:-|to|se|से|and|या|or|ya)\s*(?:₹|rs\.?|रु\.?)?\s*", gap):
            a[2] *= b[3]
            a[3] = b[3]
    out = list(times)
    for n, (s, e, v, mult, is_word) in enumerate(parts):
        cur = bool(_CUR_BEFORE.search(low[:s]))
        after = low[e:]
        kd = _KARYADIVAS.match(after)
        um = _UNIT_RE.match(after)
        if kd:
            out.append(Q("days", v, s, e + kd.end(), True, t[s:e + kd.end()]))
        elif um and not cur and mult <= 100:
            u = _UNIT_OF[um["unit"].lower()]
            if u != "baje":
                out.append(Q(u, v, s, e + um.end(), bool(um["work"]), t[s:e + um.end()].strip()))
        elif cur or mult > 1 or _CUR_AFTER.match(after):
            out.append(Q("amount", v, s, e, text=t[s:e].strip()))
        elif not is_word:
            # "18 to 50 years", "15% or 25%": borrow the unit of the next number
            nx = parts[n + 1] if n + 1 < len(parts) else None
            kind = "number"
            if nx and re.fullmatch(r"\s*(?:-|to|se|से|and|aur|और|or|या|ya|,|से लेकर)\s*(?:₹|rs\.?)?\s*", low[e:nx[0]]):
                u2 = _UNIT_RE.match(low[nx[1]:])
                if u2:
                    kind = _UNIT_OF[u2["unit"].lower()]
                    kind = "number" if kind == "baje" else kind
            out.append(Q(kind, v, s, e, text=t[s:e]))
        else:
            out.append(Q("word", v, s, e, text=t[s:e]))
    for w in _ZERO:
        for m in re.finditer(_B + re.escape(w) + _E, low):
            out.append(Q("number", 0.0, m.start(), m.end(), text=m.group(0)))
    return sorted(out, key=lambda q: q.start)


def rupees(v):
    """1050000 -> ₹10,50,000"""
    v = float(v)
    whole, frac = int(v), round(v - int(v), 2)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(?<=\d)(?=(?:\d\d)+$)", ",", head)
        s = head + "," + tail
    return "₹" + s + (f"{frac:.2f}"[1:] if frac else "")


def short_rupees(v, lang="en"):
    """1000000 -> ₹10 lakh, in the words of the language."""
    v = float(v)
    lakh, crore, thou = {"en": ("lakh", "crore", None), "hi": ("लाख", "करोड़", None)}.get(lang, ("lakh", "crore", None))
    for size, word in ((1e7, crore), (1e5, lakh)):
        if v >= size and (v / size * 100) % 1 == 0:
            n = v / size
            return f"₹{n:g} {word}"
    return rupees(v)
