---
name: rollout-review
domain: hq
purpose: Review a big change to a part, with its checks, before it's written
type: step
used_by:
  - workflow: { name: part-rollout, step: review }
decides: human
input: [change, draft, check-results, test-results]
choices: { no: end, change: propose, ok: apply }
comment: { change: required, no: optional }
covers: [hq/definitions: add, hq/definitions: change, hq/definitions: remove]
---
part-rollout waits here once the draft passes every check and every test: what it changes, each file (new ones whole, changed ones as what changes, removed ones whole), the check results, and each test with what HQ saw when it ran it. OK writes it (apply doesn't ask again); Change sends it back to part-manager with your comment; No ends the run and writes nothing.
