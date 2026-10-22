---
name: definitions
domain: hq
purpose: "Every domain's definition files: domain.md, about.md, agents, skills, sources, workflows and gates (never data/)"
where: { definitions: every domain in domains.yaml }
kind: trusted
shape: { row: [change, files, checks] }
levels:
  act: [add, change, remove]       # each written only after your OK at part-check
history: git
used_by:
  part-manager: [read]
  check-parts: [read]
  add-part: [read, add]
  change-part: [read, change]
  remove-part: [read, remove]
---
HQ's definitions: the files that say what every part is. Agents read them; only HQ's part skills change them, and only after your OK.
