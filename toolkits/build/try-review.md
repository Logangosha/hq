---
name: try-review
toolkit: build
purpose: Try the change yourself, in its copy, before anything is kept
ask: "Ready to try"
type: step
used_by:
  - workflow: { name: build, step: try }
decides: human
input: [built, tests, try]
show: { built: open, tests: rows, try: hidden }
titles: { built: "What changed" }
icons: { tests: { Passed: check_circle, New: add_circle, Changed: edit, Flaky: autorenew, Failed: cancel } }
tries: true
choices: { throw: end, replan: plan, fix: build }
labels: { fix: "Fix it", replan: "Different plan", throw: "Throw it away" }
comment: { fix: required, replan: required }
---
The build is built and tested in its copy: what changed, then the tests by kind (passed as before, new, changed with
why, flaky). **Try it** starts the copy and opens it in a new tab, to use it yourself; one try at a time, it stops after
30 minutes or when the run ends. **Fix it** sends your note back to Build, then Test, then here again. **Different
plan** sends your note back to Plan, with a fresh copy. **Throw it away** ends the run and removes the copy: nothing is
kept (owner, 2026-12-07: *we did not accept anything or reject anything*). Use it, to make it real, comes with 2b-3.
