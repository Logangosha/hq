---
name: calendar
description: "HQ's own calendar: the next 30 days (with each day's list items and sprint to-dos), and adding, changing or removing an event (no tokens)"
use: >-
  *What's on?*, *anything Friday?*, *what's in March?* → run this (with `from` set to the first day I mean) and give its lines short,
  then say I can see it in HQ (run #…). Its lines hold the whole day: events (Suzy's picks are events), and each day's list items (*list #n*) and sprint to-dos (*sprint to-do #n*) from the plan, so one run shows what's on any day; those last two change only with the plan skill, by their #. An event I tell you about (*dentist for Malachi Wednesday 3pm*) → `do` add with its
  title, date, time (or none for all day) and any note; adding is a direct ask: no "Save?", say *Added: Wed 10-28 3:00 pm
  Dentist, Malachi.* Moving or fixing one → `do` change with its `id` (the #n in this skill's lines) and only what changes;
  cancelling → `do` remove with its `id`. If you don't know the id, run it first from that day. A date I give without a year
  is the next one coming. A birthday or anniversary → `every` year, with the year it began as the date's year if I
  give it (*Rita, 8/12/1982* → 1982-08-12: it shows *Rita's birthday · 45th*); something monthly (*rent around the 20th*)
  → `every` month. Something weekly (*trash goes out Thursdays*) → `every` week with `days` Thu and the date the next one
  (or the first one); every other week (*recycling every other Tuesday from 12-01*) → `each` 2, its date the first one.
  A weekday of the month (*potluck the first Monday*, *book club the last Friday*) → `every` month with `on`. Every few
  years (*car registration every other October, the 15th*) → `every` year with `each` 2. It stops (*trash pickup until
  June*) → `ends` its last day. One day off (*no trash Thanksgiving week*) → `do` change with its `id` and `skip` that
  day; one day different (*trash is Friday 7am that week*) → `do` change with `id`, `one` that day and its new `date`,
  `time` or `title`; the whole series → `do` change without `one`, or `do` remove. Adding or changing a repeating one
  says how it repeats and the next three: pass that on. Something over several days (*family's here Wednesday to Saturday*, *lake trip the 4th to the 7th*) → one
  event with `until` its last day.
domain: general
inputs:
  do:    { kind: pick-one, options: [show, add, change, remove], default: show, check: "show the calendar, or add, change or remove one event" }
  from:  { kind: date, optional: true, check: "show: the first day to show, 30 days from it (else today)" }
  id:    { kind: number, optional: true, check: "change or remove: the event's #" }
  title: { kind: text, optional: true, check: "add: what it is, e.g. Dentist, Malachi" }
  date:  { kind: date, optional: true, check: "add: the day it's on" }
  until: { kind: date, optional: true, check: "add or change: an event over several days (a visit, a trip): its last day" }
  time:  { kind: text, optional: true, check: "e.g. 3pm, 3:30 pm or 15:30; empty is all day" }
  every: { kind: pick-one, options: [once, week, month, year], optional: true, check: "add or change: once, every week (trash day; with days and each), every month (rent) or every year (a birthday, an anniversary)" }
  days:  { kind: text, optional: true, check: "every week: its days, like Thu or Mon Thu (else the date's own day)" }
  each:  { kind: number, optional: true, check: "every week: every how many weeks; every year: every how many years (1 every one, the default; 2 every other)" }
  on:    { kind: text, optional: true, check: "every month: a weekday of the month, like first Monday, 2nd Tue or last Friday (else its date's day; - goes back to that)" }
  ends:  { kind: text, optional: true, check: "a repeating one: the last day it can fall on, like 2027-06-01 (- : never ends)" }
  skip:  { kind: date, optional: true, check: "change, a repeating one: skip that one day, the rest stay" }
  unskip: { kind: date, optional: true, check: "change, a repeating one: bring back a day that was skipped" }
  one:   { kind: date, optional: true, check: "change, a repeating one: change only that day (its date), with date, time or title for it" }
  note:  { kind: text, optional: true, more: true, check: "anything else: where, who, bring what" }
steps: script
outputs: "The next 30 days' events by day (the block: Week · 30 days · Year, ‹ ›, Today) and, for add, change or remove, what changed"
data:
  general/calendar: [read, write]
  general/plan: [read]  # each day's list items and sprint to-dos, shown in grey (owner, 2026-12-08)
skills: []
started_by: [human, { agent: advisor }, { agent: gauchat-finances/financial-adviser }]
---
HQ's own calendar (23b slice 9a). advisor and financial-adviser use it (9c). Nothing outside HQ: not iCloud, not Google.

Each event is kept as rows in `calendar`: adding writes its first row, a change or a removal writes a new row with the
same id, and the latest row is the event (so nothing is ever edited, and what it was stays). A removed event shows nowhere.

The block (23b slice 9b) opens on 30 days from today as a list by day, grouped by week (Monday to Sunday), days with
nothing left out, each event its time (or *all day*) and title. Week, 30 days and Year pick how much it shows; ‹ › move by
that much; Year shows the 12 months with how many events each, and a month opens its list (then ‹ › go month by month);
Today goes back to today and 30 days. An event with `every` shows each year, month or week (23b slice 9d; Repeating events, 2026-11-24: every week or N weeks on its days (R1), a weekday of the month (R2), every N years (R3); an end, a day skipped or changed alone (R4)), changed or
removed all at once by its id; a yearly one whose date is in an earlier year shows which one it is (*· 45th*). After adding or changing an event past the next 30 days, it opens on that event.
