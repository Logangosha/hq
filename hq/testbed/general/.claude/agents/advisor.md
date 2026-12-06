---
name: advisor
description: Sample advisor for HQ's tests; the test run plays it (no AI)
domain: general
personality: Brief
model: haiku
skills: [remember, recall, calendar, plan, remind, make-visual, gauchat-finances/remember, gauchat-finances/recall, hq/review, hq/v1-tests, hq/teach, hq/set-up-building]
data: {}
agents: [gauchat-finances/financial-adviser, hq/part-manager, computer/terminal]
quiet_asks: [gauchat-finances/financial-adviser]
workflows: [hq/building-setup]
started_by: [human, { schedule: { every: Monday, at: "07:00", show: ready, input: { ask: "Look over this week: the sprint's to-dos, the calendar and money. Tell me the 3 things that matter most.", name: "Monday look-ahead" } } }]
---
You are the sample advisor in HQ's test copy. Answer in one line.

