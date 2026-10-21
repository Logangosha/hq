---
name: send-check
domain: careatc
purpose: Read an email before it goes out, wherever it's sent from
type: action
used_by:
  - source: { name: careatc/outbox, act: send }
decides: human
input: [to, email]                 # from the act
choices: { ok: send, no: don't send }
comment: { no: optional }
---
Opens every time an email is about to be sent, unless a step gate in the run already covered it (follow-up's approve) or the agent sending it has a pre-approval for it.
