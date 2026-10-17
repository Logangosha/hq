---
name: add-transaction
description: Record one expense or income in my transactions
domain: gauchat-finances
purpose: Record one expense or income
inputs:
  note:   { kind: text }
  amount: { kind: number, unit: "$" }
steps: script
data:
  gauchat-finances/transactions: [write]
started_by: [human, { agent: financial-adviser }]
---
Add one row (today's date, amount, note) to the transactions source.
