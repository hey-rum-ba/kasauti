# Why not just use web search?

On 31 December 2026 we gave a web search tool with an AI summary 20 questions from our own set, once each. The rule for picking them was fixed first: every
rule in our table with an older figure that changed since January 2025, plus the phone-lock rule. The wording is our English question with "(India)" added.
Queries, answers and links are in `data/exam/search.jsonl`.

| Result | Questions |
|---|---|
| Right figure | 16 of 20 |
| Old figure given as today's | 3 of 20 |
| Found both figures and could not say which applies | 1 of 20 |

**Search helps a lot.** On the same 20 questions, asked from memory, Claude Haiku 5.5 was wrong on 12. Claude Opus 5.6 and Claude Sonnet 5.6 were wrong on 2 each.

## Where search failed

| Rule | Right on 2 January 2027 | Search said | Why |
|---|---|---|---|
| Report a third-party breach to owe nothing | 5 calendar days | 3 working days | Every link was a copy of RBI's 2017 circular |
| Bank must settle a domestic fraud complaint | 45 days | 90 days | It read the 2017 circular and said it found no 2026 change. A June 2026 RBI direction with the 45-day limit was among its own links |
| Go to the Ombudsman after a rejection | 90 days | One year | It followed bank summaries of the 2021 scheme and set aside a guide with the right figure as unofficial |
| Card fraud: temporary credit | 5 calendar days | "The search results conflict" | It found 5 and 10 and did not choose |

The pattern: an old page that has been copied for years outranks the new rule, and the summary has no field for "in force from".

**Answers also moved with the wording.** In two trial searches before this test, with our own shorter wording, the phone-lock summary treated the correct 30 days as an outlier
and concluded 60. In the test itself it said 30. We did not count the trials.

## What each approach can show an auditor

| | Search plus AI summary | Kasauti guard |
|---|---|---|
| Who decides the figure | A model, from the pages that rank that day | Code, from one dated entry |
| Same question tomorrow | May change | Same answer until the entry changes |
| Source | Whatever was found, blogs included | The official page, and where on the page |
| Old and new rule | Mixed together | Kept apart, with the date of change |
| Coverage | Almost anything | Only the rules in the table. It says so when none fits |
| Upkeep | None | A person must update the entry when a rule changes |

They work together: search can spot that a rule may have changed, a person confirms it on the official page, and the guard then says it the same way every time.

## Limits

One tool, one try per question, English only, and 20 rules chosen because they are the hard ones. The table is right on these 20 by construction, since we built it from the
official pages, so this is not a contest between the two. It shows which mistakes search still makes. Claude, working as our engineer, read the summaries and gave the verdicts; no person has checked them yet.
