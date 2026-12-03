"""Detect whether a posting asks candidates to email their CV, and to whom."""
from __future__ import annotations
import re

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
ASK = re.compile(r"\b(send|email|e-mail|mail|share|submit|forward|apply|resume|cv|write to|reach)\b", re.I)
GOOD = ("career", "job", "hr", "talent", "recruit", "hiring", "apply", "people")
BAD = ("noreply", "no-reply", "donotreply", "privacy", "legal", "press", "support@", "abuse",
       "security", "example.com", "sentry", "unsubscribe")


def extract_apply_email(text: str) -> str | None:
    best, best_score = None, 0
    for m in EMAIL.finditer(text):
        addr = m.group(0).rstrip(".").lower()
        if any(b in addr for b in BAD):
            continue
        ctx = text[max(0, m.start() - 150): m.end() + 80]
        if not ASK.search(ctx):
            continue
        score = 1 + sum(g in addr for g in GOOD)
        if score > best_score:
            best, best_score = addr, score
    return best
