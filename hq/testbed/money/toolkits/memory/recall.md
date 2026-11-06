---
from: memory/recall
domain: gauchat-finances
inputs:
  subject: { options: [spending, income, budget, accounts, goals, debts] }
data:
  gauchat-finances/memory: [read]
  general/memory: [read]
started_by: [{ agent: financial-adviser }, { agent: general/advisor }]
---
