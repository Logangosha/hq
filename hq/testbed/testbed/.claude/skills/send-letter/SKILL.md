---
name: send-letter
description: "Send a letter (sample: it lands in letters)"
domain: testbed
inputs:
  to:     { kind: text }
  letter: { kind: long-text }
steps: script
outputs: The letter, in letters
data:
  testbed/letters: [send]
skills: []
started_by: [human, { agent: helper }]
---
Send the letter: an act on letters, so it waits at letter-check unless the agent sending it is pre-approved.
