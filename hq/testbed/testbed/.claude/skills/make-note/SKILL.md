---
name: make-note
description: Turn a line into a note for check-note, with your comment if you sent it back
domain: testbed
inputs:
  text:    { kind: text }
  comment: { kind: long-text, optional: true, label: "What to change" }
steps: script
outputs: The note, for check-note
skills: []
started_by: [human, { workflow: { name: note-flow, step: write } }]
---
Write the note; if you sent it back with a comment, say how the comment changed it.
