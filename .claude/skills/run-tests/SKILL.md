---
name: run-tests
description: Run the tester's tests on a drafted change, in a scratch copy of HQ
domain: hq
inputs:
  draft: { kind: long-text }
  tests: { kind: long-text }
steps: script
timeout: 900
outputs: Every test with what HQ saw (for your review), only what failed (for whoever fixes it); its outcome is pass, fail or bad (a test HQ can't read)
data:
  hq/definitions: [read]
skills: []
started_by: [{ workflow: { name: part-rollout, step: run-tests } }]
---
HQ runs every test the tester wrote, itself: it makes one scratch copy of HQ and every domain with the draft applied (data copied; writes land in the copy; acts are never done), runs each test there and deletes the copy. A reach or missing test is HQ's own check, with no AI; an ask runs the drafted agent once and checks what it read, wrote and answered. Nothing reaches the real HQ.
Pass when every test passes. Fail sends only what failed back to part-manager, with what each failure means and how many other tests passed. Bad (a test HQ can't read) goes back to the tester.
