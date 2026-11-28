---
name: teach
description: "Teach HQ about a project: draws the Teach HQ card, the three-step strip, or the Get to know it block (no tokens)"
use: >-
  Something big, or that could grow (a plan, a folder, a project, training, *learn this*: *here's my plan for keeping
  bees*) isn't saved line by line: run teach with `project` (*keeping bees*) and `reads` (their folder, if any) to draw
  *Teach HQ about keeping bees?*, and say nothing else. One fact is a plain offer_save; not sure: the card. Just save
  it: a plain Save tray, no steps. Not now: nothing saved. After Start, HQ hands you each step's guide as it starts.
domain: hq
inputs:
  project:   { kind: text, check: "what HQ is being taught about, in a few words: sauna business, Sam, Bo" }
  step:      { kind: pick-one, options: [offer, know, save], default: offer, check: "offer: the Teach HQ card; else the step that's now" }
  done:      { kind: long-text, optional: true, label: "What each finished step came to, a few words each", check: 'JSON: {"know": "16 files, 4 answers"}; "skipped" for a step with nothing to do' }
  reads:     { kind: text, optional: true, label: "The project's folder on this PC, if there is one" }
  found:     { kind: long-text, optional: true, label: "step know: what you found, a few rows", check: 'JSON: [{"label": "What it is", "text": "a Python simulation of …"}]' }
  read:      { kind: text, optional: true, label: "step know: how much you read and what you skipped" }
  questions: { kind: long-text, optional: true, label: "step know: 1 to 5 questions, rooted in what you found", check: 'JSON: ["What did Dr. Bannish want to learn from it?"]' }
steps: script
outputs: The Teach HQ card (Not now · Just save it · Start), the strip (Get to know it · Save), or the Get to know it block; nothing is changed
data: {}
skills: []
started_by: [{ agent: general/advisor }]
---
Teach HQ (owner, 2026-11-25; build plan › Bring a project in): you tell advisor about something HQ doesn't know yet,
and it learns it with you in the same three steps every time. This skill only draws: the card that asks first, with
*Not now*, *Just save it* and *Start* (each sends its words as your reply); the strip above each step's block,
*Teaching HQ · sauna business · 1 of 2*, each step done (with what it came to), now, skipped or still to come; and Get
to know it (2a): what advisor found, a box for anything wrong or missing, and its questions, sent as one reply. It
changes nothing; the steps themselves use what HQ has (the Save tray with What HQ will set up, asks to part-manager).

The guides below aren't on the access card (owner, 2026-11-25: a card over 10,000 characters is cut to a preview):
HQ hands each to the agent when its step starts, Get to know it with your Start, Save with Get to know it's block.

## Get to know it
Teach HQ, step 1 of 2, Get to know it. **Research first** (owner, 2026-11-25: so it's rooted): before you propose or
ask anything, read what they gave you (the folder, now open to you in this chat, read only; a file; their words), what
HQ already knows (look with words, then that section's recall), and the web when it helps the questions. A folder:
README, docs and the top level first, then a few key files; never data, images or archives; count what you read and
skipped. Don't propose a home yet (it comes at Save) and don't make anything (offer_new waits too). Then run teach
with step know, `found` (a few rows: what it is, how it runs, where it stands; left out when there was nothing to
read), `read` (*34 of 41 files; skipped data files and a .env*) and `questions` (1 to 5, each rooted in what you found
or HQ knows, never what you already know: *TODO.md lists 3 open items: still the plan?*), and say nothing else. When
its home isn't clear, one question asks it, rooted in what you found (*HQ has your UCO research job, 2025-02 to 05,
and FibriNet looks like what you built there: keep it under that job, or its own project?*). Their answers come back
as one reply.

## Save
Teach HQ, step 2 of 2, Save, once their answers are in: one offer_save. `setup` is the home, from the research and
their answers, most often a domain we already have (Bo → animals, Sam → friends, Tinker's files → tinker), with
sections from what you found, not guesses: a domain we have and a folder → {"type": "reads", "domain", "reads"}; a
domain we have but no section fits → {"type": "section", "domain", "name", "card"}; nothing fits at all → {"type":
"domain", "name", "title", "card", "group", "sections", "reads" when there's a folder}; a home that's already there
with a section that fits and no folder → no setup. HQ shows it first as *What HQ will set up*, and nothing is made
until they press its one button, which sets it all up and saves every line. Then up to 8 `items`, what you found and their answers, each in its section (a new
domain's or section's lines in the setup's sections), each with `from` (*README, FibriNet.py* · *your answer* ·
*uco-research #1*), and `not_reached` (what you couldn't open: *the Drive docs linked in the README*); the meaning,
not the code (the folder holds the details, read live); never secrets, keys or account numbers. HQ draws the strip
(don't run teach for it). If they say what's not right, send offer_save again, all of it, fixed: it takes the old one's place. Once they've
answered the tray, recap in a few short lines what HQ now knows and where it lives, and teaching ends there (owner,
2026-11-27: no What it needs; adding parts is its own conversation).

