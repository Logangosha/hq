---
name: tidy-note
description: Tidy one line into a short, clear note (a model skill, on haiku)
domain: testbed
inputs:
  text: { kind: text }
steps: model
model: haiku
budget: { tokens: 30k }
outputs: The tidied note
skills: []
started_by: [human, { workflow: { name: tidy-flow, step: tidy } }]
---
Rewrite the line as one short, clear note. Fix spelling; add nothing.
