---
name: slow-flow
domain: testbed
purpose: Three slow steps, to pause, resume and stop
inputs:
  seconds: { kind: number }
started_by: [human]
steps:
  one:   { skill: slow-step, input: [seconds] }
  two:   { skill: slow-step, input: [seconds] }
  three: { skill: slow-step, input: [seconds] }
paths:
  one:   { done: two }
  two:   { done: three }
  three: { done: end }
---
Each step waits the seconds given.
