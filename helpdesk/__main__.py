"""python -m helpdesk ask --question "..." [--user U123] [--response-url https://hooks.slack.com/...]

Run by the "Answer question" workflow, which the Slack /askpeople command starts.
"""
import argparse
import sys

from . import log, slack
from .answer import answer, make_client

MAX_QUESTIONS_PER_DAY = 100  # spending cap: past this, questions go to a person without calling Claude


def ask(question, user=None, response_url=None, client=None, conn=None):
    conn = conn or log.connect()
    question = question.strip()[:500]
    try:
        if log.asked_today(conn) >= MAX_QUESTIONS_PER_DAY:
            result = {"outcome": "handoff", "reason": "daily_cap", "rule": None, "calls": 0,
                      "text": "The helpdesk is at its limit for today, so I've passed your question to the People team."}
        else:
            result = answer(question, client=client if client is not None else make_client())
        log.record(conn, question, user, result)
    except Exception as e:  # log and alert once, then tell the asker a person will follow up
        log.record(conn, question, user, error=f"{type(e).__name__}: {e}"[:300])
        slack.alert(f"answering failed ({type(e).__name__}). The question was passed to the People team.")
        result = {"outcome": "handoff", "reason": "error", "rule": None, "calls": 0,
                  "text": "Something went wrong on my end, so I've passed your question to the People team."}
    if result["reason"] and result["reason"].startswith("model_failed"):
        slack.alert(f"Claude failed twice on one question ({result['reason']}).")
    if response_url:
        slack.reply(response_url, result)
    if result["outcome"] == "handoff":
        slack.notify_people_team(question, user, result)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(prog="helpdesk")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask")
    a.add_argument("--question", required=True)
    a.add_argument("--user")
    a.add_argument("--response-url")
    args = ap.parse_args(argv)
    result = ask(args.question, args.user, args.response_url)
    print(f"{result['outcome']} ({result['reason'] or result['rule']})")  # never prints the question


if __name__ == "__main__":
    sys.exit(main())
