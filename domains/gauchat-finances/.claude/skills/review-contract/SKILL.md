---
# Built by HQ from the legal toolkit's review-contract and this domain's toolkits/legal/review-contract.md. Don't edit it: change those.
name: review-contract
description: Read a contract and list its risks, odd terms and what to ask about
domain: gauchat-finances
from: legal/review-contract
model: sonnet
inputs:
  contract: {kind: long-text, check: the contract's text}
steps: model
outputs: A short review, handed back to whoever asked
skills: []
started_by:
- human
- {agent: lawyer}
budget: {tokens: 30k}
---
Read the contract you're handed. Under "## Review", list in plain words:
- its risks, most serious first;
- any odd or one-sided terms;
- what to ask about before signing.
Keep it under 200 words. Don't invent terms that aren't in the text.
