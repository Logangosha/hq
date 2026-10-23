---
name: check-note
domain: testbed
purpose: Read a note before the run ends
type: step
used_by:
  - workflow: { name: note-flow, step: check }
decides: human
input: [note]
choices: { ok: end, change: write, no: end }
comment: { change: required }
---
OK ends the run; Change sends it back to write with your comment; No ends it.
