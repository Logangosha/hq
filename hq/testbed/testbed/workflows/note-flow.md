---
name: note-flow
domain: testbed
purpose: Make a note and wait for your OK
inputs:
  text: { kind: text }
started_by: [human, { agent: helper }, { workflow: { name: outer-flow, step: first } }]
budget: { loops: 1 }
steps:
  write: { skill: make-note, input: [text, comment], output: [note] }
  check: { gate: check-note, input: [note], output: [comment] }
paths:
  write: { done: check }
  check: { ok: end, change: write, no: end }
---
make-note writes the note; it waits at check-note. Change sends it back with your comment; OK ends it.
