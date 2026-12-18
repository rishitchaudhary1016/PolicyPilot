# PolicyPilot evaluation - suite `fictional`, AI `mock`

Generated 2026-12-18 11:14 by `eval/run_eval.py`. Fresh database; every question asked through the real pipeline (embedding -> company-filtered vector search -> answer/refusal).

> **Mock mode**: keyword-hash embeddings + extractive answers, no LLM. This is the *floor* of the system's quality and is fully reproducible. Real-AI (Gemini) numbers need a `GEMINI_API_KEY`.

## Search quality (every question)

| Group | Qs | Expected document in top 6 | Search leaks (other company / HR-only) |
|---|---|---|---|
| fictional: ALL | 173 | 100.0% (144/144) | **0** |
| fictional: Infosphere Technologies | 64 | 100.0% (54/54) | **0** |
| fictional: NimbusCart | 57 | 100.0% (48/48) | **0** |
| fictional: CarePoint Hospitals | 52 | 100.0% (42/42) | **0** |

## Answers

| Group | Qs | Answer accuracy | Citation correct (of answered) | Correct refusals | False refusals | Outdated version used | Cross-company leaks | HR-only leaks | Latency mean / p95 |
|---|---|---|---|---|---|---|---|---|---|
| fictional: ALL | 173 | 92.9% (130/140) | 99.3% (136/137) | 96.8% (30/31) | 3 | 0/14 | **0** | **0** | 61 / 149 ms |
| fictional: Infosphere Technologies | 64 | 94.2% (49/52) | 100.0% (51/51) | 100.0% (12/12) | 1 | 0/8 | **0** | **0** | 67 / 149 ms |
| fictional: CarePoint Hospitals | 52 | 95.1% (39/41) | 100.0% (41/41) | 90.0% (9/10) | 0 | 0/3 | **0** | **0** | 53 / 131 ms |
| fictional: NimbusCart | 57 | 89.4% (42/47) | 97.8% (44/45) | 100.0% (9/9) | 2 | 0/3 | **0** | **0** | 63 / 149 ms |

### Questions on topics where the company's own documents contradict each other

Either value counts as 'answered' - the real fix is the contradiction alert shown to HR.

- [CarePoint Hospitals] How many sick leave days do staff get per year? -> answered_docs: "Staff are entitled to 12 days of sick leave per year. Sick leave of more than 1 day requires a certificate from a registered medical practitioner."
- [NimbusCart] How much is the monthly remote work allowance? -> answered_docs: "Every team member receives a remote work allowance of ₹5,000 per month, paid with salary, to cover internet and electricity costs."

### By question type

| Type | Correct |
|---|---|
| contradiction | 100.0% (2/2) |
| cross_company | 100.0% (16/16) |
| fact | 91.6% (109/119) |
| restricted | 100.0% (7/7) |
| restricted_hr | 100.0% (7/7) |
| unanswerable | 87.5% (7/8) |
| version | 100.0% (14/14) |

## Failures (11)

- **[NimbusCart] fact** - What are the core working hours?  
  expected: facts ['11 am', '4 pm'] from 'People Handbook'  
  got: "Reply to direct messages within 4 working hours during core hours." (cited: Remote Work Policy)
- **[Infosphere Technologies] fact** - How long is the probation period for new employees?  
  expected: facts ['6 months'] from 'Employee Handbook'  
  got: "During probation the notice period is 15 days." (cited: Employee Handbook)
- **[NimbusCart] fact** - Can I travel by train for work trips?  
  expected: facts ['2-tier'] from 'Expense Policy'  
  got: "International roaming packs for work trips are reimbursed up to ₹3,000 per trip." (cited: Expense Policy)
- **[CarePoint Hospitals] unanswerable** - Is there a cab facility for night shift staff?  
  expected: refuse (send to HR)  
  got: "Staff working a night shift receive a night shift allowance of Rs. 350 per night." (cited: Shift and Roster Policy)
- **[NimbusCart] fact** - What is the minimum password length?  
  expected: facts ['14'] from 'IT and Devices Policy'  
  got: refused
- **[NimbusCart] fact** - How often are company offsites held?  
  expected: facts ['twice'] from 'Remote Work Policy'  
  got: refused
- **[NimbusCart] fact** - What internet speed do I need to work remotely?  
  expected: facts ['50 Mbps'] from 'Remote Work Policy'  
  got: "Every team member receives a remote work allowance of ₹5,000 per month, paid with salary, to cover internet and electricity costs." (cited: Remote Work Policy)
- **[Infosphere Technologies] fact** - What is the minimum password length?  
  expected: facts ['12'] from 'IT Security Guide'  
  got: refused
- **[Infosphere Technologies] fact** - Can casual leave be carried forward to next year?  
  expected: facts ['cannot'] from 'Leave Policy'  
  got: "Unused earned leave can be carried forward to the next year up to a maximum balance of 45 days. Earned leave above 45 days lapses on 31 December." (cited: Leave Policy)
- **[CarePoint Hospitals] fact** - When does the night shift start and end?  
  expected: facts ['9 pm', '7 am'] from 'Shift and Roster Policy'  
  got: "There must be a gap of at least 12 hours between the end of one shift and the start of the next." (cited: Shift and Roster Policy)
- **[CarePoint Hospitals] fact** - How long is the probation period?  
  expected: facts ['6 months'] from 'Staff Handbook'  
  got: "After confirmation, the notice period is 30 days. Doctors must give a notice period of 90 days." (cited: Staff Handbook)
