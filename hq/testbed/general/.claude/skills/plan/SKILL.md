---
name: plan
description: "Our seasons, season goals, sprints and to-dos: show them, set a focus or limits, add, change, carry, move or drop a goal or to-do (no tokens)"
use: >-
  *What are we doing this season?* → run it and give its lines short. A season's focus or limits → `do` season with its
  `season` (like 2026-fall). A season goal → `do` goal with `season`, `title`, the big goal it serves as `big`
  (domain#memory id) and `big_title`, and `done_when` if I say what finished looks like; changing one (status, note) →
  `do` goal with its `id` and only what changes; carrying one to the next season → `do` carry with its `id`.
domain: general
inputs:
  do:        { kind: pick-one, options: [show, season, goal, carry, sprint, todo, move], default: show, check: "show; a season, a season goal or carry one on; a sprint's focus, a to-do, or move one to the next sprint" }
  season:    { kind: text, optional: true, check: "the season, like 2026-fall or 2027-winter" }
  focus:     { kind: text, optional: true, check: "season or sprint: its focus, one line" }
  sprint:    { kind: number, optional: true, check: "sprint or todo: the sprint's number (sprint 1 starts 2026-10-26)" }
  limits:    { kind: long-text, optional: true, check: "season: one limit a line; after | when it ends (No pay until 01-11 | 2027-01-11)" }
  state:     { kind: pick-one, options: [draft, on, done], optional: true, check: "season: draft while it's set up, on once started" }
  id:        { kind: number, optional: true, check: "goal or carry: the season goal's #; todo or move: the to-do's #" }
  title:     { kind: text, optional: true, check: "goal or todo: what it is, e.g. Baby arrives safely, Car seat installed" }
  goal:      { kind: text, optional: true, check: "todo: the season goal's # it serves, or none (a one-off)" }
  day:       { kind: text, optional: true, check: "todo: the day it's planned, like 2026-11-19, or - for no day" }
  big:       { kind: text, optional: true, check: "goal: the big goal it serves, as domain#memory id; none for a goal of its own" }
  big_title: { kind: text, optional: true, check: "goal: that big goal's words" }
  status:    { kind: pick-one, options: [to do, doing, waiting, done, dropped], optional: true, check: "goal or todo: where it stands (waiting: on someone else, to-dos only)" }
  done_when: { kind: text, optional: true, check: "goal: what finished looks like" }
  note:      { kind: text, optional: true, more: true, check: "goal or todo: where it stands, in a few words" }
steps: script
outputs: "Every season with its goals, each sprint's to-dos, and what changed"
data:
  general/plan: [read, write]
skills: []
started_by: [human]  # advisor joins with 12d-3
---
Our seasons and season goals (12d-1), sprints and to-dos (12d-2). HQ's season and sprint pages run it for every change you make there, so each one is in History.

Each season and season goal is kept as rows in `plan`: a change writes a new row with the same kind and id, and the
latest row is the thing now (nothing is ever edited). A season is made of whole sprints: Fall 2026 is 10-26 – 12-20.
