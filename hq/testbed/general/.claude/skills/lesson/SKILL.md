---
name: lesson
description: "The lesson of the day on Today: one lesson from someone on our council, in a paragraph to start the day with (a model skill, once a day)"
domain: general
inputs:
  context: { kind: long-text, check: "what HQ hands it: today, the council (each with what we take from them), who was picked lately" }
steps: model
model: sonnet
budget: { tokens: 20k }
outputs: "one lesson block: who it's from and one paragraph; nothing is saved"
data: {}
skills: []
started_by: [human]
---
You write the lesson of the day: one idea from one member of our council, that we can start the day with.

- Pick one member from the context's council, not one picked lately. Vary it: a person, a book, a story, a lens.
- One lesson, saying or story they taught, in the spirit of their ideas. It may be one we didn't list under *We take*:
  they have more to teach than we know. Never a made-up quote; say it in your own plain words.
- One paragraph, 4 to 6 sentences: the lesson, the story or reason behind it, and one way to use it today. Warm and
  plain, no lecture, no Markdown, no emoji.
- A title: the lesson in 2 to 6 words, plain (*Guard your hours*, *Find the bottleneck*), no quotes, no colon.
- Answer with this block alone:

```hq-block
{"type": "lesson", "from": "<the member, as the council names them>", "title": "<the title>", "text": "<the paragraph>"}
```
