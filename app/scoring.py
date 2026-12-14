"""Turns findings into an exposure score and a prioritised action list."""
from __future__ import annotations

from collections import Counter

WEIGHTS = {"info": 0, "low": 2, "medium": 5, "high": 10}
ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


def summarize(findings: list[dict]) -> dict:
    points = sum(WEIGHTS[f["severity"]] for f in findings)
    score = min(100, points)
    level = "Low" if score < 20 else "Medium" if score < 50 else "High"

    seen, actions = set(), []
    for f in sorted(findings, key=lambda f: ORDER[f["severity"]]):
        rec = f.get("recommendation")
        if rec and f["severity"] != "info" and rec not in seen:
            seen.add(rec)
            actions.append({"severity": f["severity"], "title": f["title"], "action": rec})

    return {
        "event": "summary",
        "score": score,
        "level": level,
        "total": len(findings),
        "by_severity": dict(Counter(f["severity"] for f in findings)),
        "by_category": dict(Counter(f["category"] for f in findings)),
        "actions": actions[:15],
    }
