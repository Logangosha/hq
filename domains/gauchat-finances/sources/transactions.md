---
name: transactions
domain: gauchat-finances
purpose: Every expense and income
where: { folder: data/transactions.json }
kind: working
shape: { row: [date, amount, payee, category, note] }
history: none
used_by:
  add-transaction: [write]
  financial-adviser: [read]
  savings-coach: [read]
---
