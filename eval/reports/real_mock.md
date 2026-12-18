# PolicyPilot evaluation - suite `real`, AI `mock`

Generated 2026-12-18 11:14 by `eval/run_eval.py`. Fresh database; every question asked through the real pipeline (embedding -> company-filtered vector search -> answer/refusal).

> **Mock mode**: keyword-hash embeddings + extractive answers, no LLM. This is the *floor* of the system's quality and is fully reproducible. Real-AI (Gemini) numbers need a `GEMINI_API_KEY`.

## Search quality (every question)

| Group | Qs | Expected document in top 6 | Search leaks (other company / HR-only) |
|---|---|---|---|
| real: ALL | 58 | 100.0% (47/47) | **0** |
| real: Basecamp (37signals) handbook | 34 | 100.0% (28/28) | **0** |
| real: GitLab handbook (excerpt) | 24 | 100.0% (19/19) | **0** |

## Answers

| Group | Qs | Answer accuracy | Citation correct (of answered) | Correct refusals | False refusals | Outdated version used | Cross-company leaks | HR-only leaks | Latency mean / p95 |
|---|---|---|---|---|---|---|---|---|---|
| real: ALL | 58 | 78.7% (37/47) | 97.7% (43/44) | 100.0% (11/11) | 3 | 0/0 | **0** | **0** | 183 / 639 ms |
| real: GitLab handbook (excerpt) | 24 | 78.9% (15/19) | 94.7% (18/19) | 100.0% (5/5) | 0 | 0/0 | **0** | **0** | 242 / 339 ms |
| real: Basecamp (37signals) handbook | 34 | 78.6% (22/28) | 100.0% (25/25) | 100.0% (6/6) | 3 | 0/0 | **0** | **0** | 141 / 639 ms |

### By question type

| Type | Correct |
|---|---|
| cross_company | 100.0% (7/7) |
| fact | 78.7% (37/47) |
| unanswerable | 100.0% (4/4) |

## Failures (10)

- **[GitLab handbook (excerpt)] fact** - What is the limit for a co-working daily office pass?  
  expected: facts ['100'] from 'Expenses'  
  got: answered without the expected fact (handbook text omitted; cited: Expenses)
- **[Basecamp (37signals) handbook] fact** - Which Linux setup should people writing Ruby for product run?  
  expected: facts ['Omarchy'] from 'Getting Started'  
  got: refused
- **[Basecamp (37signals) handbook] fact** - How much life insurance cover do employees get?  
  expected: facts ['400000'] from 'Benefits and Perks'  
  got: refused
- **[Basecamp (37signals) handbook] fact** - How often can employees take a sabbatical?  
  expected: facts ['three years', '3 years'] from 'Benefits and Perks'  
  got: answered without the expected fact (handbook text omitted; cited: Benefits and Perks)
- **[GitLab handbook (excerpt)] fact** - How far in advance should international flights be booked?  
  expected: facts ['21 days'] from 'Expenses'  
  got: answered without the expected fact (handbook text omitted; cited: Expenses)
- **[GitLab handbook (excerpt)] fact** - How far in advance should domestic flights be booked?  
  expected: facts ['14 days'] from 'Expenses'  
  got: answered without the expected fact (handbook text omitted; cited: Expenses)
- **[Basecamp (37signals) handbook] fact** - What is the maximum length of the work week?  
  expected: facts ['40'] from 'How We Work'  
  got: refused
- **[Basecamp (37signals) handbook] fact** - What share of profits is shared with employees?  
  expected: facts ['10%', '10 percent'] from 'Benefits and Perks'  
  got: answered without the expected fact (handbook text omitted; cited: Benefits and Perks)
- **[Basecamp (37signals) handbook] fact** - Can I do an occasional paid speaking gig on the side?  
  expected: facts ['fine', 'OK', 'allowed', 'yes'] from 'Moonlighting'  
  got: answered without the expected fact (handbook text omitted; cited: Moonlighting)
- **[GitLab handbook (excerpt)] fact** - What is the monthly limit for a coworking space?  
  expected: facts ['700'] from 'Expenses'  
  got: answered without the expected fact (handbook text omitted; cited: Expenses)
