---
name: tidy-flow
domain: testbed
purpose: Tidy a note, with a budget far too small (T23)
inputs:
  text: { kind: text }
started_by: [human]
budget: { tokens: 100 }      # far too small on purpose: it waits at over-budget
steps:
  tidy: { skill: tidy-note, input: [text] }
paths:
  tidy: { done: end }
---
One model step; its tiny budget makes it wait at over-budget.
