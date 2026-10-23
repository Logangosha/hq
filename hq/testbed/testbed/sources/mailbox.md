---
name: mailbox
domain: testbed
purpose: "The sample mailbox's sign-in state (no real login: just signed in or not)"
where: { folder: data/mailbox.json }
kind: working
shape: { row: [account, signed_in] }
history: none
used_by:
  fetch-mail: [read]
---
