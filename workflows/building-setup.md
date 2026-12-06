---
name: building-setup
domain: hq
title: "Set up building on {domain}"
purpose: Set up a domain for building, once, before anything is built in it (owner, 2026-12-04)
inputs:
  domain: { kind: text, label: "The domain to set up, by its name: hq, tinker" }
  again:  { kind: text, label: "Set it up again even though it's set up: yes", optional: true }
started_by: [human, { agent: general/advisor }]
budget: { tokens: 400k, loops: 3 }
steps:
  check:   { skill: building-ready, label: "Already set up?", input: [domain, again] }
  look:    { agent: part-manager, label: "Look around", input: [domain, comment], output: [setup, plain, decided] }
  review:  { gate: setup-review, label: "Your OK", input: [domain, plain, decided, setup], output: [comment] }
  turn-on: { skill: turn-on-build, label: "Turn it on", input: [domain, setup] }
paths:
  check:   { not-set-up: look, set-up: end }
  look:    { done: review }
  review:  { ok: turn-on, change: look, no: end }
  turn-on: { done: end }
---
Set up building (build plan › HQ learns › One build workflow, any domain), as a workflow (owner, 2026-12-04: *yes, make
it a workflow*). It first checks the domain isn't set up already; if it is, it ends at once, so any workflow that needs
a domain set up can run it every time (2a-2). Else part-manager reads the domain's folder and its project folder (read
only, during this run) and works out the six things building relies on by itself (owner, 2026-12-05: *I want it to
figure it out*): the setup for the builder, the same six in plain words for you, and what it decided on its own where it
wasn't sure. It waits for your OK at setup-review: OK turns on the `build` toolkit in the domain with that setup;
Change sends your comment back to look; No ends it and changes nothing. Any domain: a sauna's setup is a checklist and
*mark it done*, HQ's a git branch, a copy on its own port and a restart.
