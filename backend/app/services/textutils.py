"""Small text helpers: words, sentences, numbers. Used by the mock AI and by
the "what changed" / contradiction logic."""
from __future__ import annotations

import re

STOPWORDS = set(
    """a an the and or but if then else of to in on at by for with from as is are was were be been
    being am do does did doing have has had having i me my we our you your he she it its they them
    their this that these those there here what which who whom whose when where why how can could
    should would will shall may might must not no nor so than too very just also any all each every
    some such only own same other into over under about above below up down out off again further
    once more most both few per via within without upon onto get gets got please tell know want need
    us let s t much many does anyone someone something thing things company policy policies
    long often soon quickly allowed able new kind sort type exactly""".split()
)
# ("long", "often", "soon"... are question words: "How LONG is maternity leave?" - the
#  answer says "26 weeks", not "long", so they must not count as words to match.)

# A tiny thesaurus so the keyword-based mock AI understands common HR synonyms.
# (The real Gemini embeddings understand meaning on their own.)
SYNONYMS = {
    "vacation": "leave", "holiday": "holiday", "pto": "leave", "timeoff": "leave",
    "wfh": "remote", "telework": "remote", "telecommute": "remote", "hybrid": "remote",
    "salary": "pay", "salaries": "pay", "wage": "pay", "wages": "pay", "compensation": "pay",
    "reimburse": "reimbursement", "reimbursed": "reimbursement", "claim": "reimbursement",
    "laptop": "device", "computer": "device", "notebook": "device",
    "password": "password", "passcode": "password",
    "sick": "sick", "illness": "sick", "ill": "sick", "unwell": "sick",
    "maternity": "maternity", "paternity": "paternity", "parental": "parental",
    "quit": "resign", "resignation": "resign", "resigning": "resign",
    "notice": "notice", "allowance": "allowance", "stipend": "allowance",
    "dress": "dress", "attire": "dress", "uniform": "uniform",
    "boss": "manager", "supervisor": "manager",
}

_WORD = re.compile(r"[a-z0-9₹$%]+(?:[.,][0-9]+)*")


def stem(word: str) -> str:
    """Very small suffix stripper ("policies" -> "polici", "working" -> "work")."""
    w = word
    if not w.isalpha():
        return w
    for suf in ("ational", "ations", "ation", "ingly", "ments", "ment", "ness", "ings", "ing",
                "ies", "ied", "edly", "ed", "ly", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            if suf in ("ies", "ied"):
                w = w[: -len(suf)] + "y"
            else:
                w = w[: -len(suf)]
            break
    if len(w) > 3 and w.endswith("e"):  # "leave"/"leaves" -> "leav", "approve(d)" -> "approv"
        w = w[:-1]
    return w


def words(text: str) -> list[str]:
    text = text.lower().replace("work from home", "wfh").replace("work-from-home", "wfh")
    text = text.replace("time off", "timeoff").replace("time-off", "timeoff")
    return _WORD.findall(text)


def content_terms(text: str) -> list[str]:
    """Meaningful, normalised word stems (stopwords dropped, synonyms merged)."""
    out = []
    for w in words(text):
        if w in STOPWORDS or len(w) < 2:
            continue
        w = SYNONYMS.get(w, w)
        out.append(stem(w))
    return out


# Split after . ! ? - but not after abbreviations like "Rs." or "No." ("Rs. 350" is one sentence).
_SENT_SPLIT = re.compile(r"(?<=[.!?])(?<!Rs\.)(?<!No\.)(?<!\be\.g\.)(?<!\bi\.e\.)\s+(?=[A-Z0-9₹\"'(])|\n+")


_SOFT_WRAP = re.compile(r"(?<![.!?:\n])\n(?!\s*(?:[-•*]|\d+[.)]|\n|#))")


def sentences(text: str) -> list[str]:
    # PDFs break lines in the middle of sentences; join those "soft" line breaks first.
    text = _SOFT_WRAP.sub(" ", text)
    parts = [p.strip(" -•*\t") for p in _SENT_SPLIT.split(text)]
    return [p for p in parts if len(p) > 3]


_NUM_UNIT = re.compile(
    r"(₹\s?[\d,]+(?:\.\d+)?|\$\s?[\d,]+(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s?%?)\s*([a-zA-Z]+)?"
)


def numbers_with_context(sentence: str) -> list[tuple[str, set[str], set[str]]]:
    """Each number with the words just before and just after it.

    "Employees get 21 days of earned leave" ->
        ('21', before={'employe'}, after={'day', 'earn', 'leav'})
    "after" usually says WHAT is counted (days of earned leave); "before" helps
    for phrases like "allowance of Rs. 5,000".
    """
    toks = sentence.split()
    out = []
    for i, tok in enumerate(toks):
        clean = tok.strip(",.;:()[]\"'")
        if re.fullmatch(r"(₹|\$)?\d[\d,]*(\.\d+)?%?", clean):
            if re.fullmatch(r"(19|20)\d\d", clean):  # years are not policy numbers
                continue
            before = set(content_terms(" ".join(toks[max(0, i - 3): i])))
            after = set(content_terms(" ".join(toks[i + 1: i + 5])))
            out.append((clean.replace(",", "").replace("₹", "").replace("$", ""), before, after))
    return out


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
