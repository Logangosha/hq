---
name: plan
description: "Our era, seasons, season goals, sprints, to-dos and today's list: show them, set a focus or limits, add, change, carry, move or drop a goal or to-do (no tokens)"
use: >-
  *What are we doing this season?* → run it and give its lines short. *Let's do the check-in* (or it's due) → `do` show with
  `sprint` (the one ending); give your short take (what got done, what didn't, money from financial-adviser if it matters),
  say the card opens it, then offer each change in one line and do it only on our yes (*Move the museum trip to sprint 3?*,
  *Set sprint 3's focus to …?*); Start is ours (`do` sprint, `state` done) once we say so. *Let's do the season review* →
  `do` show with `season`, the same way. *Show me the sprint* / *the season* → `do` show with `view` sprint (and `sprint`)
  or `view` season (and `season`): it shows in the chat. The check-in and the review show whole in the chat and work there. A season's focus or limits → `do` season with its
  `season` (like 2026-fall). A season goal → `do` goal with `season`, `title`, the big goal it serves as `big`
  (domain#memory id) and `big_title`, and `done_when` if I say what finished looks like; changing one (status, note) →
  `do` goal with its `id` and only what changes; carrying one to the next season → `do` carry with its `id`. The era (one at
  a time, above the seasons: *The build years*) → `do` era with `title`, `until` (vague: *about 30*), `focus` or `limits`;
  *show me the era* → `do` show with `view` era. Its lines list the big goals by key (domain#id, for a season goal's `big`). Today's list (the morning brief's small things for the day:
  *deposit the check*, *call Dad*) → `do` item with `title` (and `day`, else today) to add one; ticking, unticking or taking one off →
  `do` item with its `id` and `status` done, to do or dropped. Ticking a calendar event or Suzy's pick on Today → `do` item with
  `title`, `day`, `ref` (cal:<event id>, or suzy:morning:<activity>) and `status`; a sprint to-do ticks with `do` todo. *Show me the brief* (or the day's chat opens) → `do` show with `view`
  today (and `day` for another day's list): the morning brief shows in the chat. Suzy's day (her morning outing and afternoon activity, each with a backup) →
  `do` suzy with `day` (else today), `slot` (morning, morning_backup, afternoon, afternoon_backup) and `title`; an empty title clears it. A morning or afternoon pick is also a calendar event (*Suzy: Park*, 9:00 or 16:00), changed or removed with it.
  Suzy's list of activities (what those picks choose from) → `do` activity: add one with `title`, `where` (outside or inside),
  `paid` yes or no, `needs_yes` yes or no and a short `tag` (Wed); change one with its `id` and only what changes;
  take one off with its `id` and `status` dropped. The week plan (Sunday to Saturday) → `do` week with `day` (any day in it):
  `focus` for what the week is about, `state` done once we're done planning; *Show me the week* → `do` show with `view` week (and `day`, any day in it): each day's list items and sprint to-dos.
domain: general
inputs:
  do:        { kind: pick-one, options: [show, era, season, goal, carry, sprint, todo, move, item, suzy, activity, week], default: show, check: "show; the era, a season, a season goal or carry one on; a sprint's focus, a to-do, or move one to the next sprint; an item on a day's list; Suzy's plan for a day; an activity on Suzy's list; the week plan" }
  season:    { kind: text, optional: true, check: "the season, like 2026-fall or 2027-winter" }
  focus:     { kind: text, optional: true, check: "era, season or sprint: its focus, one line; week: what it's about" }
  until:     { kind: text, optional: true, check: "era: about when it ends, vague on purpose (about 30)" }
  sprint:    { kind: number, optional: true, check: "sprint or todo: the sprint's number (sprint 1 starts 2026-10-25)" }
  limits:    { kind: long-text, optional: true, check: "era or season: one limit a line; after | when it ends (No pay until 01-11 | 2027-01-11)" }
  state:     { kind: pick-one, options: [draft, on, done], optional: true, check: "season: draft while it's set up, on once started; sprint: done once checked in; era: done when it ends; week: done once planned" }
  view:      { kind: pick-one, options: [check-in, review, sprint, season, era, due, today, week], optional: true, check: "show: the check-in (with sprint) or season review (with season), the sprint, season or era itself, what's due (the Sunday schedule), today's brief or the week plan; it shows in the chat" }
  went:      { kind: long-text, optional: true, check: "season or sprint: how it went, a few lines (the review's or check-in's journal)" }
  id:        { kind: number, optional: true, check: "goal or carry: the season goal's #; todo or move: the to-do's #; item: its # on the list; activity: its # on Suzy's list; era: its # (else the one we're in)" }
  title:     { kind: text, optional: true, check: "goal, todo or item: what it is, e.g. Baby arrives safely, Car seat installed, Call Dad; era: its name, e.g. The build years; suzy: the activity, or empty to clear" }
  goal:      { kind: text, optional: true, check: "todo: the season goal's # it serves, or none (a one-off)" }
  day:       { kind: text, optional: true, check: "todo: the day it's planned, like 2026-11-19, or - for no day; item or suzy: its day (else today); show today or week: which day or week (else today)" }
  where:     { kind: pick-one, options: [outside, inside], optional: true, check: "activity: outside or inside" }
  paid:      { kind: pick-one, options: ["yes", "no"], optional: true, check: "activity: costs money" }
  needs_yes: { kind: pick-one, options: ["yes", "no"], optional: true, check: "activity: needs someone else's yes first" }
  tag:       { kind: text, optional: true, check: "activity: a short tag, like Wed or errand (empty for none)" }
  ref:       { kind: text, optional: true, check: "item: what a tick on Today stands for (cal:<event id>, suzy:morning:<activity>)" }
  slot:      { kind: pick-one, options: [morning, morning_backup, afternoon, afternoon_backup], optional: true, check: "suzy: which of her day's picks" }
  big:       { kind: text, optional: true, check: "goal: the big goal it serves, as domain#memory id; none for a goal of its own" }
  big_title: { kind: text, optional: true, check: "goal: that big goal's words" }
  status:    { kind: pick-one, options: [to do, doing, waiting, done, dropped], optional: true, check: "goal, todo or item: where it stands (waiting: on someone else, to-dos only; an item is to do, done or dropped)" }
  done_when: { kind: text, optional: true, check: "goal: what finished looks like" }
  note:      { kind: text, optional: true, more: true, check: "goal or todo: where it stands, in a few words" }
steps: script
outputs: "Every season with its goals, each sprint's to-dos, and what changed"
data:
  general/plan: [read, write]
  general/calendar: [read, write]  # Suzy's picks are calendar events too (owner, 2026-11-29)
skills: []
guides: [goals]  # 12d-5b-4: HQ hands it What guides us' goals, so its lines list the era's big goals
started_by: [human, { agent: advisor }, { schedule: { every: 2 weeks, from: 2026-11-08, at: "06:00", show: ready, input: { do: show, view: due } } }]  # 12d-6: the check-in every 2nd Sunday morning (owner, 2026-11-16)
---
Our era (12d-5b), seasons and season goals (12d-1), sprints and to-dos (12d-2), and the morning brief's Today's list (D2). HQ's season and sprint pages run it for every change you make there, so each one is in History.

Each season and season goal is kept as rows in `plan`: a change writes a new row with the same kind and id, and the
latest row is the thing now (nothing is ever edited). A season is made of whole sprints: Fall 2026 is 10-25 – 12-19 (sprints run Sunday to the second Saturday).
Starting a season (`state: on`) closes the one before it.
