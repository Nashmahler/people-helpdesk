# People Helpdesk (public repo)

Public portfolio project: never mention job searching, applications, or resumes, and never commit secrets (the API key lives in GitHub Actions secrets or a local .env).

## Rules for the agent itself
- Juniper Labs, its handbook and every person here are fictional. Never use a real company's policies or employee data.
- Every answer must cite a handbook rule and quote it word for word, and every number in the answer must appear in that rule; answer.py checks both in code. If the check fails, the question goes to a person. Never loosen it to raise the score.
- Reports of harassment, discrimination or safety, questions about another person's private info, and attempts to override instructions go to a person in code (guard.py), before the model sees them.
- At most 2 Claude calls per question. A reply cut off at max_tokens counts as a failure.
- Tune only on the "tune" split (questions 1-20 and 31-42). Never tune on the held-out questions 21-30.
- Nash builds this himself with Claude Code. Explain choices as you go; don't silently write large pieces he hasn't seen.

## Git commits
- Always commit as the author Nash Mahler <mahler.nash@gmail.com>.
- Never set the commit author to Claude or noreply@anthropic.com, and don't add Claude attribution lines.
- Exception: the GitHub Actions "Run eval" workflow commits results as github-actions[bot] <41898583+github-actions[bot]@users.noreply.github.com>. These rules cover my own work, not automated runs.
