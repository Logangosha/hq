---
name: status
description: "What's half done in HQ's folder, what's working now, and whether restarting HQ is safe (no tokens)"
use: >-
  Before changing HQ's files or restarting it (owner, 2026-12-08). It lists HQ's uncommitted files (other sessions' work:
  never touch them; if a change needs one of them, stop and ask), the chats in the middle of a reply and the runs that are
  working. Safe to restart only when nothing but you is working. Say it in one or two lines.
domain: hq
inputs: {}
steps: script
outputs: "Uncommitted files, what's working, and safe to restart: yes or no"
data: {}
skills: []
started_by: [human, { agent: general/advisor }]
---
HQ's state for working on HQ (step 6b-2, owner 2026-12-08: *other uncommitted work on HQ … restarting*): `git status` of
HQ's folder, and what HQ says is working now (its /api/busy), leaving out the chat that asked and this run.
