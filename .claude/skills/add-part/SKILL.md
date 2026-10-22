---
name: add-part
description: Add a part or a domain, after your OK
domain: hq
inputs:
  change: { kind: text, label: "The change, in one line" }
  draft:  { kind: long-text }
steps: script
outputs: The new files, written once you OK them at part-check
data:
  hq/definitions: [read, add]
skills: []
started_by: [{ agent: part-manager }]
---
Adds a new part (or a whole domain) with the lines in other files that list it, e.g. a new skill's SKILL.md, its line in domain.md and the agent that uses it. The draft must add at least one new file.
It checks the draft first (as check-parts does): if any check would fail, nothing happens and the reasons go back to part-manager. Otherwise writing is an act on hq/definitions, so it waits at part-check until you OK it; then HQ writes every file at once.
