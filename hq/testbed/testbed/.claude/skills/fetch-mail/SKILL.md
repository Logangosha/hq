---
name: fetch-mail
description: Fetch the sample mail; fails while the sample mailbox is signed out
domain: testbed
inputs:
  who: { kind: text }
steps: script
outputs: How many letters wait for who
data:
  testbed/mailbox: [read]
skills: []
started_by: [human, { workflow: { name: fetch-flow, step: fetch } }]
---
Count the mail for who. Fails while mailbox says signed out (a bad login, T19).
