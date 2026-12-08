---
name: try-copy
description: "A copy of HQ to build and try a change in: its own port (8767) and sample data, never your HQ (no tokens)"
use: >-
  For a change to HQ, after the person's yes (owner, 2026-12-08). do start: makes the copy if there's none (HQ's last
  commit, sample domains only) and starts its HQ; it says its folder and address. Hand the work to hq/part-manager with
  that folder as the job's place, then the person tries it at the address. do changes: what was changed there, file by
  file. do stop: stops its HQ. do fresh: throws the copy away and starts a new one. do remove: stops it and deletes it.
domain: hq
inputs:
  do: { kind: pick-one, options: [start, changes, stop, fresh, remove], check: "start it, see what changed, stop it, start over, or remove it" }
steps: script
timeout: 180
outputs: "One line: the copy's folder and address, or what changed in it"
data: {}
skills: []
started_by: [human, { agent: general/advisor }]
---
The try copy (step 6b-3, owner 2026-12-08: *build and try it in a copy … on a new port with new data*): hq/trycopy.py.
It never holds another session's uncommitted work, your domains or your connectors.
