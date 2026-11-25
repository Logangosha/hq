---
name: teach
description: "Teach HQ about a project: draws the Teach HQ card, the four-step strip, or the Get to know it block (no tokens)"
use: >-
  When the person tells you about something big, or that could grow (a plan, a folder, a project, training, something
  they'll keep working on, or *learn this*: *here's my plan for keeping bees*, *let me tell you about Malachi's
  training so far*), don't save it line by line: run teach with `project` (its name, *keeping bees*) and `reads` (the
  folder, if they gave one) to draw the card *Teach HQ about keeping bees?*, and say nothing else. One fact (*Malachi
  learned sit today*) is a plain offer_save. Not sure: draw the card; it has Just save it. **Just save it**: offer
  what they told you in the Save tray, as a plain save, no steps. Not now: leave it, nothing saved.
  **Research first, always** (owner, 2026-11-25: so it's rooted): before you propose or ask anything, read what they
  gave you (the folder: once they Start you can read it, read only; a file; their words), look for what HQ already
  knows (look with words, then that section's recall), and the web when it helps the questions. Folders: README, docs
  and the top level first, then a few key files; never data, images or archives; count what you read and skipped.
  When they Start: **Where it goes**: find its home, most often a domain we already have (Bo → animals, Sam →
  friends, Tinker's files → tinker), with sections from what you found, not guesses. One offer_new, and HQ draws the
  strip above it (so don't run teach for it): a domain we have but no section fits → type section; a domain we have
  and a folder → type reads (domain, reads); nothing fits at all → type domain, with `reads` when there's a folder.
  HQ refuses `reads` until they've pressed Start. Say one short line. When they ✓ it, HQ tells you (a [Teach HQ]
  message): go on. A home that's already there with a section that fits, and no folder → no card, go on at once; a
  folder always gets its card (type reads), so HQ keeps reading it after this chat. **Get to know it**:
  run teach with step know, `done` {"where": "new domain"} (or "<domain> › <section>"), `found` (what you found, a
  few rows: what it is, how it runs, where it stands; left out when there was nothing to read), `read` (*34 of 41
  files; skipped data files and a .env*) and `questions` (1 to 5, each rooted in what you found or HQ knows, never
  what you already know: *TODO.md lists 3 open items: still the plan?*), and say nothing else. Their answers come back
  as one reply. **Save** and **What it needs** aren't built yet: after their answers, say teaching goes that far for
  now, and keep what they said in mind for this chat.
domain: hq
inputs:
  project:   { kind: text, check: "what HQ is being taught about, in a few words: sauna business, Sam, Bo" }
  step:      { kind: pick-one, options: [offer, where, know, save, needs], default: offer, check: "offer: the Teach HQ card; else the step that's now" }
  done:      { kind: long-text, optional: true, label: "What each finished step came to, a few words each", check: 'JSON: {"where": "new domain"}; "skipped" for a step with nothing to do' }
  reads:     { kind: text, optional: true, label: "The project's folder on this PC, if there is one" }
  found:     { kind: long-text, optional: true, label: "step know: what you found, a few rows", check: 'JSON: [{"label": "What it is", "text": "a Python simulation of …"}]' }
  read:      { kind: text, optional: true, label: "step know: how much you read and what you skipped" }
  questions: { kind: long-text, optional: true, label: "step know: 1 to 5 questions, rooted in what you found", check: 'JSON: ["What did Dr. Bannish want to learn from it?"]' }
steps: script
outputs: The Teach HQ card (Not now · Just save it · Start), the strip (Where it goes · Get to know it · Save · What it needs), or the Get to know it block; nothing is changed
data: {}
skills: []
started_by: [{ agent: general/advisor }]
---
Teach HQ (owner, 2026-11-25; build plan › Bring a project in): you tell advisor about something HQ doesn't know yet,
and it learns it with you in the same four steps every time. This skill only draws: the card that asks first, with
*Not now*, *Just save it* and *Start* (each sends its words as your reply); the strip above each step's block,
*Teaching HQ · sauna business · 2 of 4*, each step done (with what it came to), now, skipped or still to come; and Get
to know it (2a): what advisor found, a box for anything wrong or missing, and its questions, sent as one reply. It
changes nothing; the steps themselves use what HQ has (offer_new's card, the Save tray, asks to part-manager).
