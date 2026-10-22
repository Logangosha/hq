---
name: follow-up-all
domain: careatc
purpose: Follow up with several people about the same thing, each as its own follow-up run
inputs:
  people: { kind: text, label: "Who (names, separated by commas)" }
  topic:  { kind: long-text }
started_by: [human]
budget: { tokens: 60k, loops: 0 }
steps:
  split: { agent: careatc-assistant, input: [people, topic], starts: [follow-up], output: [started] }
paths:
  split: { done: end }
---
careatc-assistant starts one follow-up run per person, each with the same topic. Each run is its own run (a child of this one) and waits for my OK before its email goes out.
