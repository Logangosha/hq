---
name: calendar
domain: general
purpose: "Sample calendar: our events, one row each time one is added, changed or removed; the latest row for an id is the event"
where: { folder: data/calendar.json }
kind: working
shape: { row: [id, date, time, title, note, removed, every, count, until] }
history: none
used_by:
  suggest: [read]
---
