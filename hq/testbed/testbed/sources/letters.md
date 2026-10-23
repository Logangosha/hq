---
name: letters
domain: testbed
purpose: "Letters sent (sample: they land here; nothing real goes out)"
where: { folder: data/letters.json }
kind: working
shape: { row: [to, letter] }
levels:
  act: [send]
history: none
used_by:
  send-letter: [send]
  helper: [send]
---
