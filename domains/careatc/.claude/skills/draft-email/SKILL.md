---
name: draft-email
description: Write an email draft for me to OK
domain: careatc
inputs:
  to:    { kind: text, check: "a known contact" }
  about: { kind: long-text }
steps: model
model: sonnet
budget: { tokens: 50k }
outputs: An email draft, for my OK
data:
  careatc/job-facts: [read]
skills: []
started_by: [{ agent: careatc-assistant }]
---
Write a short, friendly email draft to the person named, about the topic given. Use the job facts for anything about my role. Return the draft only.
