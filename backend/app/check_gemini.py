"""Check that the Gemini API key works, list usable models, and measure similarity
scores (to sanity-check the thresholds in GeminiProvider).

    cd backend
    ..\\.venv\\Scripts\\python -m app.check_gemini
"""
from __future__ import annotations

import os
import sys

os.environ["AI_MODE"] = "gemini"

from .config import settings  # noqa: E402


def main() -> None:
    if not settings.gemini_api_key:
        sys.exit("No GEMINI_API_KEY found. Put it in the .env file in the project root (see .env.example).")
    from google import genai

    client = genai.Client(api_key=settings.gemini_api_key)
    print("Models available to this key (chat + embedding):")
    names = []
    for m in client.models.list():
        n = m.name.replace("models/", "")
        if "gemini" in n and ("flash" in n or "embedding" in n or "pro" in n):
            names.append(n)
    for n in sorted(names):
        print("   ", n)
    print(f"\nConfigured: chat={settings.gemini_model}  embeddings={settings.gemini_embed_model}")

    from .services.ai import GeminiProvider, cosine

    ai = GeminiProvider()
    out = ai._text("Reply with exactly: OK")
    print("Chat model reply:", out)

    q = ai.embed(["How many days of earned leave do I get per year?"], kind="query")[0]
    docs = ai.embed([
        "Leave Policy > Earned Leave: Employees are entitled to 21 days of earned leave per calendar year.",
        "Leave Policy > Sick Leave: Employees get 12 days of sick leave per calendar year.",
        "IT Security Guide > Passwords: Passwords must be at least 12 characters long.",
    ], kind="document")
    print("\nSimilarity of the question to:")
    for label, d in zip(["relevant passage", "related passage", "unrelated passage"], docs):
        print(f"   {label:18} {cosine(q, d):.3f}")
    qs = ai.embed(["Is there a WFH allowance for internet?", "Do we get money for home internet when working remotely?",
                   "Can I bring my dog to the office?"], kind="query")
    print("Question-to-question similarity (inbox grouping / saved answers):")
    print(f"   same meaning        {cosine(qs[0], qs[1]):.3f}")
    print(f"   different meaning   {cosine(qs[0], qs[2]):.3f}")
    t = ai.thresholds
    print(f"\nCurrent thresholds: retrieve={t.retrieve_min} cache={t.cache_min} group={t.group_min} "
          f"contradiction={t.contradiction_min} stale={t.stale_min}")
    print("Gemini is working.")


if __name__ == "__main__":
    main()
