---
name: part-check
domain: hq
purpose: Look at a new part before it's written
type: action
used_by:
  - source: { name: hq/definitions, act: add }
decides: human
input: [change, files, checks]     # from the act
choices: { ok: write it, no: don't write it }
comment: { no: optional }
---
Opens every time part-manager adds a part or a domain: each file it will write (new ones whole, changed ones as what changes) and the check results. Nothing is written until you OK it.
