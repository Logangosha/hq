---
name: draft-email
description: Write an email draft for me to OK
domain: careatc
inputs:
  to:    { kind: text, check: "a known contact" }
  about: { kind: long-text }
  comment: { kind: long-text, optional: true, label: "What to change" }
steps: model
model: sonnet
budget: { tokens: 50k }
outputs: An email draft for my OK, saved in drafts
data:
  careatc/job-facts: [read]
  careatc/drafts: [write]
skills: []
started_by: [human, { agent: careatc-assistant }, { agent: gauchat-finances/financial-adviser }, { workflow: { name: follow-up, step: draft } }]
---
Write a short, friendly email draft to the person named, about the topic given.
Use the job facts for anything about my role, my team or my projects; don't invent facts.
Sign it "Logan". Keep it under 150 words.
Put the email itself, subject line first, under "## Draft" in your result.
If there's a comment, it's my note on your last draft: write it again, doing what the comment asks.
