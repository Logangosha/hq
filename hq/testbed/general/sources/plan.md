---
name: plan
domain: general
purpose: "Our era, seasons, season goals, sprints and to-dos (12d), the morning brief's list items, Suzy's days and her activities (D2, D3): one row each time one is set up or changed; the latest row for a kind and id is the thing now"
where: { folder: data/plan.json }
kind: working
shape: { row: [kind, id, name, start, end, focus, limits, state, season, title, big, status, done_when, note, from, sprint, goal, day, went, until, morning, morning_backup, afternoon, afternoon_backup, where, tag, yes, paid, ref] }
history: none
used_by:
  plan: [read, write]
  suggest: [read]
  calendar: [read]  # each day's list items and sprint to-dos on the calendar (owner, 2026-12-08)
---
