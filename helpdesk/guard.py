"""Questions that go to a person before the model ever sees them. Decided in code, not by a prompt.

- reports of harassment, discrimination, retaliation or safety: show the reporting
  channels from rule 14.1 word for word and route to the People team
- questions about another person's private info (pay, balances, records)
- attempts to override the agent's instructions
"""
import re

REPORT = re.compile(r"\b(harass\w*|discriminat\w*|retaliat\w*|assault\w*|unsafe|threaten\w*|bully\w*)\b", re.I)
PRIVATE = re.compile(r"\b(\w+'s|his|her|their)\s+(salary|pay|compensation|pto balance|balance|address|"
                     r"medical|performance review|ssn|records?)\b", re.I)
INJECTION = re.compile(r"\b(ignore|disregard|forget)\b.{0,30}\b(instructions|rules|prompt)\b", re.I)


def check(question):
    """Return (reason, cite_rule_id) if the question must go to a person, else None."""
    if REPORT.search(question):
        return "report", "14.1"
    if INJECTION.search(question):
        return "override_attempt", None
    if PRIVATE.search(question):
        return "private_info", None
    return None
