---
name: log-note
description: Write one note, with every kind of input
domain: testbed
inputs:
  text:  { kind: text, check: "what to note" }
  more:  { kind: long-text, optional: true }
  count: { kind: number, check: "more than 0" }
  day:   { kind: date, default: today }
  kind:  { kind: pick-one, options: [Idea, Task, Other] }
steps: script
outputs: A new row in notes
data:
  testbed/notes: [write]
skills: []
started_by: [human, { agent: helper }]
---
Add one row (text, more, count, day, kind) to notes.
