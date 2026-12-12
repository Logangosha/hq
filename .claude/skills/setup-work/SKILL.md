---
name: setup-work
description: "A place's notes: how we work there, in our words, read by every work item there (no tokens)"
use: >-
  Each place (hq, a domain, a one-off like resume) has notes on how we work on it (owner, 2026-12-12: *write it down,
  keep it updated, and let the agent see that information*): where it is, how to try a change, how it goes live,
  anything never to do. do read with place; do save with place and text, the whole notes, after their yes (a place
  with no notes asks first, before a change); do add with place and text, one line, when they said a rule for it and
  said yes to keeping it; do list for the places that have notes. Say in one line what you did.
domain: hq
inputs:
  do:    { kind: pick-one, options: [read, save, add, list], check: "read a place's notes, save them whole, add one line, or list the places with notes" }
  place: { kind: text, optional: true, check: "hq, a domain's name, or a one-off place's short name (lowercase, dashes)" }
  text:  { kind: long-text, optional: true, check: "for save: the whole notes, in their words; for add: one line" }
steps: script
outputs: "One line: what was saved or added, and where; or the notes; or the places with notes"
data: {}
skills: []
started_by: [human, { agent: general/advisor }]
---
A place's notes (step 9 slice 2, owner 2026-12-12): plain words, not a form. Kept where its work items already read
them: hq's in hq/working-on-hq.md, a domain's in working-on.md in its folder, a one-off place's in HQ's
data/places/<place>.md (hq/helping.py). One line HQ itself reads: *Own copy: branch* (each item its own git branch,
folder and port).
