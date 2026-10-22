---
name: change-part
description: Change parts that exist, after your OK
domain: hq
inputs:
  change: { kind: text, label: "The change, in one line" }
  draft:  { kind: long-text }
steps: script
outputs: The changed files, written once you OK them at small-change or part-check
data:
  hq/definitions: [read, change]
skills: []
started_by: [{ agent: part-manager }]
---
Changes files that already exist (an agent's personality, a skill's wording, who may start what), each written whole with the change in it. It adds and removes nothing.
It checks the draft first (as check-parts does): if any check would fail, nothing happens and the reasons go back to part-manager. Otherwise writing is an act on hq/definitions. HQ decides how big it is: a small change (only wording, a personality, a number or the model) waits at small-change, anything else at part-check. Both show only what changes; on your OK HQ writes every file at once.
