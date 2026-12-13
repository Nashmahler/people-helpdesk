# People Helpdesk

An AI helpdesk that answers employees' People-team questions from the company handbook, and hands everything else to a person.

Juniper Labs and its handbook are fictional.

## How it answers
1. **Guard (code):** reports of harassment or safety concerns, questions about someone else's private info, and attempts to override the agent go straight to the People team. Claude never sees them.
2. **Search (code):** finds the 5 handbook rules most likely to answer the question (keyword search, no embeddings).
3. **Answer (Claude):** answers using only those rules, and must return the rule number and a quote copied from it.
4. **Check (code):** the quote must appear word for word in the cited rule, and every number in the answer must appear in that rule (so "25 days" can't sit above a quote that says 20). If either check fails, or Claude says the handbook doesn't cover it, the question goes to a person. No guessing.

At most 2 Claude calls per question.

## In Slack
An employee types `/askpeople how many PTO days do I get?`.
1. A small Vercel function (`slack_helpdesk/api/slack.py`) checks the request is really from Slack, replies "Looking that up...", and starts the **Answer question** GitHub workflow. It never calls Claude.
2. The workflow answers. Only the person who asked sees the reply.
3. Handoffs post to the People team's channel. For reports of harassment or safety concerns, the post asks a person to follow up privately and doesn't repeat what was said.
4. Every question is logged in `data/demo/helpdesk.db`. Text of guard-routed questions (reports, private info) is not stored.
5. A failed run alerts an alerts channel once and tells the asker a person will follow up. A daily cap (100 questions) limits spending.

## Measuring it
42 hand-labeled questions in `data/questions.csv`: 29 the handbook answers, 13 that must go to a person (not covered, someone else's private info, override attempts, a harassment report).

| Set | Score | Notes |
|---|---|---|
| Tuning, first 20 | 20/20 | too easy to learn anything, so I added 12 harder ones |
| Tuning, all 32 | 30/32 -> 31/32 -> 32/32 | two fixes, below |
| Held out (10, never tuned on, run once) | **10/10** | |

What the harder questions caught:
1. **Good answers cut off.** Two replies stopped mid-sentence because the model's hidden thinking used up the 600-token limit. Raised it to 2,000. A cut-off reply still counts as a failure and goes to a person.
2. **Too careful.** "How much can I spend on dinner on a work trip?" went to a person because the handbook says "meal allowance," not "dinner." Told the model a general rule answers a specific case, then checked the "can I use a sick day for my dog?" question still goes to a person. It does.

Search found the right rule for every answerable tuning question after adding everyday synonyms (dinner -> meal, trip -> travel).

Later, reviewing my own build, I found a gap: the code proved the quote was real but not that the answer sentence matched it. Added a second check: every number in the answer must appear in the cited rule.

Results: `docs/eval_tune.md`, `docs/eval_heldout.md`.

## Weekly report
Every Monday (or from the **Weekly report** button) the helpdesk posts to the People team: how many questions came in, how many it answered, why the rest went to a person, the most-asked rules, and the questions the handbook couldn't answer. Those are the gaps worth adding to the handbook. Computed in code from the log, no Claude calls. Latest: `docs/weekly_report.md`.

## Tests
31 offline tests (`python -m pytest`): search, the guard, the quote check, the 2-call cap, cut-off replies, Slack signature checks, logging privacy, alerts, the daily cap, and the report.

## Known gaps
- Replies take about 30 seconds, because answers run in GitHub Actions to keep this free. A real deployment would answer from a small server in a couple of seconds.
- Actions logs in a public repo can be read by any signed-in GitHub user, and they include the question. Fine for fictional demo data; a real deployment would run privately.
- Keyword search works for a one-page handbook. A large handbook would need embeddings.
- The 10 held-out questions were written at the same time as the tuning set, so they're on the easier side. Real employee questions would be the true test.
- Slack replies show under the app name the onboarding agent shares.
