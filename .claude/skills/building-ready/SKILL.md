---
name: building-ready
description: "Is the domain already set up for building? building-setup's first step: set up, it ends at once (no tokens)"
domain: hq
inputs:
  domain: { kind: text }
  again:  { kind: text, optional: true }
steps: script
outputs: "Outcome set-up (nothing to do) or not-set-up (building-setup goes on to look)"
data: {}
skills: []
started_by: [{ workflow: { name: building-setup, step: check } }]
---
building-setup's first step, no AI (owner, 2026-12-05: *check if we need to and maybe skip it*). A domain already set
up for building (the `build` toolkit on) ends building-setup at once, as *already set up*, so a workflow that needs a
domain set up can run building-setup every time and it costs nothing when there's nothing to do.
`again` (Set it up again, on the domain's page): it goes on to look even so.
