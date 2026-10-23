---
name: lease-check
domain: gauchat-finances
purpose: Have the lawyer look over a lease before I sign it
inputs:
  lease: { kind: long-text }
started_by: [human]
budget: { tokens: 60k }
steps:
  review: { agent: lawyer, input: [lease], output: [review] }
paths:
  review: { done: end }
---
The lawyer reads the lease, checks the rent against my budget and lists what to ask before I sign.
