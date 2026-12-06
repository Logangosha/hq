---
name: set-up-building
description: "Check a domain is set up for building; if not, draw Set up building on X? (no tokens)"
use: >-
  Before anything is built or changed in a domain's own work (its code, a website, its files: *change my number on my
  okctechhelp website*, *add a greeting to the Testbed page*), check it's set up for building: run set-up-building with
  `domain`. Set up: it says so, and building comes with slice 2b. Not set up: it draws *Set up building on X?* (Not now ·
  Set it up); say one short line (*Sure, but I need to set that up first so I can work with it.*) and nothing else. On
  their *Set up building on X*, start the workflow hq/building-setup with domain X, and say in one line that its review
  will wait for them in Ready for you. A project HQ doesn't know yet gets Teach HQ first, then this.
domain: hq
inputs:
  domain: { kind: text, check: "the domain to set up, by its name: hq, testbed" }
steps: script
outputs: Whether the domain is set up for building; if not, the Set up building card (Not now · Set it up)
data: {}
skills: []
started_by: [{ agent: general/advisor }]
---
Set up building (owner, 2026-12-04; build plan › HQ learns › One build workflow, any domain): a domain is set up once
before anything is built in it, by hq's building-setup workflow. This skill only checks and draws the card that asks
first (*Not now* and *Set it up*, each sending its words as your reply). It changes nothing.
