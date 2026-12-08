---
name: definitions
domain: hq
purpose: "Every domain's definition files: domain.md, about.md, agents, skills, sources, workflows and gates (never data/)"
where: { definitions: every domain in domains.yaml }
kind: trusted
shape: { row: [change, files, checks] }
levels:
  act: [add, change, remove]       # each written only after your OK: at small-change, rollout-review or part-check
history: git
used_by:
  part-manager: [read]
  tester: [read]
  check-parts: [read]
  change-part: [read, change, add]
  apply-part: [read, add, change, remove]
  run-tests: [read]
---
HQ's definitions: the files that say what every part is. Agents read them; only HQ's part skills change them, and only after your OK.
