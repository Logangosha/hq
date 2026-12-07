---
# Built by HQ from the build toolkit's plan-review and this domain's toolkits/build/plan-review.md. Don't edit it: change those.
name: plan-review
domain: hq
from: build/plan-review
purpose: OK a build's plan before anything is built
ask: Here's my plan
type: step
used_by:
- workflow: {name: build, step: plan-ok}
decides: human
input: [change, plan, details]
show: {change: hidden, plan: rows, details: folded}
titles: {details: 'The details, for the builder'}
icons: [build, speed, verified, lock]
choices: {'no': end, change: plan, ok: end}
comment: {change: required, 'no': optional}
---
You see the builder's plan in plain words, one line each: what changes, how we'll know it worked (a number, before and
after), the tests, and what it won't touch. The details it will build from are folded under it. OK builds it; Change
sends your comment back to Plan; No ends it and nothing is built.
