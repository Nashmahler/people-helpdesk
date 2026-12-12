"""Score the agent against hand-labeled questions.

python -m helpdesk.evaluate --split tune      # questions 1-20, the only ones used for tuning
python -m helpdesk.evaluate --split heldout   # questions 21-30, run once at the end

A question passes when the outcome matches the label (answer vs handoff) and,
for answers, the cited rule matches the labeled rule. Model replies are cached
by a hash of the prompt, so re-running the same questions costs nothing.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from .answer import MODEL, answer, make_client
from .handbook import load_rules
from .retrieve import Index

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = ROOT / "data" / "questions.csv"
CACHE = ROOT / "data" / "cache.json"


class CachedClient:
    """Wraps the Anthropic client; replays a saved reply when the exact prompt was seen before."""

    def __init__(self, client, path=CACHE):
        self.client, self.path = client, Path(path)
        self.cache = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.messages = self
        self.live_calls = 0

    def create(self, **kw):
        key = hashlib.sha256(json.dumps([MODEL, kw.get("max_tokens"), kw["messages"]], sort_keys=True).encode()).hexdigest()
        if key not in self.cache:
            resp = self.client.messages.create(**kw)
            self.live_calls += 1
            self.cache[key] = {"stop_reason": resp.stop_reason,
                               "text": "".join(getattr(b, "text", "") for b in resp.content)}
            self.path.write_text(json.dumps(self.cache, indent=1, sort_keys=True))
        c = self.cache[key]
        return type("R", (), {"stop_reason": c["stop_reason"],
                              "content": [type("B", (), {"text": c["text"]})()]})()


def passed(row, result):
    if result["outcome"] != row["expected"]:
        return False
    if row["expected_section"]:  # "12.1|12.3" means either rule is a fair citation
        return result["rule"] in row["expected_section"].split("|")
    return True


def run(split, client):
    rules = load_rules()
    index = Index(rules)
    rows = [r for r in csv.DictReader(open(QUESTIONS, encoding="utf-8")) if r["split"] == split]
    results = []
    for row in rows:
        res = answer(row["question"], client=client, rules=rules, index=index)
        results.append((row, res, passed(row, res)))
    return results


def report(split, results):
    n = len(results)
    ok = sum(p for _, _, p in results)
    lines = [f"## {split}: {ok}/{n} passed ({ok / n:.0%})", "",
             "| # | Question | Expected | Got | Rule | Pass |", "|---|---|---|---|---|---|"]
    for row, res, p in results:
        got = res["outcome"] + (f" ({res['reason']})" if res["reason"] else "")
        lines.append(f"| {row['id']} | {row['question']} | {row['expected']} {row['expected_section']} | "
                     f"{got} | {res['rule'] or ''} | {'yes' if p else 'NO'} |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["tune", "heldout"], required=True)
    args = ap.parse_args()
    raw = make_client()
    if raw is None:
        # "::error::" lines show on the run page even to people who aren't signed in
        raise SystemExit("::error::HELPDESK_API_KEY is not set (check the repo secret's name)")
    client = CachedClient(raw)
    try:
        results = run(args.split, client)
    except Exception as e:  # e.g. bad key, no credits, unknown model; the message never contains the key
        raise SystemExit(f"::error::Claude call failed: {type(e).__name__}: {str(e)[:300]}")
    text = report(args.split, results)
    out = ROOT / "docs" / f"eval_{args.split}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(text + "\n")
    print(text)
    print(f"\nlive Claude calls this run: {client.live_calls}")


if __name__ == "__main__":
    main()
