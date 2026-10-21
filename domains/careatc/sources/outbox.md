---
name: outbox
domain: careatc
purpose: "Emails sent (sample: they land here; no real email goes out)"
where: { folder: data/outbox.json }
kind: working
shape: { row: [to, email] }
levels:
  act: [send]                      # sample: sending puts the email here
history: none
used_by:
  send-email: [send]
  careatc-assistant: [send]
---
