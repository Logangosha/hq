---
name: letter-check
domain: testbed
purpose: Read a letter before it goes out
type: action
used_by:
  - source: { name: testbed/letters, act: send }
decides: human
input: [to, letter]
choices: { ok: send, no: don't send }
comment: { no: optional }
---
Opens every time a letter is about to be sent, unless the agent sending it is pre-approved for it.
