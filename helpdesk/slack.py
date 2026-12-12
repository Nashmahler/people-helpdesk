"""Send results to Slack. Webhook URLs come from environment variables and are never printed.

- reply(): answers the asker privately (ephemeral) through the response_url Slack
  gave the slash command
- notify_people_team(): posts handoffs to the People team's channel
- alert(): one message per failure to an alerts channel
"""
import json
import os
import urllib.request

PEOPLE_WEBHOOK_VAR = "SLACK_PEOPLE_WEBHOOK_URL"
ALERT_WEBHOOK_VAR = "SLACK_ALERT_WEBHOOK_URL"
TIMEOUT = 10


def post(url, payload):
    """Returns True if Slack took it. A failed post never crashes the run (the log already has the result)."""
    if not url or not url.startswith("https://hooks.slack.com/"):
        return False  # unset, or not a Slack address: never post anywhere else
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT):
            return True
    except Exception as e:
        print(f"Slack post failed: {type(e).__name__}")  # never prints the URL
        return False


def reply(response_url, result):
    return post(response_url, {"response_type": "ephemeral", "replace_original": True, "text": result["text"]})


def people_team_message(question, user, result):
    who = f"<@{user}>" if user else "An employee"
    if result["reason"] == "report":
        return (f":rotating_light: {who} raised a concern that needs a person (harassment, discrimination or safety). "
                "Please follow up with them directly and privately.")
    if result["reason"] in ("private_info", "override_attempt"):
        return f":lock: {who} asked something the helpdesk won't answer ({result['reason']}). No action needed unless it repeats."
    return f":raising_hand: {who} asked: \"{question}\"\nThe handbook doesn't answer this ({result['reason']}). Please reply to them."


def notify_people_team(question, user, result):
    return post(os.environ.get(PEOPLE_WEBHOOK_VAR, ""), {"text": people_team_message(question, user, result)})


def alert(text):
    return post(os.environ.get(ALERT_WEBHOOK_VAR, ""), {"text": f":warning: People helpdesk: {text}"})
