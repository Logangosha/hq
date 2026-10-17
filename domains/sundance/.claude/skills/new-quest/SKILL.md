---
name: new-quest
description: Add a quest to the game's quest list
domain: sundance
purpose: Add a quest to the quest list
inputs:
  title:  { kind: text }
  region: { kind: pick-one, options: [village, forest, mountains] }
steps: script
data:
  sundance/quests: [write]
started_by: [human, { agent: sundance-dev }]
---
Add one quest (title, region, status "draft") to the quests source.
