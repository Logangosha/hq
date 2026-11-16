---
name: plan
description: "Our seasons and their season goals: show them, set a season's focus and limits, add, change, carry or drop a season goal (no tokens)"
use: >-
  *What are we doing this season?* → run it and give its lines short. A season's focus or limits → `do` season with its
  `season` (like 2026-fall). A season goal → `do` goal with `season`, `title`, the big goal it serves as `big`
  (domain#memory id) and `big_title`, and `done_when` if I say what finished looks like; changing one (status, note) →
  `do` goal with its `id` and only what changes; carrying one to the next season → `do` carry with its `id`.
domain: general
inputs:
  do:        { kind: pick-one, options: [show, season, goal, carry], default: show, check: "show, or change a season, a season goal, or carry one to the next season" }
  season:    { kind: text, optional: true, check: "the season, like 2026-fall or 2027-winter" }
  focus:     { kind: text, optional: true, check: "season: its focus, one line" }
  limits:    { kind: long-text, optional: true, check: "season: one limit a line; after | when it ends (No pay until 01-11 | 2027-01-11)" }
  state:     { kind: pick-one, options: [draft, on, done], optional: true, check: "season: draft while it's set up, on once started" }
  id:        { kind: number, optional: true, check: "goal or carry: the season goal's #" }
  title:     { kind: text, optional: true, check: "goal: what it is, e.g. Baby arrives safely" }
  big:       { kind: text, optional: true, check: "goal: the big goal it serves, as domain#memory id; none for a goal of its own" }
  big_title: { kind: text, optional: true, check: "goal: that big goal's words" }
  status:    { kind: pick-one, options: [to do, doing, done, dropped], optional: true, check: "goal: where it stands" }
  done_when: { kind: text, optional: true, check: "goal: what finished looks like" }
  note:      { kind: text, optional: true, more: true, check: "goal: where it stands, in a few words" }
steps: script
outputs: "Every season with its goals, and what changed"
data:
  general/plan: [read, write]
skills: []
started_by: [human]  # advisor joins with 12d-3
---
Our seasons and season goals (12d-1). HQ's season page runs it for every change you make there, so each one is in History.

Each season and season goal is kept as rows in `plan`: a change writes a new row with the same kind and id, and the
latest row is the thing now (nothing is ever edited). A season is made of whole sprints: Fall 2026 is 10-26 – 12-20.
