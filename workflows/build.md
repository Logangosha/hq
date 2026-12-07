---
# Built by HQ from the build toolkit's build and this domain's toolkits/build/build.md. Don't edit it: change those.
name: build
domain: hq
from: build/build
title: '{change}'
purpose: Build one change in this domain, the same way in every domain with Build on (owner, 2026-12-04)
inputs:
  change: {kind: text, label: 'What should change, in one line'}
  request: {kind: long-text, label: 'More about it, if you like', optional: true}
started_by: [human]
budget: {tokens: 1M, loops: 3}
steps:
  plan:
    agent: builder
    label: Plan
    input: [change, request, comment]
    output: [plan, details]
  plan-ok:
    gate: plan-review
    label: Your OK
    input: [change, plan, details]
    output: [comment]
paths:
  plan: {done: plan-ok}
  plan-ok: {ok: end, change: plan, 'no': end}
---
The build workflow (build plan › HQ learns › One build workflow, any domain; the page drawn in chat 2026-12-06: *this
looks nice … lets go with it*). Part of the Build toolkit (owner, 2026-12-07: a toolkit holds workflows and gates too):
each domain that turns Build on gets it as is, so it runs in that domain, and Build being on means the domain is set
up. Plan: the domain's own builder reads the domain and writes the plan: four plain lines for you (what changes, how
we'll know with its number, the tests, what it won't touch) and the details for itself, folded. It waits for your OK at
plan-review: Change sends your comment back to Plan; No ends it. Build, Test, Update ready and Live come next (2b-2,
2b-3); until then OK ends the run with the plan kept.
