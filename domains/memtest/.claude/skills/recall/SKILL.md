---
# Built by HQ from the memory toolkit's recall and this domain's toolkits/memory/recall.md. Don't edit it: change those.
name: recall
description: Look things up in this domain's memory, cheapest first (no tokens)
domain: memtest
from: memory/recall
model: null
inputs:
  words: {kind: text, optional: true, check: 'what to look for: hens, rent'}
  subject:
    kind: pick-one
    optional: true
    options: [chickens, garden, land]
    check: only this subject
  kind:
    kind: pick-one
    optional: true
    options: [record, fact, event, idea, note, document, outside]
    check: only this kind
  since: {kind: date, more: true, optional: true, check: from this day}
  until: {kind: date, more: true, optional: true, check: up to this day}
  as_of: {kind: date, optional: true, check: facts true on this day (else today)}
  limit: {kind: number, more: true, optional: true, default: 10, check: at most this many}
  open: {kind: number, more: true, optional: true, check: 'one memory''s id: the whole row, a note''s words, a document''s card'}
  used: {kind: text, more: true, optional: true, check: 'ids you actually used in an answer, comma-separated: they get stronger'}
steps: script
outputs: Short lines (id, kind, title, gist, date); a document as its card only
skills: []
data:
  memtest/memory: [read]
started_by: [human]
---
Finds memories in this domain. HQ runs the search and hands over only the matches: text match first, nudged by
strength (how often and how recently a memory was used), pinned first on a tie. Facts show as true now, or on `as_of`.
`open` shows one memory whole. `used` marks which ones went into an answer, which makes them stronger next time.
