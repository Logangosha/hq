---
name: inbox
domain: gauchat-finances
purpose: "My personal Gmail: bills, receipts, bank notices (real data, read-only)"
where: { connector: gmail, place: inbox }
kind: trusted
shape: message
levels:
  read: [search_threads, get_thread]
history: gmail
used_by:
  financial-adviser: [read]
---
