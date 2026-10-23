---
name: fetch-flow
domain: testbed
purpose: Fetch the sample mail (fails while the mailbox is signed out)
inputs:
  who: { kind: text }
started_by: [human]
steps:
  fetch: { skill: fetch-mail, input: [who] }
paths:
  fetch: { done: end }
---
One step; it stops with the reason while the sample mailbox is signed out.
