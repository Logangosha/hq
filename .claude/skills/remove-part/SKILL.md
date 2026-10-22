---
name: remove-part
description: Remove a part or a domain, after your OK
domain: hq
inputs:
  change: { kind: text, label: "The change, in one line" }
  draft:  { kind: long-text }
steps: script
outputs: The part's files gone, once you OK it at part-check; its past runs stay in History
data:
  hq/definitions: [read, remove]
skills: []
started_by: [{ agent: part-manager }]
---
Removes a part (`=== remove careatc/.claude/skills/summarize-email`) or a whole domain (`=== remove fitness`), with every change that takes it out of the files that still name it (C1: check-parts lists them). A removed domain loses everything HQ made in its folder (its data too) and its line in domains.yaml, and the folder goes once it's empty; a removed local source loses its data file. Any data that would go is listed by name and size at part-check before you OK it.
It checks the draft first: if any check would fail, nothing happens and the reasons go back to part-manager. Otherwise removing is an act on hq/definitions, so it waits at part-check; on your OK HQ removes and writes everything at once. Past runs stay in the record.
