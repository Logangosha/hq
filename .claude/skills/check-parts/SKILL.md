---
name: check-parts
description: Check a draft change against every rule, before anyone sees it
domain: hq
inputs:
  change: { kind: text, label: "The change, in one line", optional: true }
  draft:  { kind: long-text, optional: true }
steps: script
outputs: What the draft would break (rule, part and why), or that every check passes; its outcome is pass or fail
data:
  hq/definitions: [read]
skills: []
started_by: [{ agent: part-manager }, { workflow: { name: part-rollout, step: check } }]
---
Runs Checks C0–C20 on a copy of every domain's definition files with the draft applied, and lists only what the draft would newly break. Nothing is written. With no draft, it checks the parts as they are now and lists every check that fails (owner, 2026-12-07: part-manager checks its own job this way, after writing).
The draft: one block per file, each starting with a line `=== <domain>/<path in its folder>`.
