---
name: v1-tests
description: Run HQ's v1 tests (its safety net) in a scratch copy of HQ, with their progress live
domain: hq
inputs:
  set:  { kind: pick-one, options: [fast, everything, ai], default: fast, check: "fast: every test with no AI (about 18 min); everything: those, then the ones with AI; ai: only the ones with AI" }
  just: { kind: text, optional: true, label: "Just these tests", check: "test ids, e.g. T2 T130 (T1 always runs too); empty: the whole set" }
steps: script
timeout: 3600
background: true
outputs: Every test with passed or failed and what HQ saw; you look at it in Ready for you
data: {}
skills: []
started_by: [human, { agent: general/advisor }, { agent: part-manager }]
---
Runs `python -m hq.v1tests` in a scratch copy of HQ (its own HQ on port 8766; yours, your domains and HQ's data/ are never touched) and writes how it's going to HQ's data/tests-run.json as it goes. While it runs it's in Running, and the Tests block shows live on Home, on its run page and in the chat that started it: one row per test, passed, failed, running or to do, failures first with what HQ saw. The agent that starts it gets its run number at once and doesn't wait. When it ends it waits in Ready for you (red if any failed) until you OK it.
Only one test run at a time: a second waits for nothing; it says one is already going.
