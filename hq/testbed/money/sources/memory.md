---
name: memory
domain: gauchat-finances
purpose: Everything sample finances remembers
where: { memory: data/memory.sqlite }
kind: working
shape: "a memory: kind, subject, title, text, date, source, strength, pin"
history: none
used_by:
  remember: [read, write]
  recall: [read]
  budget: [read]
  net-worth: [read]
  transactions: [read]
  general/recall: [read]
---
