---
name: calendar
domain: general
purpose: "Sample calendar: our events, one row each time one is added, changed or removed; the latest row for an id is the event"
where: { folder: data/calendar.json }
kind: working
shape: { row: [id, date, time, title, note, removed, every, count, until, days, each, nth, weekday, ends, skip, moved, suzy] }  # suzy: <day>:<slot>, the event of her pick (owner, 2026-11-29)
history: none
used_by:
  suggest: [read]
  calendar: [read, write]
  plan: [read, write]
---
