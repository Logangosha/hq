---
name: mail
domain: testbed
purpose: "Sample mail behind the testbed-mail connector"
where: { connector: testbed-mail, place: inbox }
kind: trusted
shape: message
levels:
  read: [list_mail]
history: none
used_by:
  helper: [read]
---
