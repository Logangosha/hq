---
name: follow-up
domain: careatc
purpose: Turn who and what into an email that has the facts right, sent after my OK
inputs:
  to:    { kind: text, check: "a known contact" }
  topic: { kind: long-text }
started_by: [human, { agent: careatc-assistant }]
budget: { tokens: 12k, loops: 1 }      # low on purpose (T23): every run pauses at over-budget
steps:
  brief:   { agent: careatc-assistant, input: [to, topic], output: [about] }
  draft:   { skill: draft-email, input: [to, about, comment], output: [draft] }
  approve: { gate: approve, input: [to, draft], output: [comment] }
  send:    { skill: send-email, input: [to, draft] }
paths:
  brief:   { done: draft }
  draft:   { done: approve }
  approve: { ok: send, change: draft, no: end }
  send:    { done: end }
---
careatc-assistant first works out what the email should say, from the job facts; then draft-email writes it, and it waits for my OK. Change redrafts it with my comment; OK sends it.
