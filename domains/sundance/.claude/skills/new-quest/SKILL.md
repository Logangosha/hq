---
name: new-quest
description: Add a quest to the game's quest list
domain: sundance
inputs:
  title:  { kind: text, check: "not already a quest" }
  region: { kind: pick-one, options: [village, forest, mountains] }
steps: script
outputs: A new quest in quests, marked draft
data:
  sundance/quests: [read, write]
skills: []
started_by: [human, { agent: sundance-dev }]
---
Add one quest (title, region, status "draft") to the quests source.
