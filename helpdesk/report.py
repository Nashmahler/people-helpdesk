"""Weekly report for the People team, computed in code from the log (no Claude calls).

python -m helpdesk.report [--days 7] [--post]

Shows how many questions came in, how many the helpdesk answered, why the rest
went to a person, which handbook rules get asked about most, and the questions
the handbook couldn't answer (the gaps worth fixing). Private questions are
counted but never listed.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import log, slack

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "weekly_report.md"
REASON_LABELS = {
    "not_in_handbook": "handbook doesn't cover it",
    "report": "concern needing a person (harassment, safety)",
    "private_info": "asked for someone else's info",
    "override_attempt": "tried to override the helpdesk",
    "quote_not_in_rule": "answer failed the quote check",
    "cited_rule_not_retrieved": "answer cited the wrong rule",
    "daily_cap": "daily limit reached",
    "error": "something broke",
}
GAP_REASONS = {"not_in_handbook", "quote_not_in_rule", "cited_rule_not_retrieved"}


def build(conn, days=7, now=None):
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(days=days)).isoformat(timespec="seconds")
    rows = conn.execute("SELECT question, outcome, reason, rule, calls FROM questions WHERE asked_at >= ?",
                        (since,)).fetchall()
    total = len(rows)
    answered = sum(1 for r in rows if r[1] == "answer")
    reasons = Counter(("model_failed" if (r[2] or "").startswith("model_failed") else r[2])
                      for r in rows if r[1] != "answer")
    rules = Counter(r[3] for r in rows if r[1] == "answer")
    gaps = Counter(r[0].strip().rstrip("?").lower() for r in rows if r[2] in GAP_REASONS and r[0])
    calls = sum(r[4] or 0 for r in rows)
    return {"days": days, "total": total, "answered": answered, "reasons": reasons, "rules": rules,
            "gaps": gaps, "calls": calls, "end": now.date().isoformat()}


def to_markdown(s):
    if s["total"] == 0:
        return f"# People helpdesk: last {s['days']} days (to {s['end']})\n\nNo questions this week.\n"
    pct = s["answered"] / s["total"]
    lines = [f"# People helpdesk: last {s['days']} days (to {s['end']})", "",
             f"- **{s['total']}** questions, **{s['answered']}** answered from the handbook ({pct:.0%})",
             f"- **{s['total'] - s['answered']}** passed to the People team",
             f"- **{s['calls']}** Claude calls", ""]
    if s["reasons"]:
        lines += ["## Why questions went to a person", ""]
        lines += [f"- {REASON_LABELS.get(k, k)}: {v}" for k, v in s["reasons"].most_common()]
        lines.append("")
    if s["rules"]:
        lines += ["## Most-asked handbook rules", ""]
        lines += [f"- {rule}: {n}" for rule, n in s["rules"].most_common(5)]
        lines.append("")
    if s["gaps"]:
        lines += ["## Questions the handbook couldn't answer", "These are the gaps worth adding to the handbook.", ""]
        lines += [f"- {q}?" + (f" (asked {n}x)" if n > 1 else "") for q, n in s["gaps"].most_common(10)]
        lines.append("")
    return "\n".join(lines)


def to_slack(s):
    if s["total"] == 0:
        return ":bar_chart: People helpdesk weekly: no questions this week."
    text = (f":bar_chart: *People helpdesk, last {s['days']} days:* {s['total']} questions, "
            f"{s['answered']} answered from the handbook ({s['answered'] / s['total']:.0%}), "
            f"{s['total'] - s['answered']} passed to you.")
    if s["gaps"]:
        text += "\n*Handbook gaps:* " + "; ".join(f"{q}?" for q, _ in s["gaps"].most_common(5))
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(prog="helpdesk.report")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--post", action="store_true", help="also post a summary to the People team channel")
    args = ap.parse_args(argv)
    s = build(log.connect(), args.days)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(to_markdown(s))
    print(to_markdown(s))
    if args.post:
        import os
        slack.post(os.environ.get(slack.PEOPLE_WEBHOOK_VAR, ""), {"text": to_slack(s)})


if __name__ == "__main__":
    main()
