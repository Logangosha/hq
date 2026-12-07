---
# Built by HQ from the build toolkit's try-review and this domain's toolkits/build/try-review.md. Don't edit it: change those.
name: try-review
domain: hq
from: build/try-review
purpose: Try the change yourself, in its copy, before anything is kept
ask: Ready to try
type: step
used_by:
- workflow: {name: build, step: try}
decides: human
input: [built, tests, try]
show: {built: open, tests: rows, try: hidden}
titles: {built: What changed}
icons:
  tests: {Passed: check_circle, New: add_circle, Changed: edit, Flaky: autorenew, Failed: cancel}
tries: true
choices: {close: end}
---
The build is built and tested in its copy: what changed, then the tests by kind (passed as before, new, changed with
why, flaky). **Try it** starts the copy and opens it in a new tab, to use it yourself; one try at a time, it stops after
30 minutes or when the run ends. **Close** ends the run and removes the copy: nothing is kept. Use it, Fix it and
Different plan come with 2b-3.
