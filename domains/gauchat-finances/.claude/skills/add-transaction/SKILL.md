---
name: add-transaction
description: Record one thing I spent or earned
domain: gauchat-finances
inputs:
  date:     { kind: date, default: today, check: "can't be in the future" }
  amount:   { kind: number, unit: "$", check: "more than 0" }
  payee:    { kind: text, check: "who was paid" }
  category: { kind: pick-one, options: [Housing, Groceries, Eating out, Transport, Homestead, Savings, Other] }
  note:     { kind: text, optional: true }
steps: script
outputs: A new row in transactions
data:
  gauchat-finances/transactions: [write]
skills: []
started_by: [human, { agent: financial-adviser }, { agent: lawyer }]
---
Add one row (date, amount, payee, category, note) to the transactions source.
