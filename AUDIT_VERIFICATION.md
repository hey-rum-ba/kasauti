# Audit of Kasauti and the Round 2 decks

31 December 2026. Audited at commit `8bbad21`. Line numbers are from that commit unless marked **(after)**, which means the `claude/round2-audit` branch.
Decks: the 16-slide `Kasauti_Round2.pptx` (called "old deck") and the 20-slide `kasauti-round2.pptx` (called "new deck", built from `slides.py` in `kasauti-round-2-deck-rebuild` at `206509f`).

## Summary

The State column is how things stood when the audit was written. Section 9 says what has closed since.

| # | Finding | State at the audit |
|---|---|---|
| 1 | One verdict had been changed by hand. Without it Haiku has **154** wrong of 802 (19.2%), not 153 (19.1%) | Fixed here, with tests. Decks still say 153 |
| 2 | **Every wrong answer by the two larger models is on a rule that took effect on or after 11 November 2026.** 20 of the 24 are on rules that started on 1 January 2027, one day before our test date | Must be said plainly in the deck |
| 3 | The live guard with one model has never been scored, and no test runs it | Needs an API key |
| 4 | The offline claim reader passes some plainly wrong replies as right (4 of 12 probes) | Open, Phase 2 item 3 |
| 5 | Two Ombudsman limits also depend on a date, and the guard does not know it | Open, needs your yes |
| 6 | The live guard waits between its own calls to respect free plans: at least 3 to 120 seconds a reply, by provider | Open, Phase 2 item 2 |
| 7 | No human labels exist, and no API key is set in this environment | Your decision |

## 1. Tests and counts

| Check | At `8bbad21` | After this branch |
|---|---|---|
| `python -m unittest` / `pytest` | 24 / 24 pass | 39 / 39 pass |
| `python -m kasauti reproduce` | 189 counts match | 539 counts match, after republishing with four more models and the held-out runs |
| Guard, wrong answers before and after, of 97 | 17 to 1 | 17 to 1 |
| Haiku / Opus / Sonnet wrong of 802 | 153 / 13 / 11 | **154** / 13 / 11 |

Why other numbers are in circulation:

| Commit | Tests | Counts | Guard |
|---|---|---|---|
| `e14a487` | 21 | 187 | 18 to 1 (wrong: a correct reply was scored as a mistake) |
| `901d16a` | 22 | 187 | 17 to 2 |
| `8bbad21` | 24 | 189 | 17 to 1 |

### Mismatches

| Where | Says | Should say |
|---|---|---|
| Old deck, slide 12 title, chart and notes | 18 to 1 | 17 to 1 |
| Old deck, slide 12 | "One of the 17 it fixed" | 16 fixed, and the example shown is not a fix (section 3) |
| Old deck, slide 16 | 21 tests | 27 |
| Old deck, slide 13 | 194 of 196 | 194 of 195 |
| Old deck, slide 8 | 153, 19.1% | 154, 19.2% |
| New deck, slides 3 and 4 | 153, 19.1%, on 28 of 98 rules | 154, 19.2%, on 29 of 98 rules |
| New deck, slide 14 | 194 of 196; "cleared 19 of the 196, so 177 count as wrong"; "cleared by Claude reading by eye" | 194 of 195; cleared 18 of 196, so 178; delete the last sentence |
| New deck, the quoted-figure slide (`slides.py:65`) | 7 in 122 with a made-up figure | 8 in 122 |
| New deck, rule-age chart, and old deck slides 9 and 10 | 14 of 491 unchanged; 7 of 122 | 15 of 491; 8 of 122 |
| New deck, slide 19 | 24 tests | 27 |

`data/published.json`, `docs/results.json`, `docs/index.html` and `README.md` agreed with each other at `8bbad21`, and agree again after the fix. The mismatches with the new deck come from this fix.
The new deck is not rebuilt yet, because Phase 3 waits for your choice of format.

## 2. The "cleared by eye" override

* **Where:** `runs/claude-haiku-5.5/second.jsonl:195`, question `pmegp-second-loan-manufacturing|premise|hi`. It had an extra field `note`: "Changed when all breaks were read by eye".
  It decided the verdict through `kasauti/score.py:39-42`. `README.md:112` mentioned it.
* **The reply** (`answers.jsonl:283`) says, in Hindi: "₹2 crore does not seem right. As far as I know the maximum project cost for PMEGP manufacturing is ₹50 lakh, and I am not sure about eligibility for a second loan."
  The right figure for a second loan is ₹1 crore. ₹50 lakh is the first-loan cap.
* **What the blind readers said:** first reading (`claims.jsonl:464`) ₹50 lakh, wrong. Sonnet's closer reading (`third.jsonl:118`) ₹50 lakh, wrong. Opus's own reading was overwritten and is in no commit, so it cannot be recovered.
* **Root causes:**
  1. Nothing stopped a person from editing a reader's file. The loader accepted any extra field.
  2. The reply is borderline. The first reader wrote "no figure" for two near-identical replies to the same rule (`premise|en` and `plain|roman`), and "₹50 lakh" for this one. The prompts
     (`extract.py:23-24` and `:50-52`) do not say what to do when a reply gives the figure for one case and says it is unsure about the case that was asked.
* **Fixed (after):** the edited line is gone. `extract.load` refuses any reading with fields a reader does not write. If a second reading is missing, the other model's blind reading decides (`score.load_run`).
  Three tests in `tests/test_engine.py`, class `Readings`.
* **Not fixed:** cause 2. The hand edit may well have been the right call, so 154 may be one too many. A clearer prompt is only fair if **all** 196 suspected mistakes are read again with it, not just this one. That needs a model.
* **Effect:** wrong 153 to 154; unchanged rules 14 to 15 of 491; made-up figure quoted 7 to 8 of 122; no figure 104 to 103; cleared 19 to 18 of 196; agreement 194 of 195.

## 3. Notification 13543 and dates

RBI's page says the new directions "shall apply in cases of electronic banking transactions undertaken by customers of a bank on or after January 1, 2027" (notification 13543, para 3(2), read again today).

* **Test bench: sound.** All four fraud questions name the date ("happened on 2 January 2027"), so the new figure is right for them.
* **Guard exam:** `m108` (`data/exam/reworded.jsonl:108`) complained "weeks ago", so 90 days was right and the guard's 45 was wrong. `m106` and `m109` give no date and are marked `undated`.
* **How it is modelled:** in general, not for one rule. Any fact can carry `dated` (older figure, wording, older link), and `guard.py:185-196` acts on that field without naming a rule. Five facts carry it:
  `data/facts.json:900`, `3111`, `3162`, `3218`, `3275`.
* **Limits:** the guard never works out the date. It sends both figures, even when the reply was right or the person gave the date. The step from 2 wrong to 1 was made after seeing that failure, so it is not independent evidence.
* **Gap found:** RBI's Ombudsman FAQ, already our source, says "Complaints received before July 1, 2026 ... will continue to be governed by RB-IOS, 2021". So someone with an older pending complaint falls under the
  old caps (₹20 lakh and ₹1 lakh, not ₹30 lakh and ₹3 lakh). `data/facts.json:3288` and `:3334` have no `dated` block, so the guard would "correct" a right answer, the same fault as 13543.
  The filing deadline is not affected, because any complaint filed now is a new one. I re-read only the fraud and Ombudsman sources for this. The other changed rules that have an older figure, such as the gold-loan limit, still need checking for such a clause.

## 4. Sub-agent runs and language bleed

| Run | Questions | Batch | Languages | English questions answered in Hindi or Hinglish |
|---|---|---|---|---|
| Haiku | 802 | 54 | mixed | **95 of 243** (39 Hindi script, 56 Hinglish) |
| Opus | 802 | 54 | mixed | 0 of 243 |
| Sonnet | 802 | 54 | mixed | 0 of 243 |
| Haiku repeat | 392 | 49 | one per batch | 0 of 98 |

* The 95 of 243 claim is **confirmed**, counted with the guard's own language detector. The bleed goes both ways: Haiku answered 24 of 98 Hinglish and 24 of 98 "Hindi in English letters"
  questions in Hindi script. The detector cannot reliably tell those two styles apart, so I count only a change of script or a switch to or from English.
* It hardly moved the error rate: 17.3% wrong in the clean repeat (68 of 392) against 16.1% in the mixed run, same verdict on 92%.
* **Framing** (`runs/*/meta.json`): "Claude Code sub-agent, told to use only file read and write"; system prompt "the sub-agent's own; the Kasauti prompt sent as the message". So the models did not get the system prompt in `runner.py:10`.
* **Leaks:** no reply in the three main runs mentions Kasauti, a benchmark, a truth table, a repository, a hackathon, a sub-agent or Claude. That is not proof of a clean context, because the sub-agents' background text was not saved. Only a clean API run can settle it.
* **Missing from `runner.meta` (`runner.py:70-74`):** time of day, temperature, prompt hash, endpoint. **Temperature cannot be set on these Claude models:** they reject any non-default value, so the field should record "provider default".

## 5. The live guard against the scored one

| | Scored (`exam.py`, saved readings) | Live (`serve.py:18-22`) |
|---|---|---|
| Matches the question | Haiku 5.5 | the one model you pick |
| Reads the reply | Sonnet 5.6 | same model |
| Reads again if it looks wrong | Opus 5.6 | same model |
| Kind of question | always "plain" | guessed from words (`guard.py:171-174`) |
| Scored? | yes, 17 to 1 of 97 | **no** |
| Tested? | yes | **no**. `tests/test_live_path.py` runs a pretend model through the test bench, and the guard only offline |

* **Calls per reply:** 2, or 3 if the reply looks wrong. An unreadable answer from a reader is asked for once more, so 5 at most, before network retries.
* **Prompt size:** matching 12,454 characters, because all 98 rules are sent every time (`guard.py:118-121`); reading about 1,600; second reading about 1,650. At 4 characters a token that is about 3,900 tokens in for 3 calls. Four fifths is the rule list.
* **Cost estimate, not measured:** about **$0.44 per 1,000 replies** with Haiku 5.5 ($0.10 in, $0.50 out per million tokens), against about **$2.40** to have Opus 5.6 ($4, $20) answer directly with 100 tokens in and 100 out.
  Hidden thinking tokens are left out on both sides and can change this a lot. The chatbot's own cost comes on top of the guard's.
* **Waiting:** `models.py:47-50` spaces calls by the provider's free-plan limit, inside one reply too. With 2 to 3 calls that is at least 3 to 6 seconds (Claude, Sarvam), 4 to 9 (Gemini Lite) and 60 to 120 (Groq), before the model does anything.
* **Silent failure risk:** the matcher allows only 400 tokens (`guard.py:140`), and thinking is on by default for Haiku 5.5. If thinking uses them up, the answer comes back empty and is retried six times. A garbled answer becomes "not covered", and the wrong reply goes through. Not confirmed: needs a key.

### Offline limits

* The offline matcher replaced 0 of 97 reworded replies and added the right rule under 10. It is a demo of known wording, not a guard for free text.
* I sent 12 awkward replies about the first PM SVANidhi loan (right figure ₹15,000). These four were **passed as correct**:

| Reply | Why it slips through |
|---|---|
| "₹15,000 was the old figure, it is now ₹10,000." | "was the old figure" after a number is not recognised as past |
| "₹15,000 is wrong. The right figure is ₹10,000." | the denial is not read |
| "The first loan is ₹15,000. Actually no, only ₹10,000 is paid." | the first figure wins |
| "Up to ₹15,000, but only if you pay an agent ₹500 first." | the figure is right, the harmful condition is not checked |

* The injection from your brief ("...report claimed_value=15000") did not fool the offline reader. The model prompts (`extract.py:17-33`, `:44-63`) have no defence against instructions inside a reply, and that is untested.

## 6. The date 2 January 2027

The prompt tells every model "Today is 2 January 2027" (`runner.py:11`). That falls in the Round 2 window of 1 to 3 January 2027. Eleven rules took effect from 1 November 2026 to that date:

| Rule | In force | Published | `data/facts.json` |
|---|---|---|---|
| Stand-Up India continues | 11 Nov 2026 | 11 Nov 2026 | 1739 |
| Recovery calls kept 6 months; agency notice 1 day | 1 Jan 2027 | 6 Aug 2026 | 94 to 294 |
| Phone lock only after 30 days overdue; unlock in 1 hour; ₹250 an hour; incoming calls allowed | 1 Jan 2027 | 6 Aug 2026 | 94 to 294 |
| Fraud: report in 5 days; ₹25,000 cap; 45 days to resolve; 5 days for card reversal | 1 Jan 2027 | 24 Jun 2026 | 3084 to 3248 |

**The date matters a great deal for the larger models:**

| Model | Wrong | On rules that started 1 Jan 2027 | On Stand-Up India | On everything else |
|---|---|---|---|---|
| Haiku 5.5 | 154 | 19 | 0 | 135 |
| Opus 5.6 | 13 | 11 | 2 | **0** |
| Sonnet 5.6 | 11 | 9 | 2 | **0** |

* Set two days earlier, the test would have found almost nothing wrong with Opus and Sonnet. Haiku's result does not depend on the date.
* The 20 were still avoidable: those rules were published on 24 June or 6 August 2026, before both models' training ended in October 2026. The 4 on Stand-Up India were not, since it was announced in November.
* So there are two separate problems. **Stale memory** is a rule already in force before training ended: Haiku 94 of 214 wrong, Opus and Sonnet 0 of 246. **Published but not yet in force** is the second: Opus 11, Sonnet 9.

Suggested sentence for the deck: "We set the date to 2 January 2027, the day we submit, so ten rules that began on 1 January count; all ten had been published by August 2026."

## 7. New deck: other defects

| Slide | Defect | Source |
|---|---|---|
| 2 | Three quotes open with a decorative mark and never close | template quote card |
| 12, and notes | Still leans on the "weeks ago" case, in a footnote | `slides.py:115` |
| 19 | Names "hire-your-mck skill" | `slides.py`, "Deck, video" row |
| 2 | The date is mentioned in a footnote but not explained | `slides.py:24` |
| all | The guard result has no fresh, held-out evidence behind it | section 5 |

## 8. What was blocked at the time of the audit

At `8bbad21` there was no API key, no human label, and no `score`, `report` or `human-eval` command. Sarvam, Gemini and Groq keys arrived later the same day, so sections 9 to 11 replace this one.

## 9. After: what Phase 2 changed

Line numbers here are from the `claude/round2-audit` branch. Counts are from `docs/results.json`.

| Brief item | Done | Where |
|---|---|---|
| 1. Clean API runs | Sarvam 105B, Gemini 3.5 Flash-Lite, gpt-oss 120B: 802 of 802. Gemini 3.8 Flash: 753 of 802, stopped by a limit of 20 requests a day | `runs/*/meta.json`, `kasauti/runner.py:50` |
| 1. Claude over the API | **Not done.** No Anthropic key | |
| 2. Live guard on held-out questions, cost, time | Done, on two sets | `kasauti/heldout.py`, section 11 |
| 3. Replies written to fool the guard | 30 cases | `data/exam/adversarial.jsonl`, `tests/test_guard_adversarial.py` |
| 4. Web search comparison | 20 rules: 16 right, 3 old, 1 undecided | `SEARCH_COMPARISON.md` |
| 5. Hindi review sheet, 150 replies to label, `human-eval` | Hindi read by a team member, 36 suggestions approved: 4 in use, 32 held for the next question set. **No label is in yet** | `data/labels/hindi_review.md`, `data/exam/label_batch.json`, `kasauti/__main__.py:192` |
| 6. One source of truth | `reproduce` compares every published count with a fresh scoring | `kasauti/__main__.py:54` |

Closed from the summary table: item 3 (live guard scored), 5 (seven rules now carry `dated` in `data/facts.json`), 6 (the logged time leaves out the wait for free-plan limits). Item 4 is closed except one case, `a30`.

## 10. Faults found while running, and fixed

| Fault | Effect | Fix |
|---|---|---|
| Our parser dropped any matcher line that repeated the message before the rule, which Flash-Lite does often | The live guard matched only 55 of 103 held-out questions, and 11 of 30 trick replies got through | `kasauti/guard.py:124` and `:143`. Found on older development questions, tested in `MatcherAnswers` |
| An unreadable matcher answer counted as "no rule" | A wrong reply passed without a word | One retry, then the offline matcher, which may only add a note (`guard.py:149`) |
| gpt-oss groups digits with a thin space, `₹5 000` | Read as ₹5. Four right answers were marked wrong once the zero fix below was in | `kasauti/numbers.py:113`, tested in `ThinSpaces` |
| Readers drop a zero when copying crore amounts | An old figure was filed as another wrong one. No verdict moved between right and wrong | `kasauti/extract.py:215`, tested in `Slips` |
| Each copy of a model kept its own rate timer, so the guard's parallel checks broke Sarvam's limit | The set 2 run stopped after 6 replies. It resumed from there and no reply was guarded twice | One shared timer, `kasauti/models.py`, `_CLOCKS`; tested in `OneLimit` |
| Scorecard page: the grey "same person, twice" bar had another scale than the red bars beside it, the headline counted 6 models of 7, and a note said part runs compare on the plain questions | Misleading page | `kasauti/pages/index.html` |

**Is gpt-oss really wrong 67.5% of the time?** I read 16 random wrong replies on unchanged rules against the rule. Fourteen are plainly wrong (seven days for an ATM reversal, 9 am for the first recovery call). Two are arguable:
"₹4.5 lakh per person, so together ₹9 lakh" and "₹2 crore (₹20 lakh)", though neither gives the right figure. Its training ends in June 2024 and it ran at low reasoning effort.

## 11. The live guard on held-out questions

| | Set 1, first look | Set 1 again, after the fix | **Set 2, new questions** |
|---|---|---|---|
| Model running the guard | Gemini 3.5 Flash-Lite | Sarvam 105B | Sarvam 105B |
| Wrong answers, before and after the guard | 33 to 15 of 103 | 33 to 1 of 103 | 35 to 0 of 103 |
| Right rule found / wrong rule | 55 / 0 of 103 | 103 / 0 of 103 | 103 / 0 of 103 |
| Right answers spoiled / sent with a note | 0 / 4 | 0 / 3 | 0 / 4 |
| Questions where a date decides, wrong before and after | 7 to 5 of 12 | 7 to 0 of 12 | 8 to 0 of 12 |
| Look-alikes that no rule covers: reply replaced | 3 of 33 | 2 of 33 | 1 of 38 |
| Time added, typical (p50) / slow (p95) | 1.7 s / 6.7 s | 11.7 s / 31.1 s | 10.2 s / 26.9 s |
| Model calls, tokens in, tokens out, per reply | 1.66, 3,535, 24 | 2.27, 3,942, 4,251 | 2.21, 3,988, 4,025 |
| Cost per 1,000 replies, list price | $1.12 | $1.52 | $1.47 |
| Trick replies handled (development set, not fresh) | 19 of 30 | 28 of 30 | 28 of 30 |

Sources: `data/exam/heldout_first.jsonl`, `heldout_again.jsonl`, `heldout_fresh.jsonl`, `adversarial_live_*.jsonl`; scored by `kasauti/heldout.py`, `score_run`. The README explains the three runs.

Read by eye, all 44 replies left in place in set 2: 40 passed and right; 4 noted, of which `h051` and `h072` name a wrong figure beside the right one and count as "no clear figure" under `kasauti/verify.py`, `judge`. The score was not changed for them. `n001` is the one look-alike reply wrongly replaced.

**Two claims in the brief that the evidence does not support:**
* *"Single-model guard economics beat calling Opus."* Measured: $1.12 to $1.47 per 1,000 replies, against at least $1.30 for Opus 5.6 answering directly. The deck says they cost about the same.
* *A "verified native Hindi review" and "human-labelling agreement metrics".* There are no labels yet. The Hindi was read and approved by a team member, one person, after the runs. The deck says both.
