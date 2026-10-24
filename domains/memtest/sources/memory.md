---
name: memory
domain: memtest
purpose: Everything this domain remembers
where: { memory: data/memory.sqlite }
kind: working
shape: "a memory: kind, subject, title, text, date, source, strength, pin"
history: none
used_by:
  remember: [read, write]
  recall: [read]
---
