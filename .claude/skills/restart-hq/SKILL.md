---
name: restart-hq
description: "Make a change live: a Work item's own branch, or the try copy's files, into HQ; HQ restarts when it's safe (no tokens)"
use: >-
  Only after the person tried it and said yes to going live (owner, 2026-12-08). A Work item with its own copy (its
  first message names its branch, step 9 slice 4): do bring with why starting with its number (#31 …); it waits its
  turn and HQ makes it live by itself, one at a time: catches its branch up, runs its tests, brings it in, closes it
  and restarts HQ when nothing is working. Never do restart after it; if it stops, HQ says why in this chat. Otherwise
  (the try copy): do bring, with why (the
  change in a few words, with the line's number): copies the try copy's changed files into HQ's folder and commits only
  those; it stops if one of them has other uncommitted work. do restart: restarts HQ when nothing else is working, in a
  few seconds; your reply ends with it, and their next message picks this chat up again. Say that in one line first.
domain: hq
inputs:
  do:  { kind: pick-one, options: [bring, restart], check: "bring the try copy's change over, or restart HQ" }
  why: { kind: text, optional: true, check: "for bring: the change in a few words, with the line's number" }
steps: script
outputs: "One line: what was brought (and its commit), or that HQ restarts, or why not"
data: {}
skills: []
started_by: [human, { agent: general/advisor }]
---
Going live (step 6b-5, owner 2026-12-08: *restart only when nothing's running, after my OK*): hq/golive.py. It never
touches another session's uncommitted files and never deletes one.
