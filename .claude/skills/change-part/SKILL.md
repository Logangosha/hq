---
name: change-part
description: Make a small change to parts that exist, after your OK
domain: hq
inputs:
  change: { kind: text, label: "The change, in one line" }
  draft:  { kind: long-text }
steps: script
outputs: The changed files, written once you OK them at small-change
data:
  hq/definitions: [read, change, add]
skills: []
started_by: [{ agent: part-manager }]
---
Makes a small change to files that already exist: only wording, a personality, a number, the model, or a schedule line in started_by (an agent's personality, a skill's instructions, a page's purpose), each file written whole with the change in it. HQ decides whether it's small; a big change (anything a part can reach, start, accept or skip, or anything added or removed) is refused here and goes through part-rollout.
It checks the draft first (as check-parts does): if any check would fail, nothing happens and the reasons go back to part-manager. Otherwise writing is an act on hq/definitions that waits at small-change, which shows only what changes; on your OK HQ writes every file at once. On Change, part-manager makes your change in the background and it comes back there.
Inside a job you said Yes to (owner, 2026-12-07: one OK, not a chain): when every file is in the job card's folders, the job's Yes is the OK, so it's written at once, big or small, and new files too (never a remove). Claude Code won't let an agent write a .claude file itself, so part-manager's part changes come here.
