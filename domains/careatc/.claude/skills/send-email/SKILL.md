---
name: send-email
description: Send an email I've OK'd
domain: careatc
inputs:
  to:    { kind: text }
  draft: { kind: long-text }
steps: script
outputs: The email, in the outbox
data:
  careatc/outbox: [send]
skills: []
started_by: [{ agent: careatc-assistant }, { workflow: { name: follow-up, step: send } }]
---
Send the email: an act on the outbox, so it waits at send-check unless a step gate covers it or it's pre-approved.
Sample only: the email lands in the outbox; nothing really goes out.
