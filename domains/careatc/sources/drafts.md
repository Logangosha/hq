---
name: drafts
domain: careatc
purpose: Email drafts waiting for my OK
where: { folder: data/drafts.json }
kind: drafts
shape: { row: [to, subject, body] }
history: none
used_by:
  draft-email: [write]
  careatc-assistant: [read]
---
