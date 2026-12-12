"""Offline tests for logging, Slack posting, the ask command and the Vercel function."""
import hashlib
import hmac
import importlib.util
import json
import time
from pathlib import Path

import pytest

from helpdesk import __main__ as cli
from helpdesk import log, slack
from tests.test_helpdesk import FakeClient

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("vercel_slack", ROOT / "slack_helpdesk" / "api" / "slack.py")
vercel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vercel)

GOOD = {"covered": True, "answer": "Paid on the 15th and last day.", "rule": "7.1",
        "quote": "on the 15th and the last day of the month"}


@pytest.fixture
def posts(monkeypatch):
    sent = []
    monkeypatch.setattr(slack, "post", lambda url, payload: sent.append((url, payload)) or True)
    monkeypatch.setenv("SLACK_PEOPLE_WEBHOOK_URL", "https://hooks.slack.com/people")
    monkeypatch.setenv("SLACK_ALERT_WEBHOOK_URL", "https://hooks.slack.com/alerts")
    return sent


@pytest.fixture
def conn(tmp_path):
    return log.connect(tmp_path / "t.db")


def rows(conn):
    return conn.execute("SELECT question, outcome, reason, rule, calls, error FROM questions").fetchall()


def test_answer_replies_privately_and_is_logged(posts, conn):
    r = cli.ask("When is payday?", "U1", "https://hooks.slack.com/resp", client=FakeClient(GOOD), conn=conn)
    assert r["outcome"] == "answer"
    assert posts == [("https://hooks.slack.com/resp", {"response_type": "ephemeral", "replace_original": True, "text": r["text"]})]
    assert rows(conn) == [("When is payday?", "answer", None, "7.1", 1, None)]


def test_handoff_tells_asker_and_people_team(posts, conn):
    cli.ask("Is there a pet insurance benefit?", "U1", "https://hooks.slack.com/resp",
            client=FakeClient({"covered": False}), conn=conn)
    urls = [u for u, _ in posts]
    assert urls == ["https://hooks.slack.com/resp", "https://hooks.slack.com/people"]
    assert "pet insurance" in posts[1][1]["text"]


def test_report_text_is_not_stored_or_reposted(posts, conn):
    q = "My manager keeps harassing me in meetings"
    cli.ask(q, "U1", "https://hooks.slack.com/resp", client=FakeClient(), conn=conn)
    assert rows(conn) == [(None, "handoff", "report", "14.1", 0, None)]
    people = posts[1][1]["text"]
    assert "<@U1>" in people and "harassing" not in people


def test_crash_is_logged_alerted_once_and_asker_told(posts, conn, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("network down")
    monkeypatch.setattr(cli, "answer", boom)
    r = cli.ask("When is payday?", "U1", "https://hooks.slack.com/resp", client=FakeClient(), conn=conn)
    assert rows(conn)[0][1] == "error" and "network down" in rows(conn)[0][5]
    alerts = [p for u, p in posts if u.endswith("/alerts")]
    assert len(alerts) == 1
    assert "passed your question" in r["text"]


def test_model_failing_twice_alerts(posts, conn):
    cli.ask("When is payday?", "U1", None, client=FakeClient("x", "y"), conn=conn)
    assert sum(u.endswith("/alerts") for u, _ in posts) == 1


def test_daily_cap_stops_claude_calls(posts, conn, monkeypatch):
    monkeypatch.setattr(cli, "MAX_QUESTIONS_PER_DAY", 1)
    cli.ask("When is payday?", "U1", None, client=FakeClient(GOOD), conn=conn)
    c = FakeClient()
    r = cli.ask("When is payday?", "U1", None, client=c, conn=conn)
    assert r["reason"] == "daily_cap" and c.calls == 0


def test_post_refuses_non_slack_urls():
    assert slack.post("https://evil.example/hook", {"text": "x"}) is False
    assert slack.post("", {"text": "x"}) is False


def test_calls_column_rejects_more_than_two(conn):
    with pytest.raises(Exception):
        conn.execute("INSERT INTO questions (asked_at, outcome, calls) VALUES ('x', 'answer', 3)")


# --- Vercel function ---------------------------------------------------------

def sign(secret, body, ts=None):
    ts = str(int(ts or time.time()))
    return ts, "v0=" + hmac.new(secret.encode(), f"v0:{ts}:".encode() + body, hashlib.sha256).hexdigest()


def test_signature_checks():
    body = b"text=hi"
    ts, sig = sign("s3cret", body)
    assert vercel.verify_signature("s3cret", ts, sig, body)
    assert not vercel.verify_signature("wrong", ts, sig, body)
    assert not vercel.verify_signature("s3cret", ts, sig, b"text=changed")
    old_ts, old_sig = sign("s3cret", body, time.time() - 600)
    assert not vercel.verify_signature("s3cret", old_ts, old_sig, body)


def test_command_starts_workflow(monkeypatch):
    started = []
    monkeypatch.setattr(vercel, "start_workflow", lambda inputs: started.append(inputs))
    msg = vercel.handle_command({"text": "When is payday?", "user_id": "U1",
                                 "response_url": "https://hooks.slack.com/commands/x"})
    assert "Looking that up" in msg
    assert started == [{"question": "When is payday?", "user": "U1", "response_url": "https://hooks.slack.com/commands/x"}]


def test_empty_command_shows_help_and_bad_response_url_is_refused(monkeypatch):
    monkeypatch.setattr(vercel, "start_workflow", lambda inputs: pytest.fail("should not start"))
    assert "/askpeople" in vercel.handle_command({"text": "  "})
    assert "looked off" in vercel.handle_command({"text": "hi", "response_url": "https://evil.example/x"})


def test_workflow_start_failure_tells_asker(monkeypatch):
    monkeypatch.setattr(vercel, "start_workflow", lambda inputs: "HTTP 401")
    assert "couldn't start" in vercel.handle_command({"text": "hi", "response_url": "https://hooks.slack.com/x"})
