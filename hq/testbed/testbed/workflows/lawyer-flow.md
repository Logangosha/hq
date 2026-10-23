---
name: lawyer-flow
domain: testbed
purpose: Have the lawyer look over a lease (uses the legal toolkit's agent; T33)
inputs:
  lease: { kind: long-text }
started_by: [human]
budget: { tokens: 60k }
steps:
  review: { agent: lawyer, input: [lease], output: [review] }
paths:
  review: { done: end }
---
The lawyer reads the lease and lists what to ask before signing.
