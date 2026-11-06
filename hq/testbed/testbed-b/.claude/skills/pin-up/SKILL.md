---
name: pin-up
description: Pin a line on the board
domain: testbed-b
inputs:
  text: { kind: text }
steps: script
outputs: A new row on board
data:
  testbed-b/board: [write]
skills: []
started_by: [human, { agent: testbed/helper }, { agent: lawyer }]
---
Add one row to board.
