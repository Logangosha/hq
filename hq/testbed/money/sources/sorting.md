---
name: sorting
domain: gauchat-finances
purpose: "Sample answers: which category a transactions row is in, and splits"
where: { folder: data/sorting.json }
kind: working
shape: { row: [date, rows, payee, category, always, note, parts] }
history: none
used_by:
  budget: [read, write]
  transactions: [read, write]
---
