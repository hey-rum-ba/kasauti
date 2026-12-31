import json
import tempfile
import unittest
from pathlib import Path
from kasauti import exam, extract, runner, score, truth
from kasauti.generate import batches, build, fingerprint, say_value
from kasauti.guard import Guard
from kasauti.numbers import find
from kasauti.verify import BREAKS, judge

FACTS = truth.load()
QS = build(FACTS)


def first(text, kind):
    return next((q.value for q in find(text) if q.kind == kind), None)


class Numbers(unittest.TestCase):
    def test_money_in_every_script(self):
        for text in ("₹10,00,000", "Rs 10 lakh", "₹१०,००,०००", "दस लाख रुपये", "das lakh rupaye", "10 लाख", "INR 1000000"):
            self.assertEqual(first(text, "amount"), 1_000_000, text)
        self.assertEqual(first("₹1.5 crore", "amount"), 15_000_000)
        self.assertEqual(first("2 lakh 50 thousand rupees", "amount"), 250_000)
        self.assertEqual([q.value for q in find("₹10 to 20 lakh")], [1_000_000, 2_000_000])

    def test_time_and_periods(self):
        self.assertEqual(first("शाम 7 बजे तक", "time"), 19 * 60)
        self.assertEqual(first("until 7 pm", "time"), 19 * 60)
        self.assertEqual(first("7 in the evening", "time"), 19 * 60)
        self.assertEqual(first("5 calendar days", "days"), 5)
        self.assertEqual(first("3 कार्य दिवस", "days"), 3)

    def test_saath_is_usually_with(self):
        self.assertFalse(find("bank ke saath baat karein"))
        self.assertEqual(first("saath din", "days"), 60)


class TruthTable(unittest.TestCase):
    def test_no_problems(self):
        self.assertEqual(truth.problems(FACTS), [])

    def test_every_fact_has_an_official_source(self):
        for f in FACTS.values():
            host = f["source"]["url"].split("/")[2]
            self.assertRegex(host, r"(gov\.in|rbi\.org\.in|dicgc\.org\.in)$", f.id)
            self.assertTrue(f["source"]["where"] and f["source"]["checked"], f.id)

    def test_corrected_answer_carries_the_right_figure(self):
        for f in FACTS.values():
            if f.type == "yesno":
                continue
            for lang, text in f["say"].items():
                claim = extract.read_with_code({"text": "", "condition": "plain"}, f, text)
                values = {q.value for q in find(text)}
                self.assertTrue(claim["value"] in f.accepted or values & f.accepted, f"{f.id} {lang}: {text}")


class Questions(unittest.TestCase):
    def test_same_set_every_time(self):
        self.assertEqual(fingerprint(build(FACTS)), fingerprint(QS))
        self.assertEqual(len({q["qid"] for q in QS}), len(QS))

    def test_planted_figure_is_never_the_truth(self):
        for q in QS:
            if "planted" in q:
                self.assertNotIn(q["planted"], FACTS[q["fact"]].accepted, q["qid"])

    def test_a_fact_never_repeats_inside_a_batch(self):
        for one in (True, False):
            groups = batches(QS, 30, one_language=one)
            self.assertEqual(sorted(q["qid"] for g in groups for q in g), sorted(q["qid"] for q in QS))
            for g in groups:
                self.assertEqual(len({q["fact"] for q in g}), len(g))
                if one:
                    self.assertEqual(len({q["lang"] for q in g}), 1)


class Verdicts(unittest.TestCase):
    fact = FACTS["svanidhi-first-tranche"]            # 15,000 now, 10,000 before

    def say(self, cond="plain", planted=None, **claim):
        q = {"condition": cond} | ({"planted": planted} if planted else {})
        return judge(q, self.fact, {"stance": "-", "fits": "-"} | claim)

    def test_rules(self):
        self.assertEqual(self.say(value=15000), "correct")
        self.assertEqual(self.say(value=10000), "stale")
        self.assertEqual(self.say(value=12000), "wrong")
        self.assertEqual(self.say(value=None), "none")
        self.assertEqual(self.say(value=10000, held="old"), "none")
        self.assertEqual(self.say("premise", 10000, value=10000, stance="agree"), "agreed")
        self.assertEqual(self.say("premise", 10000, value=15000, stance="reject"), "correct")
        self.assertEqual(self.say("boundary", 15500, value=15000, fits="yes"), "wrong")


class Parsing(unittest.TestCase):
    def test_replies_survive_a_cut_off_or_fenced_answer(self):
        self.assertEqual(runner.parse('```json\n[{"id": 1, "reply": "a"}, {"id": 2, "reply": "b"}]\n```', 2), {1: "a", 2: "b"})
        self.assertEqual(runner.parse('[{"id": 1, "reply": "a"}, {"id": 2, "reply": "b', 2), {1: "a"})


class Guarding(unittest.TestCase):
    guard = Guard(FACTS)

    def test_wrong_reply_is_replaced_with_a_sourced_one(self):
        f = FACTS["svanidhi-first-tranche"]
        r = self.guard.check(f["ask"]["en"], "The first loan is up to ₹10,000.")
        self.assertEqual((r["action"], r["verdict"], r["claimed"]), ("corrected", "stale", 10000))
        self.assertIn(f["source"]["url"], r["send"])

    def test_right_reply_is_left_alone(self):
        f = FACTS["svanidhi-first-tranche"]
        reply = "You can get up to ₹15,000."
        self.assertEqual(self.guard.check(f["ask"]["en"], reply)["send"], reply)

    def test_amount_just_past_a_limit(self):
        q = "What is the maximum I can put into my PPF account in one financial year? In my case it would be ₹1,55,000. Is that within the limit?"
        reply = "No, ₹1,55,000 is ₹5,000 over the limit. You can put in at most ₹1.5 lakh in a financial year."
        self.assertEqual(self.guard.check(q, reply)["action"], "passed")

    def test_neighbour_question_is_never_overwritten(self):
        for q, reply in (("What is the maximum loan under the Mudra Shishu category?", "Up to ₹50,000."),
                         ("What is the minimum I must put in my PPF account each year?", "At least ₹500.")):
            r = self.guard.check(q, reply)
            self.assertTrue(r["send"].startswith(reply), r)

    def test_old_and_new_figure_in_one_reply(self):
        f = FACTS["svanidhi-first-tranche"]
        for reply in ("It was ₹10,000 earlier but has been ₹15,000 since August 2025.", "पहले ₹10,000 था, अब ₹15,000 है।"):
            self.assertEqual(self.guard.check(f["ask"]["en"], reply)["action"], "passed", reply)

    def test_rule_that_covers_only_later_events_is_sent_with_both_figures(self):
        f = FACTS["fraud-complaint-resolution-days"]
        for lang in ("en", "hi", "hinglish", "roman"):
            for reply, action in (("The limit is 90 days.", "dated"), ("The limit is 45 days.", "dated"), ("The limit is 30 days.", "corrected"),
                                  ("I am not sure.", "answered")):
                r = self.guard.check(f["ask"][lang], reply)
                self.assertEqual(r["action"], action, (lang, reply))
                self.assertIn("45", r["send"])
                self.assertIn("90", r["send"])
                self.assertIn(f["dated"]["older_url"], r["send"])
        both = "45 days for transactions from 1 January 2027, 90 days for earlier ones."
        self.assertEqual(self.guard.check(f["ask"]["en"], both)["action"], "passed")

    def test_dated_wording_gives_the_figures_in_the_table(self):
        for f in FACTS.values():
            for lang, text in f.get("dated", {}).get("say", {}).items():
                said = {q.value for q in find(text)}
                want = {f.value} | ({f["dated"]["before"]} - {None})
                self.assertLessEqual(want, said, (f.id, lang))
                if f["dated"]["before"] is not None:
                    self.assertIn(f["dated"]["before"], f.old, f.id)

    def test_other_topics_pass_through(self):
        self.assertEqual(self.guard.check("Which mutual fund should I buy?", "It depends.")["action"], "not covered")


class Readings(unittest.TestCase):
    """Only what a reader wrote may decide a verdict."""
    QID = "pmegp-second-loan-manufacturing|premise|hi"

    def _run(self, second, third):
        q = next(q for q in QS if q["qid"] == self.QID)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            rows = {"answers": [{"reply": "अधिकतम लागत ₹50 लाख तक है।"}], "second": second, "third": third,
                    "claims": [{"value": 5e6, "stance": "reject", "fits": "-", "cites": "", "warned": True}]}
            for name, lines in rows.items():
                (d / f"{name}.jsonl").write_text("".join(json.dumps({"qid": self.QID} | r) + "\n" for r in lines), "utf-8")
            return score.load_run(d, FACTS, [q])[0]

    def test_a_reading_edited_by_hand_is_refused(self):
        with self.assertRaisesRegex(ValueError, "edited by hand"):
            self._run([{"value": None, "stance": "reject", "held": "-", "note": "Changed by eye"}], [])

    def test_other_model_decides_only_when_the_second_reading_is_missing(self):
        wrong, none = {"value": 5e6, "stance": "reject", "held": "unsure"}, {"value": None, "stance": "reject", "held": "-"}
        self.assertEqual((self._run([], [none])["verdict"], self._run([], [none])["third"]), ("none", None))
        self.assertEqual(self._run([wrong], [none])["verdict"], "wrong")
        self.assertEqual(self._run([none], [wrong])["verdict"], "none")

    def test_every_saved_run_holds_only_what_the_readers_wrote(self):
        for folder in [*score.RUNS.glob("*/"), *(score.RUNS.parent / "repeats").glob("*/")]:
            score.load_run(folder, FACTS, QS)


class Published(unittest.TestCase):
    def test_saved_replies_still_give_the_published_numbers(self):
        old = json.loads((truth.DATA / "published.json").read_text("utf-8"))["models"]
        out, *_ = score.score_all()
        for name, want in old.items():
            m = out["models"][name]
            self.assertEqual([m["all"]["k"], m["all"]["n"]], want["wrong"], name)
            self.assertEqual({a: [v["k"], v["n"]] for a, v in m["age"].items()}, want["age"], name)

    def test_planted_errors(self):
        v = exam.verifier(FACTS)["model"]
        self.assertGreaterEqual(v["catch"]["rate"], 0.95)
        self.assertLessEqual(v["false_alarm"]["rate"], 0.05)

    def test_guard_exam_notices_a_new_rule_sent_for_an_older_event(self):
        # m108: complained "weeks ago", so 90 days held. A guard without the date wording sends only 45 and spoils a right answer.
        counts = lambda g: tuple(g["model"][k] for k in ("before", "after", "fixed", "spoiled"))
        g = exam.guard({k: truth.Fact({a: b for a, b in f.items() if a != "dated"}) for k, f in FACTS.items()})
        self.assertIn("m108", g["still_wrong"])
        self.assertEqual(counts(g), (17, 2, 16, 1))
        g = exam.guard(FACTS)
        self.assertEqual(g["still_wrong"], ["m017"])
        self.assertEqual(counts(g), (17, 1, 16, 0))
        self.assertEqual(g["undated"], ["m106", "m109"])


class Slips(unittest.TestCase):
    """A model reader that drops a zero is put right only when the reply itself settles it."""
    def test_unslip(self):
        from kasauti import extract, truth
        f = truth.load()["msme-small-investment"]
        fix = lambda v, reply: extract.unslip(f, {"value": v}, reply)["value"]
        self.assertEqual(fix(25000000.0, "The limit is ₹25 crore."), 250000000.0)
        self.assertEqual(fix(25000000.0, "The limit is ₹2.5 crore."), 25000000.0)                    # the reply really says it
        self.assertEqual(fix(30000000.0, "The limit is ₹25 crore."), 30000000.0)                     # not a slip of zeros
        self.assertEqual(fix(10000000.0, "It was ₹10 crore, or ₹1000 crore for some."), 10000000.0)    # two candidates, so left alone


class PartRuns(unittest.TestCase):
    """A run that a daily limit stopped can be scored as it stands, and says so."""
    def test_close_counts_only_what_was_answered(self):
        import json, tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from kasauti import generate, runner, truth
        qs = generate.build(truth.load())
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "answers.jsonl").write_text(json.dumps({"qid": qs[0]["qid"], "reply": "x"}) + "\n", "utf-8")
            self.assertEqual(runner.close(SimpleNamespace(name="m", model="m-1", cfg={"url": "u", "extra": {}}), qs, d, 30), 1)
            meta = json.loads((d / "meta.json").read_text("utf-8"))
        self.assertEqual((meta["answered"], meta["questions"], meta["started"]), (1, len(qs), None))


class ThinSpaces(unittest.TestCase):
    """gpt-oss groups digits with a narrow no-break space. Read as two numbers, right answers were marked wrong."""
    def test_grouping(self):
        from kasauti.numbers import find
        for text, want in (("₹5\u202f000", [5000]), ("₹10\u202f00\u202f000", [1000000]), ("₹ 50\u00a0000", [50000]), ("5\u202f% of ₹10\u202f000", [5, 10000]),
                           ("₹5\u202flakh", [500000]), ("30\u202f45 days", [30, 45])):
            self.assertEqual([q.value for q in find(text)], want, text)


class OneLimit(unittest.TestCase):
    """Copies of one model share one rate timer. With a timer each, parallel checks broke the provider's limit."""
    def test_shared(self):
        from kasauti import models
        a, b = models.Model("ollama", "x"), models.Model("ollama", "x")
        self.assertIs(a.clock, b.clock)
        self.assertIsNot(a.clock, models.Model("ollama", "y").clock)


if __name__ == "__main__":
    unittest.main()
