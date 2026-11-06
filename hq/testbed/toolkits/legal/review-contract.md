---
name: review-contract
toolkit: legal
description: Read a contract and list its risks, odd terms and what to ask about
inputs:
  contract: { kind: long-text, check: "the contract's text" }
steps: model
model: sonnet
budget: { tokens: 30k }
outputs: A short review, handed back to whoever asked
skills: []
---
Read the contract you're handed. Under "## Review", list in plain words:
- its risks, most serious first;
- any odd or one-sided terms;
- what to ask about before signing.
Keep it under 200 words. Don't invent terms that aren't in the text.
