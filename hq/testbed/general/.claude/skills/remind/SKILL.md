---
name: remind
description: "A reminder: puts its words in Ready for you, with Done (no tokens)"
use: >-
  *Remind me every Sunday at 7 pm to take the bins out* → that's a schedule line on this skill, a small change for
  part-manager (`{ schedule: { every: Sunday, at: "19:00", show: ready, input: { text: "Take the bins out" } } }`);
  say so and hand it on. Run by hand, it just shows the text once.
domain: general
inputs:
  text: { kind: text, check: "what to remind us of, in a few words, like Take the bins out" }
steps: script
outputs: "The reminder's words"
data: {}
skills: []
started_by: [human, { agent: advisor }, { schedule: { every: Sunday, at: "19:00", show: ready, input: { text: "Take the bins out" } } }]
---
A reminder (step 12c-5): each schedule line on it is one reminder, its words the `input`. When one comes it waits in
Ready for you with **Done**; it comes back at its next time, and an unread one is replaced, never piled up.
