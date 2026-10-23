---
name: apply-part
description: Write a big change you OK'd at rollout-review
domain: hq
inputs:
  change: { kind: text, label: "The change, in one line", optional: true }
  draft:  { kind: long-text }
steps: script
outputs: The files written, removed or changed
data:
  hq/definitions: [read, add, change, remove]
skills: []
started_by: [{ workflow: { name: part-rollout, step: apply } }]
---
part-rollout's last step. It checks the draft once more (in case something changed since your review), then hands it to HQ as the act on hq/definitions: remove if it removes anything, add if it adds anything, else change. Your OK at rollout-review covers that act, so it isn't asked again; HQ writes every file at once.
