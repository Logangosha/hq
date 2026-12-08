---
name: improve
description: "Improve HQ's list: add a line, list the open or closed ones, close one or open it again (no tokens)"
use: >-
  For what's broken in HQ, what gets in the way or what would be better (owner, 2026-12-07). do add with kind (broke,
  friction or idea) and text in their words; do list for what's open (closed: yes for what's closed); do close or do open
  with line, its number, and why if they said. Say in one line what you did, with the line's number.
domain: hq
inputs:
  do:     { kind: pick-one, options: [add, list, close, open], check: "add a line, list them, close one or open it again" }
  kind:   { kind: pick-one, options: [broke, friction, idea], optional: true, check: "for add: something broke, friction or an idea" }
  text:   { kind: text, optional: true, check: "for add: what it is, in their words" }
  line:   { kind: number, optional: true, check: "for close and open: the line's number, from list" }
  why:    { kind: text, optional: true, check: "for close: why, if they said" }
  closed: { kind: pick-one, options: ["no", "yes"], default: "no", optional: true, check: "for list: yes for the closed ones" }
steps: script
outputs: "One line: what was added, closed or opened; or the list, each line with its number"
data: {}
skills: []
started_by: [human, { agent: general/advisor }]
---
Improve HQ's list (owner, 2026-12-07: *advisor can create new issues in Improve HQ … look up what's open and what's closed …
set it to open or to closed*): the same lines as Tell HQ on Improve HQ, each only open or closed. Nothing works on a
line by itself. Kept in HQ's data/help.sqlite (hq/helping.py).
