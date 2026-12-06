---
name: part-rollout
domain: hq
title: "{change}"
purpose: Make, change or remove a part the big way, checked, tested, then reviewed (U11, U18)
inputs:
  request: { kind: long-text, label: "Which part, and what should change?" }
  change:  { kind: text, label: "The change, in one line", optional: true }
  draft:   { kind: long-text, label: "The draft, if there is one (else part-manager writes it)", optional: true }
started_by: [human, { agent: part-manager }]
budget: { tokens: 1M, loops: 3 }
steps:
  check:       { skill: check-parts, label: "Check it", input: [change, draft], output: [check-results] }
  write-tests: { agent: tester, label: "Write tests", input: [request, draft, test-problems], output: [tests] }
  run-tests:   { skill: run-tests, label: "Run tests", input: [draft, tests], output: [test-results, failures, test-problems] }
  review:      { gate: rollout-review, label: "Your review", input: [change, draft, check-results, test-results], output: [comment] }
  apply:       { skill: apply-part, label: "Write it", input: [change, draft] }
  propose:     { agent: part-manager, label: "Fix it", input: [request, draft, comment, check-results, failures], output: [change, draft] }
paths:
  check:       { pass: write-tests, fail: propose }
  write-tests: { done: run-tests }
  run-tests:   { pass: review, fail: propose, bad: write-tests }
  review:      { ok: apply, change: propose, no: end }
  apply:       { done: end }
  propose:     { done: check }
---
It starts at check, with the draft part-manager wrote in your session (step 18c, owner 2026-10-23: the session already has the context, so the draft isn't written twice). Started from HQ with only a request, check finds no draft and part-manager writes it here. check-parts runs every check (a failure goes to part-manager with the reasons); the tester writes the tests from the request, and HQ runs them itself in a scratch copy (a failed test goes to part-manager with only what failed; a test HQ can't read goes back to the tester); it waits for your review; on OK apply-part writes it. part-manager's propose step only fixes: a failed check, a failed test or your comment.
