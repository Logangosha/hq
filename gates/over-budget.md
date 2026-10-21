---
name: over-budget
domain: hq
purpose: Decide what happens when a run goes past its budget
type: rule
used_by:
  - rule: over-budget              # Budgets nest: a run past its budget pauses here
decides: human
input: [the run, what it used, its limit]   # from the rule
choices: { stop: end, extend: back to the paused step }
comment: { extend: "Extend by" }   # how much more
---
Opens when a workflow run goes past its token budget, or one of its agent steps past the agent's own. Stop ends the run; Extend raises the limit by the amount you write (e.g. 10k) and the run goes on.
