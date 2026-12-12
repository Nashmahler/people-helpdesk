"""Slack /askpeople handler, deployed on Vercel at /api/slack.

Slack must get an answer within 3 seconds, and Claude can take longer, so this
function only checks the request and hands it off:
1. Check the request really came from Slack (signed with the app's signing secret, < 5 min old).
2. Reply right away, privately: "Looking that up in the handbook..."
3. Start the "Answer question" GitHub workflow, which answers and replies through response_url.

It never calls Claude and never stores anything. Standard library only.
Settings (Vercel environment variables), never printed or returned:
  SLACK_SIGNING_SECRET  from the Slack app's Basic Information page
  GITHUB_TOKEN          fine-grained token: this repo only, Actions read and write
  GITHUB_REPO           optional, default Nashmahler/people-helpdesk
"""
import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler

MAX_AGE_SECONDS = 300
DEFAULT_REPO = "Nashmahler/people-helpdesk"
WORKFLOW = "ask.yml"
TIMEOUT = 2.5  # stay inside Slack's 3-second window


def verify_signature(secret, timestamp, signature, body, now=None):
    if not (secret and timestamp and signature):
        return False
    try:
        if abs((now or time.time()) - int(timestamp)) > MAX_AGE_SECONDS:
            return False
    except ValueError:
        return False
    base = b"v0:" + timestamp.encode() + b":" + body
    expected = "v0=" + hmac.new(secret.encode(), base, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def start_workflow(inputs):
    repo = os.environ.get("GITHUB_REPO", DEFAULT_REPO)
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/workflows/{WORKFLOW}/dispatches",
        data=json.dumps({"ref": "main", "inputs": inputs}).encode(), method="POST",
        headers={"Authorization": f"Bearer {os.environ.get('GITHUB_TOKEN', '')}",
                 "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return None if resp.status == 204 else f"HTTP {resp.status}"
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}"
    except Exception as e:
        return type(e).__name__


def handle_command(form):
    """form: the slash command's fields. Returns the private message to show the asker."""
    question = (form.get("text") or "").strip()
    if not question:
        return "Ask me anything about the Juniper Labs handbook, e.g. `/askpeople how many PTO days do I get?`"
    response_url = form.get("response_url", "")
    if not response_url.startswith("https://hooks.slack.com/"):
        return "Sorry, something looked off with that request. Please try again."
    err = start_workflow({"question": question[:500], "user": form.get("user_id", ""), "response_url": response_url})
    if err:
        return "Sorry, I couldn't start looking that up. Please ask the People team directly."
    return ":mag: Looking that up in the handbook. I'll reply here in about 30 seconds."


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
        if not verify_signature(os.environ.get("SLACK_SIGNING_SECRET", ""),
                                self.headers.get("X-Slack-Request-Timestamp", ""),
                                self.headers.get("X-Slack-Signature", ""), body):
            self.send_response(401)
            self.end_headers()
            return
        form = {k: v[0] for k, v in urllib.parse.parse_qs(body.decode()).items()}
        text = handle_command(form)
        out = json.dumps({"response_type": "ephemeral", "text": text}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(out)
