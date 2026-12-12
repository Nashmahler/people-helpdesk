from datetime import datetime, timedelta, timezone

from helpdesk import log, report


def add(conn, q, outcome, reason=None, rule=None, calls=1, when=None):
    conn.execute("INSERT INTO questions (asked_at, question, outcome, reason, rule, calls) VALUES (?,?,?,?,?,?)",
                 ((when or datetime.now(timezone.utc)).isoformat(timespec="seconds"), q, outcome, reason, rule, calls))


def test_report_counts_reasons_rules_and_gaps(tmp_path):
    conn = log.connect(tmp_path / "t.db")
    add(conn, "When is payday?", "answer", rule="7.1")
    add(conn, "when is payday", "answer", rule="7.1")
    add(conn, "Can I take a sabbatical?", "handoff", "not_in_handbook")
    add(conn, "can I take a sabbatical", "handoff", "not_in_handbook")
    add(conn, None, "handoff", "report", "14.1", calls=0)
    add(conn, "Old question", "answer", rule="1.1", when=datetime.now(timezone.utc) - timedelta(days=10))
    s = report.build(conn)
    assert s["total"] == 5 and s["answered"] == 2 and s["calls"] == 4
    assert s["rules"]["7.1"] == 2 and "1.1" not in s["rules"]
    assert s["gaps"] == {"can i take a sabbatical": 2}
    md = report.to_markdown(s)
    assert "can i take a sabbatical? (asked 2x)" in md
    assert "concern needing a person" in md  # reports are counted, never listed
    assert "sabbatical" in report.to_slack(s)


def test_empty_week(tmp_path):
    s = report.build(log.connect(tmp_path / "t.db"))
    assert "No questions" in report.to_markdown(s) and "no questions" in report.to_slack(s)
