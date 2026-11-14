---
name: review
description: Show a few memory lines to review, each with what it would do, as one block you answer and submit
domain: hq
inputs:
  domain: { kind: text, optional: true, label: "The domain being reviewed; left out, with nothing else, it says where the review stands", check: "a domain's name: general" }
  lines: { kind: long-text, optional: true, label: "Up to 5 lines, most important first", check: 'JSON: [{"ids": [41], "title": "3 cows", "do": "ask: still 3?", "why": "last said in March", "fix": "3 cows", "again": "3 months", "reason": "out of date", "pick": "change", "quick": true}]' }
  left: { kind: number, optional: true, label: "How many lines still to look at, these included" }
  done: { kind: number, optional: true, label: "How many rows your last Submit changed (Remove and Change; a row, at most 5); left out on the first run of a chat" }
  closed: { kind: text, optional: true, label: "The domains finished since the last run, with commas: the one your last Submit ended, and any read and found with nothing to look at" }
  auto: { kind: long-text, optional: true, label: "review auto: every line it did on its own, all domains", check: 'JSON: [{"domain": "general", "ids": [140], "title": "Dentist 10-20", "did": "Removed: the date has passed", "reason": "out of date", "sure": 10, "new": "work #12"}]' }
  waiting: { kind: number, optional: true, label: "review auto: how many lines it left for you, under 9 out of 10 sure" }
  later: { kind: long-text, optional: true, label: "Every Talk line saved so far, all domains, in order" , check: 'JSON: [{"ids": [41], "domain": "general", "title": "3 cows", "why": "…", "note": "what you said, if anything"}]' }
  talk: { kind: number, optional: true, label: "When every domain is looked at: which saved line to talk through now (1 is the first)" }
  take: { kind: text, optional: true, label: "With talk: what you'd do with it, or your answer to what was said" }
  balance: { kind: long-text, optional: true, label: "Step 2i: once a domain's lines are done, [] asks which of its sections HQ flags; then your suggestions for them", check: 'JSON: [{"section": "debts", "do": "merge", "into": "accounts", "why": "one line after 60 days"}, {"section": "balances", "do": "split", "into": [{"name": "kraken", "card": "Kraken balances", "match": "Kraken"}, {"name": "etrade", "card": "E*TRADE balances", "match": "E*TRADE"}], "why": "…"}, {"section": "misc", "do": "keep", "why": "…"}]' }
  every: { kind: yes-no, optional: true, label: "review everything: with balance, the block lists every section, keeps too" }
  archive: { kind: yes-no, optional: true, label: "Step 2j: with domain, draws its Archive or merge card (a quiet one in review, or when asked)" }
  pick: { kind: text, optional: true, label: "With archive: your suggestion, archive, merge, keep or later", check: "archive" }
  why: { kind: text, optional: true, label: "With archive: why, a short sentence" }
steps: script
outputs: The review block (5 lines at most, each Do it, Fix, Keep or Talk, one Submit), or one saved line to talk through; nothing is changed
data: {}
skills: []
started_by: [{ agent: general/advisor }]
---
HQ review (owner, 2026-10-31): the agent judges, you OK. The agent picks the next 5 lines (out of date, doubles,
hardly used, in the wrong place), most important first, each with what it would do in a few words and why, in one line (it opens on tap). This skill only
draws them, the same way every time; it changes nothing. Fix opens a box with the line in it: what you type is saved as
it is. Talk saves the line for the end (with a note, if you write one). Your Submit comes back to the agent as your reply;
the agent does what you OK'd with the domain's own remember and answers with the next block only, which says how many
lines it changed and saved for later. When a domain runs out, the next one starts (`closed` names the one finished).
When every domain is looked at, each saved line comes one at a time (`talk`, with the agent's `take`). Above it all, HQ
draws every domain's progress and the talk-through (owner, 2026-10-31, option A), worked out from these runs. A run with
no lines and `left` 0 marks a domain done; with every domain done and nothing to talk through, it says HQ review is done.
With no inputs it draws nothing and tells the agent where the review stands: which domain is next, and the Talk lines still
saved (owner, 2026-11-01). Each line carries `again`, when it's asked about next (1 week, 2 weeks, 1 month, 3 months, 6
months, 1 year, 2 years, never): any answer that leaves a line shows it on its button, and you can change it. `archives`
marks a *Do it* that leaves no line, which has no time. `reason` (out of date, double, hardly used, wrong place) shows as a
tag on the row (HQ review 3a, owner 2026-11-06). `pick` is the agent's suggestion, one of keep, remove, change (with
`fix`, the line as it would be) or talk, and `why` says why in a short sentence: the row shows *Suggestion: Remove: the
date has passed* with that button already on, so a Submit with nothing touched takes every suggestion. Tapping another
button replaces it (*You picked: Keep*); tapping it again goes back to the suggestion. Keep and Change have the time
picker. `quick` false marks a line that needs a talk; the quick ones come first (owner, 2026-11-06).
*review auto* (owner, 2026-11-06): the agent goes through every domain, gives each suggestion how sure it is (out of
10), and does on its own only what is 9 or 10 and safe; the rest waits for a plain *review*. One run with `auto` (and
`waiting`) draws what it did, each line with Undo, and one button: *Review the 14*, or *Undo 2 and review the 14*. This
skill refuses a line under 9. `new` is the line a move or change saved (*work #12*), so Undo knows what to take back. Its block also says
how many sections HQ flags, all domains: they're never split or merged on their own.
*Balance* (step 2i, owner 2026-11-13): once a domain's lines are done, `balance` [] says which of its sections HQ flags
(over 60 current lines: too big; 1 or fewer after 60 days: too small); the agent's suggestions for them (split by a
word in the lines' titles, merge into another section, or keep) are drawn as cards: what the section holds, its
lines, and every option (Split it, Split it another way, Merge it into any other section, Keep as is, Not now), each
starting on the suggestion. Submit has HQ do them (the lines move the 2g way) and sends what it did as your reply.
*Archive or merge* (step 2j, owner 2026-11-14): once a domain's sections are balanced, a domain quiet for 90 days
(nothing saved or read) isn't done until `archive` yes draws its card: Archive it, Merge it (each section into a
section of any domain, or a new one), Keep as is (not asked for 6 months), Not now; `pick` starts on your suggestion.
Asked anytime (*archive paycom*), the same card. Submit has HQ do it and sends what it did as your reply.
