---
# Built by HQ from the memory toolkit's remember and this domain's toolkits/memory/remember.md. Don't edit it: change those.
name: remember
description: Save one thing to this domain's memory, the standard way (no tokens)
domain: memtest
from: memory/remember
model: null
inputs:
  kind:
    kind: pick-one
    optional: true
    options: [record, fact, event, idea, note, document, outside]
    check: what kind of memory (needed to add)
  subject:
    kind: pick-one
    optional: true
    options: [chickens, garden, land]
    check: one of this domain's subjects (needed to add)
  title: {kind: text, optional: true, check: 'a few words: hens, rent, sauna business (needed to add)'}
  text: {kind: long-text, optional: true, check: 'the value or your words: 10, $550, the whole rant'}
  key: {kind: text, more: true, optional: true, check: 'facts: what it''s about, the same each time (hens); a new value closes the old'}
  true_from: {kind: date, more: true, optional: true, check: 'facts: true since (else today)'}
  date: {kind: date, more: true, optional: true, check: when it happened (else today)}
  status:
    kind: pick-one
    more: true
    optional: true
    options: [raw, exploring, parked, doing, dropped]
    check: ideas
  gist: {kind: text, more: true, optional: true, check: 'notes, ideas, documents: one line'}
  topics: {kind: text, more: true, optional: true, check: 'notes: comma-separated'}
  people: {kind: text, more: true, optional: true, check: 'notes: comma-separated'}
  file: {kind: text, more: true, optional: true, check: 'documents: the file''s full path on this PC; kept as is'}
  card: {kind: long-text, more: true, optional: true, check: 'documents: what it is, summary, page map, key facts'}
  source: {kind: text, more: true, optional: true, check: 'where it came from: you, an email, a document'}
  pin:
    kind: pick-one
    more: true
    optional: true
    options: ['yes', 'no']
    check: 'yes: never suggested for archiving'
  id: {kind: number, more: true, optional: true, check: 'to change one memory instead of adding: its id'}
  change:
    kind: pick-one
    more: true
    optional: true
    options: [status, pin, unpin, undo]
    check: 'with id: what to change'
steps: script
outputs: One line saying what was saved or changed; the memory actions show in History
skills: []
data:
  memtest/memory: [read, write]
started_by: [human]
---
Saves one memory in this domain. The agent decides what's worth keeping and asks "save?" first, unless you said
*save this*; this skill just stores it the standard way.

- A **fact** with a `key` closes the fact open under that key (true until = the new one's true from) and opens the new one.
- A **note** keeps your full words in `files/`, with the gist, topics and people on its row.
- A **document** keeps the file as is in `files/`, with its card beside it.
- With `id` and `change`: an idea's new status, pin or unpin, or undo (archived, never deleted).
