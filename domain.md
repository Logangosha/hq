---
name: hq
title: HQ
icon: terminal
purpose: Build and change HQ itself
belongs_here: changes to HQ and to any definition
not_here: the work itself in other domains
agents: [builder, tester]
skills: [check-parts, change-part, apply-part, run-tests, review, v1-tests, teach, todo, work, setup-work, status, try-copy, restart-hq]
workflows: [part-rollout]
gates: [over-budget, first-ask, small-change, rollout-review, part-check]
sources: [definitions]
toolkits: []
---
