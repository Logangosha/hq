---
name: recall
toolkit: memory
description: Look things up in this domain's memory, cheapest first (no tokens)
inputs:
  words:   { kind: text, optional: true, check: "what to look for: hens, rent" }
  subject: { kind: pick-one, optional: true, options: [], check: "only this subject" }
  kind:    { kind: pick-one, optional: true, options: [record, fact, event, idea, note, document, outside], check: "only this kind" }
  frame:   { kind: pick-one, optional: true, options: [any, goals, aspirations, values, principles, commitments, season, avoid, dreams, lessons, council], check: "only what guides us: one frame, or any (any leaves the council out: ask for it by name)" }
  since:   { kind: date, more: true, optional: true, check: "from this day" }
  until:   { kind: date, more: true, optional: true, check: "up to this day" }
  as_of:   { kind: date, optional: true, check: "facts true on this day (else today)" }
  limit:   { kind: number, more: true, optional: true, default: 10, check: "at most this many" }
  open:    { kind: number, more: true, optional: true, check: "one memory's id: the whole row, a note's words, a document's card" }
  review:  { kind: pick-one, more: true, optional: true, options: ["yes"], check: "HQ review: leave out the lines not due to be asked about again, and say how much each was used" }
  used:    { kind: text, more: true, optional: true, check: "ids you actually used in an answer, comma-separated (another domain's as gauchat-finances#3): they get stronger" }
steps: script
outputs: Short lines (id, kind, title, gist, date); a document as its card only
skills: []
---
Finds memories in this domain. HQ runs the search and hands over only the matches: text match first, nudged by
strength (how often and how recently a memory was used), pinned first on a tie. Facts show as true now, or on `as_of`.
Lines from another domain's memory it may read say where they're from. A line that guides us says its frame (*guides us: principles*); `frame` finds only those (`any`: every frame).
`open` shows one of this domain's memories whole. `used` marks which ones went into an answer, which makes them stronger next time; given alone, it only marks them and finds nothing.
A line you answered in HQ review says when it was checked and when it's asked again; `review` leaves it out until then, and lists it at the end as answered, so the same question isn't asked again through another line. With `review`, each line also says how much it was used (*used 3×, last 2026-10-30*, or *never used, saved 2026-10-24*), so a hardly used one can come up.
