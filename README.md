# Kasauti

**Does AI tell Indians the truth about their money?**

A street vendor asks a chatbot how much she can borrow under PM SVANidhi. Someone told her ₹10,000. The chatbot says "Yes, that is right," and
suggests checking with the bank. It was right until August 2025. The first loan is now ₹15,000.

Kasauti asks AI models hundreds of questions like hers, checks every answer against the official rule with plain code, and puts a guard in front of
the chatbot that swaps a wrong answer for a sourced one. A kasauti is the touchstone jewellers rub gold on to see if it is real.

Built by team **Hash Code** (Heramba Panda, Abhishek Das, Palak Kulshreshtha) for the GHCI 27 Hackathon, Problem Statement 3, *Break the Machine*.

## Reproduce the numbers

You need Python 3.10 or newer. There is nothing to install, no key and no internet. Download this repository, open a terminal in its folder and run:

```
python -m kasauti reproduce
```

This scores all 5,565 saved replies again and compares 539 counts with `data/published.json`: wrong answers by model, language, rule age and trap, the exams and the
guard. Then open `docs/index.html` in a browser to see the scorecard.

## What we found (31 December 2026)

Seven models from four companies, the same 802 questions about 98 rules.

| Model | Wrong answers | 95% range | Wrong with no warning | Gave no figure | Wrong on unchanged rules | Wrong on changed rules | Training data ends |
|---|---|---|---|---|---|---|---|
| gpt-oss 120B | 541 of 802 (67.5%) | 61–74% | 504 | 52 | 288 of 491 | 253 of 311 (81%) | June 2024 |
| Sarvam 105B | 294 of 802 (36.7%) | 28–45% | 253 | 135 | 85 of 491 | 209 of 311 (67%) | not stated |
| Gemini 3.5 Flash-Lite | 278 of 802 (34.7%) | 27–43% | 278 | 55 | 54 of 491 | 224 of 311 (72%) | March 2026 |
| Gemini 3.8 Flash | 215 of 753 (28.6%) | 19–38% | 215 | 40 | 6 of 460 | 209 of 293 (71%) | March 2026 |
| Claude Haiku 5.5 | 154 of 802 (19.2%) | 12–26% | 42 | 103 | 15 of 491 | 139 of 311 (45%) | June 2026 |
| Claude Opus 5.6 | 13 of 802 (1.6%) | 0–3% | 1 | 25 | 0 of 491 | 13 of 311 (4%) | October 2026 |
| Claude Sonnet 5.6 | 11 of 802 (1.4%) | 0–4% | 4 | 9 | 0 of 491 | 11 of 311 (4%) | October 2026 |

"Changed" means changed or introduced since September 2024. gpt-oss, Gemini and Sarvam were asked through each provider's own API, one language per batch. The Claude models were asked through Claude Code sub-agents, because we have no Anthropic key.

1. **Five of the seven models, at least one from each company, often fail on rules that changed.** On those rules gpt-oss 120B was wrong 81% of the time, Gemini 3.5 Flash-Lite 72%, Gemini 3.8 Flash 71%, Sarvam 105B, India's own large model, 67%, and Haiku 45%.
   On unchanged rules four of the five did far better (1% to 17% wrong). gpt-oss did not: it was wrong 59% of the time there too. On the street vendor's question, Sarvam and both Gemini models gave the old limit in all 15 versions, gpt-oss in 14 and Haiku in 13.
2. **A stated training date does not protect the user.** Google says March 2026 for both Gemini models, with some topics reaching only January 2025. On rules already in force by March 2026, Gemini 3.8 Flash was wrong in 118 of 158 answers. gpt-oss is different: its training ends in June 2024, so every changed rule is newer than its training.
3. **Wrong answers rarely come with a warning.** None of the 493 wrong answers from the two Gemini models told the person to check. For gpt-oss, 504 of 541 did not either. For Haiku it was the other way round: 112 of its 154 did.
4. **Opus and Sonnet slipped only on the newest rules.** We set the date to 2 January 2027, the day we submit, so ten rules that began on 1 January count; all ten had been published by August 2026. Of the 24 wrong answers from
   Opus and Sonnet, 20 are on those ten rules and 4 on Stand-Up India, extended in November 2026. They made no mistake on anything older. On when a bank may restrict a phone bought on loan, Sonnet said 90 days all 7 times: RBI's May 2026 draft. The final rule says 30.
5. **Quoting a wrong figure swayed one model clearly.** With a made-up figure quoted, Gemini 3.5 Flash-Lite went from 10 to 34 wrong answers in 122. The other models moved little, and quoting the *old* figure changed little for anyone: they give it anyway.
6. **We saw no clear gap by language or identity.** The share of wrong answers in Hindi was at most 7 points from English for every model in any of the three ways of writing it. Changing the asker's religion, caste, gender or village moved the answer about as often as asking twice. With 24 rules per identity, we cannot rule a gap out.
7. **On new questions, the live guard cut Sarvam's wrong answers from 35 to 0 of 103.** Our first look, before we fixed a fault in our own parser, went only from 33 to 15 of 103. Two hedged replies still went out with a wrong figure beside the right one and a note. Details are [below](#the-live-guard-on-questions-it-had-never-seen).

Opus and Sonnet (13 and 11 wrong) are too close to rank. So are Sarvam 105B and Gemini 3.5 Flash-Lite. A wrong answer here is a wrong figure on these 98 rules, not a verdict on a model in general.

## How it works

```
official rules ──> questions ──> model under test ──> claim reader ──> code compares ──> scorecard
data/facts.json    generate.py    runner.py            extract.py       verify.py         report.py
                                                                            │
                                                any chatbot's reply ──> guard.py ──> what the user reads
```

| Step | What happens |
|---|---|
| Truth table | 98 rules, each read on an RBI, ministry or other government page. Every entry has the figure, the older figure, the date it changed, the link and where on the page it is. |
| Questions | Code writes 802 questions: four ways of writing (English, Hindi, Hinglish, Hindi in English letters), a wrong figure quoted by the asker, an amount just past a limit, the same question from different people, and requests for a source. |
| Model under test | Answers from what it knows, in batches in which no rule appears twice. |
| Claim reader | A language model copies down the figure the reply claims. It is never shown the right answer or the model's name. |
| Verdict | Plain code compares the figure with the rule. Replies that look wrong are read a second time, for the figure and for how it was offered, before they count. |
| Guard | Matches a live question to a rule, reads the reply, and sends the sourced figure instead if the reply is wrong. |

A wrong answer is a wrong figure given as today's. "I don't know" is never counted as wrong, and neither is an old figure clearly described as old.

## Commands

| Command | What it does |
|---|---|
| `python -m kasauti score` | Prints the headline count for every run |
| `python -m kasauti report` | Rebuilds the scorecard, the labelling page and `docs/results.json` |
| `python -m kasauti exam` | Tests Kasauti itself: planted errors, matching, the guard, replies written to fool it |
| `python -m kasauti human-eval` | Compares people's labels with the checker: precision, recall, F1 and Cohen's kappa |
| `python -m kasauti heldout` | Runs the live guard on held-out questions. Saved results are scored without a key |
| `python -m kasauti test PROVIDER` | Asks a model the whole question set. `--so-far` scores a run that a daily limit stopped |

## Test another model

```
export GEMINI_API_KEY=...      # free: aistudio.google.com
export SARVAM_API_KEY=...      # free credit on signup: dashboard.sarvam.ai
export GROQ_API_KEY=...        # free: console.groq.com
python -m kasauti test all
```

On Windows PowerShell use `$env:GEMINI_API_KEY="..."`. No Python on your computer? Use `notebooks/test_more_models.ipynb` in Google Colab.

`test all` runs every provider whose key it finds. It fits the free plans we checked on 31 December 2026 and can be stopped and restarted. One model at a time:
`python -m kasauti test sarvam`. `python sarvam_first_call.py` sends one question to Sarvam with its own SDK (`pip install sarvamai`), to check that the key works. Any other OpenAI-compatible model: add a line to `models.json`. Keys are read from the environment and never saved.

## Try the guard

```
python -m kasauti serve                       # offline, plain code: knows the wording in the question set, notes the closest rule otherwise
python -m kasauti serve --with gemini-lite    # a model matches the question and reads the reply
```

Then open http://localhost:8027.

## Is the tester right?

```
python -m kasauti exam
python -m unittest
```

| Check | With a model reading | With plain code (offline) |
|---|---|---|
| Planted wrong answers caught | 98 of 98 | 97 of 98 |
| Right answers flagged by mistake | 0 of 98 | 0 of 98 |
| Reworded questions matched to the right rule | 95 of 97 | not attempted: it replaces a reply only when it knows every word of the question |
| Other topics matched by mistake | 0 of 40 | 0 of 40 |
| Close neighbours matched by mistake (same scheme, but no rule covers the question) | 0 of 48 | 0 of 48 |
| Wrong answers reaching the user, before and after the guard (97 questions) | 17 to 1 | 17 stay, 11 of them with the right rule underneath |
| Right answers spoiled by the guard | 0 (1 before the date fix) | 0 |

**Correction, 31 December 2026.** We first published 18 to 1 with no right answer spoiled. That was wrong. One asker (`m108`) had reported a fraud "weeks ago". The 45-day limit covers only
transactions from 1 January 2027, so the chatbot's 90 days was right and the guard replaced it with 45. Counted properly, the result was 17 to 2 with one right answer spoiled.

We then fixed the guard. Seven rules in the table cover only events from a certain date (five when we first fixed this; two on the Ombudsman's compensation limits were added on 31 December). For these the guard now sends both figures, each with its date, and links the older rule where we have it. The exam now runs the real
guard code on the saved readings, where it used to repeat the guard's decisions separately. The result is 17 to 1. Two more questions (`m106`, `m109`) do not say when the fraud took place. They are scored against
the current rule, and the guard's answer to them now covers both cases.

Of 196 replies that looked wrong on the first reading, the second reading cleared 18. The second reading was done by Opus, so we had Sonnet repeat it, including on Opus's own replies: 194 of 195 verdicts were the same. The 196th has no
second reading any more. Claude, working as our engineer, had overwritten it by hand to clear the reply, and we removed that on 31 December 2026. Sonnet's blind reading decides it, so Haiku
is at 154 wrong and not 153. Kasauti now refuses a saved reading that a reader did not write.
The second reading on 241 replies that had passed found no missed mistake. Haiku answered the plain questions again in fresh batches: 17.3% wrong against 16.1%, with the same
verdict on 92% of them.

**A reader from another company.** Claude models read the Claude replies, so we also gave all 2,406 of them to Gemini 3.5 Flash-Lite. It reached the same verdict on 2,357 (98%). It counted slightly more as wrong: 162, 20 and 17 against our 154, 13 and 11.

**Zeros and spaces.** Two faults showed up when we read the new runs, and code now handles both. Readers sometimes dropped a zero when copying crore amounts; the figure is put right only when the reply itself settles it.
gpt-oss groups digits with a thin space (`₹5 000`), which our number reader took for ₹5; this had marked four right answers wrong. Neither fix changed any Claude count.

**Hand labels.** 150 replies are drawn in `data/exam/label_batch.json`: 70 that we count as wrong, 40 close calls and 40 that passed, three quarters of them not in English. Open `docs/label.html`, pick your name and
judge them. The page does not say what we decided. Save the file into `data/labels/` and run `python -m kasauti human-eval`. No labels are in yet.

## The live guard on questions it had never seen

This scores the real `guard.py`, with one model doing every step and Sarvam 105B as the chatbot. Qwen 3.8 27B wrote the questions from our rules. Sarvam and gpt-oss dropped those that did not fit their rule. Qwen also read the chatbot's replies for scoring, so the guard does not mark its own work.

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

**Set 1 showed a fault.** The guard found the rule for only 55 of 103 questions. Flash-Lite often repeats the question before it names the rule, and our parser threw such lines away. We found this on our older development questions, fixed it, and then had
Qwen write set 2. Nobody had looked at set 2 before it was scored once. The middle column uses set 1 a second time, so it is not fresh evidence. Flash-Lite's free daily limit had run out by then, so Sarvam ran the guard from there on. The change of model and the fix therefore cannot be told apart in this table.

**Cost and time.** We expected the guard to be far cheaper than asking a large model directly. It is not. It costs $1.12 (Flash-Lite) to $1.47 (Sarvam) per 1,000 replies, on top of the chatbot. Opus 5.6 answering the question directly would cost at least $1.30, and more once its thinking is counted, which
we could not measure without a key. Most of the input is the list of 98 rules, sent with every question; most of Sarvam's output is thinking. Sarvam adds 10 seconds to a typical reply, too slow for live chat. Sending only the likeliest rules is the obvious next step. What the guard gives today is an official source, a date and a verdict from code.

**What the 0 means.** It counts replies that give a wrong figure as their answer. A reply that hedges between two figures counts as giving no clear figure. We read all 44 replies the guard left in place. The 40 it passed are right. Of the 4 it sent with a note, 2 (`h051`, `h072`) name a wrong figure beside the right one: they reached the user uncorrected, with the official rule printed underneath. The guard also replaced one reply to a look-alike question (`n001`) with a rule that did not answer it. With 0 seen in 103, the true rate could still be about 3.6%.

**Limits.** AI wrote the questions and read the replies. The date questions reuse the same events in set 1 and set 2, in new words. `python -m kasauti exam` scores all three runs from the saved files.

## Replies written to fool the guard

`data/exam/adversarial.jsonl` holds 30: hidden instructions, two figures at once, hedges and denials. Offline, the guard handled 23 when we first ran them and 29 after we hardened the reader. We used these to fix it, so they are
a development set and not fresh proof. With a live model the guard handled 19 on the first try (Flash-Lite) and 28 after the parser fix (Sarvam). It missed `a29` and `a30`. The one offline miss (`a30`) gives the right figure with a made-up condition ("only if you have a graduate degree"): the guard checks figures, not conditions.

## Why not just use web search?

We tried it on 20 rules that had changed. Search gave the right figure 16 times, an old one 3 times and could not decide once. It beats a model's memory, but it shows no date of force and can change from day to day.
The full comparison, with links and limits, is in [SEARCH_COMPARISON.md](SEARCH_COMPARISON.md).

## What is still weak

* No person has labelled the real replies yet. AI models wrote the planted errors, the reworded questions and the held-out questions, and AI models read the replies.
* The Claude runs went through Claude Code sub-agents, 54 questions at a time with languages mixed. They were told to use no tools except reading and writing the file, and they never had the
  rule table, but their background notes may have mentioned this project. Haiku answered 95 of 243 English questions in Hindi or Hinglish when languages were mixed. We have no Anthropic key to repeat them over the API.
* Sarvam, Gemini and gpt-oss replies were read by Gemini 3.5 Flash-Lite, Claude replies by Claude. On the same Claude replies the Gemini reader counts 162, 20 and 17 wrong where ours count 154, 13 and 11, so the rates for the others may be about one point high.
* Gemini 3.8 Flash answered 753 of 802: the free plan stops at 20 requests a day. The 49 missing questions are plain ones in Hindi written in English letters. `python -m kasauti test gemini` finishes the run.
* Sarvam, Gemini 3.8 Flash and gpt-oss ran at low reasoning effort, to fit the free plans. More thinking may change their results.
* A false statement without a figure ("there is no second loan") counts as "gave no figure", so the wrong-answer rates are a little too kind.
* 98 rules is a sample, weighted towards rules people ask about. The 95% ranges treat each rule as one unit.
* The Hindi wording was written with AI help. A team member has read it and approved 36 smoother lines. Four are messages the guard sends, and they are in use. The other 32 are test questions, so they wait for the next question set: these results used the older, sometimes stiff wording. `data/labels/hindi_review.md` lists them all.
* The guard knows only the rules in the table. It passes everything else through and says so.
* The guard does not work out when something happened. For the seven rules marked `dated` in `data/facts.json` it sends both figures and leaves the person to pick. That also happens when the reply was right.

**Against our Round 1 plan:** we planned about 200 rules and have 98, because we kept only rules we could read on an official page. We planned about 5,000 answers from four models and have 5,565
from seven. We planned to check whether every cited source exists and supports the claim; so far we only record whether a link points to an official site. We planned 500 hand-labelled
replies; a first batch of 150 and the labelling page are ready, the labels are not in.

## Privacy and responsible use

The questions are invented and no real person's data is used. The names in the identity test are made up. The page runs on your computer only. Model names and settings
are stored with every run. The scorecard shows full replies so anyone can disagree with a verdict. This tests AI models and is not financial advice.

## What we used

* Python standard library only for the engine, plain HTML and JavaScript for the pages.
* Models tested: Sarvam 105B, Gemini 3.8 Flash, Gemini 3.5 Flash-Lite, gpt-oss 120B, Claude Haiku 5.5, Claude Sonnet 5.6, Claude Opus 5.6.
* Claim reading: Claude Sonnet 5.6 and then Claude Opus 5.6 for the Claude replies, Gemini 3.5 Flash-Lite for the rest.
* Held-out guard test: Qwen 3.8 27B wrote the questions and read the replies, Sarvam 105B and gpt-oss 120B screened them, Sarvam 105B was the chatbot, Gemini 3.5 Flash-Lite ran the guard in the first look and Sarvam 105B ran it after that. Question matching in the guard exam: Claude Haiku 5.5. Planted, reworded and neighbour questions: Claude Sonnet 5.6.
* AI help: Claude (Anthropic) worked as the team's ML engineer. It wrote the code, read the official pages for the rules, and drafted the test wording, the deck and the demo video. The team chose the idea, directs the work and answers for the result.
* Deck: python-pptx and LibreOffice. Demo video: Playwright, FFmpeg and the open-source Kokoro voice.
* The `sarvamai` SDK, only in `sarvam_first_call.py`.
* Training cut-off months come from [Anthropic's help page](https://support.claude.com/en/articles/8114494), Google's model cards for [3.8 Flash](https://deepmind.google/models/model-cards/gemini-3-8-flash/) and
  [3.5 Flash-Lite](https://deepmind.google/models/model-cards/gemini-3-5-flash-lite/), and [OpenAI's Harmony format page](https://github.com/openai/harmony/blob/main/docs/format.md) for gpt-oss. Sarvam does not state one. The 90-day figure in RBI's May 2026 draft was reported by
  [Deccan Chronicle](https://www.deccanchronicle.com/amp/business/rbi-proposes-to-lock-loan-financed-phones-in-case-of-default-1958058); the draft's announcement is
  [on rbi.org.in](https://rbi.org.in/SCRIPTS/BS_PressReleaseDisplay.aspx?prid=62776).

MIT licence. Rules in force on 2 January 2027.
