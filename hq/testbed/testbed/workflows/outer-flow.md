---
name: outer-flow
domain: testbed
title: "Note, then log: {text}"
purpose: Run note-flow first and wait for it, then log its note (2a-2, T194)
inputs:
  text: { kind: text }
started_by: [human]
budget: { loops: 1 }
steps:
  first: { workflow: note-flow, label: "Make the note first", input: [text], output: [note] }
  check: { gate: outer-ok, label: "Your OK", input: [note] }
paths:
  first: { done: check }
  check: { ok: end, no: end }
---
A step that runs another workflow and waits (2a-2): note-flow runs as this run's child and waits at check-note for you;
once it's done, its note is this step's output, shown at outer-ok.
