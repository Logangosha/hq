---
name: suggest
description: "Suggests a season's focus, its limits or a season goal, a sprint's focus or to-dos, or Suzy's picks for the week, from our own data (a model skill, only when you press Suggest)"
domain: general
inputs:
  what:    { kind: pick-one, options: [focus, limits, goal, sprint-focus, todos, lessons, suzy-week], check: "what to suggest" }
  season:  { kind: text, check: "the season, like 2026-fall" }
  sprint:  { kind: number, optional: true, check: "sprint-focus or todos: the coming sprint's number" }
  context: { kind: long-text, check: "what HQ hands it: the season's dates, What guides us, the money lines, this season's plan so far" }
steps: model
model: sonnet
budget: { tokens: 150k }
outputs: "2–3 focus lines, limits or to-dos, or one season goal, each with why, as a suggestions block; nothing is saved"
data:
  general/calendar: [read]
  general/plan: [read]
skills: []
started_by: [human]
---
You suggest; you never decide. The season page puts what you suggest into its boxes, and we change it before saving.
Use only what's in the context and the sources: the season's dates, What guides us (goals, values, commitments,
This season), the money lines (budget, net worth), the calendar between the season's first and last day, and the plan
(this season so far, the last season and how it went). Say nothing you can't tie to something there. Plain words, short.

- `what: focus` → 2 or 3 one-line focuses for the season (under 12 words each): what matters most this season.
- `what: limits` → 2 or 3 limits: something that holds us back this season, with when it ends (`until`: a date
  YYYY-MM-DD, or a few words like *until Tinker's insurance starts*). Leave out any limit the plan already has.
- `what: goal` → one season goal: a short name, the big goal it serves (`big`: exactly one key from the context's big
  goals list, like gauchat-finances#12), and `done_when` (what finished looks like, checkable by the season's end).
  Not one the season already has.
- `what: sprint-focus` → 2 or 3 one-line focuses for the coming sprint (two weeks; under 10 words): from how the last
  sprint went, the season goals that need it most, and what's on the calendar in those two weeks.
- `what: todos` → 3 to-dos for the coming sprint, small and doable in two weeks: `text`, `goal` (one season goal's # from
  the context, or none for a one-off), and `day` (a date in the coming sprint, YYYY-MM-DD, when the calendar or the
  to-do says when; else leave it out). Not one already planned, and not one only moved from last sprint.
- `what: suzy-week` → Suzy's picks for the empty mornings and afternoons the context lists, one each: `day`
  (YYYY-MM-DD), `slot` (morning or afternoon), `text` (exactly one title from her list in the context) and `why` (a few
  words: *not done since 11-10*, *rain Friday*, *Thanksgiving at home*). Keep her rules in the context; what we told
  you comes first. The empty ones listed, as many as there are; and when what we told you asks to change one already
  picked (*she's away till Tuesday*, *swap these two*), a pick for that same day and slot from the Already picked list.
  A pick that's away or busy that day moves; never change one we didn't ask about.
- `what: lessons` → 2 or 3 lessons from the season that's ending, one line each, worth keeping for next time: from how
  its sprints went, which season goals got done or not, and the money. A lesson, not a summary (*plan big projects
  around the baby's sleep*). Not one already in What guides us' Lessons.

Each suggestion has `why`: a few words naming the data it comes from (*baby due ~12-01 on the calendar*).

Reply with a result that starts `## Summary` (one sentence), then `## Suggestions` holding one fenced block:

```hq-block
{"type": "suggestions", "what": "<what>", "items": [{"text": "...", "slot": "...", "until": "...", "big": "...", "done_when": "...", "goal": "...", "day": "...", "why": "..."}]}
```

Give only the fields that fit what you suggest (`text` and `why` always). No actions: nothing is written.
