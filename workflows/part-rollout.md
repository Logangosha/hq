---
name: part-rollout
domain: hq
purpose: Make, change or remove a part the big way, checked, proven by a separate tester, then reviewed (U11, U18)
inputs:
  request: { kind: long-text, label: "Which part, and what should change?" }
started_by: [human, { agent: part-manager }]
budget: { tokens: 1M, loops: 3 }
steps:
  propose: { agent: part-manager, input: [request, comment, check-results, evidence], output: [change, draft, test-plan] }
  check:   { skill: check-parts, input: [change, draft], output: [check-results] }
  test:    { agent: tester, input: [draft, test-plan], output: [evidence], tries: true }
  review:  { gate: rollout-review, input: [change, draft, check-results, test-plan, evidence], output: [comment] }
  apply:   { skill: apply-part, input: [change, draft] }
paths:
  propose: { done: check }
  check:   { pass: test, fail: propose }
  test:    { pass: review, fail: propose }
  review:  { ok: apply, change: propose, no: end }
  apply:   { done: end }
---
part-manager writes the draft and a test plan from the request; check-parts runs every check on it (a failure goes back to part-manager with the reasons); the tester tries it for real in a scratch copy and proves each line of the test plan (a failure goes back to part-manager with the evidence); it waits for your review; on OK apply-part writes it.
