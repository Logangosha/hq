---
name: build
toolkit: build
title: "{change}"
purpose: Build one change in this domain, the same way in every domain with Build on (owner, 2026-12-04)
inputs:
  change:  { kind: long-text, label: "What should change?" }
started_by: [human]
budget: { tokens: 1M, loops: 3 }
result: { built: "What changed", tests: "Tests" }
steps:
  plan:    { agent: builder, label: "Plan", input: [change, comment], output: [plan, details] }
  plan-ok: { gate: plan-review, label: "Your OK", input: [change, plan, details], output: [comment] }
  build:   { agent: builder, label: "Build", copy: true, input: [change, plan, details, copy, failed, comment], output: [built, try] }
  test:    { agent: builder, label: "Test", copy: true, input: [change, plan, details, built, copy], output: [tests, failed] }
  try:     { gate: try-review, label: "Try it", input: [built, tests, try], output: [comment] }
paths:
  plan:    { done: plan-ok }
  plan-ok: { ok: build, change: plan, no: end }
  build:   { done: test }
  test:    { pass: try, fail: build }
  try:     { fix: build, replan: plan, throw: end }
---
The build workflow (build plan › HQ learns › One build workflow, any domain; the page drawn in chat 2026-12-06: *this
looks nice … lets go with it*). Part of the Build toolkit (owner, 2026-12-07: a toolkit holds workflows and gates too):
one box, *What should change?* (owner, 2026-12-07: *why not just one?*), the run named by its first line;
each domain that turns Build on gets it as is, so it runs in that domain, and Build being on means the domain is set
up. Plan: the domain's own builder reads the domain and writes the plan: four plain lines for you (what changes, how
we'll know with its number, the tests, what it won't touch) and the details for itself, folded. It waits for your OK at
plan-review: Change sends your comment back to Plan; No ends it. OK goes on to Build (2b-2): the builder makes the change in the
run's own copy, which HQ makes for it and removes when the run ends. Test runs every test there, by kind; a real
failure goes back to Build with what failed, at most 3 times (budget loops), then the run stops and asks. Then it waits at
*Ready to try* (try-review): Try it opens the copy on its own port in a new tab (a domain living in HQ, in a copy
of HQ); Fix it sends your note back to Build; Different plan sends it back to Plan, with a fresh copy; Throw it away
ends the run and removes the copy. Update ready and Live come with 2b-3.
