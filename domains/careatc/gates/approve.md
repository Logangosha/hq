---
name: approve
domain: careatc
purpose: Read a follow-up email before it goes out
type: step
used_by:
  - workflow: { name: follow-up, step: approve }
decides: human
input: [to, draft]
choices: { ok: send, change: draft, no: end }
comment: { change: required }
covers: [careatc/outbox: send]
---
You see who it goes to and the draft. OK sends it (this OK covers the send, so send-check doesn't ask again); Change has it redrafted with your comment; No ends the run, nothing sent.
