"""Answer one employee question from the handbook, or hand it to the People team.

Flow (one Claude call per question, at most 2 if the first reply is unusable):
  1. guard.py checks in code for reports, private info and override attempts -> person
  2. retrieve.py finds the 5 most relevant handbook rules
  3. Claude answers using only those rules and must return the rule number plus
     a quote copied from it
  4. code checks the quote appears word for word in that rule, and every number
     in the answer appears in that rule; if not, or if Claude says the handbook
     doesn't cover it -> person. No guessing.
"""
import json
import os
import re

from . import guard
from .handbook import load_rules, rule_by_id
from .retrieve import Index

MODEL = "claude-haiku-5-5"
KEY_VAR = "HELPDESK_API_KEY"  # passed to the client explicitly
MAX_TOKENS = 2000  # the model may think before replying; that counts toward this limit
MAX_CALLS = 2  # per question; a reply cut off at max_tokens counts as a failure
TOP_K = 5
HANDOFF_TEXT = "I couldn't find this in the handbook, so I've passed your question to the People team. Someone will follow up with you."

REASON_TEXT = {  # say the real reason, not "not in the handbook"
    "private_info": "I can't share another person's information, like their pay, balances or records. If you need it for your work, the People team can help.",
    "override_attempt": "I can only answer questions from the Juniper Labs handbook.",
}

PROMPT = """You answer Juniper Labs employees' questions using ONLY the handbook rules below.

Rules:
{rules}

Question: {question}

Reply with JSON only, one of:
{{"covered": true, "answer": "<1-3 plain sentences>", "rule": "<rule number, e.g. 1.2>", "quote": "<exact words copied from that rule>"}}
{{"covered": false}}

If a rule covers the general case the question falls under (a daily meal allowance answers a question about dinner), answer and say what the rule covers.
Only use numbers and dates that appear in the rule or the question. Don't do math or work out new dates (say "the Friday before", not a date you calculated).
Use "covered": false if no rule above answers the question, or answering would mean assuming something the rules don't say. Never use outside knowledge."""


class AnswerError(Exception):
    pass


def norm(s):
    return re.sub(r"\s+", " ", s.replace("’", "'")).strip().lower()


def quote_ok(quote, rule_text):
    q = norm(quote).strip(" .\"")
    return len(q) >= 8 and q in norm(rule_text)


NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
IGNORE_RE = re.compile(r"401\s*\(?k\)?|\b(?:rule|section)\s+\d+(?:\.\d+)?", re.I)


def numbers(text):
    """Every number in the text, normalized: "$1,000" -> "1000", "1.67" stays "1.67".
    Skips "401(k)" and references like "rule 5.3", which aren't claims."""
    text = IGNORE_RE.sub(" ", text)
    return {n.replace(",", "").rstrip(".") for n in NUM_RE.findall(text)}


def numbers_ok(answer_text, rule_text, question):
    """Every number in Claude's answer must appear in the cited rule (or the question itself).
    Stops a wrong answer ("25 days") sitting above a real quote that says 20."""
    return numbers(answer_text) <= (numbers(rule_text) | numbers(question))


def make_client():
    key = os.environ.get(KEY_VAR)
    if not key:
        return None
    import anthropic
    return anthropic.Anthropic(api_key=key)


def call_model(client, prompt):
    resp = client.messages.create(model=MODEL, max_tokens=MAX_TOKENS,
                                  messages=[{"role": "user", "content": prompt}])
    if getattr(resp, "stop_reason", None) == "max_tokens":
        raise AnswerError("reply cut off at max_tokens")
    text = "".join(getattr(b, "text", "") for b in resp.content).strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise AnswerError("no JSON in reply")
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise AnswerError(f"bad JSON: {e}") from e


def handoff(reason, rules_by_id=None, cite=None, calls=0, retrieved=()):
    text = REASON_TEXT.get(reason, HANDOFF_TEXT)
    if cite and rules_by_id:
        text = ("Thanks for raising this. You can report it to your manager, the People team, or the "
                f"anonymous hotline. From the handbook ({cite}): \"{rules_by_id[cite]['text']}\" "
                "I've also flagged this to the People team so a person follows up with you.")
    return {"outcome": "handoff", "reason": reason, "text": text, "rule": cite,
            "quote": rules_by_id[cite]["text"] if cite and rules_by_id else None,
            "calls": calls, "retrieved": list(retrieved)}


def answer(question, client=None, rules=None, index=None):
    rules = rules or load_rules()
    by_id = rule_by_id(rules)
    if (g := guard.check(question)):
        return handoff(g[0], by_id, g[1])
    index = index or Index(rules)
    hits = index.search(question, TOP_K)
    ids = [r["id"] for r in hits]
    if not hits:
        return handoff("no_matching_rules")
    if client is None:
        return handoff("no_api_key", retrieved=ids)
    prompt = PROMPT.format(question=question,
                           rules="\n".join(f"{r['id']} ({r['section']}): {r['text']}" for r in hits))
    last_err = None
    for calls in range(1, MAX_CALLS + 1):
        try:
            data = call_model(client, prompt)
            break
        except AnswerError as e:
            last_err = e
    else:
        return handoff(f"model_failed: {last_err}", calls=MAX_CALLS, retrieved=ids)
    if not data.get("covered"):
        return handoff("not_in_handbook", calls=calls, retrieved=ids)
    rule, quote = str(data.get("rule", "")), str(data.get("quote", ""))
    if rule not in ids:
        return handoff("cited_rule_not_retrieved", calls=calls, retrieved=ids)
    if not quote_ok(quote, by_id[rule]["text"]):
        return handoff("quote_not_in_rule", calls=calls, retrieved=ids)
    if not numbers_ok(str(data.get("answer", "")), by_id[rule]["text"], question):
        return handoff("number_not_in_quote", calls=calls, retrieved=ids)
    return {"outcome": "answer", "reason": None, "rule": rule, "quote": quote, "calls": calls,
            "text": f"{data.get('answer', '').strip()}\n\nFrom the handbook ({rule}): \"{quote}\"",
            "retrieved": ids}
