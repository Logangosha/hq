---
name: budget
domain: gauchat-finances
purpose: How much I plan to spend each month, by category
where: { folder: data/budget.json }
kind: trusted
shape: { row: [category, monthly] }
history: none
used_by:
  financial-adviser: [read]
  budget-coach: [read]
  savings-coach: [read]
---
