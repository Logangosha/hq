---
name: teach
description: "Teach HQ about a project: draws the Teach HQ card, or the five-step strip of where it stands (no tokens)"
use: >-
  When the person tells you about something big, or that could grow (a plan, a folder, a project, training, something
  they'll keep working on, or *learn this*: *here's my plan for keeping bees*, *let me tell you about Malachi's
  training so far*), don't save it line by line: run teach with `project` (its name, *keeping bees*) and `reads` (the
  folder, if they gave one) to draw the card *Teach HQ about keeping bees?*, and say nothing else. One fact (*Malachi
  learned sit today*) is a plain offer_save. Not sure: draw the card; it has Just save it. **Just save it**: offer
  what they told you in the Save tray, as a plain save, no steps. When they Start: **Where it goes**, look
  first and find its home, most often a domain we already have (Bo → animals, Sam → friends, Tinker's files → tinker).
  One offer_new, and HQ draws the strip above it (so don't run teach for it): a domain we have but no section fits →
  type section; a domain we have and a folder → type reads (domain, reads); nothing fits at all → type domain, with
  `reads` when there's a folder. HQ refuses `reads` until they've pressed Start. A home that's already there, no folder
  and a section that fits → no card: run teach with step there and `done` {"where": "<domain> › <section>"}. Say one
  short line. **What's there**, **How you see it**, **Save** and **What it needs** aren't built yet: once step 1 is done,
  say teaching goes that far for now; don't read the folder or promise to. Not now: leave it, nothing saved.
domain: hq
inputs:
  project: { kind: text, check: "what HQ is being taught about, in a few words: sauna business, Sam, Bo" }
  step:    { kind: pick-one, options: [offer, where, there, see, save, needs], default: offer, check: "offer: the Teach HQ card; else the step that's now" }
  done:    { kind: long-text, optional: true, label: "What each finished step came to, a few words each", check: 'JSON: {"where": "new domain"}; "skipped" for a step with nothing to do' }
  reads:   { kind: text, optional: true, label: "The project's folder on this PC, if there is one" }
steps: script
outputs: The Teach HQ card (Not now · Start), or the strip (Where it goes · What's there · How you see it · Save · What it needs); nothing is changed
data: {}
skills: []
started_by: [{ agent: general/advisor }]
---
Teach HQ (owner, 2026-11-25; build plan › Bring a project in): you tell advisor about something HQ doesn't know yet,
and it learns it with you in the same five steps every time. This skill only draws: the card that asks first, with
*Not now* and *Start* (each sends its words as your reply), and the strip above each step's block, *Teaching HQ ·
sauna business · 2 of 5*, each step done (with what it came to), now, skipped or still to come. It changes nothing;
the steps themselves use what HQ has (offer_new's card, the Save tray, asks to part-manager).
