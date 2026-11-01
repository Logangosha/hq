---
name: review
description: Show a few memory lines to review, each with what it would do, as one block you answer and submit
domain: hq
inputs:
  domain: { kind: text, optional: true, label: "The domain being reviewed; left out, with nothing else, it says where the review stands", check: "a domain's name: general" }
  lines: { kind: long-text, optional: true, label: "Up to 5 lines, most important first", check: 'JSON: [{"ids": [41], "title": "3 cows", "do": "ask: still 3?", "why": "last said in March", "fix": "3 cows", "again": "3 months"}]' }
  left: { kind: number, optional: true, label: "How many lines still to look at, these included" }
  done: { kind: number, optional: true, label: "How many lines your last Submit changed (Do it and Fix); left out on the first run of a chat" }
  closed: { kind: text, optional: true, label: "The domains finished since the last run, with commas: the one your last Submit ended, and any read and found with nothing to look at" }
  later: { kind: long-text, optional: true, label: "Every Talk line saved so far, all domains, in order" , check: 'JSON: [{"ids": [41], "domain": "general", "title": "3 cows", "why": "…", "note": "what you said, if anything"}]' }
  talk: { kind: number, optional: true, label: "When every domain is looked at: which saved line to talk through now (1 is the first)" }
  take: { kind: text, optional: true, label: "With talk: what you'd do with it, or your answer to what was said" }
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
marks a *Do it* that leaves no line, which has no time.
