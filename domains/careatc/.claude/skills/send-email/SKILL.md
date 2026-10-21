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
  careatc/outbox: [write]
skills: []
started_by: [{ workflow: { name: follow-up, step: send } }]
---
Put the email in the outbox. Sample only: nothing really goes out.
