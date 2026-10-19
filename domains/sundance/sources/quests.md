---
name: quests
domain: sundance
purpose: Every quest in the game
where: { folder: data/quests.json }
kind: working
shape: { row: [title, region, status] }
history: none
used_by:
  new-quest: [read, write]
  sundance-dev: [read, write]
---
