---
name: part-rollout
domain: hq
purpose: Make, change or remove a part the big way, checked, tested, then reviewed (U11, U18)
inputs:
  request: { kind: long-text, label: "Which part, and what should change?" }
started_by: [human, { agent: part-manager }]
budget: { tokens: 1M, loops: 3 }
steps:
  propose: { agent: part-manager, input: [request, comment, check-results, failures], output: [change, draft] }
  check:   { skill: check-parts, input: [change, draft], output: [check-results] }
  write-tests: { agent: tester, input: [request, draft, test-problems], output: [tests] }
  run-tests:   { skill: run-tests, input: [draft, tests], output: [test-results, failures, test-problems] }
  review:  { gate: rollout-review, input: [change, draft, check-results, test-results], output: [comment] }
  apply:   { skill: apply-part, input: [change, draft] }
paths:
  propose: { done: check }
  check:   { pass: write-tests, fail: propose }
  write-tests: { done: run-tests }
  run-tests:   { pass: review, fail: propose, bad: write-tests }
  review:  { ok: apply, change: propose, no: end }
  apply:   { done: end }
---
part-manager writes the draft and a test plan from the request; check-parts runs every check on it (a failure goes back to part-manager with the reasons); the tester writes the tests from the request, and HQ runs them itself in a scratch copy (a failed test goes back to part-manager with only what failed; a test HQ can't read goes back to the tester); it waits for your review; on OK apply-part writes it.
