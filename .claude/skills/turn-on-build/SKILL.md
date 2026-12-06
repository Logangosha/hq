---
name: turn-on-build
description: Turn on the build toolkit in a domain, with the setup you OK'd at setup-review
domain: hq
inputs:
  domain: { kind: text }
  setup:  { kind: long-text }
steps: script
outputs: build is on in the domain, its builder holding the setup
data: {}
skills: []
started_by: [{ workflow: { name: building-setup, step: turn-on } }]
---
building-setup's last step, no AI. HQ turns on `build` in the domain (its `toolkits` and `agents` lines in domain.md) and
writes the domain's version of `builder` with exactly the setup you OK'd; put back if HQ's checks don't pass. Your OK
at setup-review covers it. Any idea that waited for the domain to be set up goes on.
