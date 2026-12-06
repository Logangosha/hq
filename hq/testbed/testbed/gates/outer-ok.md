---
name: outer-ok
domain: testbed
purpose: Read the note the inner run made
ask: "The note for {text}"
type: step
used_by:
  - workflow: { name: outer-flow, step: check }
decides: human
input: [note]
choices: { ok: end, no: end }
---
outer-flow's last step: the note note-flow made, passed up as the first step's output (2a-2, T194).
