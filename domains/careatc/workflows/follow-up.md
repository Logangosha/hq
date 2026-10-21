---
name: follow-up
domain: careatc
purpose: Turn who and what into an email draft that has the facts right
inputs:
  to:    { kind: text, check: "a known contact" }
  topic: { kind: long-text }
started_by: [human]
budget: { tokens: 150k, loops: 1 }
steps:
  brief: { agent: careatc-assistant, input: [to, topic], output: [about] }
  draft: { skill: draft-email, input: [to, about] }
paths:
  brief: { done: draft }
  draft: { done: end }
---
careatc-assistant first works out what the email should say, from the job facts; then draft-email writes it and saves it in drafts.
