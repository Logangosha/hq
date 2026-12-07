---
name: todo
description: Open a new session that shows HQ's to-do list (what we plan to do next, in order)
domain: hq
---

# /todo: a new session with the to-do list

The owner typed `/todo` (owner, 2026-12-01): open a fresh session that shows what we plan to do next. Don't show the list here.

1. Start a new session with `mcp__ccd_session__start_session`: `initiation` "user_asked", `context` "fresh", `use_worktree` false, title "HQ to-do list". If the tool is only listed as deferred, load it first with ToolSearch (`select:mcp__ccd_session__start_session`). Use this brief:

   > Show the owner HQ v1's to-do list. Read `decisions/feature-todo.md`, the section *Next, in order*. Show each item as one short plain line: its number, its name and what it is in a few words, plus how far along it is if it has started (e.g. *slice 1 passed*). Mark the first item as next. Leave out the dated notes in brackets and the *After v1* list (say only that it exists). Don't open links or build anything. End by asking which one to start, with the first as the recommendation. Change no files and commit nothing. Then follow `CLAUDE.md` for whatever the owner picks.

2. Here, say in one line that the to-do list is opening in the new session, with a link to it.
