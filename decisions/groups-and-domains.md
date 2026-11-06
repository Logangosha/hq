# HQ Decisions › Groups and domains

[All decisions](README.md)

(owner, 2026-11-06; talked through, not built yet. It starts after the [Safety net](feature-todo.md).)

## Why
General, finances, work and health each hold everything about their area, so each one keeps growing. To find something, an agent searches a whole domain at once, which costs context. Instead, HQ saves and finds **top-down**, a few small reads from high to low. It's pictured like a library, but built in plain data words.

## The levels
- **Group:** a name, a one-line summary and its domains. Nothing else. It's what you see on Home and what an agent reads first. Today's four domains become groups: **General, Finances, Work, Health**. Later: Homestead, our business.
- **Domain:** something specific (*Tinker*, *Paycom*, *CareATC*, *Cactus Jacks* in Work). A domain *can* have agents, skills, workflows, toolkits and data; each is optional. About 100 domains, not thousands, and domains come and go.
- **Data:** each domain keeps its own small database, `memory.sqlite`, with the same `remember` and `recall`. Other data it has (bank rows, the calendar) keeps its own tables, each with a card saying what it holds and its columns.
- **Section:** today's *subject*, the one label each saved line gets from its domain's fixed list (general's: people, values, goals, place, routines, history, misc). Each section gets a one-line card and a live count from the database.
- **Line:** one saved memory.

```
Work                "my jobs"
  Tinker            "my job at Tinker: pay, schedule, people, documents"
    pay             "what I earn and when"        3 lines
```

## Finding and saving
- **Finding:** advisor reads the group cards, picks one, reads its domain cards, picks one, reads its section cards, then recalls in one section. *How much do I make at Tinker?* → Work → Tinker → pay.
- **Saving:** the same path top-down. When nothing fits, the *Save?* line suggests a new section or domain, and you OK it.
- **One home per line:** a CareATC document lives in the CareATC domain's documents section. *All my documents* is a search across domains, not a domain of its own. Other places point to a line and never copy it.

## Who reads and writes
**Advisor** runs every domain's `remember` and `recall` (true today for all four). A new domain gives advisor both automatically. A domain agent (finance, health, work …) is only for its judgment: you ask it, or advisor hands the question over.

## Balance
The counts on the cards make balance measurable. A section that's too big splits (general's *people*, 79 lines on 11-06), and a domain doing too many jobs splits (homestead out of general). Tiny ones merge, and a dead domain is archived, never deleted. HQ review suggests the change and you OK it; HQ learns spots it from use later.

## Steps
Each one adds its own tests to the safety net.

| Step | Adds | Check |
|---|---|---|
| 2a Groups | the four groups, each holding today's domain with a summary line; Home shows groups (mockup first); nothing moves | Home shows 4 groups, and one opens to its domain |
| 2b Section cards | a card and a live count for each subject, on the domain page | Work: *jobs 15 · skills 7 · projects 2 · education 2* |
| 2c Finding top-down | advisor walks group → domain → section → recall | the Tinker pay question answered in a few small reads, with the path shown |
| 2d Saving top-down | remember picks the path; a new section or domain suggested when nothing fits | something new is told, and where it would go is shown |
| 2e A new domain, easily | *make a Tinker domain in Work* creates the database, sections, and advisor's remember and recall | Tinker shows under Work |
| 2f Split Work | a sketch with the real lines, then the move into Tinker, CareATC, Paycom and Cactus Jacks (copy first, old lines archived) | nothing lost or doubled |
| 2g Split General | the same for General; a look at finances' *accounts* (244 lines) | *people* spread into its new domains |
| 2h Balance in HQ review | a section too big, too small or in the wrong place → split, merge or move, which you OK | *review* suggests a real one |
| 2i Retire a domain | archive or merge a domain, keeping its data | a test domain retired, its lines still found |
