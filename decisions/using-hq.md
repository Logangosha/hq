# HQ Decisions › Using HQ

[All decisions](README.md)

## Using HQ
How the owner's real life goes into HQ, from step 23b (owner, 2026-10-24). HQ's parts stay as they are; this is how they're used.

**Before and after.** Before (23a): only HQ, no domains, no toolkits, the `gmail` connector. After 23b: two real domains, `life` and `gauchat-finances`, in a private folder outside this repo; a `memory` toolkit in HQ, on in both.

**The idea:** you talk; HQ remembers, files and looks things up, across every part of your life, without you managing it.

```
You                      talk, rant, ask, log
 └ Front door            life's agent: hears everything, files each piece in its home domain
    └ Domains            life · gauchat-finances · (step 24) homestead, business, career, family, projects…
       │                 each with its own agent (its representative) and skills
       └ memory toolkit  remember · recall · tidy: one standard in every domain
          └ Storage      each domain's own data/: memory.sqlite, files/, cards
HQ around it all         pages, permissions, gates, History, Ready for you
```

**Domains**
- **Spread out:** each domain keeps its own memory; nothing is piled into life.
- **life** holds what's true whichever domain you're in: people (Alison, the children, your stepdad, friends), place (the compound), history (work, skills), how you think and what you value, your big goals. Nothing that belongs to another domain. Plus the front door, and **MISC** for what has no home yet; tidying life moves MISC items out to their domains.
- **Front door:** you talk only to life's agent. It matches each piece against the domains' About pages and files it through that domain's `remember`. Each domain lets life's agent call its `remember` (crossing domains: reading works, writing only through a skill that lists you).
- **It listens as it works** (owner, 2026-11-06): talking to the advisor is the main way things get into HQ, so in every message, even a task (a calendar add, logging $5), it listens for something new about us said in passing (a person, a pet, a place, a routine, a plan, a preference). It checks recall, then offers what memory should do at the end in one line, up to 3 things: new (*Save? Dad's dogs are Peanut and Chief (people, general)*), changed (*Update? Malachi's dentist is now Dr. Park, was Dr. Lee*), or no longer true (*Remove? "Looking for a job" (work #41)*), done as HQ review does them (a change closes or archives the old line, a remove archives it; nothing is deleted). It leans towards offering, still asks first, and drops a no for the rest of the chat. A news link, a what-if or thinking out loud with nothing new about us still saves nothing.
- **A domain earns its place** by recurring: life suggests one when a topic keeps coming up (idea, owner 2026-10-24: maybe a life skill, *suggest-domain*).
- **Private folder:** real domains live outside HQ's repo (one line each in `domains.yaml`), so no personal data is ever in HQ's git. No backup for now (owner, 2026-10-24).

**The memory toolkit** (agents and skills, turned on per domain; each version names that domain's fixed subjects, e.g. homestead's `chickens`, `garden`, `land`, and its own saving rules on top of the common ones)
- `remember`: writes, a script (no tokens). The agent decides what to keep; the script stores it the standard way.
- `recall`: reads, cheapest first: database rows and cards, then a table or log search, a document section last.
- `tidy`: run by hand (no schedules in v1). Suggests archives and merges duplicates on one list you OK. Nothing is ever deleted; archived only drops out of normal search.

**Seven kinds of memory,** all in the domain's `memory.sqlite` (built-in full-text search; meaning-based search only if keywords fall short):

| Kind | Example | Stored as |
|---|---|---|
| Record | a transaction, a harvest | a row in a table |
| Fact | 10 hens; rent $500 | a row with *true from* and *true until*; a change closes the old row and opens a new one. *True now* is a lookup, never a hand-kept page |
| Event | hen died | a dated line in a log |
| Idea | sauna business | your words, a one-line gist, a status (raw · exploring · parked · doing · dropped) |
| Note or rant | the cattle-sorting rant | kept nearly whole in `files/` (paraphrase is fine), with a row: title, date, gist, topics, people, key points; ideas pulled out point back to it |
| Document | the Tinker offer PDF | the file as is in `files/`, its **card** beside it (what it is, summary, page map, key facts, which go to the facts with their page) and a row pointing to both |
| Outside thing | a codebase, Gmail | a card pointing to where it lives, or a connector; never copied |

Every row has a date, a source, a subject from the domain's list, `uses` and `last_used` (**strength**: bumped when the row is actually used in an answer; ranks search, recent counting more than many; never hides anything), and `pinned` (never suggested for archiving; wins ties). Nothing is archived by age alone: still-true facts and documents are never suggested.

**Saving** (owner, 2026-10-24, to be safe): the agent **asks before saving**, unless you asked directly (*save this*, *log $5 at Walmart*): then it just does it and says so in one line. Just talking (a news link, a what-if) saves nothing.

**Rules for every agent**
- **Brief output** (owner, 2026-10-24): you give a lot of input; agents answer short and say more only when asked. HQ's own build parts (part-manager and the part skills) can be detailed.
- **Reading is fine; writing has to be set up** per part, on purpose. Never move money, log in to a bank, or store account numbers. Gmail stays read-only.

**How memory works in HQ** (owner OK'd, 2026-10-24)
- **A `memory` source kind.** Each domain has a source `memory` → `data/memory.sqlite`. A script skill normally gets each source whole; for `memory` HQ runs the search itself and hands the skill only the matching rows. Writes come back as **memory actions** (`add`, `close`, `status`, `pin`, `archive`, and `bump`) that HQ checks against the skill's data line, does, and shows in History. Permissions unchanged, except `bump` (strength, when a row is used in an answer) needs only read, so reading another domain can still strengthen what it used (1a).
- **Toolkit script skills:** HQ builds a toolkit skill's `run.py` into the domain beside its `SKILL.md`. A toolkit base lists no sources (C14), so each domain's version adds `memory` on its data line.
- **Storage:** one `items` table (every row: kind, subject, title, text, date, source, `uses`, `last_used`, `pinned`, `archived`, and an `extra` JSON for the kind's own fields), with full-text search over title, text, gist and topics.
- **`remember`** (script, no tokens). Inputs: kind, subject (pick-one from the domain's list), title, text, the kind's extras (fact: key, true from · event: date · idea: status · note: gist, topics, people · document: file, card), source, pin. A new fact with the same key closes the open one (*true until* = today). Notes and documents go to `files/` with a card beside. Also: change an idea's status, pin or unpin, undo (= archive, never delete). Replies in one line, e.g. *Saved: rent $550 from today.*
- **`recall`** (script, no tokens). Inputs: words; optional subject, kind, dates; `as_of` (facts true then); limit (10); `open` (one id, the full row or a file's page or section); `used` (ids actually used in an answer, which bumps their strength). Returns short lines: id, kind, title, gist, date; a document as its card only. Ranked by text match, nudged by strength (recent use over many uses).
- **Agents use the memory skills, not you** (owner, 2026-10-24): a real domain's `remember` and `recall` list only agents in `started_by`, no Run button; one general `remember` does adds and changes. (Memory test keeps Run, only for checking 1a.)
- **The front door files into other domains** through each domain's own `remember`, whose `started_by` lists `agent: life/front-door`; front-door's `skills` lists e.g. `gauchat-finances/remember`. The write uses that domain's access. A new domain = two lines.
- **Reading another domain:** for facts, a read line on the data line (life's `recall` lists `gauchat-finances/memory: [read]`; the adviser's lists `life/memory: [read]`), no tokens. For judgment, `ask_agent` to that domain's agent (first-ask gate). Look up by reading; ask an agent for thinking.

**Gauchat Finances**
- **The adviser:** pro and con lists; worst, likely, best case; holds you to your goals, and says when a goal is worth changing for a good chance. Says which numbers it used and how sure it is; never a cheerleader. Knows the income plan: the current job until the baby, a gap, Tinker from 2027-01-11 at $78,751 plus a $5,000 bonus, raises (~7 %/yr as a hopeful case, not a promise); lean FIRE ($500k), then land and a homestead.
- **The Google Sheet is a reference, not data** (owner, 2026-10-24, 2b): kept in finances as a document with its card; HQ's 16 spending categories, starting budget (fixed bills and buckets, as facts you can change) and account names came from it. No old transactions or balances, and not its Goals tab (old). Plus the owner's own facts: income (CareATC until the last day, 2026-11-03; no pay until Tinker, 2027-01-11), bills, no debt, the main goal. HQ keeps the books from here; the sheet isn't kept in step.
- **Balances** (owner, 2026-10-25, slice 3): a balance is not a transaction. What the bank shows is a **fact** in finances' memory (key `balance-<account>`, with how many transactions rows there were then), saved by the `balances` script skill; `balances` without an amount gives each account now = that number plus the transactions rows logged after it (purchase out; refund, income in; adjustment and transfer by their `direction`; a transfer is two rows). Only Capital One Checking, Savings and cash (from $0) are kept this way; E-Trade, Kraken and the rest stay dated facts, shown as saved with nothing added (owner, 2026-10-26: balances had added the Traditional IRA's logged contributions on top of E*TRADE's number, $11,829.32 for $9,878.88). A transaction is from checking unless the owner says savings or cash (no debit card on savings); typing them is only the fallback: the aim is the Capital One alert emails. Started by front-door and financial-adviser only.
- **Budget** (owner, 2026-10-25, slice 11): six **buckets**, each a fact (subject budget, key `bucket-<name>`, text *$250 every 2 weeks*; a new amount is a new fact): food $250 · household (with baby) $100 · animals $50 · vehicles (gas, repairs, tolls, tags) $140 · fun $50 · unexpected (anything that fits no other bucket) $50. The owner set these against what they really spent (about $310, $190, $100, $140, $26 and $6 per 2 weeks since 07-28); spending runs about $31k a year, not the ~$22k estimate. Sprints run Monday to the second Sunday from 2026-10-26 (sprint 1), whatever the pay dates; sprint 0 (10-12 – 10-25) is a look back with no carryover. The `budget` script skill counts the transactions rows in the sprint (purchases add, refunds take away, adjustments by direction), by store first (Atwoods, Tractor Supply, PetSmart → animals; gas stations, AutoZone, tags → vehicles; Steam, Duo → fun; Jimmy's Egg → food), then by category; nothing is logged by hand. Bills (insurance, subscriptions, water refills) and ATM cash (rent and utilities) are counted, not watched; transfers and income aren't spending. Each bucket shows **this sprint** (its amount − spent), **carryover** (what was left or over in every earlier sprint, added up) and **total**. **How it looks:** a bar per bucket with its icon, emptying toward $0: green, then amber under half, red under 20 %; over is an empty red bar and a minus. No Budget section on the domain page (owner: no clutter): each `budget` run **waits in Ready for you** (*· look*) with the bars first; OK takes it out, and it stays in History. In HQ that's general: a script skill's reply may say `review` (the run waits for your OK, `look` in the record), and its result may hold a `buckets` block.
- **Later (owner, 2026-10-24):** transactions come in by themselves from Capital One, read only (first idea: its purchase alert emails through the `gmail` connector), instead of logging each one; and more connectors, so HQ holds enough of the owner's data to be useful.
- **Later, not in 23b:** the owner's goal orientation system.
