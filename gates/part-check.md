---
name: part-check
domain: hq
purpose: Look at a change to any part before it's written
type: action
used_by:
  - source: { name: hq/definitions, act: add }
  - source: { name: hq/definitions, act: change }
  - source: { name: hq/definitions, act: remove }
decides: human
input: [change, files, checks]     # from the act
choices: { ok: write it, no: don't write it }
comment: { no: optional }
---
Opens every time part-manager adds, changes or removes a part or a domain: each file it will write or remove (new ones whole, changed ones as what changes, removed ones whole) and the check results. Nothing is written until you OK it.
