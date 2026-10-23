---
name: fan-out
domain: testbed
purpose: helper starts one note-flow per item (T24)
inputs:
  items: { kind: text, label: "Items (separated by commas)" }
started_by: [human]
budget: { tokens: 80k }
steps:
  split: { agent: helper, input: [items], starts: [note-flow], output: [started] }
paths:
  split: { done: end }
---
helper starts one note-flow run per item; each is its own run, a child of this one, and waits at check-note.
