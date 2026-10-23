---
name: slow-step
description: Wait a few seconds, so a run can be paused, resumed and stopped mid-way
domain: testbed
inputs:
  seconds: { kind: number, check: "1 to 20" }
steps: script
outputs: How long it waited
skills: []
started_by: [human, { workflow: { name: slow-flow, step: one } }, { workflow: { name: slow-flow, step: two } }, { workflow: { name: slow-flow, step: three } }]
---
Wait the seconds given, then say so.
