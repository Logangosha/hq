---
name: teach
description: "Teach HQ about a project: draws the Teach HQ card, or the five-step strip of where it stands (no tokens)"
use: >-
  When the person tells you about something HQ doesn't know yet and it's more than a line or two (a project, a folder
  of theirs, a person or animal they want to tell you about), don't save it line by line: run teach with `project`
  (its name, *sauna business*) and `reads` (the folder, if they gave one) to draw the card *Teach HQ about sauna
  business?*, and say nothing else. One fact still gets a plain offer_save. When they Start: **Where it goes**, look
  first; a project with no home gets offer_new type domain, with `reads` when there's a folder (HQ refuses `reads`
  until they've pressed Start, and draws the strip above that card itself, so don't run teach again for it); say one
  short line. **What's there**, **How you see it**, **Save** and **What it needs** aren't built yet: once the domain is
  made, say teaching goes that far for now; don't read the folder or promise to. `step` and `done` draw the strip at a
  later step (`done` {"where": "new domain"}). Not now: leave it, nothing saved.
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
