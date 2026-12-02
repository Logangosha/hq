---
name: remember
toolkit: memory
description: Save one thing to this domain's memory, the standard way (no tokens)
inputs:
  kind:       { kind: pick-one, optional: true, options: [record, fact, event, idea, note, document, outside], check: "what kind of memory (needed to add)" }
  subject:    { kind: pick-one, optional: true, options: [], check: "one of this domain's subjects (needed to add)" }
  title:      { kind: text, optional: true, check: "a few words: hens, rent, sauna business (needed to add)" }
  text:       { kind: long-text, optional: true, check: "the value or your words: 10, $550, the whole rant" }
  key:        { kind: text, more: true, optional: true, check: "facts: what it's about, the same each time (hens); a new value closes the old" }
  true_from:  { kind: date, more: true, optional: true, check: "facts: true since (else today)" }
  date:       { kind: date, more: true, optional: true, check: "when it happened (else today)" }
  status:     { kind: pick-one, more: true, optional: true, options: [raw, exploring, parked, doing, dropped], check: "ideas" }
  gist:       { kind: text, more: true, optional: true, check: "notes, ideas, documents: one line" }
  topics:     { kind: text, more: true, optional: true, check: "notes: comma-separated" }
  people:     { kind: text, more: true, optional: true, check: "notes: comma-separated" }
  file:       { kind: text, more: true, optional: true, check: "documents: the file's full path on this PC; kept as is" }
  card:       { kind: long-text, more: true, optional: true, check: "documents: what it is, summary, page map, key facts" }
  source:     { kind: text, more: true, optional: true, check: "where it came from: you, an email, a document" }
  frame:      { kind: pick-one, more: true, optional: true, options: [goals, aspirations, values, principles, commitments, season, avoid, dreams, lessons, council, none], check: "What guides us: the frame it belongs to (with id and change: frame, none takes it off)" }
  pin:        { kind: pick-one, more: true, optional: true, options: ["yes", "no"], check: "yes: never suggested for archiving" }
  id:         { kind: number, more: true, optional: true, check: "to change one memory instead of adding: its id" }
  change:     { kind: pick-one, more: true, optional: true, options: [status, pin, unpin, frame, undo, restore], check: "with id: what to change (restore: an archived one back)" }
  checked:    { kind: text, more: true, optional: true, check: "HQ review, on its own: the lines you answered, each with its time: 41 1 year, 57 2 weeks, 60 never" }
  ask_again:  { kind: text, more: true, optional: true, check: "HQ review, with a new line: when it's asked about again: 3 months, 1 year, never" }
steps: script
outputs: One line saying what was saved or changed; the memory actions show in History
skills: []
---
Saves one memory in this domain. The agent decides what's worth keeping and asks "save?" first, unless you said
*save this*; this skill just stores it the standard way.

- A **fact** with a `key` closes the fact open under that key (true until = the new one's true from) and opens the new one.
- A **note** keeps your full words in `files/`, with the gist, topics and people on its row.
- A **document** keeps the file as is in `files/`, with its card beside it.
- With `frame`, a new memory guides us (shows on Home's *What guides us*, tagged with this domain); goals carry no dates.
- With `id` and `change`: an idea's new status, pin or unpin, its frame (`none` takes it off What guides us; the
  memory stays), or undo (archived, never deleted), or restore (an archived one back, for HQ review's Undo; a fact a change closed
  opens again).
- HQ review: `checked` marks lines you answered, each with when it's asked about again; `ask_again` does the same for a
  new line. Until then, a recall with `review` leaves them out.
