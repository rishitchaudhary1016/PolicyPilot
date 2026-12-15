"""'What changed' between two versions of a document.

Step 1 (exact, no AI): compare the two texts sentence by sentence with
Python's difflib and list sentences that were changed, added or removed.
Step 2 (AI): turn that list into a short plain-English summary. Because the AI
only sees the real differences, it cannot invent changes.
"""
from __future__ import annotations

import difflib
import re

from . import textutils as tu


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lstrip("# ").strip())


def diff_versions(old_text: str, new_text: str) -> list[dict]:
    old_s = [_norm(s) for s in tu.sentences(old_text)]
    new_s = [_norm(s) for s in tu.sentences(new_text)]
    sm = difflib.SequenceMatcher(a=old_s, b=new_s, autojunk=False)
    changes: list[dict] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        olds, news = old_s[i1:i2], new_s[j1:j2]
        used: set[int] = set()
        for o in olds:
            best_j, best_r = -1, 0.0
            for j, n in enumerate(news):
                if j in used:
                    continue
                r = difflib.SequenceMatcher(None, o, n).ratio()
                if r > best_r:
                    best_j, best_r = j, r
            if best_j >= 0 and best_r >= 0.5:
                used.add(best_j)
                changes.append({"type": "changed", "old": o, "new": news[best_j]})
            else:
                changes.append({"type": "removed", "old": o})
        for j, n in enumerate(news):
            if j not in used:
                changes.append({"type": "added", "new": n})
    return changes
