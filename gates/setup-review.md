---
name: setup-review
domain: hq
purpose: Review a domain's setup for building before build is turned on there
ask: "Here's how I'll work on {domain}"
type: step
used_by:
  - workflow: { name: building-setup, step: review }
decides: human
input: [domain, plain, decided, setup]
show: { domain: hidden, plain: rows, decided: open, setup: folded }
titles: { decided: "What I decided on my own", setup: "The full setup, for the builder" }
icons: [folder_open, content_copy, notifications_off, checklist, play_arrow, rocket_launch]
choices: { no: end, change: look, ok: turn-on }
comment: { change: required, no: optional }
---
You see how HQ will work on the domain, in plain words, one line each: where it changes things, how it keeps your real
things safe, what it turns off while trying, how it tests, how you try it, how it goes live. Under it, what it decided
on its own where it wasn't sure, and the full setup it gives the builder (folded). OK turns on building there; Change
sends your comment back to look; No ends it.
