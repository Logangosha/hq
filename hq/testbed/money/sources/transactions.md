---
name: transactions
domain: gauchat-finances
purpose: Sample rows in and out, never edited
where: { folder: data/transactions.json }
kind: working
shape: { row: [date, type, direction, amount, category, payee, account, note, logged_by, bank_id] }
history: none
used_by:
  budget: [read, write]
  net-worth: [read]
  transactions: [read, write]
---
