---
name: first-ask
domain: hq
purpose: Decide whether an agent may ask other agents in this session
type: rule
used_by:
  - rule: first-ask                # P9: the first ask in a session waits here
decides: human
input: [who asks, who it asks, the question]   # from the rule
choices: { no: it may not ask, ok: it may ask agents on its list this session }
comment: { no: optional }
---
Opens the first time an agent asks another agent (one on its agents list) in a session. OK lets it ask agents on its list for the rest of that session without asking you again; No means no asking in that session.
