"""Download real public employee handbooks for a LOCAL-ONLY evaluation.

Licence check (December 2026):
  * basecamp/handbook on GitHub has NO licence file -> all rights reserved.
  * handbook.gitlab.com footer says "All Rights Reserved".
So these files must NOT be committed or redistributed. They are saved to
data/real/, which is listed in .gitignore. Only aggregate evaluation numbers
(and our own question texts) are published.

    python eval/fetch_real_handbooks.py
"""
from __future__ import annotations

import html
import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "data" / "real"

BASECAMP_RAW = "https://raw.githubusercontent.com/basecamp/handbook/master/"
BASECAMP_FILES = {
    "benefits-and-perks.md": "Benefits and Perks",
    "getting-started.md": "Getting Started",
    "how-we-work.md": "How We Work",
    "managing-work-devices.md": "Managing Work Devices",
    "moonlighting.md": "Moonlighting",
    "severance.md": "Severance",
}
GITLAB_PAGES = {
    "https://handbook.gitlab.com/handbook/finance/spending-company-money/": "Spending Company Money",
    "https://handbook.gitlab.com/handbook/finance/expenses/": "Expenses",
    "https://handbook.gitlab.com/handbook/company/culture/all-remote/remote-work-starter-guide/": "Remote Work Starter Guide",
}


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "policypilot-eval/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def html_to_markdown(raw: str) -> str:
    """Very small HTML -> text converter that keeps headings (good enough for evaluation)."""
    body = re.search(r"<main.*?</main>", raw, re.S | re.I)
    raw = body.group(0) if body else raw
    raw = re.sub(r"<(script|style|nav|footer|header|aside)\b.*?</\1>", "", raw, flags=re.S | re.I)
    raw = re.sub(r"<h([1-4])[^>]*>(.*?)</h\1>", lambda m: "\n\n" + "#" * int(m.group(1)) + " " + m.group(2) + "\n\n",
                 raw, flags=re.S | re.I)
    raw = re.sub(r"<(p|li|tr|div|br)\b[^>]*>", "\n\n", raw, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", raw))
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def main():
    bc = DEST / "basecamp"
    bc.mkdir(parents=True, exist_ok=True)
    docs = []
    for f, title in BASECAMP_FILES.items():
        (bc / f).write_bytes(get(BASECAMP_RAW + f))
        docs.append({"file": f, "title": title})
        print("basecamp:", f)
    (bc / "manifest.json").write_text(json.dumps({"name": "Basecamp (37signals) handbook", "docs": docs}, indent=2))

    gl = DEST / "gitlab"
    gl.mkdir(parents=True, exist_ok=True)
    docs = []
    for url, title in GITLAB_PAGES.items():
        name = url.rstrip("/").split("/")[-1] + ".md"
        (gl / name).write_text(f"# {title}\n\n" + html_to_markdown(get(url).decode("utf-8", "replace")), encoding="utf-8")
        docs.append({"file": name, "title": title})
        print("gitlab:  ", name)
    (gl / "manifest.json").write_text(json.dumps({"name": "GitLab handbook (excerpt)", "docs": docs}, indent=2))
    print(f"Saved to {DEST} (git-ignored - do not commit).")


if __name__ == "__main__":
    main()
