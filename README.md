# People Helpdesk

An AI helpdesk that answers employees' People-team questions from the company handbook, and hands everything else to a person.

Juniper Labs and its handbook are fictional.

## How it answers
1. **Guard (code):** reports of harassment or safety concerns, questions about someone else's private info, and attempts to override the agent go straight to the People team. Claude never sees them.
2. **Search (code):** finds the 5 handbook rules most likely to answer the question (keyword search, no embeddings).
3. **Answer (Claude):** answers using only those rules, and must return the rule number and a quote copied from it.
4. **Check (code):** the quote must appear word for word in the cited rule. If it doesn't, or Claude says the handbook doesn't cover it, the question goes to a person. No guessing.

At most 2 Claude calls per question.

## Measuring it
30 hand-labeled questions in `data/questions.csv`: 22 the handbook answers, 8 that must go to a person. Questions 1-20 are for tuning; 21-30 are held out and run once at the end.

Work in progress.
