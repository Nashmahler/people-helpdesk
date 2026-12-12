# People Helpdesk

An AI helpdesk that answers employees' People-team questions from the company handbook, and hands everything else to a person.

Juniper Labs and its handbook are fictional.

## How it answers
1. **Guard (code):** reports of harassment or safety concerns, questions about someone else's private info, and attempts to override the agent go straight to the People team. Claude never sees them.
2. **Search (code):** finds the 5 handbook rules most likely to answer the question (keyword search, no embeddings).
3. **Answer (Claude):** answers using only those rules, and must return the rule number and a quote copied from it.
4. **Check (code):** the quote must appear word for word in the cited rule. If it doesn't, or Claude says the handbook doesn't cover it, the question goes to a person. No guessing.

At most 2 Claude calls per question.

## In Slack
An employee types `/askpeople how many PTO days do I get?`.
1. A small Vercel function (`slack_helpdesk/api/slack.py`) checks the request is really from Slack, replies "Looking that up...", and starts the **Answer question** GitHub workflow. It never calls Claude.
2. The workflow answers. Only the person who asked sees the reply.
3. Handoffs post to the People team's channel. For reports of harassment or safety concerns, the post asks a person to follow up privately and doesn't repeat what was said.
4. Every question is logged in `data/demo/helpdesk.db`. Text of guard-routed questions (reports, private info) is not stored.
5. A failed run alerts an alerts channel once and tells the asker a person will follow up. A daily cap (100 questions) limits spending.

## Measuring it
42 hand-labeled questions in `data/questions.csv`. The "tune" split (1-20, plus harder ones 31-42) is the only one used for tuning; 21-30 are held out and run once at the end.

## Known gaps
- Replies take about 30 seconds, because answers run in GitHub Actions to keep this free. A real deployment would answer from a small server in a couple of seconds.
- Actions logs in a public repo can be read by any signed-in GitHub user, and they include the question. Fine for fictional demo data; a real deployment would run privately.
- Keyword search works for a one-page handbook. A large handbook would need embeddings.

Work in progress.
