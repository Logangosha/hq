---
name: work
description: "The Work list: add an item (it starts by itself), list them, close one or open it again (no tokens)"
use: >-
  For work we want done, in any place (owner, 2026-12-11): improve HQ, update the resume, a test suite for Care ATC.
  do add with text in their words and place: hq for HQ itself, else the domain it belongs to (careatc, tinker), or a
  new short name; it starts by itself. do list for what's open (closed: yes for what's closed; place to narrow it); do
  close or do open with item, its number, and why if they said. Say in one line what you did, with the item's number.
domain: hq
inputs:
  do:     { kind: pick-one, options: [add, list, close, open], check: "add an item, list them, close one or open it again" }
  text:   { kind: text, optional: true, check: "for add: what it is, in their words" }
  place:  { kind: text, optional: true, check: "for add: hq, a domain's name, or a new short one (lowercase, dashes); for list: only this place" }
  item:   { kind: number, optional: true, check: "for close and open: the item's number, from list" }
  why:    { kind: text, optional: true, check: "for close: why, if they said" }
  closed: { kind: pick-one, options: ["no", "yes"], default: "no", optional: true, check: "for list: yes for the closed ones" }
steps: script
outputs: "One line: what was added (its number, place and status), closed or opened; or the list, each with its number"
data: {}
skills: []
started_by: [human, { agent: general/advisor }]
---
The Work list (steps 7-9, owner 2026-12-11: *a place we can put our work items in and an agent can pick up on it*): one
list, each item in a place, Improve HQ its hq view. An added item starts its own chat with advisor (the general
guideline, then its place's), or waits Queued while another is Working. Kept in HQ's data/help.sqlite (hq/helping.py).
Was hq/improve (2026-12-07).
