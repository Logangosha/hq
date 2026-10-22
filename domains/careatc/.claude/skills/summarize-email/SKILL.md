---
name: summarize-email
description: Sum up an email in a few lines
domain: careatc
inputs:
  email: { kind: long-text, label: "The email (or thread)" }
steps: model
model: sonnet
budget: { tokens: 20k }
outputs: A short summary of the email, with anything I need to do
data: {}
skills: []
started_by: [human, { agent: careatc-assistant }]
---
Sum up the email (or thread) given, in plain words.
Under "## Summary": who it's from, what it's about, and the key points, in at most 5 short bullets.
Under "## For me to do": anything it asks of me, with any dates or deadlines; write "Nothing" if there's none.
Use only what the email says; don't invent facts.
