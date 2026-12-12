"""Find the handbook rules most likely to answer a question (the "retrieval" in RAG).

Plain keyword search (BM25), no embeddings: it runs offline, costs nothing,
and you can see exactly why a rule matched. Each rule is searched together
with its section title, so "parental leave" finds every rule in section 4.
"""
import math
import re
from collections import Counter

STOP = set("a an the i my me we our you your do does is are am can how what when where which who why "
           "of to in on for at by with if it be get got have has or and as this that there any much many "
           "should would will right away now just".split())

# Everyday words people use for handbook words. Written by hand and kept short.
SYNONYMS = {
    "vacation": "pto time off", "days off": "pto", "roll": "carry", "rollover": "carry",
    "insurance": "medical benefits coverage", "health": "medical", "coverage": "benefits",
    "w2": "tax forms", "w-2": "tax forms", "paycheck": "payroll paid", "payday": "paid payroll",
    "quit": "notice leaving", "resign": "notice leaving", "kid": "family child", "spouse": "married family",
    "baby": "parental child birth", "monitor": "equipment expense", "abroad": "outside united states",
    "dinner": "meal", "lunch": "meal", "breakfast": "meal", "food": "meal",
    "trip": "travel traveling", "flight": "travel flights",
    "match": "401k match", "401k": "401", "stipend": "stipend office",
}


def tokens(text):
    text = text.lower().replace("401(k)", "401k")
    for phrase, extra in SYNONYMS.items():
        if phrase in text:
            text += " " + extra
    words = re.findall(r"[a-z0-9]+", text)
    return [w[:-1] if len(w) > 4 and w.endswith("s") else w for w in words if w not in STOP]


class Index:
    def __init__(self, rules, k1=1.5, b=0.75):
        self.rules, self.k1, self.b = rules, k1, b
        self.docs = [Counter(tokens(r["section"] + " " + r["text"])) for r in rules]
        self.avg = sum(sum(d.values()) for d in self.docs) / len(self.docs)
        df = Counter(w for d in self.docs for w in d)
        n = len(self.docs)
        self.idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}

    def search(self, question, k=5):
        q = set(tokens(question))
        scored = []
        for rule, doc in zip(self.rules, self.docs):
            length = sum(doc.values())
            s = sum(self.idf[w] * doc[w] * (self.k1 + 1) /
                    (doc[w] + self.k1 * (1 - self.b + self.b * length / self.avg)) for w in q if w in doc)
            if s > 0:
                scored.append((s, rule))
        scored.sort(key=lambda x: -x[0])
        return [r for _, r in scored[:k]]
