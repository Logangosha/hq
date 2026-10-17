---
name: draft-email
description: Write an email draft for me to OK
domain: careatc
purpose: Write an email draft for me to OK
inputs:
  to:    { kind: text }
  about: { kind: long-text }
steps: model
model: sonnet
data:
  careatc/job-facts: [read]
started_by: [{ agent: careatc-assistant }]
---
Write a short, friendly email draft to the person named, about the topic given. Use the job facts for anything about my role. Return the draft only.
