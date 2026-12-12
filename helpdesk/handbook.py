"""Load the handbook into numbered rules, e.g. {"id": "1.2", "section": "Time off (PTO)", "text": "..."}.

Every rule keeps its number so an answer can cite exactly where it came from.
"""
import re
from pathlib import Path

HANDBOOK = Path(__file__).resolve().parent.parent / "data" / "handbook.md"
SECTION_RE = re.compile(r"^## (\d+)\. (.+)$")
RULE_RE = re.compile(r"^(\d+\.\d+) (.+)$")


def load_rules(path=HANDBOOK):
    rules, section = [], None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if m := SECTION_RE.match(line):
            section = m.group(2)
        elif (m := RULE_RE.match(line)) and section:
            rules.append({"id": m.group(1), "section": section, "text": m.group(2)})
    return rules


def rule_by_id(rules):
    return {r["id"]: r for r in rules}
