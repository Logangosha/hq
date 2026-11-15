# HQ Decisions › Build plan and v2

[All decisions](README.md)

## Build plan
How v1 gets built (owner, 2026-10-17). Not with the old HQ or its Work Items: the old HQ is a reference only. Built by hand, with Claude Code, one step at a time.

- **One step at a time, forward only.** Each step ends with something the owner can see and try. The owner is QA: if it looks right, the step is checked off and only then does the next one start. If not, it's fixed inside the same step. There is no going back to an earlier step.
- **Each step says how it's checked:** what to look at, and what would make it fail. Where a v1 test covers it, that test must pass.
- **Its own branch, nothing old in it.** Every step adds to the new branch only.
- **Tech** (owner, 2026-10-17): Python with FastAPI. Pages are built on the server from small templates, one per canvas part, using the canvas's own CSS (`hq-views.css`, `bundle.css`); only a little JavaScript. Start HQ with `python -m hq`; it serves `http://localhost:8765`.
- **Thin slices, not layers** (owner, 2026-10-17): each step adds one small piece end to end: its file format, the service code, its checks and the page that shows it, so the owner can try it at once. Never all the back end first and the pages later. Inside a step, the same: the smallest working piece first, then the next. Home grows the same way: each section appears in the step that makes it work.
- **Sample data:** the four domains on the canvas (HQ, Gauchat Finances, CareATC, Sundance), with test data, until step 23. **One exception** (owner, 2026-10-21, step 11): the owner's real personal Gmail, **read-only**, as `gauchat-finances/inbox` behind the `gmail` connector. Only `search_threads` and `get_thread` are labelled read; every other Gmail tool is an act, so no agent can change, send or delete anything until gates (step 14). The record keeps only the connector's name for a Gmail call, never a search or a message.
- **Steps can be split** if one turns out too big; the order stays.
- **A tag per passed step** (owner, 2026-10-17): every step is one or more commits on `hq-v1`; when the owner passes it, the checkbox commit gets the tag `step-N` (e.g. `step-0`). To look at or go back to any passed step: `git checkout step-N`.

### Where we are
- **Last passed:** step 23b, slice 23d (2026-10-29, tag `step-23b-23d`); 23 Domains for both of us is done. Steps 0–23a are all passed (19 dropped).
- **Next:** step 23b's [To do](#to-do-in-order), from the top.
- **Open checks:** slice 4 (built, its check put off).

### Running HQ while building
- **HQ now starts hidden when the owner signs in** (`pythonw -m hq`, output in `data/hq.log`): before starting a test copy with the `hq` launch entry, end that `pythonw.exe`; restart after code changes (auto-reload is off: it served stale code).
- `hq-slow-act` starts HQ with acts taking 20 s (T20).
- Write files UTF-8 with LF line endings.

### Step history
What was decided and seen as each step passed (from *Where we are (2026-10-23)*).

- **Tags:** steps 0–21 passed (19 dropped) and are tagged `step-0` … `step-12`, `step-13a`, `step-13b`, `step-14a`, `step-14b`, `step-14c`, `step-15a`, `step-15b`, `step-15c` (also `step-15`), `step-16a`, `step-16b` (also `step-16`), `step-17a`, `step-17b` (also `step-17`), `step-18a`, `step-18b1`, `step-18b`, `step-18c` (also `step-18`).
- **14 and 15:** Step 14 (Gates) was split into 14a step gates · 14b action gates and pre-approvals · 14c rule gates; step 15 (Stops and restarts) into 15a Stopped pages · 15b surviving a restart · 15c starting with the PC (owner, 2026-10-21); Results in Ready for you are v2.
- **16:** Step 16 is split into 16a waiting on other runs (T8) · 16b one run starting many (T24) (owner, 2026-10-22). Both passed.
- **17:** Step 17 is split into 17a adding parts (T1) · 17b changing and removing parts (owner, 2026-10-22); Both passed: through sessions with part-manager the owner added the sample domain Fitness and CareATC's `summarize-email` (17a), then made careatc-assistant warmer, removed summarize-email (its two mentions fixed in the same draft) and removed Fitness, leaving nothing behind (17b).
- **18:** Step 18 is split into 18a small changes (T15) · 18b part-rollout and the tester (T16) · 18c removing through part-rollout (T10) (owner, 2026-10-22).
  - 18a passed: through a session with part-manager the owner made careatc-assistant's wording shorter, which waited at small-change with only the changed lines and the checks (T15).
  - 18b's first part, b1, passed: through a session with part-manager the owner added budget-coach to Gauchat Finances by part-rollout (propose → check → review, one Change: a Dave Ramsey-style personality → apply, with no second ask).
  - 18b2 passed too (T16): the owner added savings-coach to Gauchat Finances by part-rollout; the tester proved all six test-plan lines on the first try (reach for access, two asks for behaviour, about 28k tokens) and the review showed its evidence.
  - 18c passed (T10): started from HQ with one line, part-rollout removed new-quest from Sundance (Used by: sundance-dev, domain.md, quests; the tester's 6 tests all passed when HQ ran them); its 4 past runs stay in Sundance's History.
  - Along the way (owner, 2026-10-23): the tester writes the tests and HQ runs them; the draft is written once (part-rollout starts at check); a session is that agent and nothing more; a session is for talking it out.
- **19:** Step 19 is dropped (owner, 2026-10-23: see its row).
- **20:** Step 20 (Toolkits) is split into 20a make a toolkit · 20b turn it on and use it as is · 20c a version made more specific · 20d change a base · 20e turn off and remove, built and checked by hand, not through part-rollout (owner, 2026-10-23; see Toolkits in v1).
  - 20a passed (tag `step-20a`): Home › Toolkits shows the sample `legal` toolkit, its page and base pages, and C14.
  - 20b passed (tag `step-20b`): legal is on in Gauchat Finances and CareATC as is; HQ builds each domain's lawyer and review-contract; a lawyer session works from what it's told, and since 20b no agent sees the owner's claude.ai connectors unless its card needs one.
  - 20c passed (tag `step-20c`): Gauchat's lawyer made more specific (Saul Goodman, opus, budget, add-transaction), CareATC's unchanged; C16; and every agent now gets its personality at session start.
  - 20d passed (tag `step-20d`): a changed base waits in HQ's Ready for you, re-checked and re-tested in every domain; the owner OK'd the lawyer base's *Precise* (#565) and both built lawyers changed together.
  - 20e passed (tag `step-20e`, also `step-20`): Turn off and Remove, each with a review first; the owner turned legal off in CareATC (#566) and, after lease-check was removed, in Gauchat Finances (#569; a No first, #568), then removed the legal toolkit from Home (#570). Their past runs stay in History. No toolkit is left; the sample `legal` can be brought back from tag `step-20d` for step 22.
- **21:** Step 21 passed (tag `step-21`): the owner moved Sundance out of HQ's repo and changed its one line; everything still worked, an old session reopened (HQ copies it under the new folder), and a wrong line fails C1 with where it looked (see Moving a domain in v1). Sundance is back at `domains/sundance`.
- **22:** Step 22 (All v1 tests, together) is split into 22a the tests without AI · 22b the tests with AI, then the full run (owner, 2026-10-23; see All v1 tests together).
  - 22a passed (tag `step-22a`): `legal` is back from `step-20d`, and `python -m hq.v1tests` passed 24 of 24 in one run with no tokens, in the throwaway domains Testbed and Testbed B (runs #610–#641).
  - 22b passed (tag `step-22b`, also `step-22`): every v1 test T1–T33 passed on 2026-10-23, five AI ones run by HQ, four by the owner in HQ, and the 24 without AI again on the final code; agents now see skill choices and defaults, and reach tests handle removed parts. Testbed is removed (its runs stay in History); `python -m hq.v1tests` brings it back for any later check.
- **23a:** Step 23a passed (tag `step-23a`).
- **23b:** goes in slices, each passed by the owner: **1a passed** (tag `step-23b-1a`), **1b passed** (tag `step-23b-1b`), **2a passed** (tag `step-23b-2a`), **2b passed** (tag `step-23b-2b`), **2c passed** (tag `step-23b-2c`), **3 passed** (tag `step-23b-3`); the Capital One alert emails are deferred until there are real transactions to look at (owner, 2026-10-25); **3b passed** (tag `step-23b-3b`: Talk to an agent on Home); next: 4. Later slices: see [Step 23b](#step-23b--first-real-domain).

### Steps
| # | ✓ | Step | You check it by |
|---|---|---|---|
| 0 | [x] | **New branch, clean** (`hq-v1`, no history from the old HQ). Only `decisions.md`, `diagrams/`, a short README pointing to the canvas, and a CLAUDE.md with the build rules | The branch has nothing from the old HQ |
| 1 | [x] | **Folders.** HQ's domain list (`domains.yaml`); a folder per sample domain with `domain.md`, `about.md`, `.claude/agents/`, `.claude/skills/`, `sources/`, `data/`; one simple agent and skill each | Claude Code opened in a domain's folder sees its agents and skills, and no other domain's (T26); `data/` is never in git (T27) |
| 2 | [x] | **Service and top bar.** The always-on service and the web page; the top bar read from `domains.yaml` | Add a line to `domains.yaml`: the domain appears in the top bar (T1) |
| 3 | [x] | **Domain page header and About page.** `domain.md` and `about.md` read and shown | Each domain's header and About page show what its files say |
| 4 | [x] | **Agents section and Agent page.** The agent file format (checks come in step 7) | financial-adviser's page shows what its file says |
| 5 | [x] | **Skills section and Skill page.** The skill file format and inputs | add-transaction's page shows its inputs |
| 6 | [x] | **Data section and Source page.** The source file format (local sources) | transactions' page shows its shape and who uses it |
| 7 | [x] | **Checks and Ready for you.** The checks for agents, skills and sources (C1–C5, C11, C13, and "a file can't be read") run on every page load; a failed check shows in Ready for you (domain page and Home) and opens a Stopped page with Check again; the top bar counts what's ready | Rename a skill: the failed check shows and opens a Stopped page naming the file, line and rule (T9) |
| 8 | [x] | **Run a script skill, the record and History.** The Run button and form; the SQLite record; History section | "Coffee, $4.50" from add-transaction lands in the data in under 10 s and shows in History (T2) |
| 9 | [x] | **Model skills and budgets** | A model skill runs within its token budget (T17) |
| 10 | [x] | **Permissions.** The access card and the permission hook; denials recorded and shown in History | An agent reaching past its list is denied with the reason (T4); crossing domains: read works, write is denied (T13, without the skill-call part); no login ever lands in the record or git (T14) |
| 11 | [x] | **Connectors.** Connectors section on Home, Connector pages, sources behind connectors with levels | An agent reads a source through a connector; one without access is denied (T7) |
| 12 | [x] | **Sessions.** New session opens Claude Code; Sessions table on the Agent page; session rows in History | Start a session with an agent and it runs its skill (T3); an agent in A calls B's skill that lists it, and it works (T13's last part) |
| 13a | [x] | **Runs in the background, and Running** (step 13 split, owner 2026-10-21). Skill runs in the background; live run pages; Running on the domain page, Home and the Skill page; spinning rows | Two draft-email runs at once both show in Running with spinners while HQ stays usable, and each run page turns Done by itself |
| 13b | [x] | **Workflows.** Workflows section and page; the runner: steps and paths; C9 · C10; workflow Run pages; pause, resume, stop; two runs at once | T18 · T21 |
| 14a | [x] | **Step gates** (step 14 split, owner 2026-10-21). Gate files; C7; a workflow waits at a gate step in Ready for you; the Decision page (choices as buttons, comment); follow-up gets approve and send | T5 |
| 14b | [x] | **Action gates and pre-approvals.** Acts on sources, action gates, `covers`; C6 · C8; sending becomes an act | T11 · T12 |
| 14c | [x] | **Rule gates.** over-budget (Stop · Extend); agent asks agent (`ask_agent`) with the first-ask gate | T22 · T23 |
| 15a | [x] | **Stopped pages** (step 15 split, owner 2026-10-21). A failing workflow step waits in Ready for you on a Stopped page: Send back to + Comment, Stop run · Try again | T19 |
| 15b | [x] | **Surviving a restart,** also in the middle of an act | T6 · T20 |
| 15c | [x] | **HQ starts by itself when the PC starts** | Sign in again: HQ is there, and what waited still waits |
| 16a | [x] | **Waiting on other runs** (step 16 split, owner 2026-10-22). `after`, blocked runs, the start_workflow tool, to-do lists in Running and the To-do list page | T8 |
| 16b | [x] | **One run starting many.** start_workflow in a workflow's agent step; each run a child of that run; Runs it started | T24 |
| 17a | [x] | **Adding parts, by hand** (step 17 split, owner 2026-10-22). `part-manager`, `check-parts`, `add-part`, `hq/definitions` and the `part-check` gate, made directly in Claude Code (the bootstrap rule) | part-manager adds a domain on request (T1); a skill added to CareATC runs |
| 17b | [x] | **Changing and removing parts, by hand.** `change-part`, `remove-part` | A changed personality shows as a diff and goes live on OK; removing a skill something still lists names it, and the draft fixes it; a removed domain leaves nothing behind |
| 18a | [x] | **Small changes** (step 18 split, owner 2026-10-22: 18a small changes · 18b part-rollout and the tester · 18c removing through part-rollout). HQ decides small or big; a small change waits at the small-change gate; your Change comment reaches the session. From here on, domain parts (agents, skills, workflows, gates, sources) are made through HQ; HQ itself (the build plan's steps, its code, and part-rollout and the tester themselves) is still built by hand in Claude Code with the owner, and tested like any step (owner, 2026-10-22) | T15 |
| 18b | [x] | **part-rollout and the tester** (b1 part-rollout without the tester · b2 the tester, owner 2026-10-22). Change at small-change goes back on its own; Your changes; part-rollout (propose → check → review → apply, apply-part; add-part and remove-part gone); big changes proven by a separate tester on a scratch copy; rollout-review shows its evidence | T16 |
| 18c | [x] | **Removing through part-rollout** | T10 |
| 19 | — | **Dropped** (owner, 2026-10-23). *Was: rebuild through HQ, the part skills and part-manager from step 17 remade through part-rollout.* HQ's own parts already pass every check like any part and already change through HQ; their logic is HQ's code, built by hand (step 18's rule); remaking them would only rewrite the parts running the rewrite. Instead the owner proved HQ changes itself: a small change to the tester's description through small-change (#537), and a big one through part-rollout (the tester may read sundance/quests, #548) and its undo (#555) | — |
| 20a | [x] | **Make a toolkit** (step 20 split, owner 2026-10-23; built and checked by hand, not through part-rollout). `toolkits/` in HQ's folder, toolkit.md and base files; C14; Home › Toolkits, the Toolkit page and base pages | Home › Toolkits shows legal; its page lists lawyer and review-contract and *No domain has it on yet*; their base pages have no runs and no buttons; give the lawyer base a data line and C14 shows in HQ's Ready for you (T28, without the tester) |
| 20b | [x] | **Turn it on, use as is.** Versions, building base + version into `.claude/`, C15 · C17, the domain's Toolkits section and page, *From the legal toolkit* on a version's page | legal on in Gauchat Finances and CareATC, as is: in each, a New session with lawyer works from what you tell it and asks when it needs more; review-contract runs; each domain's runs show only in its own History; Home's legal page lists both under Used by (T29) |
| 20c | [x] | **A version made more specific.** Base + version rules, C16 | Gauchat's lawyer page: Saul Goodman personality, opus, budget, add-transaction; CareATC's lawyer unchanged; legal's Used by says *made more specific* (T30). A CareATC version that drops review-contract's input, or the lawyer base listing a source, shows in Ready for you and nothing is rebuilt (T31) |
| 20d | [x] | **Change a base** (without part-rollout: HQ keeps the last OK'd base and builds from it). A changed base waits in Ready for you; its page re-checks and re-tests every domain's version, all or nothing | The lawyer base's *Neutral and precise* → *Precise* waits in HQ's Ready for you; its page lists Gauchat Finances and CareATC, each passing, with what changes in its lawyer; OK changes both built lawyers together; a change that fails one domain has no OK and changes nothing (T32) |
| 20e | [x] | **Turn off and remove** (buttons with a review first, no change until OK) | In CareATC › Toolkits › legal, Turn off: the review lists what goes and every check passes; OK removes its lawyer and review-contract, and its past review-contract run (#557) stays in History. In Gauchat Finances, Turn off lists the workflow lease-check and has no OK: legal stays on. Home › Toolkits › legal has no Remove while Gauchat Finances has it on (T33) |
| 21 | [x] | **Move a domain** | Move a domain's folder and change one line: everything still works (T25). Passed (owner, 2026-10-23): Sundance moved to `Documents/Sundance` with its one line changed; same parts, Quests and History, an old session reopened, a new one read the quests and was refused CareATC's data; a wrong line failed C1; moved back. See Moving a domain in v1 |
| 22a | [x] | **All v1 tests, together: the ones without AI** (step 22 split, owner 2026-10-23: 22a no AI · 22b with AI, then the full run). `legal` back from `step-20d`; Testbed and Testbed B; `python -m hq.v1tests` (see All v1 tests together) | The run passes T1, T2, T4–T9, T11–T14, T18–T21, T25–T28, T30–T33 in one go, with no tokens; each shows right on its page. Passed (owner, 2026-10-23): 24 of 24, runs #610–#641 |
| 22b | [x] | **All v1 tests, together: the ones with AI, then the full run** | T3, T10, T15, T16, T17, T22, T23, T24, T29 pass once each, kept small; then T1–T33 in one sitting, and Testbed is removed. Passed (owner, 2026-10-23): HQ ran T17, T22, T23, T24, T29 (#649–#663); the owner did T3 (#711), T15 (#713), T16 (#715) and T10 (#758) by hand; the 24 without AI passed again on the final code (#764–#796). Two gaps found and fixed: agents now see a skill's choices and defaults (T3), and a reach test after a removal no longer fails (T10, after a 3-loop part-rollout of about 450k tokens). Testbed removed |
| 23a | [x] | **Clean slate** (step 23 split, owner 2026-10-24: 23a clean slate · 23b the real Gauchat Finances). CareATC, Sundance, the sample Gauchat Finances and the `legal` toolkit removed by hand (no tokens; all still in tag `step-22`); History emptied (the old record kept as a backup outside git). The `gmail` connector stays | The top bar shows only HQ; Home has no runs and nothing in Ready for you; HQ's own pages still open and pass their checks. Passed (owner, 2026-10-24) |
| 23b | [ ] | **First real domain.** Gauchat Finances with your real finances, plus `life` and the `memory` toolkit, built in slices: see [Step 23b](#step-23b--first-real-domain) | Each slice's own check, under its heading |
| 24 | [ ] | **Shake-down** (owner, 2026-10-24). You add a few more domains as you like; what breaks gets fixed. First **24a** homestead (chickens, garden, Malachi, sauna, gear move from general); **24b** family dropped (owner, 2026-10-29: general is ours) | You use HQ day to day with no open problems |
| SN | [x] | **Safety net** (moved up from step 25 by the owner, 2026-11-06: every change from here on is guarded by tests). `python -m hq.v1tests` runs every v1 test in a scratch copy of HQ with its own test domains (Testbed, Testbed B, a sample general and a sample gauchat-finances, from `hq/testbed/`), its own record and memory, and its own HQ on port 8766; the owner's HQ, domains and data are never read or written, except a read-only copy of the real budget, transactions and net-worth code into the sample finances. T34–T44 cover step 23b. The fast set (no AI) runs before the owner is asked to check any step; every new step adds its own tests (CLAUDE.md). See [Safety net](#safety-net) | The fast set passes in a few minutes with no tokens; break one thing on purpose and its test fails naming what it saw; your HQ on 8765 and your domains are unchanged after a run. Passed (owner, 2026-11-06; tag `step-23b-safety-net`): the fast set 35 of 35 in 4 m 47 s; T36 failed when What guides us was broken on purpose; `--all` 40 of 40 in 6 m 12 s, about 26k tokens |
| 25 | [ ] | **Stable v1** (owner, 2026-10-24). every v1 test passes (the suite with its own test domains is the Safety net, moved up); the commit is tagged `v1.0`. Then v2 starts | The full test run passes on a fresh checkout; `git checkout v1.0` gives the stable version |

### Safety net
(owner, 2026-11-06; moved up from step 25) The tests that run after every change, so a new step can't quietly break an old one.

- **The rule** (owner, 2026-11-06): every new feature gets a test that proves it still works, in the same step, so the list grows with HQ and one command says whether everything still works. Without AI wherever it can be; where only an AI can do it, an AI test runs it and a script checks its result against what we expected.
- **Two commands:** `python -m hq.v1tests` is the fast set, every test without AI (a few minutes, no tokens). `python -m hq.v1tests --all` adds the five that use AI (T17, T22, T23, T24, T29: haiku, small budgets). `T5 T38` runs only those (after T1); `--look` stops where a test waits for you; `--keep` keeps the copy.
- **Its own copy:** each run copies HQ's code (what git has, plus new files) to a temp folder whose domain list has only `hq`, then T1 adds Testbed, Testbed B, a sample general (a sample advisor) and a sample gauchat-finances (a sample financial-adviser, made-up rows). The copy's HQ runs on port 8766 (`HQ_PORT`; HQ itself still defaults to 8765) with its own record and memory bases; T6 and T20 restart only the copy's HQ. No connector is copied, so nothing can reach a bank or a mailbox. The copy and the chat files it leaves are deleted at the end. The suite refuses to run anywhere but in a copy it made.
- **The real finance code, read only** (owner OK'd, 2026-11-06): the budget, transactions and net-worth skills live only in the owner's gauchat-finances folder, so each run copies just their skill files (never `data/` or memory) into the sample finances and runs them on made-up rows.
- **The `legal` toolkit** is a test toolkit in `hq/testbed/toolkits/`, on in Testbed (as is) and Testbed B (the Saul Goodman version), replacing CareATC and Gauchat in T28–T33.
- **Step 23b's tests (no AI):** T34 memory keys (a fact closes only the same key; no key closes nothing) · T35 archive never deletes, restore · T36 What guides us on Home and `/guides`, recall's frame · T37 review times (`checked`, recall with `review`, review everything) · T38 the hq `review` skill (picks, quick first, times, refusals, review auto, where it stands) · T39 budget block and sprint stepping · T40 transactions, What is this? and its answer · T41 split · T42 net worth · T43 a chat's block under its step with its model, Home's Last conversations · T44 an agent reads only its own card, run_skill refuses an unknown setting.
- **Found by it:** on a fresh record, `review` with no inputs crashed (`hq/reviewing.py`, a second review run assumed); fixed.

- **T22 brought up to date:** the first ask asks you in the session (19b), not at a gate; the test plays your Yes through the hook.

**Passed** (owner, 2026-11-06; tag `step-23b-safety-net`).

**Check:** the fast set passes in one go; one thing broken on purpose fails its test, naming what it saw; afterwards your HQ on 8765, your domains and History are as they were.

### Step 23b · First real domain
Gauchat Finances with your real finances, plus `life` and the `memory` toolkit (see Using HQ), built fresh *in* HQ, in thin slices, each checked by the owner before the next (owner, 2026-10-24).

Then you use it for a week: log spending, the monthly report, a stop and a fix (U2 · U17 · U21). 5–17: each slice's check is written when we reach it.

**Making HQ really usable** (owner, 2026-10-25; free options only, every connector read-only, no key, password or account number in git or any file, the owner enters any secret himself; no triggers or schedules yet: the parts they'll start are built now and run by hand, triggers stay v2).

#### To do (in order)
**Next, in this order** (owner, 2026-10-25; reordered by the owner the same day: **17** routines first, then **18** general, **19** Gmail, then 11, 11b, 11c, 11d, 9, 10, 12, 13, 15, 16). Done since: 17, 18, 19, 11, 11b, 11c, 8, 11d, 9, 23, 11f, 11g, 12, *Fresh data first*, *Chat: send anytime*. Added since: 11e, 21, 22 (done), 11f, 23, 11g, *Fresh data first*, *Chat: send anytime*, *HQ review*, *HQ learns*, *Last conversations on Home*, *Split a transaction* (done), *Agents read their whole card* (done). Reordered (owner, 2026-10-28): 9, 23, 11f, 12, then 13, 15, 16; 10 moved to later. Reshaped (owner, 2026-10-31): 13 and 4's check into HQ review, which opens This season; 15 and 16 into HQ learns; sprint and season reviews to v2.

##### 9 · Calendar in life
(owner, 2026-10-28) HQ's own calendar, part of `life`, so general can answer *what's on this week?* Not iCloud or Google (owner, 2026-10-28: we have no family calendar anywhere yet): no outside service, no password or sign-in; events are kept in `life` and you add them by telling general. Not on your phone or Alison's until HQ has a phone (v2).

**What it's for** (owner OK'd, 2026-10-28): your events (appointments, visits, family plans), added, changed and removed by telling general; dates HQ already knows (sprints, bills due, paydays, goal dates, the CareATC and Tinker days) shown from where they're kept, not copied, tagged with where from; and agents you allow read it and add to it (the adviser, gmail spotting a date in an email).

**Looks like** (owner picked A from mockups, 2026-10-28): a list by day, days with nothing left out, each event its time (or *all day*) and title; a span to pick, Week · Month · 3 months (grouped by month), ‹ › jumping by that span and Today; the same block on its page and in a chat.

Slices: **9a** events added, changed and removed through general, and the week list with ‹ ›; **9b** Week · Month · 3 months and Today; **9c** other agents read it and add to it; **9d** events that repeat (was *dates from other places on it*: owner, 2026-10-29, see 9d).

**9a ✓** (passed, owner 2026-10-28, tag `step-23b-9a`) **as built:** a `calendar` source in life (`data/calendar.json`, rows `id, date, time, title, note, removed`): adding writes an event's first row, a change or removal a new row with the same id, and the latest row is the event (HQ only adds rows; nothing is edited). A `calendar` script skill (no tokens; started by you and general) shows a week, or adds, changes or removes one event, and draws a calendar block holding every week from 4 back (or the first event) to 12 ahead (or the last), with ‹ › (header A); its In words lists the week's events with their #, for agents. general has it, with *adding is a direct ask, no Save?*; a date coming up goes in the calendar, not memory. First event: *Last day at CareATC*, Tue 11-03 (run #638).

**Check (9a):** in a chat, tell general *dentist for Malachi Friday at 3* → it adds it and the week's block shows under its step; *move it to 10:30* and *cancel it* → the block changes each time; *what's on next week?* → Last day at CareATC; fails if it asks "Save?", saves to memory instead, or a removed event still shows

**9b ✓** (passed, owner 2026-10-28, tag `step-23b-9b`; OK'd from a clickable preview): opens on today and the next 30 days; **Week · 30 days · Year** pick how much it shows, ‹ › move by that much, **Today** goes back to today and 30 days; Year shows the 12 months with how many events each, a month opens its list (then ‹ › go month by month). After adding or changing an event past the next 30 days, it opens on that event. **As built:** the calendar block holds every event and HQ's page script draws the views (the same on its page and in a chat); the skill's `week` input became `from` (the first day to show). Older 9a runs keep their week panes.

**Check (9b):** open a calendar run: 30 days from today; Year → a month opens its list; ‹ › and Today move as said; in a chat, *add the Tinker start Jan 11* opens on January; fails if a view shows the wrong days or Today doesn't come back

**9c ✓** (passed, owner 2026-10-29, tag `step-23b-9c`) **as built:** no agent has to go through another to use the calendar. financial-adviser has the `life/calendar` skill (and is in its `started_by`): it looks at what's on when a decision has dates, and adds an event only when you ask. gmail doesn't get the calendar: it stays the one agent that only reads email, never runs or saves anything. Instead general, given a date from an email, checks the calendar and asks *Add to the calendar? …*; it never adds one from an email without your yes.

**Check (9c):** in a chat, ask general *can we afford a trip Dec 4–6?* → the adviser's answer mentions the Wisdom tooth appointment on 12-05; open the financial-adviser from Home and say *add: roll over the 401k, Nov 10* → *Added: …* and it shows in the calendar; ask general *any dates in my email this week?* → it asks *Add to the calendar?* for one not on it; fails if any agent has to ask general to see the calendar, or a date from an email is added without your yes

**9d ✓** (passed, owner 2026-10-29, tag `step-23b-9d`) **as built:** only big things go on the calendar, not small, routine or organizing ones: no sprints, bills, E\*TRADE buys or goal deadlines for now; paydays once Tinker starts. With those left off, almost nothing needed showing from elsewhere, so instead of linking, an event can **repeat**: `every` year or month (a new `every` input and `every`, `count` in each row). A yearly event dated in an earlier year counts its years (*Rita's birthday · 45th*); one with no known year doesn't. Change or remove one by its id changes every time it falls. Added (runs #664–#675): birthdays (Logan, Alison, Susie, Rita, Matt, Mom, Mario, Dad, Grandma Paula), our anniversary 10-19, rent and utilities around the 20th (monthly), baby #2 due about 11-14; Tinker start was already on (#5).

**Check (9d):** open the calendar: Mon 11-16 Mario's birthday, Fri 11-20 Rent and utilities; Year → next year → Aug shows *Rita's birthday · 45th* and *Matt's birthday · 47th*; Oct shows *Logan's birthday · 26th* and the anniversary; in a chat, *Alison's friend Abby's birthday is 3/2* → general adds it every year; fails if a repeat is missing in some year or month, an age is wrong, or one shows with no known year

##### 23 · Domains for both of us: general, work, health
(owner, 2026-10-28; reshaped 2026-10-29, was *Tinker and health domains*) Domains are ways to organize our life, and both of us (Logan and Alison) use HQ. One hub that's always there; areas that come and go, each named for what lasts, not what's current (a job changes, **work** stays).
- **general** (was `life`; owner, 2026-10-29: not *family*, too narrow; not in the `hq` domain, which is HQ's own software in git): people, values, goals, routines, the calendar, and the agent you talk to.
- **advisor** (was `general`): the one agent either of us talks to; it knows who's talking (Logan or Alison), so *my dentist* lands under the right person.
- **gauchat-finances** keeps its name: it's our family's money, and a business could have its own finances domain later.
- **work** (new; was *tinker*): Tinker now, the job history, skills, résumé, projects (about 18 memories from life's history).
- **health** (new): the insurance gap, fitness, habits, the jiu-jitsu goal; then appointments, the baby and the kids' checkups.
- Not now: a space for each of us (owner: removed); *family* (24b, dropped: general is ours). Later: **homestead** (24a), and a sauna business with its own finances once it sells.

**Icons** (owner, 2026-10-29: no colors; same family, same kind of picture): Home `home` (the house) · HQ `terminal` (it's a project: projects and tech get the terminal) · General `chat` (a speech bubble: where we talk to advisor; owner picked it, 2026-10-30, was `hub`) · Gauchat Finances `savings` (the piggy bank: money things) · Work `work` (the briefcase) · Health `favorite` (the plain heart). Later ones follow the same pattern (e.g. Homestead `cottage`).

Slices: **23a** `life` → `general` and `general` → `advisor`; **23b** who's talking (dropped, owner 2026-10-29: enough that advisor knows we both use it; one line in advisor says so, and it asks when it matters); **23c** work; **23d** health. Each one's details when we reach it.

**23a ✓** (passed, owner 2026-10-29, tag `step-23b-23a`) **as built:** the folder `Documents/Life/life` is now `Documents/Life/general`, its line in `domains.yaml` too; `general.md` is `advisor.md`. Every file that named them changed (22 across general and gauchat-finances: `life/…` → `general/…`, `life/general` → `general/advisor`, `{ agent: general }` → `{ agent: advisor }`, and the words in about, domain and the agents). Nothing in memory, the calendar or gmail changed. HQ's record: its 367 `life` runs now say `general`, sessions with general say advisor, so every old run opens (`/d/general/run/…`; `/d/life` is gone). Home's *Talk to an agent* picks advisor first (it picked part-manager after the rename). Past terminal chats were copied to the new folder's place in Claude Code (83), so they still show and resume. Backups of both domains and the record before the change are kept outside HQ.

**Check (23a):** Home shows **General** with **advisor** and gmail; talk to advisor: *what's on this week?* → the calendar; *what's my net worth?* → it asks the financial-adviser; an old run (#675) opens; a past session with general shows under advisor; fails if anything still says `life`, or general as the agent, or a memory or run is missing

**23c ✓** (passed, owner 2026-10-29, tag `step-23b-23c`) **as built:** a `work` domain (`Documents/Life/work`, the briefcase icon) with its own memory (the memory toolkit: remember and recall; subjects jobs, skills, education, projects) and no agent yet. advisor files work things there (`work/remember`) and lists them with `work/recall` by subject (owner's first try: *where did I work before Paycom?* found only Paycom by word, and work/recall was refused as not on its list; fixed, 2026-10-29); general's and finances' recall read it too, so any word search finds it. 20 memories moved through HQ (saved in work by its remember, then archived in general with *undo*; nothing deleted; their strength starts fresh): the jobs (Tinker AFB, Tinker hiring, the job choice, CareATC and its hours, Paycom, UCO research, ODMHSAS, QualityLogic, Cactus Jacks, the spring 2026 job search), the résumé (its file copied into work), skills (tech, languages, self-taught math), education (UCO, BPA), projects (personal, PAT and the goals app, GitHub). Stayed in general: the marriage, good memories, music and hands-on skills, sewing; in finances: Tinker pay, benefits, the commute.

**Check (23c):** Home's menu shows **Work** with the briefcase; Work's page shows its 20 memories; ask advisor *where did I work before Paycom?* → it finds it in work; tell it *I finished the Tinker onboarding paperwork* → it saves to work; fails if a moved memory is missing, still shows twice, or a work thing lands in general

**23d ✓** (passed, owner 2026-10-29, tag `step-23b-23d`; 23 is done) **as built:** a `health` domain (`Documents/Life/health`, the plain heart), for both of us and the kids, with its own memory (subjects fitness, habits, care, conditions, insurance, goals) and no agent yet. The calendar says when; health keeps what happened and what's true (*Dentist 11-19* in the calendar, *2 cavities, fillings planned* in health). A health detail that makes up a person stays with them in general (Matt's cancer). advisor files and lists health things with `health/remember` and `health/recall`; general's and finances' recall read it. advisor now files goals by C: one area's goal to that area, a goal across areas or about both of us stays in general. 4 memories moved through HQ (archived in general, nothing deleted): Fitness, Habits (sleep, screens, stretching), the Insurance gap, and the jiu-jitsu black belt goal.

**Check (23d):** Home's menu shows **Health** with the heart and its 4 memories; ask advisor *what are my health goals?* → the black belt and the habits, from health; tell it *the dentist found 2 cavities* → saved to health, not the calendar; fails if a moved memory is missing or shows twice, or a date goes into health instead of the calendar

**Seen in a chat ✓** (owner, 2026-10-29; between 23c and 23d; passed, tag `step-23b-seen-in-chat`): a run that asks you to look at it (the budget, net worth) used to wait in Ready for you until you opened it and pressed OK, even after you'd seen it in a chat. Now, once a chat has shown its block, it counts as seen: it leaves Ready for you by itself, stays in History, and its page says *seen in a chat*. One you didn't see in a chat (run from a domain page, or in a terminal) still waits, as before; budget rows still to sort come back on the next budget. **As built:** the chat's charts call marks the run `look = chat` (`record.looked(rid, "chat")`). Tried: net worth run #728 → in Ready; its charts shown → gone, *seen in a chat*.

**Check (seen in a chat):** in a chat, ask advisor *how's the budget?*, see the block, then go to Home: nothing new in Ready for you; run the budget from Gauchat Finances' page instead → it waits in Ready for you; fails if a run seen in a chat stays, or one not seen leaves

**Fresh rows ✓** (owner, 2026-10-30; after 11f; passed, owner 2026-10-30, tag `step-23b-fresh-rows`): a refresh in a chat gave new balances but no new bank rows, so advisor said checking *hadn't moved* while it had gone up $1,457 (the 10-30 paycheck). Balances are asked of the bank live; transactions come from Plaid's copy, which it updates on its own a few times a day (Capital One's was from 10-29 5:58 AM, rows to 10-27). **As built:** update-accounts now has Plaid fetch new transactions first (`/transactions/refresh`, in the free Trial) and waits up to 30 seconds; its first line says *Capital One: rows up to date, as of 10-30 11:25 AM*, or *rows BEHIND, as of …* when Plaid hadn't finished, and the adviser says that first and never explains a balance by missing rows. A refresh takes about 45 s. Tried: run #781 brought the paycheck, a $200 check deposit and the two E\*TRADE transfers.

**Check (fresh rows):** in a chat, ask advisor *refresh and show the last 5 transactions* → its answer says the rows are up to date with a time, and the newest rows are today's or yesterday's; fails if the time is missing, or a balance change is put down to rows that aren't there

##### 11f ✓ Investment review
*Passed 2026-10-30 · `step-23b-11f`*

(owner, 2026-10-26; to do, after 11d; owner, 2026-10-28: a skill in finances, after 23): a review of how our investments are doing (E*TRADE and Kraken: each account and holding, what we put in vs what it's worth, how it moved this sprint, against the risk rule) and whether something needs fixing (too much in one thing, money sitting uninvested, an account off its plan); details when we reach it

**Looks like** (owner OK'd the mockup, 2026-10-29: no sprints, one view as of today; *going further back in time* is the over-time chart, which reaches back to the first statement and grows by itself each month). **11f ✓** (passed, owner 2026-10-30, tag `step-23b-11f`: *investments look good*) **as built:** an `investments` script skill in gauchat-finances (no tokens; started by you and the financial-adviser), its block first on the run page and in a chat, waiting in Ready for you. Header *Investments · as of <day>*, the total, put in and what markets added (Kraken left out until its put in is known). **Over time:** a bar for each month-end, split by account, from the statements, then the last balance saved in each later month (a month with none keeps the one before); tap a month for its accounts. **Accounts:** put in, worth, gained, cash %; tap one for its holdings. *Put in* is the last statement's money in plus what the bank sent since (it only says *Morgan Stanley*: $375 a week counts to the Brokerage, $150 to the Traditional IRA); Kraken counts once you tell its total (a `put-in-kraken` fact, later transfers added), never guessed. **Each fund:** gain since bought, both accounts, from the last statements. **Mix** across all accounts. **Worth a look**, the same checks each time: money not invested (20%+ cash), buys going on through the pay gap (`income-gap`, against the risk rule), empty accounts (and Alison's IRA), overlapping funds (QQQ, VGT, SPY, VTI half or more), a put in not known. It points things out; what to do is ours (not licensed advice). First run #754: $38,628, +$1,844 (+5.5%) from markets.

**Check (11f):** run *investments* from Gauchat Finances: $38,628, Dec 25 → Now bars, tap Apr → *$13,407 · Brokerage $11,372 · Traditional IRA $2,034*; Brokerage opens its 6 holdings; Kraken *not known*; in a chat ask advisor *how are our investments doing?* → the block shows under its step; tell it what we really put in Kraken → it saves `put-in-kraken` and the next run counts Kraken; fails if a month is missing, a put in is guessed, or it tells us to buy or sell

##### 11g ✓ Transactions
*Passed 2026-10-30 · `step-23b-11g`*

(owner, 2026-10-30; after 11f and fresh rows) A view of every row in and out, like budget, net worth and investments: a table, ‹ › by sprint, each row's category, a *What is this?* for each one not labeled (your answer fills the table and the budget), and a heads up when the bank's balance and its rows don't add up.

**Looks like** (owner OK'd the mockup, 2026-10-30, with one change: the heads up on top is short, *Heads up: checking is $1,702 off from its rows*; the details go under *What is this?*). **11g ✓** (passed, owner 2026-10-30, tag `step-23b-11g`) **as built:** a `transactions` script skill in gauchat-finances (no tokens; started by you and the financial-adviser), its block first on the run page and in a chat, waiting in Ready for you. A sprint's rows newest first (date, payee, amount with money in green, category, account), ‹ › from sprint 0 to now, the sprint's rows, in, spent and invested. **One labeling:** how a row is sorted moved out of budget into `budget/sorting.py`, which both skills use (budget's output unchanged, byte for byte), so the table shows the budget's categories and its questions have the same keys; an answer through either (`sort`) is saved in `sorting` for both. A card purchase logged early and the bank's row show once, marked *logged early*; test rows that cancel out are left off. **Earlier sprint** (owner, 2026-10-30): before 11e, two purchases from 10-24 came in from the bank dated 10-26 and 10-27 (Jimmy's Egg $37.25, Cash App $3); each was offset by hand and logged again on its real day. They can't be removed and mustn't count now, so the bank row and its offset show as *earlier sprint*, counted nowhere, and the 10-24 rows count in Sprint 0 (they were wrongly paired with the bank rows and counted nowhere). Sprint 1 is unchanged; Sprint 0's food is $410 (was $373); Cash App's $3 is asked. **Heads up:** for checking and savings, the first balance saved after the bank's rows were first brought in, plus every bank row since, should be the bank's balance now (both $0 off today); when not, a short heads up on top, and under *What is this?*: *Checking: the bank says $19,279.39, its rows add up to $17,577.51, so $1,702 in isn't in the rows yet (rows as of 10-29 5:58 AM)…*. update-accounts now saves the time of the bank's rows (`rows-capital-one`) for it. First run #790: Sprint 1, 12 rows, 1 to label (the $200 check deposit).

**Check (11g):** run *transactions* from Gauchat Finances: *In step with the bank*, Sprint 1's rows with the paycheck on top, ‹ to Sprint 0; in a chat ask advisor *show our transactions* → the block under its step and it asks about the $200 check deposit; answer it → the next run shows it labeled, and the budget counts it too; fails if a row shows twice that the budget counts once, a label differs from the budget's, or the heads up shows while the numbers add up

**Block is the answer ✓** (owner, 2026-10-30; after 11g; passed, owner 2026-10-30, tag `step-23b-block-is-the-answer`): when a chat shows a block (the budget, net worth, investments, transactions, the calendar), the block is everything we need; the agent's words after it shouldn't follow it. **As built:** in a chat, a turn whose step showed a block folds the agent's words after it to one line, *advisor added a note ›* (tap opens it); words before the block, and turns with no block, stay as they are; the reply box is there for a follow-up. advisor and the financial-adviser now answer such a turn in a line at most, only what the block can't say (a refresh failed, rows behind, an answer saved), never repeating its numbers or where the run waits. Tried on the 8:55 chat (#755): the net worth, refresh and investments turns fold; the last-10-transactions and money-coming-in turns don't.

**Check (block is the answer):** in a chat, ask advisor *how's the budget?* → the block, then only *advisor added a note* (or nothing); ask *what's our biggest bill?* → a normal answer; fails if words after a block show unfolded, or a turn with no block folds

##### 12 ✓ What guides us
*Passed 2026-10-31 · `step-23b-12`* (slices 1 and 1b; This season waits for its own slice)

(owner, 2026-10-28, was *Financial independence*; reshaped 2026-10-29, was *Goals*) One place, for both of us (shown on Home; lines spanning areas saved in `general`), that shows what guides our decisions, in frames (owner OK'd the breakdown, 2026-10-29):
- **Goals:** what we're actively working towards, with a plan (saving and investing, a homestead, more children).
- **Aspirations:** what we'd like but aren't working on now (work out more, the black belt, another language).
- **Values:** what we value (having options, thinking outside the box).
- **Principles:** how we decide (money is a means, big decisions in lockstep, the risk rule).
- **Commitments:** non-negotiables that come first (family time, faith, the kids).
- **This season:** what matters most right now and its limits (baby #2, no pay until 01-11, the insurance gap). Kept small so it doesn't bloat: a few items, each with an end (a date or *until …*), and at each sprint's end anything past its end is asked about (*still true?*) and moves to Lessons or drops.
- **Avoid:** what we don't want, even if it pays (losing options, debt).
- **Dreams:** bigger than aspirations, no plan yet (a community homestead, the dream house).
- **Lessons:** what past choices taught us (sewing takes real skill: hire it).

**Where each one lives** (owner picked C, 2026-10-29; A: each domain owns its own, no one view; B: all in general, areas lose theirs): each domain keeps its own goals and other frames (*$500k net worth* in finances, *good sleep* in health); one that spans areas, or is about both of us, lives in general (*a homestead*, *4+ kids*, values, commitments, this season). Home (was General's page, see below) **reads** every domain's and shows them together, tagged by area, never copied (as recall already reads across). It's mostly what we did already (money goals in finances, the rest in general until their domains exist); as each domain is made, its goals move in. advisor and financial-adviser read it when they judge it matters to a decision (owner: not every time), and say which frame shaped their answer. Folds in the old 12: financial-adviser moves from *lean FIRE* to financial independence, one of the goals. Most of it is already in general's memory (values, goals) and gets sorted into frames.

**Details** (owner, 2026-10-30):
- **Where it shows:** on **Home**, not General's page (owner, 2026-10-30: *I don't go to the domains often, I stay at home*; each line stays saved in its domain, Home is where it shows). A simple *What guides us* section, one row per frame that has something (like Connectors); a click opens its own page, `/guides`, every frame folding, each line tagged with its area (layout A). Empty frames wait on that page, not on Home.
- **How a line joins:** a memory line gets `frame` in its `extra` (`goals`, `aspirations`, `values`, `principles`, `commitments`, `season`, `avoid`, `dreams`, `lessons`); it keeps its domain and subject. Closed or archived lines drop off.
- **Start almost empty, add as we go:** much of what's in memory is out of date, so nothing is sorted in bulk. Only *$500k net worth* and *financial independence* (finances) go in now. Goals carry no dates (*4 kids by 2031-10-27* was strict and old: we want it, no deadline).
- **How a line is added** (slice 1b; owner, 2026-10-30: *I don't want to remember the frames; this is where judgment comes in*): what you tell an agent is either a plain memory (most things) or something that guides us; the agent judges which, and its *Save?* line says it (*Save? A dream: a Beauceron, blue heeler or Rottweiler one day (dreams, general).*). Not sure, it asks. It recalls first, so a line already in memory is labelled, never saved again (*Mark "Money is a means" (general #125) as a principle?*). A new one goes to its home domain: about both of us or how we live and decide → general, even when it mentions money; only one about money itself → finances. It saves with `remember` and a `frame`; one already in memory gets `change: frame` (`none` takes it off, the memory stays). A fact's new value keeps its frame. *This season* stays closed.
- **The advisors CAN read it; they don't read it automatically** (built with 1b: `recall` takes `frame`, one or `any`, and marks a line that guides us *guides us: <frame>*; financial-adviser's goal check reads the goals instead of *lean FIRE*). advisor and financial-adviser reach for it only when they judge it matters to a decision, and say which frame shaped the answer. Never loaded into every turn.
- **This season waits** until there's a way to keep it current: the end on each line and the *still true?* ask come first; nothing goes in before. The ask is part of [HQ review](#hq-review) (owner, 2026-10-31; was *at each sprint's end*, which waits for triggers in v2). Moved back to v2 (owner, 2026-11-06): it opens with the season review.

**Slices:** (1) ✓ the page and Home's section, the two finance goals labelled; (1b) ✓ agents judge guide or plain memory when saving and reading (owner's five tests, 2026-10-31: an unlabelled line found and offered for labelling, #125 and the risk rule #78; a plain memory with no frame; a new commitment judged; the truck question read the risk rule); (2) ✓ folded into 1b: the advisors read it when it matters and name the line; financial-adviser's goal check reads the goals, not *lean FIRE*; (3) This season kept current, then it opens (with HQ review).

**Check (slice 1):** Home shows *What guides us · 2* with one row, *Goals · 2*; it opens the page with Goals open (*Financial independence*, *$500k net worth*, both tagged *finances*) and the other eight frames at 0, *Nothing yet*. Fails if a date shows, a line is copied into general's memory, or an empty frame shows on Home.

##### Fresh data first ✓
*Passed 2026-10-31 · `step-23b-fresh-data-first`*

(owner, 2026-10-30, next after 12; changed by the owner 2026-10-31) Net worth, transactions, investments and budget show data that's up to date, without refreshing over and over: asked one after another in a chat (net worth, five minutes later transactions), the second uses what the first pulled. Refresh only when the data is out of sync, and say so. Today they refresh every time: 10-31, transactions refreshed at 9:19 and budget refreshed again at 9:21.

**How often it's out of sync** (looked at 2026-10-31): Capital One gets about 2.5 rows a day, on 81 of 95 days (most days 1–4), a steady trickle, not bursts. Of 51 refreshes, 32 came within an hour of the last, and none of those found anything new at the bank; 1–6 hours apart, 5 of 12 did; over 6 hours, 3 of 6. E*TRADE's values move on most refreshes (market prices, a few dollars). So an hour (owner OK'd as the baseline) loses almost nothing.

**As built:** a skill can say `fresh: <minutes>` (update-accounts: 60). HQ doesn't run it again when its last real run is newer than that; it writes *Up to date: refreshed 1:10 PM, 1 min ago (run #861); nothing asked again* and nothing is asked of the banks. `now: yes` asks anyway (*now*, *update*). Budget, transactions, net worth and investments run update-accounts first every time and let it decide. Each of their blocks shows a line on top: *Refreshed at 9:19 AM · the last was 18 h before* (owner, 2026-10-31: the time, not *just now*), *Up to date · refreshed 9:19 AM, 5 min before this*, or a heads up (*Couldn't refresh at …, showing data from … ago*, *Not refreshed: data from 2 h before this*).

**Check:** in a chat, ask advisor for net worth → it refreshes and its block says *Refreshed at <time>*; a few minutes later ask for transactions → update-accounts says *Up to date …, nothing asked again* and the block says *Up to date · refreshed …*; ask for the budget *now* → it asks the banks again; fails if a second view within the hour asks the banks, or a block says up to date over an hour later.

##### Chat: send anytime ✓
(owner, 2026-10-30, after *Fresh data first*) In a chat you can always send a message; no waiting for the agent's answer first.

**How it works** (owner OK'd, 2026-10-31): like a Claude Code terminal session. The box always takes a message and it shows at once. It isn't answered on its own and it doesn't wait in a line: the agent takes it into the answer it's giving, at its next step if it's doing things, or right after its words if it's only writing (several sent then go in together). Looked at 10-31 in Claude Code: three slow commands, *also tell me 17×3* and *name a red fruit* sent during the first → one answer with both at the end; a story, *make the keeper a cat* and *set it in winter* sent while writing → one new story with both. While it's answering, the button is Stop when the box is empty and Send once you type; it's done (suggestions show, Send comes back) only when every message has been taken in.

**Check:** in a chat, ask advisor *net worth?* and while it's refreshing send *and the budget* → your message shows at once and one answer covers both; fails if Send is blocked, a message is lost or answered as its own reply, or Stop is gone while it's still working.

##### Advisor: quick or deep

**Passed** (owner, 2026-11-05; tag `step-23b-advisor-quick-or-deep`).

Owner, 2026-11-02: most of HQ's use is talking to advisor, so it should know us before it answers, without slowing down the small things. One agent, not two: a chat often changes as it goes. Before answering it asks itself: *would knowing more about our life change my answer?*
- **Quick:** a task, a lookup, a simple question (*draft a message to my boss saying I'm putting in my 2 weeks*). One look at most; just the thing, short.
- **Deep:** a decision or tradeoff (*I'm considering contracting with my boss: what should I get paid, what hours?*). A private plan, research across the domains it touches, a detailed answer, and *Checked: work, finances, general, calendar* at the end. Not sure: Deep. You can overrule it: *quick answer*, *think this through*.
- **Reads everything:** advisor reads every domain's saved lines in any chat, not only in HQ review. Live balances and *can I afford it?* still go to financial-adviser.
- **Model:** Sonnet stays the default and the Model menu stays. An agent can't switch itself mid-answer, so on a chat's first Deep question it offers *Use Opus* and *Stay on Sonnet* before any research. It never suggests Haiku: by then the easy answer is already written, so it would save nothing.
- **The model on each message:** `advisor · Sonnet · 12:18 PM`, the model that wrote that message, so it's right after a switch.

**As built:** the *Quick or deep* rules are in `advisor.md`. `model_name` in `hq/chat.py` reads the model from Claude Code's stream or a past chat's file; `chat.html` shows it; a *Use Opus* suggestion sets the Model dropdown, then sends the reply.

**Check:** a new chat, *draft a message to my boss saying I'm putting in my 2 weeks*: a fast draft, no Opus offer, *advisor · Sonnet · time*. A new chat, the contracting question: the offer and two buttons, no research yet. *Use Opus*: the dropdown says Opus, it researches several domains, the reply says *advisor · Opus · time* and ends with *Checked: …*. A new chat set to Opus, the same question: no offer. Fails if a quick ask gets researched or offered Opus, a big one gets a thin answer, the note names the wrong model, or anything is sent or saved without asking.

##### Split a transaction ✓
*Passed 2026-11-05 · `step-23b-split`*

(owner, 2026-11-05, chosen from a clickable mockup) One transaction across several categories: *split that $500 into $250 unexpected and $250 food*, through financial-adviser.

- **In words:** two or more parts; *$250 unexpected, the rest food* works (the adviser works out the rest). The adviser runs transactions with `split` (`walmart 11-04 500: unexpected 250, food 250`), naming the row by who, the day and the amount as you said them (or its `#`). If several match it lists them and asks in your words; it never asks you for a row number (first try, owner 2026-11-05: it did).
- **Parts must add up** to the row, to the cent. If not, nothing is saved and the adviser asks where the difference goes (*those add up to $450, and the row is $500*); it never guesses.
- **The transactions list:** one row at the full amount marked *split*, its parts under it.
- **The budget:** each part counts in its own category; a bucket's open rows show *Sample store (part of $500), $250*.
- **The account:** still moves by the full amount, since rows are never edited. A split is an answer in `sorting` (its new `parts` column); balances and net worth don't read it.
- **Changing it:** a later answer wins, so split again, or *put it all in food* (`312: food`).
- **A row logged early:** its split passes to the bank's row when that comes in, counted once; a bank amount a little off goes to the last part.

**As built:** `split_answer`, `split_rows` and `pieces` in the shared `budget/sorting.py`, read by budget and transactions; parts under the row in the transactions block. Tested on sample rows only: script checks, and the skill forms and pages of a throwaway HQ copy with no real data. The owner's pass was the real one: the $315.59 Walmart from 11-04 into $100 unexpected, $100 household, $115.59 food, through the adviser in a chat (run #1214).

**Check:** ask the adviser to split a transaction; the list shows one row at its full amount with both parts; each bucket drops by its part and opens to *part of*; the account balance doesn't change. Parts that don't add up: asked where the difference goes, nothing saved. Fails if a part counts twice or in the wrong bucket, the balance moves, or the adviser guesses.

##### Agents read their whole card ✓
*Passed 2026-11-05 · `step-23b-whole-card`*

(owner, 2026-11-05, found through the split) The adviser told you it couldn't label a row, though it can. Its access card had grown past Claude Code's 10,000-character limit on 10-31, so it saw only the first 2,000 characters, and HQ kept it out of the saved rest, which sits where logins are kept. It then guessed: a skill that doesn't exist (refused), then transactions with a setting it doesn't have (ignored, and *Done*).

Two fixes: an agent may read its own saved card and nothing else there; and `run_skill` refuses a setting the skill doesn't have, saying what it takes. See [How v1 works](how-v1-works.md#how-v1-works).

**Check:** a new chat, *label the $25 check deposit from 11-02 as income*: the adviser does it and the question is gone. Fails if it says it can't, or logins become readable.

##### Last conversations on Home ✓
*Passed 2026-11-06 · `step-23b-last-conversations`*

(owner, 2026-11-01) So it's easy to get back to where you left off: as part of Talk to an agent on Home, rows for our last 3 conversations; a row opens that chat.

**Looks like** (owner OK'd the mockup, 2026-11-06): under the box, *Last conversations* and 3 rows, newest first, from every domain: *advisor · Thanksgiving visit in Oklahoma City · today 11:02* (*advisor · Session with advisor* until it has a name). Last used is the chat's last message (when Claude Code last wrote its file), not when it started.

**The top bar, with it** (owner, 2026-11-06, same mockup): on every page a Home button (the house) first, one click back to Home; then the page menu as before (it reads *Home* on Home); on the right, after the counts, a new-chat button that opens a new, empty chat with advisor.

**As built:** `last_conversations` in `hq/web.py` (into `talk_section`), the rows in `talk.html`; the house and new-chat buttons in `top_bar.html` (posting to advisor's New session); styles in `hq.css`.

**Check:** Home shows 3 rows under the box, newest first; send a message in the third and reload: it's on top. Each row opens its own chat. On a domain page and a chat page, the house goes to Home and the new-chat button opens an empty advisor chat. Fails if the order is wrong, a row opens the wrong chat, or Home is slow to load.

##### 12b · Access as HQ grows
(owner, 2026-10-29) With 100 agents and 1,000 sources, a map of who reads and changes what is too much to remember. Three things, so you never have to: **you say it, part-manager writes it** (*let the adviser see the calendar* → the line is added for you); **a who-uses-what page** (pick a source: who reads it, who changes it and how; pick an agent: all it can reach), drawn from the files so it's never out of date; **shared sources** (a source like the calendar or goals marked once as readable by every agent; changing it still only through its skill's `started_by`). Keep reading open and changing narrow; an agent that can send things out keeps a short read list. Base agents (already in HQ) can carry common reads; `*` in data lines stays set aside. Details when we reach it.

**In pieces** (owner, 2026-11-14): **12b-1** shared skills, **12b-2** the map, **12b-3** you say it, part-manager writes it, **12b-4** agents that send keep a short read list. Base agents with common reads go after v1 (with 3 agents there's nothing to gain). **12b-3 skipped for now** (owner, 2026-11-14): part-manager already writes an access change you say (part-rollout: draft, checks, tester, your OK in Ready for you); what's missing is speed, cost (about 235k tokens for a session) and a review that shows the change on the map. Moved to after v1; try it once for real first. **12b-4 moved after v1** (owner, 2026-11-14): no agent can send today, and every send already stops at a gate for your OK; the check comes with the first agent that can send, above all one with a pre-approval (which skips the gate). **12b is done** with 12b-1 and 12b-2.

**12b-1 Shared skills** (owner, 2026-11-14). *Why:* on 11-14 advisor's access card was 30,017 characters, 25,776 of them (86%) recall and remember written out once for each of 21 domains; past 10,000 an agent gets only a preview and a file (see How v1 works), and each new domain added about 1,200 more. (HQ already adds a new domain's pair to advisor itself, 2e, so it's the card's size, not hand edits.) *What:* a toolkit part that's on in many domains and that a caller may start is **one line on the caller's card**: *recall, remember: in every domain*, *log-harvest: in garden, animals*, with the base's inputs once. Not only memory: any toolkit, its skills and its agents (*lawyer: in work, us*). A domain's version can only add to its base (C16), so the base is true everywhere: new section names and sources it also reads show nothing (look gives the sections; finances' recall reading general, work and health memory is its own business); an input a caller must give extra shows as one short note (*in garden, also asks: bed*). A renamed part or a domain's own skill (budget, net-worth) keeps its own line, as now. In the files, the caller's list and each part's `started_by` say it once instead of per domain. *Stays strict:* a caller may start a part in a domain only if that domain has the toolkit on and the part allows that caller; turning a toolkit off in a domain takes it off the card by itself. *Check:* advisor's card is under 10,000 characters and arrives whole; *what do we grow in the garden?* still finds garden's lines and saving to tinker still works; a no-AI test compares advisor's and financial-adviser's reach before and after (fails if anything is gained or lost).

**12b-2 The map: how it looks** (owner, 2026-11-14, chosen from clickable mockups in chat). **12b-2 ✓** (passed, owner 2026-11-14, tag `step-12b-2`): the information map, Access, One agent and a source's rows, as built below. Drawn from the files every time, never stored. Two maps, each a picture, not a list:
- **Every map has a key**, and every kind of thing has one shape on every map: agent a purple dot (its domain under its name), group a box, domain a small square, source a cylinder, memory section a small dot, outside service a dashed pill. Colour = which group. Lines: dashed orange *can change*, teal *can read*, grey *can ask / can run*; **every line has an arrowhead** from who to what. The key and the buttons have a solid background, never see-through.
- **The information map: cards, left to right** (picked over a mind map, top-down and radial): group, domain, source, memory's sections, each on a small coloured card. Click to open or close; **at most 2 open at a time** at each level (opening a third closes the oldest: you might have General and Work open, never everything); opening a domain opens its memory too. It **zooms and moves** (scroll or pinch, drag; + − Fit). Services outside HQ aren't on it (owner, 2026-11-14, after the first try): they're on the access map.
- **The access map, two views:** (2) **agents ↔ information**, the main one: outside services on the far left, agents next to them (each in its domain), the information cards on the right (2 open at most; owner, 2026-11-14: outside on the left of the agents); click an agent and arrows show what it can change and read, landing on the open card they reach (a closed group takes them); grey arrows between agents show who asks whom; click a source or group and the arrows show who reaches it, with *through which skill* underneath. (1) **one agent's reach**: pick an agent and see a card tree: *can ask*, *can run skills*, *can change*, *can read*, *outside it uses*, each item saying through which skill. Both zoom and move.
- **As built (slices 1 and 2):** `/map`, linked from Home's last section *Map*; *Information* and *Access* buttons on top, each with its own key. `hq/mapping.py` (`info_tree`, `access`), `templates/map.html`, `static/map.js` (no library), styles in `hq.css`. An agent's reach is HQ's own check, drawn: its data line, plus the data lines of the skills on its list whose `started_by` names it (a skill that names it but isn't on its list, or the other way round, isn't drawn: on 11-14 advisor was named by update-accounts and balances but hasn't them on its list, so it can't run them). T62 (information against the files), T63 (each agent's asks and reach against HQ's check).
- **Slice 3, one agent's reach, as built:** a third button, *One agent*, with a row of agent buttons and its own key; Access's line under the map has *See all it can do →* for the picked agent. The card tree goes agent → *Can ask* · *Can run skills* · *Can change* · *Can read* · *Outside HQ it uses* → one card per domain (a domain's things together, in its group's colour), each saying *through* which skill; names over the same 3+ domains share one card (*remember, recall · 21 domains*); hovering a card shows all of it; clicking an agent it can ask opens that one. The data's `runs` is each skill HQ lets the agent run; T65.
- **A source's rows** (owner, 2026-11-14, from a mockup in chat; *not on the map: send us there*): a read-only **Rows** page for memory and local file sources (`/d/<domain>/source/<source>/rows`): memory with a chip per section (and *all*), each with its live count; newest first, 50 at a time (*Show 50 more*); a search; tap a row to see it whole. A file source (transactions, calendar …) shows its rows by their shape, numbered as kept (from 1, as the budget numbers them). Sources behind a connector (bank, Gmail) keep no rows here. It opens from the map (a leaf's *See its rows →* under the map), a domain's memory sections (each opens its section's rows), and the source page's bottom button **View rows** (memory has no Open: no app opens it). As built: `hq/rows.py`, `templates/rows.html`; T64.
- Not used: a metro map (confusing), a floating network (no fixed places), a grid, an outline or plain sentences (not a map). Reading is open across domains in principle, but each agent reads only what's on its list, so the access map draws reads too.

**12b-1 ✓** (passed, owner 2026-11-14, tag `step-12b-1`) **as built:** in an agent's skills list `every/recall` means recall in every domain that has its toolkit on and whose version lets this agent start it (`*/recall` can't be used: in YAML `*` starts an alias; `every` can't be a domain's name). HQ reads it as one ref per domain (`expand_skills` in `hq/parts.py`, in `load_agents` and the checks), so the hook, the tool server and C1/C3 see exactly what they saw before. The caller stays named in each domain's version (`started_by: [{ agent: general/advisor }]`): a base has no `started_by` (C14), and that's what keeps it strict. A 2e domain gets no line in the agent's file when it says `every/`; turning a toolkit off isn't blocked by it. The card: `shared_skills` in `hq/access.py` groups a toolkit skill reached in two or more domains into one line with the domains and the base's inputs once (`card_note`). T61.

##### 12c · Triggers and schedule
(owner, 2026-11-14, planned in chat; see Components › Trigger) Things start on their own at a time (a **schedule**) or when something new turns up (a **watch**). One general mechanism; every choice is made per trigger. Schedules first, proven with what we do regularly: the bank refresh, then the sprint and season reviews (the next to-do item). Watches after, with a website (the Zillow search was the example). Each piece is drawn in chat before it's built, and passes on the owner's OK, tag `step-12c-N`.

- **12c-1 ✓ A schedule, seen** (passed, owner 2026-11-15, tag `step-12c-1`: update-accounts every day at 06:00, added through part-manager's chat and OK'd on its card; nothing fires yet). `schedule` lines in `started_by` are read and checked (C20); each domain page's *Schedules and watches* lists its own with their next run, and Home's gives the big picture (counts, coming up, by domain; Display › Schedules and watches). First real line, through part-manager: `update-accounts` every day at 06:00, `show: quiet`.
  **Check:** Home and Gauchat Finances' page show *update-accounts · every day 06:00 · next: tomorrow 06:00*; change it to `every: Funday` → C20 in Ready for you, that row off, everything else runs; fails if the next run is wrong or a broken line blocks more than itself. **Test:** T66 next run for each `every` kind, C20 (no AI).
  **As built** (2026-11-15): `hq/triggers.py` reads every `schedule` line in a domain's skills, agents and workflows (unquoted `06:00` comes from YAML as 360 and is read back), works out the next run in the HQ PC's local time, and builds both sections; a `watch` line is off for now (*watches aren't built yet*). C20 names the line (*make-note › schedule*), never the part, so the part still runs; the row says *off:* and the short reason, the whole one waits in Ready for you. Home's four counts: Off and Need a look are the same until 12c-2/12c-3 (failed last time, turned off). Added on the way (owner, 2026-11-15): **adding, changing or removing a schedule is a small change** (part-manager first called it big), and **a part change is OK'd in the chat** that sent it, as a card (How v1 works › A part change, OK'd in the chat; T67), so the real line goes in without leaving part-manager's chat.
- **12c-2 ✓ It fires** (passed, owner 2026-11-15, tag `step-12c-2`: the bank refresh, moved to 13:38 to try it, ran by itself as #1615, Started by *schedule*, ✓ on its row, nothing in Ready for you; back to 06:00). The runner's clock starts each due one once, Started by *schedule*; a History row; the row's last run (✓ or failed); `quiet` goes to History only, a failure to Ready for you; a time missed while HQ was off shows as *missed*, never run after.
  **Check:** the 06:00 bank refresh ran by itself (History, *Started by: schedule*), nothing in Ready for you; stop HQ over a due time and start it again → *missed 06:00* on the row, no run; fails if it runs twice, catches up, or a quiet success shows in Ready. **Test:** T68 with a fake clock: due, not due, missed, once only (no AI).
  **As built** (2026-11-15): HQ's clock (`hq/triggers.py`, `watch_schedules`) looks every 20 seconds. What it keeps is in `data/schedules.json`, never in the part's file: per line, the last due time handled, its last run and how it went, its last missed time. A due time is started if HQ gets to it within 3 minutes; later than that (HQ was off) it's **missed**, and after a long gap only the latest time is noted. A line HQ hasn't seen before (or a changed one) waits for its next time. If its last run is still going, the next time is skipped, not stacked. Where it shows: a failed run always waits in Ready for you (*… · started by its schedule · look*); `quiet` keeps a good run out of it; `ready` puts it there. The row adds *last: today 06:00 ✓*, *failed* (red) or *missed* (amber); Home's *Need a look* counts failed ones too. History's *Started by* has **A schedule**. Added (owner, 2026-11-15): **C20 also checks a schedule's input** gives everything its part needs (and nothing it hasn't), and a schedule on an agent stays off until 12c-5. T68 (about 3 min: it waits for a real minute in the copy).
- **12c-3 Off, on, run now.** Kept in HQ's own data, not in the file. Run now starts it as the schedule would.
  **Check:** Off the bank refresh → ○, its time passes, no run; On → next run back; Run now → a run Started by *schedule*; fails if Off changes the part's file or Run now waits for the time. **Test:** T69 (no AI).
- **12c-4 Every 2 weeks, and the sprint review.** `every: 2 weeks, from: <date>`; the sprint review skill built with it (with item 2, Sprint and season reviews), `show: ready`, on the second Sunday of each sprint (2026-11-08, 11-22 …). Seasons with the season review.
  **Check:** the row says *every 2nd Sunday 18:00 · next: Sun 11-22*; Run now → the review waits in Ready for you; fails if the next date is off by a week. **Test:** T66 grows; the review's own test with it.
- **12c-5 Reminders and agents on a schedule** (with the first real one you want): a no-token `remind` skill, `input` the text; an agent's schedule opens a new session with its `ask`.
- **12c-6 Watches.** `watch` lines (C12, C20); a `web` source; `check: script`, `ai` or `both`; `on_match: keep` or `stop`; `max`; where it left off, so a match shows once. Proven with one real watch picked when we reach it (Zillow was the example). The row shows last checked and how many it has shown.
  **Check:** a watch with a rule you can trigger (a test page we change) shows one new match in Ready for you, then not again; `on_match: stop` turns itself off after the first; past `max` it waits; fails if a match shows twice or a watch hands data to a part that can't read it. **Test:** T70 script watch on a local test page (no AI); `both` as a small AI test, script-checked.
- **12c-7 advisor suggests, part-manager makes.** advisor knows part-manager: when it notices something we keep doing by hand it suggests a schedule or watch in one line and asks *Send this to part-manager?*; a yes hands it the request. (This is the suggesting half of 12b-3; part-manager's speed and cost stay after v1.)
  **Check:** tell advisor *I check the budget every other Sunday* → one line suggesting a schedule and *Send this to part-manager?*; yes → a part-manager run with the request, which waits for your OK; fails if advisor changes anything itself or asks twice in a chat.

##### Bring a project in
(owner, 2026-11-15: after 12c) You tell advisor about something you're already working on (*here's my sauna business, it's in C:/…/Sauna*), and it sets HQ up to manage it with you. Or one that's only in your head, no folder yet (owner, 2026-11-15): the same card with no Reads line, and slice 2 is a short interview instead of reading files. Today (2e) it can only make an empty domain: it can't see your work, doesn't learn it, and can't hand off to part-manager. Works for any project, the sauna first (the plan's *sauna business, once it sells* can start now).
- **Slice 1 · Reads on the new-domain card:** the 2e card gets a **Reads** line (a folder on this PC, e.g. a cloned GitHub repo; read only); ✓ makes the domain with that folder as a source, and advisor gets read on it. No GitHub connector (owner: not needed now).
- **Slice 2 · Get to know it:** advisor reads the folder and offers what it found in the Save tray, by section (*build › frame done, stove not picked*, *costs › $2,400 so far*); only what you ✓ is saved. Never secrets, keys or account numbers. With no folder, advisor asks a few questions per section instead (*what's built? what's decided? what's open?*) and offers your answers the same way.
- **Slice 3 · part-manager for the rest:** agents, skills or workflows the domain needs go through 12c-7's *Send this to part-manager?*.
- Each slice's check and test are written when we reach it (mockup of the card first).

##### HQ review
(owner, 2026-10-31; takes in 13 *Clean as it goes*, 4's check, and This season's *still true?*) A skill in the **hq** domain that keeps what HQ knows clean and in the right place. Run it any time: from the hq domain, or ask advisor, who can run it or hand it to hq. It goes **one domain at a time** and brings **a few lines at a time** (about 5–10, most important first), each with what it would do. **It judges, you OK:** nothing changes before your OK, and this is where we talk it through. It looks for:
- **Out of date:** past its date or its end, or a newer line says otherwise (*Goal: 4 kids by 2031-10-27* still has the date we dropped; the four *by Christmas 2026* goals; *CareATC coworkers* after 11-03). Where a source has the answer (paychecks, bank rows), it checks the line against it (general #92, *learn changing things from the data*); otherwise it asks, never guesses.
- **Doubles and conflicts:** *Morning routine* #82 and *Daily routine* #84 share a key and say different things.
- **Hardly used:** on 10-31, 131 of general's 155 live memories had never been read; each is kept, merged or archived.
- **In the wrong place:** a work or health line still in general, a date that belongs in the calendar.
- **This season:** a line past its end gets *still true?* and moves to Lessons or drops, so This season opens with HQ review instead of waiting for a sprint's end. *Moved to v2* (owner, 2026-11-06): This season opens with the season review, once triggers and schedule exist.

It **remembers your answers** (changed by the owner, 2026-11-01): any answer that leaves a line gets a checked date and a time until it's asked about again, and until then a review leaves it out. It archives, never deletes. Start with general (most of the stale lines).

**The review block** (owner, 2026-10-31, chosen from mockups: C, **5 at a time**): the same every time. A top line (*general · 5 of 7 to look at*), then one row per line: the line, short, and under it what it would do; tap the line and its **why** opens under it (*Why: we dropped the date on 10-30*; option E, added by the owner the same day); on the right **Do it · Keep · Talk**. **Talk** opens a box on its row for your words (owner, the same day). Nothing goes until **Submit**, so picking never moves the page; Submit sends everything as your reply (*Review of general: Do it #3 (archive #3, #43 says it) · Talk #60 "back in church since May" · Not picked #12*). A line not picked comes back next time; a *Talk* with words is your answer, and the agent acts on it (asks only if it's unclear); a *Talk* with no words is talked through after the rest; then *Next 5?*.

**Progress on top** (owner, 2026-10-31, chosen from mockups: A): HQ review covers every domain with a memory (general, gauchat-finances, work, health, in that order). Above the 5 lines, a second block: *HQ review · 1 of 4 domains done*, then a row per domain with its bar and *8 of 8 · done*, *1 of 12 · now* or *not looked at yet*. HQ works it out from the review runs (nothing else is kept): done grows by the batch you answered when the next run counts fewer left (*5 of 7*, owner 2026-10-31), the total is done plus what's left; a domain is done when a run has no lines and 0 left, the next domain's first run names it in `closed` (a domain read and found empty is named there too; the skill refuses to mark one done unread), or the talk-through starts. A Keep-only Submit still counts as answered. A chat's first run on a domain already done starts a new pass, from 0. The talk-through counts against the most lines saved in the pass.

**It stays in the blocks** (owner, 2026-10-31, from clickable mockups): no chat back and forth unless you ask for it. **Fix** (a fourth choice) opens a box with the line in it; you type the right value (*4 cows*) and it's saved as typed, no follow-up. **Talk** doesn't start a talk: it saves the line for the end, with a note if you write one. Each Submit brings, at once, the progress block and the next 5; when a domain runs out the next one starts. The new block's top line says what your last Submit did, as coloured text on the right (*✓ 3 done · 2 later*; option 4, counts only, kept lines not counted). The progress block gets a *talk through* row (*2 saved for the end*). When every domain is looked at, the saved lines come **one at a time**, the progress block above each: the line, why it came up, what you said, what the agent would do; **Do that · Fix · Keep**, or say more in the box and the agent answers in the next block. Then *HQ review is done*. The agent says nothing outside the blocks; whatever it writes after a review block doesn't show, and neither do its suggestion buttons (owner, 2026-11-01).

**Where it starts** (owner, 2026-11-01): *review* alone starts at the first domain not done and carries on through the rest; all done, it starts a new pass at general. The agent asks first: `review` with no inputs draws nothing and says where things stand, with any Talk lines still saved. A named domain (*review work*) is only that domain: its lines, then the lines it saved to talk through, then it stops; the other domains keep their progress.

**Slices:** (1) ✓ the block in a chat with advisor (*review general*): advisor reads general with recall, judges out of date and doubles, shows 5 with the hq `review` skill, and does what you OK'd with general's remember; (2) ✓ it remembers your answers (a time per line, *review everything*); (3) ✓ hardly used and wrong place, checked against sources, 4's check; (4) This season moved to v2, with the season review (owner, 2026-11-06).

**The time** (owner, 2026-11-01, from clickable mockups): no fixed length, because some lines change sooner than others. Advisor proposes one per line (*CareATC coworkers* 2 weeks, *Truck* 1 year); you see it on the button you tap (*Keep · 1 year*) and tap again for the menu: 1 week, 2 weeks, 1 month, 3 months, 6 months, 1 year, 2 years, *Don't ask again*. Keep, Fix and a Do it that leaves a line have one; a Do it that archives has none; a merge's time goes on the line that stays. Talk and Not picked have none: Talk gets its time at the talk-through, on Do that, Fix and Keep (your own words alone bring the block back with its buttons). A Fix or Do it's time counts from the new line.

**Review everything** (owner, 2026-11-01): HQ can't tell a test line from a true one, and answers given while testing shouldn't hide a wrong line for good. *review everything* ignores the dates and brings every line back; plain *review* skips what isn't due. No test mode, and the 18 lines kept on 11-01 stay unmarked, so they come back. Step 24's shake-down starts with *review everything*: the one real pass, with honest answers.

**Slice 1 passed** (owner, 2026-11-01, after a full run through all four domains; tag `step-23b-hq-review-1`). **1b passed** (owner, 2026-11-01; tag `step-23b-hq-review-1b`): where a review starts, a named domain stops after itself, Keep-only Submits count, nothing shows outside the blocks.

**As built (slice 1):** `review` in hq (a script; draws the block or one saved line to talk through, changes nothing; started by general/advisor; the saved Talk lines travel as its `later` input, so nothing new is stored); the block in `block.html`, its picks and Submit in `fold.js`; the progress and counts in `hq/reviewing.py`; advisor's *HQ review* lines say how to pick, show and do. On a run's page the block can't send (*Answer it in the chat it came from*).

**Slice 2 passed** (owner, 2026-11-01, on the clickable preview and the sample tries; tag `step-23b-hq-review-2`). **2b passed** (owner, 2026-11-02, after real runs; tag `step-23b-hq-review-2b`): an answered question isn't asked again through another line, no review of one domain, *review everything* is every line.

**Reading a whole domain** (owner, 2026-11-01): advisor was refused `gauchat-finances/recall` 3 times on 11-01 and fell back to a word search, so finance reviews saw about 37 of 98 live lines. Advisor now has it, for HQ review only (money questions still go to financial-adviser, so 4's tidy holds), and reads with `limit` 500.

**Review everything is every line** (owner, 2026-11-02): in real runs, advisor hid answered lines on some reads, read only *people*, and said *5 of 5*. Now it reads each domain once, never with `review`, and goes through every line in recall's order, 5 at a time, with a real count (*5 of 128*). No judging or picking: about 250 lines, roughly 50 blocks. Plain *review* stays the quick one. A new chat starts the pass over.

**No review of one domain** (owner, 2026-11-02): just *review*, which walks every domain from the first not done, and *review everything*. *review general* and *review general everything* are gone; this replaces 1b's *a named domain stops after itself*.

**The same question twice** (owner, 2026-11-02, from the first real run): *has the baby come yet?* was answered on #51 and #54, and the next chat asked it again through #134, because a hidden line can't be seen. Now a recall with `review` ends with *Answered, not due yet* (title, a little of the text, when it's asked again), and advisor doesn't ask the same thing through another line.

**As built (slice 2):** `extra.checked` and `extra.ask_again` (a date or `never`) on a memory; `remember` takes `checked` (*41 1 year, 57 2 weeks, 60 never*, once per Submit) and `ask_again` on a new line, working out the date; `recall` takes `review` (leaves out what isn't due) and says *checked …, asked again …* on a line; `review` needs `again` on each line, and `archives` on a Do it that leaves none. The time is on the button in `block.html` and `fold.js`, and in your reply (*Keep #57 (2 weeks)*). Two memory base changes, OK'd in Ready for you.

**Check (slice 2):** OK the *memory/recall* and *memory/remember* base changes in Ready for you. In a new chat, *review*: tap Keep on a line and it shows advisor's time (*Keep · 1 year*); tap it again for the menu and pick another; Do it that archives shows no time. Submit, then in a new chat *review*: the kept line is gone and the left count is lower, a Not picked line is still there. *review everything*: the kept line is back. History shows *checked #… asked again …*. Fails if a kept line shows in plain *review*, stays hidden in *review everything*, a line's words change on Keep, or the time saved isn't the one on the button.

**Slice 3** (owner, 2026-11-06, from the mockup: a tag on each row). **3a hardly used and wrong place:** with `review`, recall says how much each line was used (*used 3×, last 2026-10-30*, *never used, saved 2026-10-24*); on 11-06, 112 of general's 156 live lines had never been used. Plain *review* brings, after out of date and doubles, lines in the wrong place (*move to work*, *put on the calendar*) and hardly used ones it would change: unused isn't wrong, so a standing fact is kept with a long time, trivia archived, a near-double merged, and it never shows a block of keeps. A move saves the same line with the other domain's remember and archives the old; a date goes on HQ's calendar and the line is archived. Each row has a tag: *out of date*, *double*, *wrong place*, *hardly used* (`reason` on the line). **3b checked against sources:** a money line (pay, bills, balances, accounts) is checked with one ask to financial-adviser per batch, from the bank rows and balances; a date with the calendar; what it showed goes in the why (*Checked: bank rows show CareATC pay on 10-31*), and it asks only when the source can't tell. **3c, 4's check:** Tidy's pieces still hold: `used` alone finds nothing, front-door is gone and advisor sends money questions to financial-adviser, the 13 live *Old sheet* lines are under `old-sheet`.

**Keep, Remove, Change, Talk** (owner, 2026-11-06, from mockups; replaces *Do it · Fix · Keep · Talk* and *Not picked* on the 5-line block): each row has the agent's suggestion picked already, one of the four, and under the line *Suggestion: Remove: the date has passed* (a change shows its words: *Change to "Goal: 4 kids"*; a move is a change, *Move to work: …*; a line no source can answer suggests Talk and says what it would ask). A Submit with nothing touched takes every suggestion, so a line you agree with costs no tap. Tapping another button replaces it (*You picked: Keep*); tapping it again goes back to the suggestion. Remove archives; Change opens its box with the line to edit; Keep and Change have the time picker beside the buttons, and the time shows in the line. **Easiest first:** quick lines come first (a passed date, a dropped detail, an obvious move), the ones that need a talk last, marked *quick* or *needs a talk*. Your reply: *Review of general: Remove #140 · Change #41 (1 year) "Goal: 4 kids" · Keep #22 (1 year) · Talk later #60*. The talk-through at the end keeps *Do that · Fix · Keep*. Older blocks in past chats keep their old buttons.

**Review auto** (owner, 2026-11-06, from a mockup; changes 10-31's *nothing changes before your OK*, for *review auto* only, always with Undo after): plain *review* showed *5 of 130* in general, which would take too long and too many credits. *review auto* goes through every domain, gives each suggestion how sure it is (out of 10) that you'd pick the same, and does on its own only what's 9 or 10 and safe: a past one-time date (remove), an exact double (remove the older), a line plainly in another domain (move), a detail a newer line already dropped (change). Never on its own: a Talk, anything it would ask, a goal's, value's or principle's meaning, a number no source confirms, a keep. At the end one block: what it did (*✓ 31 done · 14 for you*), each line with how sure and **Undo** (tap again: Redo), 8 shown and *show all*, and one button: *Review the 14*, or *Undo 2 and review the 14*. Undo archives the line a move or change saved and restores the old one (memory's new `restore`: archived back, and a fact a change closed opens again). After one or two auto runs, plain *review* should be about a dozen; *review everything* stays the pass you do yourself.

**Honest count** (owner, 2026-11-06): *5 of 130* was the domain's size, not what needed a look. In plain *review*, advisor goes through every line once when it reads a domain and counts only the ones it would suggest something for besides keep; `left` only counts down. *✓ 8 done* after a block of 5 was the lines touched: done counts rows (a double or a move is 1), and the skill caps it at 5.

**A save closed its whole subject** (found 2026-11-06, fixed with the owner's OK): remember saving a fact with no `key` got every fact in its subject from HQ's search and closed them all. On 10-31 two *Friends* saves hid 19 of general's lines (*Wife's name*, the family lines, the vet), and on 11-06 the skills move hid work's *Skills: tech* and *Languages*. Remember now closes only a fact open under the same key (a base change, OK'd in Ready for you). The 21 were reopened (copies first: `memory.before-reopen-2026-11-06.sqlite` in general and work); lines a newer one really replaced stay closed (general #13, #72, #187; work #15, #27).

**As built (slice 3):** `auto` and `waiting` in hq `review` (refuses a line under 9), the *review-auto* block in `block.html`, `hqReviewUndo`, `hqReviewAll`, `hqReviewAutoGo` in `fold.js`; `restore` in `hq/memory.py` and memory's remember (`change` restore: a base change, OK'd in Ready for you); `pick` and `quick` on a line in hq `review` (the quick ones sorted first; a pick is needed, Remove needs no time); the new row in `block.html`, `hqReviewChoose`, `hqReviewShow` and the picks' Submit in `fold.js`; `toolkits/memory/recall.py` (the use line, only with `review`; a memory base change, OK'd in Ready for you); `reason` in hq `review` and its tag in `block.html` and `hq-views.css`; advisor's *HQ review* lines (what each kind means, the move, the source check).

**Slice 3 passed** (owner, 2026-11-06, checked for now; tag `step-23b-hq-review-3`): how well it judges is only known after real use, so step 24's *review everything* is its real test.

**Check (slice 3):** OK the *memory/recall* and *memory/remember* base changes in Ready for you. **Review auto first:** in a new chat with advisor, *review auto*: after its reads and changes, one block only, *Auto review* with *✓ n done · n for you*; every line 9/10 or 10/10 with what it did; check a few in memory (removed ones archived, a moved one in its new domain). Undo one moved line and press *Undo 1 and review the n*: the line is back in general and gone from the other domain, then the plain review starts. Fails if anything under 9 was done, a Talk or a goal's meaning was changed, something was deleted, or Undo leaves a line missing or doubled. In a new chat with advisor, *review*: every row has a tag, *quick* or *needs a talk* (quick ones first), and a suggestion already picked with its reason under the line; general brings wrong place or hardly used rows. Tap Keep on a Remove row: *You picked: Keep* and the time picker; tap Keep again: back to the suggestion. Leave a wrong place row on its suggestion and Submit with nothing else touched: your reply lists every line with its suggestion; the line shows in that domain's memory and is archived in general; a calendar row's date is on the calendar. A money line (gauchat-finances, when it comes): its why starts *Checked:*, and the run shows one ask to financial-adviser for that block. 4's check: ask advisor *what's in the old budget?* and the answer comes from *Old sheet* lines through financial-adviser. The plain review's count is the auto block's *for you* number or close, and *✓ n done* is never more than 5. Fails if a plain *review* row has no tag or no suggestion picked, the count is the domain's size, an untouched Submit leaves a line out, a needs-a-talk line comes before a quick one, a block is all keeps, a moved line is missing from its new domain or still live in the old, a money line is asked about without a check, or anything is deleted.

**Check (slice 1):** in a new chat with advisor, *review general* → after its recalls, the progress block (general *now*, the other three *not looked at yet*) and one review block, 5 rows at most, nothing else; Fix opens a box with the line, Talk a box for a note. Submit → your answers as your reply, the block can't be sent twice; then, with no words from advisor, the progress block and the next 5, *✓ n done · n later* on top; advisor changes only the *Do it* and *Fix* lines (Fix as you typed it), leaves Keep, Not picked and Talk; the domain's end goes straight on to the next. After the last domain, the saved lines one at a time with *talk through* on the progress, then *HQ review is done*. Fails if anything changes before Submit, a Keep, Not picked or Talk line changes before its talk, a line is deleted, or advisor asks in the chat instead of the block.

##### HQ learns
(owner, 2026-10-31; takes in 15 *What I noticed* and 16 *suggest-domain*) A skill in the **hq** domain that studies how we use HQ and tells you what it thinks, so HQ lines up with how you work. Run it any time, the same way as HQ review. **It tells, you decide:** nothing changes on its own; an OK'd part change goes to part-manager or the to-do list, and an OK'd *how you work* line is saved to memory so every agent works that way. It looks at:
- **Statistics** (owner: very important): counts from HQ's record (10-24 to 10-31, 861 runs: advisor chats 77, update-accounts 54 with only 11 by you, investments 3, health 4) and **page traffic**: which pages we open (if we never open the domain pages, do we need to show them? if never Home, do we need Home?), and how much a feature is used from the day it was added. Today only runs are recorded; page opens aren't counted yet, and counting starts with HQ learns (owner, 2026-10-31: not before). Worth little at first, a lot after a year.
- **Friction:** times you corrected an agent, asked the same thing twice, or hit a gate or a refused call.
- **How you work:** from chats and runs (*you stay on Home*). We both use HQ, Logan mostly; it doesn't need to say whose.
- **What it suggests:** a domain to add, a part to add or take away, a workflow for something we keep doing, an agent or its personality, each with why.

Most useful after a week or two of use. Details when we reach it.

##### 4 · Tidy: built, its check goes with HQ review
Tidy (owner, 2026-10-25: items 1–3 OK'd; the Roth's type put off): a recall with only `used` only marks them (no search lines back); front-door no longer has gauchat-finances/recall (its own recall already reads finances' memory; financial-adviser keeps it); the old sheet's budget facts #3–#24 moved to subject `old-sheet`, titles *Old sheet: …* (one time, by hand; a copy before it in finances' data), and financial-adviser reads them as how we spent before, not the plan (built, commit 4171d72; its check put off, owner 2026-10-25: *do the tidy part later*).

**Check:** one list to OK, nothing changes before; then the memory/recall base change OK'd in HQ's Ready for you, a money question to front-door shows one recall and a `used` recall with no Found lines, and *what's in the old budget?* answers with *Old sheet* lines.

#### Replaced or done elsewhere
An older list (*Runs by hand for now* · *Improves itself*) reused some slice numbers:
- **11** the finance update, monthly (replaces *every 2 weeks*): the owner runs it or asks the agent to. Replaced by slice 11, the 2-week budget.
- **14** a regular tidy. **14** becomes a **monthly review**, not a skill: once a month, a conversation about how we've used HQ and the last sprints, and what to tidy or improve; nothing built for it. Replaced (owner, 2026-10-31) by the season review in v2; the tidying is HQ review's.
- **13** clean as it goes, **15** what I noticed, **16** suggest-domain (owner, 2026-10-31): 13 is in HQ review (spotting on entry is mostly done by 12's 1b, agents recall first); 15 and 16 are in HQ learns.
- **17** a `routines` subject in life. Done: slice 17.
- **10** a photos drop folder: taken off for now (owner, 2026-10-28); later, not in v1's order.

#### Done
##### 1a ✓ Memory toolkit
*Passed 2026-10-24 · `step-23b-1a`*

Memory toolkit + the `memory` source kind + toolkit `run.py`, by hand (passed, owner 2026-10-24, tag `step-23b-1a`: hens 10 then 9 in the sample Memory test, recall now and as of yesterday, History shows the memory actions; Memory test removed, its runs stay in History)

**Check:** in a test domain, remember *10 hens* then *9 hens*: recall shows 9 now and 10 as of yesterday, History shows the memory actions.

##### 1b ✓ life and front-door
*Passed 2026-10-24 · `step-23b-1b`*

`life` in `Documents/Life/life` + front-door, built by hand, not through part-manager (owner, 2026-10-24: part-manager later; passed, owner 2026-10-24, tag `step-23b-1b`)

**Check:** tell life about Alison: it asks *save?*, recall finds it, nothing in HQ's git.

##### 2a ✓ gauchat-finances
*Passed 2026-10-24 · `step-23b-2a`*

gauchat-finances + filing across domains, by hand (passed, owner 2026-10-24, tag `step-23b-2a`; in `Documents/Life/gauchat-finances`; life's recall reads its memory, lines marked *gauchat-finances #3*)

**Check:** *log $5 at Walmart* said to life lands in finances, started by front-door.

##### 2b ✓ The sheet and the owner's facts
*Passed 2026-10-24 · `step-23b-2b`*

The sheet as a reference + the owner's facts (one-time, by Claude Code: runs #23, #24; passed, owner 2026-10-24, tag `step-23b-2b`. Noted for later: a recall with only `used` shouldn't search, and front-door shouldn't look twice)

**Check:** counts and net worth match the sheet, goals in life, no account numbers.

##### 2c ✓ financial-adviser
*Passed 2026-10-24 · `step-23b-2c`*

The adviser, named `financial-adviser` (owner), by hand (passed, owner 2026-10-24, tag `step-23b-2c`): its recall reads life's memory; front-door asks it for money judgment calls (first-ask gate)

**Check:** *can I afford a $3k sauna kit?* gives pros and cons, three cases, its numbers and how sure.

##### 3 ✓ Transactions and balances
*Passed 2026-10-25 · `step-23b-3`*

The `transactions` table + log-transaction + balances (passed, owner 2026-10-25, tag `step-23b-3`; owner, 2026-10-25: no budget and no reports yet; transactions are their own append-only list of purchases, refunds, income, adjustments and transfers, decoupled from any budget, which will only read it; balances are facts, not rows, read by the `balances` skill (owner, 2026-10-25; see Using HQ › Gauchat Finances); reports later, every 2 weeks rather than monthly, once HQ holds more facts)

**Check:** October's report matches the logs.

##### 3b ✓ Talk to an agent on Home
*Passed 2026-10-25 · `step-23b-3b`*

Talk to an agent on Home (passed, owner 2026-10-25, tag `step-23b-3b`; see Sessions and run_skill in v1)

**Check:** on Home, *how much is in checking?* to front-door opens a terminal with it already sent and an answer coming; the session shows in front-door's Sessions; a long message grows the box, then scrolls.

##### 5 ✓ Capital One and E*TRADE through Plaid
Connect: **5** Capital One via Plaid (owner, 2026-10-25; Teller takes no new sign-ups, and Capital One doesn't email statements): Plaid's free *Trial* plan (10 bank logins, a removed one doesn't free its slot; for hobbyist use; read-only products only: transactions, balance, investments, statements). The owner signs up (website: his GitHub profile) and puts the client secret in Windows Credential Manager himself; he types the bank login only in Plaid's own window; each access token goes to Credential Manager too.

First plan: **5a** a *Link a bank* page in HQ on localhost (Plaid Link, the bank's sign-in in a pop-up) + a `sync-bank` skill, run by hand, saving each account's balance as a `balance-<account>` fact (check: *how much is in checking?* gives the bank's number for today) · **5b** its new transactions into `transactions`, no duplicates (likely replaces the alert-email idea).

**5 back on** (owner, 2026-10-25; put off for an hour while Plaid's Trial wasn't active): the Trial is on (*Free trial 0/10*, bank access automatic; *Get full access* is the paid plan, never used). Capital One **and E*TRADE** both through Plaid, behind **one `accounts` skill** agents call for any balance or holding; it says where each number came from and how fresh (*live from Capital One* · *as of the 09-30 statement*), so a source can change underneath without changing the agents. Capital One's own API is for business partners only.

##### 5a ✓ Balances through Plaid
*Passed 2026-10-25 · `step-23b-5a`*

**5a as built** (owner OK'd the outline, 2026-10-25): the one lookup is a **connector**, not a skill: `plaid` (HQ's own small MCP server, `hq/plaid.py`, registered in Claude Code as `plaid-bank`, user scope), tool `accounts` (read: each linked account's name, last 4 and balance, asked of the bank now, *live from Capital One at …*), behind the source `gauchat-finances/bank`, read by financial-adviser and front-door (balances stays the fallback, and for cash). Keys only in Credential Manager (`hq-plaid`; `hq-plaid-item-<n>` per bank, user name the bank's name), read only by `hq/plaid.py` (`hq/creds.py`); the connector page's **Link a bank** starts `python -m hq.plaid link`, Plaid's own window on localhost:8766, and keeps the names linked in `data/plaid-links.json` (*n of 10 used*). Plaid is asked only for `transactions`. Linked 2026-10-25: Capital One, E*TRADE (5 accounts; the Roth is a Roth IRA) and **Kraken** (Plaid had it too; removed from Plaid 2026-10-25 for its own `kraken` connector: slice 7).

**Saved, then Update** (owner, 2026-10-25: asking on every open was slow): the `update-accounts` script skill (started by you, front-door, financial-adviser) gets the bank source's rows asked through plaid (`hq.plaid rows`; HQ gets numbers, never keys) and saves each account as a `balance-<account>` fact (Capital One Checking and Savings under balances' keys, so balances still adds what was logged since; a changed number closes the old fact). The bank page shows the saved facts at once with an **Update** button; agents answer from balances with the date and run update-accounts when asked for *now*.

**5a passed** (owner, 2026-10-25, tag `step-23b-5a`: front-door added up every account from that day's saved balances; the skill was then called update-balances)

##### 5b ✓ Transactions and holdings through Plaid
*Passed 2026-10-25 · `step-23b-5b`*

Transactions on the same Update (owner, 2026-10-25): the skill, renamed **`update-accounts`**, also adds each posted bank transaction of the last 90 days (what Plaid keeps for a link made without asking for more; 24 months would need a new link and a connection) not already in `transactions` (new field `bank_id`, Plaid's ID): purchase or refund, income, or transfer (Plaid's TRANSFER_*, e.g. *investment and retirement funds*, *crypto*), a category from Plaid's where clear (else other), Plaid's category in the note, `logged_by` update-accounts; a balance saved in the same run counts those rows as already in the bank's number. Pending ones wait until posted.

Then **holdings**: the Link a bank page lists each linked non-bank account with *Allow investments* (Plaid update mode, `additional_consented_products: [investments]`: same connection, nothing new used); for those, update-accounts saves one `holdings-<account>` fact per account (*VTI $8,400 (40%) · …*). financial-adviser traces investing in transactions (TRANSFER_OUT_INVESTMENT_AND_RETIREMENT_FUNDS to Morgan Stanley = E*TRADE, TRANSFER_OUT_CRYPTO to Kraken) and reads the holdings facts; front-door asks it.

Update also brings in, for accounts allowed investments, the money into or out of each one (Plaid investment transactions of type cash or transfer: deposits, contributions, dividends; not buys or sells), so each bank transfer can be matched to the account it landed in (owner, 2026-10-25: the weekly $150 + $375 to E*TRADE, and an IRA showing $0). E*TRADE reported the $150 as Traditional IRA contributions but not the $375 deposit, which showed only as weekly buys in the Individual Brokerage: so Update also saves one `investing-<account>` fact per account from its buys and sells of the last 90 days (*buys about $359 a week … VGT · GLD · QQQ · VTI · SPY; last buy 10-21*), and the adviser matches a transfer with no deposit to those buys.

**5b passed** (owner, 2026-10-25, tag `step-23b-5b`: the adviser explained how much is invested, where and how). With Kraken and E*TRADE in through Plaid, **7 and 8 are done inside 5** (the Roth is a Roth IRA)

##### 6 ✓ Bills and subscriptions
*Passed 2026-10-25 · `step-23b-6`*

Bills and subscriptions (owner OK'd, 2026-10-25; passed, owner 2026-10-25, tag `step-23b-6`: a new session's *what are my bills?* lists the 6 saved bills and asks nothing): from the bank's 90 days already in transactions, no statements.

A `find-bills` script skill (no tokens; reads transactions and memory, writes nothing; started by financial-adviser and front-door) lists what repeats: *steady* (same payee, about the same amount, a steady gap; several charges on one day are one, e.g. the water refill 4 × $3.10; two exact charges are enough, about the same needs three and most of that payee's charges; shops like groceries, restaurants, gas and superstores never count), insurance seen *once* (*how often?*), and monthly ATM cash (rent and utilities are paid in cash, owner). One-offs are never listed or asked about (owner: the tag agency, SQ LTRCON, a $130 transfer). Each line is new, saved or *changed* (over 5 % off), with its key `bill-<payee>`.

*What are my bills?* → the adviser shows one list in our words, asks what an unclear one is, then "Save?"; on OK each is a fact through remember (subject budget, title *Bill: …*, text starting with the amount).

Front-door now logs only cash: card and bank rows come in through update-accounts (first try, owner 2026-10-25: front-door asked the adviser, which as an asked agent can't run skills and guessed from the rows; a bill list is a lookup, so front-door runs find-bills itself and saves through gauchat-finances/remember; second and third tries: a saved bill came back with the bank's *how often?*, and Pikepass, which changes a lot, kept being asked about, so a saved bill now shows in our words with no question, and the *varies* rule is gone: tolls are spending, not a bill)

##### 17 ✓ A routines subject in life
*Passed 2026-10-25 · `step-23b-17`*

A `routines` subject in life (owner OK'd, 2026-10-25; passed, owner 2026-10-25, tag `step-23b-17`): life's memory subjects are people, place, history, values, goals, **routines** (what we do regularly: daily, weekly, seasonal), misc; front-door's card says when to use it; #86 (*Saturdays*: Jimmy's Egg) and #87 (*Weekly cooking*) moved from misc to routines (one time, by hand; a copy before it, `life/data/memory.before-routines.sqlite`).

**Check:** a new front-door session, tell it a routine → *Save? … (routines)*; *what do we do on Saturdays?* finds #86. Reminders and a daily plan need triggers: v2

##### 18 ✓ front-door becomes general
*Passed 2026-10-25 · `step-23b-18`*

Front-door becomes **`general`** (owner OK'd, 2026-10-25; passed, owner 2026-10-25, tag `step-23b-18`): the one door to HQ, the only agent the owner talks to. Conversational about anything (work, people, a Zillow link), it gives its own view, then asks an expert when it needs one (*here's my take; let me ask the financial-adviser*) and gives both.

It does lookups itself: recall across every domain, the finance skills, reading transactions (*I lost my card* → update-accounts, then the last days' rows, odd ones marked; it never acts on an account). Its card says `web: read` (new, below: reading pages and searching only), so it reads links itself and passes the adviser the numbers, since an asked agent can't run skills or read the web.

The money rules moved off its card into each finance skill's new `use:` line (log only cash; balances; update before recent rows; bills: a saved line asks nothing), which HQ shows on the caller's card next to the skill's inputs, so any agent that starts the skill gets them. Renamed everywhere (`domain.md`, every `started_by`, the transactions source, Home's first pick); past sessions and History keep *front-door*. Gmail is handed on once 19 is built.

**Check:** a new `general` session from Home: *what are my bills?* lists the 6 and asks nothing; *$5 cash at Walmart for diapers* logs it; *what do we do on Saturdays?* finds #86; a Zillow link gets its take, then the adviser's; *I think someone's using my card* runs Update and lists recent rows

##### 19 ✓ A gmail agent in life
*Passed 2026-10-25 · `step-23b-19`*

A **`gmail`** agent in life (owner OK'd, 2026-10-25; passed, owner 2026-10-25, tag `step-23b-19`): reads logangosha@gmail.com through the `gmail` connector behind a new source `life/gmail` (read: search_threads, get_thread, get_message, list_labels; get_message and list_labels relabelled read, every other tool still an act, so nothing is sent, drafted, labelled or deleted). general asks it (*anything from the school?*, *did a bill come by email?*) and gives its lines short, with *Save?* for anything worth keeping; a reply is written in chat for the owner to send.

It's its own agent so an email's text (from anyone) reaches only one that can read and answer, never save, run or send; an email that tells the assistant to do something, or asks for a login, code or money, comes back as a warning; codes and numbers in an email are never repeated. First ask through HQ: run #268 (a count only).

**Check:** ask general *any emails from Capital One this week?* → a short list, no raw email; *reply to the first one* → a draft in chat, nothing sent

##### 19b ✓ The first ask's OK in the terminal
*Passed 2026-10-25 · `step-23b-19b`*

(passed, owner 2026-10-25, tag `step-23b-19b`) the first ask's OK **in the terminal** (owner, 2026-10-25: going to Ready for you, then back to say *go on*, was too slow; then Claude Code's permission box was too noisy): at a session's first ask_agent call, HQ's hook sends the agent to show you one question, *Do you give general permission to ask gmail?* with **Yes · No** (Claude Code's AskUserQuestion, added to sessions that can ask), and reads your pick after it (a PostToolUse hook), so the answer is Claude Code's record of what you picked, never the agent's: a question sent with answers already filled in is refused.

Yes is recorded as *You chose OK, in the session* at first-ask and the agent asks again at once; No as *You chose No, in the session*. A first ask with neither still waits in Ready for you, as before (P9). Tried by hand (2026-10-25, the hook fed made-up events): first ask → the question; a pick for another question, or answers filled in by the agent → refused or ignored; Yes → the next ask goes through.

**Check:** a new general session, *any emails from Capital One this week?* → yes/no in the terminal → Yes → the answer, with *OK, in the session* in life's History

##### 19c ✓ The new terminal comes to the front
*Passed 2026-10-25 · `step-23b-19c`*

(passed, owner 2026-10-25, tag `step-23b-19c`) Send on Home brings the new terminal to the front, with focus (owner, 2026-10-25: it opened behind the browser): HQ watches for the new Windows Terminal window and brings it forward (`hq/desktop.py`, the same Alt trick as opening a file).

##### 20 ✓ Get to know me
*Passed 2026-10-25 · `step-23b-20`*

*Get to know me*, before the budget (passed, owner 2026-10-25, tag `step-23b-20`: a new general session's *what do you know about me?* works) (owner, 2026-10-25: a budget, and HQ, need much more about us): one pass by hand per source, each a list of new facts the owner OKs before anything is saved (never account numbers, passwords, codes or others' private messages):
- past Claude sessions (the owner's own messages, plus the goals app file `LoganGoals.json` and journal they pointed to) → 24 facts saved through remember (runs #287–#310: 14 goals with dates, sprints and habits, Malachi's bite, the job choice, sewing, projects, three values; the net-worth milestones in finances);
- a ChatGPT recap the owner brought (`logan_digital_brain_v1.md`, his own export of what ChatGPT remembered) → 9 facts saved (runs #313–#321: how to talk to Logan, replacing *not settled yet*; ideas: dream house, earth-tube cooling, Dexter cattle; land wish; fun; in finances: yearly spending, the risk rule, the real-estate view; skipped: politics, health scores, passing ideas and ChatGPT's stale numbers), then 6 more in life (runs #322–#327: Alison's nickname, CareATC coworkers, Montessori, homestead extras and income ideas, fitness); the full ChatGPT export later, as its own pass;
- GitHub → 1 fact, *GitHub projects* (run #328: a line per repo worth knowing; tests, school work and helpers skipped; OKCTECHHELP is its own conversation later);
- Gmail → 7 facts (runs #329–#335, from the subject lines of about 200 emails, sent mail, receipts, job and money mail: the 2026 job search, Tinker hiring, Dr. Jicheng Fu, Polyface, Alison's email, Rosie Sockwell; in finances the USAA card, likely closed; skipped: codes, account and phone numbers, promos);
- a short interview → 5 facts (runs #336–#340: Brooklynn the cat, the insurance gap, Alison tells her own story; in finances coming costs and the Tinker commute).

##### 11 ✓ A 2-week budget
*Passed 2026-10-26 · `step-23b-11`*

A 2-week budget (passed, owner 2026-10-26, tag `step-23b-11`: general's *update and tell me how the budget's going* ran update-accounts then `budget`, and the bars waited in Ready for you; see Using HQ › Gauchat Finances › Budget), replacing the monthly update: sprints Monday to the second Sunday, the first 2026-10-26 – 11-08 (pay is every 2 weeks now; Tinker's may differ, the sprint stays); each limit = monthly × 12 / 26 (not halved); fixed bills counted but not watched, food, household, gas and fun watched; *update and tell me how the budget's going* pulls the bank and counts since the sprint began, nothing logged by hand

##### 11b ✓ Every dollar has a reason, and cash on hand
*Passed 2026-10-26 · `step-23b-11b`*

Every dollar has a reason, and cash on hand (owner OK'd, 2026-10-26; grew from *cash on hand*; slice 1 passed, owner 2026-10-26, tag `step-23b-11b`; slice 2 moved to **11d**, after 11c, owner: *on to net worth*): every transactions row gets a **category**; only some are **buckets** with a limit (food, household, animals, vehicles, fun, unexpected), the rest are **tracked**, a total each sprint and no limit: *rent and utilities*, *bills*, *investing* (E*TRADE), *crypto* (Kraken), *cash on hand* (ATM), *income*, *moves* (our own money between our own accounts, inside E*TRADE too: never spending) and *cancelled* (a test row and its reversal).

A category is set only when it's 100% sure (the slice-11 store list, Plaid's clear ones such as groceries, restaurants, gas, tolls, insurance, pet supplies, a hand-logged row's own category, a store you said *always* for); anything else is **?** and asked in the review. Rows are never edited: your answers go in their own append-only source `sorting` (which rows, the category, *always* for a store), read with transactions.

**Cash:** every ATM withdrawal adds to cash (balances); about $650–800, or two the same day adding up to that, is asked (*09-26 ATM $820: rent and utilities?*): yes logs a cash purchase in that category (out of cash), *no* keeps it as cash; small ones are never asked.

**The budget review** is the `budget` skill grown like a tidy: the bars, the tracked lines, the sprint's rows with their categories, then the questions, one per store (*Target ×10, $412: household?*); you answer in chat, answers saved on the rows, *always* makes the store sure. No splits (owner: not now). Slice 1: categories, the review and its questions, cash and rent. Slice 2 is now **11d**

##### 11c ✓ Net worth
*Passed 2026-10-26 · `step-23b-11c`*

Net worth: the rest of what we own as facts (two cars about $5,000 each, silver about $1,000, things we could sell about $2,000) (owner OK'd, 2026-10-26; passed, owner 2026-10-26, tag `step-23b-11c`; general later named them *Van: 2006 Toyota Sienna* and *Truck: 2007 Ford Ranger*; Plaid's transaction list can lag its live balance by a day, so a swipe shows in checking's number before its row: wait, no paid refresh, owner): four facts in finances' memory, subject accounts, key `asset-<name>` (*Car 1*, *Car 2*, *Silver*, *Things we could sell*, text starting with our own estimate; runs #417–#420, by hand).

A `net-worth` script skill (no tokens, reads only; started by you, general, financial-adviser) adds every `balance-<account>` fact (Capital One and cash counted as balances counts them, the rest as saved, with its date) + the `asset-` facts − debts (`debt`, `debt-<name>`; *none* is $0), and how each changed **this sprint**, since the end of the Sunday before it began (owner: we work in sprints; no milestone, no 30 days).

Each run waits in Ready for you with a new **networth block** (owner picked it from mockups, 2026-10-26): the sprint and its day, the total and its change this sprint ($ and %), a bar split by account in shades of its group's color, then a table *Start · Now · Change · %* with Total on top, each group and each account in it.

**Money moved to investing** (owner, 2026-10-26: never out of checking without showing up in investing): a bank transfer out to Morgan Stanley (E*TRADE) or Kraken counts under Investing as *On the way to E*TRADE* until that place's balance is saved on a later day, and a line *Moved this sprint: Checking → E*TRADE $375* says where it went (not spending; net worth unchanged by it).

Capital One goes by the number the bank showed each day (it already holds card swipes that haven't posted, e.g. Target and Casey's on 10-26: checking −$121 this sprint, not before it), worked back through transactions before its first number (only rows in the bank's number: the bank's own and those logged after it, so the 10-25 test rows on savings don't count); cash through transactions; the rest through their closed facts, so memory's search got `history` (facts closed since too); a part with no number that far back counts as its first one (*since 10-25*), so a new fact is never a jump.

**Check:** a new general session, *what's our net worth?* → the total (about $87.6k) and its change this sprint, and the run waiting in Ready for you shows the block

##### 7 ✓ Kraken, its own connector
*Passed 2026-10-26 · `step-23b-7`*

Kraken, its own **`kraken` connector** (owner OK'd, 2026-10-25; passed, owner 2026-10-26, tag `step-23b-7`: run #401 showed *Kraken: $3,496.31* and its 3 holdings, no error line): from run #220 on, Plaid's calls for Kraken failed on Plaid's side (*INTERNAL_SERVER_ERROR*), first its investments, then (run #396) its balance, so Kraken left Plaid (its link removed at Plaid, its `hq-plaid-item-3` key deleted; the plaid page keeps it as *removed*, since its slot isn't given back: 3 of 10 used).

`kraken` is HQ's own small MCP server (`hq/kraken.py`, registered in Claude Code as `kraken`, user scope), tool `accounts` (read), with the owner's new read-only key as `hq-kraken` in Credential Manager (Query Funds only; ledgers and withdrawals refused). A connector file's new `rows: live` (beside plaid's `link:`) means a source behind it hands a skill its accounts asked now (`python -m hq.kraken rows`). The new source `gauchat-finances/kraken` is read by update-accounts: Kraken's balance is what its holdings are worth at Kraken's public dollar prices, saved under the same `balance-kraken` and `holdings-kraken` facts, *source: Kraken, through Kraken's own API*. Kraken's buys and deposits (an `investing-kraken` fact) need *Query Ledger Entries* on the key: later.

**Check:** Update shows *Kraken: $3,4xx (was $3,465.93)* and *Kraken holdings: 3 positions*, no Kraken error line; the kraken connector page says On, its tool `accounts` read, used by gauchat-finances/kraken

##### 11e ✓ Early rows
*Passed 2026-10-26 · `step-23b-11e`*

Early rows (owner OK'd, 2026-10-26, before 11d; passed, owner 2026-10-26, tag `step-23b-11e`: Target $70.73 and Casey's $50.18 logged early, counted in household and vehicles at once; a net worth or budget run now opens first on its run page: Plaid's transaction list can lag a day or more behind the bank): a card purchase you tell general is logged as an early row on checking; the budget counts it at once and pairs it with the bank's own row when that comes in (same account and way, 1 day before to 7 after: the same amount and the only one each way is sure, and the bank's row takes your category; a near amount, within $2 or 20 %, is asked in the review: *match-12: … = … from the bank? (yes / no)*, saved in `sorting`); once paired yours counts nowhere.

Balances and net worth unchanged: an early row counts until the next Update saves the bank's number, which already holds the swipe. Net worth's line was taken out (owner, 2026-10-26: only worth it as steps for each transaction). Not yet: an early row the bank never brings (asked after 10 days).

**Check:** tell general *$45 at Casey's, van gas*: budget shows it in vehicles today; once the bank's row is in, it's counted once

##### 21 ✓ general hands money to the adviser
*Passed 2026-10-28 · `step-23b-21`*

General hands money to the adviser (owner OK'd, 2026-10-26; passed, owner 2026-10-28, tag `step-23b-21`; owner: general had too many finance skills; each domain keeps its own data and rules, general stays small, and for a long money talk open the adviser from Home): an asked agent gets `run_skill` for its own skills (see Claude Code › An ask).

general keeps only `gauchat-finances/remember` from finances (to file money facts it hears; its recall still reads finances' memory) and no longer reads transactions; every money question (balances, bills, budget, net worth, recent rows, logging cash, judgment calls) goes to financial-adviser, which gets `budget`. log-transaction, find-bills, budget and net-worth no longer list general in `started_by`, nor transactions in `used_by` (balances and update-accounts still do, to tidy).

Cost: a money question through general is a second agent run, about a minute (the adviser runs update-accounts and budget each time). First try (2026-10-28): Claude Code gave up on ask_agent after 60 s and general asked again, so every run happened twice; fixed by the timeout and the shared ask. A newer run of the same skill that asks you to look (budget, net-worth) replaces the older one in Ready for you; the older stays in History.

**Check:** a new general session, *how is the budget going and our net worth* → one ask, one each of update-accounts, budget and net-worth, at most one of each in Ready for you

##### 22 ✓ Chat in HQ
Chat in HQ (owner, 2026-10-28; see Sessions and run_skill in v1 › Chat in HQ), outside in:

- **22a** ✓ (passed, owner 2026-10-28, tag `step-23b-22a`) Home's Send opens the chat page, the reply as it's written.
  **Check:** from Home, *what do you know about me?* to general opens the chat page with your block, general's reply appears word by word in its block, and the session is in general's Sessions; fails if a terminal opens or the reply shows only at the end
- **22b** ✓ (passed, owner 2026-10-28, tag `step-23b-22b`) reply in the page; the heading link and back; Send spins (Home, and in the chat until the reply is done), Home's box empty when you come back; a chat HQ closed (restart) picks up again on your reply
- **22c** ✓ (passed, owner 2026-10-28, tag `step-23b-22c`) Sessions and History rows and New session open the chat page, past messages shown; *Open in terminal* (under Send).
  **Check:** a session from general's Sessions started in a terminal opens its chat page with its past messages as blocks (yours and general's, with their times), and a reply continues it; New session on general's page opens an empty chat page; *Open in terminal* opens the same session in a terminal (HQ's own copy of it closes first); fails if a row opens a terminal or past messages are missing
- **22d** ✓ (passed, owner 2026-10-28, tag `step-23b-22d`; the first ask stays stuck in the chat until the Yes/No card, 22h: headless Claude Code turns AskUserQuestion off unless HQ answers it; owner kept the order) what it did as its own blocks (see Chat in HQ › The blocks): what it did, went wrong, warnings.
  **Check:** ask general something that makes it read its memory and ask financial-adviser; each shows as its own grey block in order between its words, spinning while it runs; something it isn't allowed shows as a red block with HQ's reason; a run waiting in Ready shows amber; reopening the chat from Sessions shows the same blocks; fails if a raw tool name shows, a refusal isn't red, or the blocks are missing from a past chat
- **22e** ✓ (passed, owner 2026-10-28, tag `step-23b-22e`) suggested replies (see Chat in HQ › Suggested replies).
  **Check:** ask general something; up to 3 suggestions show above the box, and a click sends it as your reply; fails if the raw suggestion text shows in its block, more than 3 show, or they stay after you send
- **22f** ✓ (passed, owner 2026-10-28, tag `step-23b-22f`) charts and tables (see Chat in HQ › Charts and tables).
  **Check:** ask general how the budget's going; the budget's bars show under its step (if it asks the adviser instead, the *Asked* step opens the adviser's run); ask for your food spending as a table, then as a chart: a real table, then bars; fails if raw `|` rows or chart JSON show, or a step doesn't open its run
- **22g** ✓ (passed, owner 2026-10-28, tag `step-23b-22g`) files and voice (see Chat in HQ › Files and voice).
  **Check:** + adds a photo of a receipt; its chip shows in the box and in your block, and the agent reads it; the mic fills the box and sends nothing by itself; a *Wrote* step opens its file; fails if the agent can't see the file or speaking sends anything
- **22h** ✓ (passed, owner 2026-10-28, tag `step-23b-22h`) the three asking modes and the Yes/No card (see Chat in HQ › Asking other agents).
  **Check:** ask general *Can you show me my budget please?*; a card shows who it asks and the question; Yes and the adviser's answer comes back; on *Ask me every time* a card shows on each ask; on *Don't ask me* no card; fails if the chat gets stuck, or Yes or No don't take effect
- **22i** ✓ (passed, owner 2026-10-28, tag `step-23b-22i`) Stop; a chat picked up after an idle stop or HQ restart (see Chat in HQ › Stop and picking up).
  **Check:** ask for something long, press Stop: it stops, *You stopped it* shows, and your next message gets a reply; restart HQ, write in the chat: *Picked up where you left off*, and it still knows what was said; fails if Stop leaves the chat stuck or a picked-up chat forgets

## v2 (not in v1)
Needed, but left out while prototyping.
- *Moved into v1* (owner, 2026-11-06; order in the [Feature to-do](feature-todo.md)): **Schedule and event triggers,** and the Triggers section on domain pages. v1 starts things by hand, from an agent, as a workflow step, or through `after`.
- *Moved into v1, right after triggers* (owner, 2026-11-06): **Sprint and season reviews** (owner, 2026-10-31: they come with triggers, so a review just shows up when a sprint or season ends). **Sprint review** at each 2-week sprint's end: what we were trying, how it went. **Season review** once a season (owner, 2026-11-06: the seasons are fall, winter, spring and summer, so about 6–7 sprints each; exact start and end decided when we reach it): the sprints together, goals moved, lessons; it replaces the monthly review (14). **This season** opens with it: its lines get an end, and the season review asks *still true?* (moved from HQ review, owner 2026-11-06). Owner, 2026-11-06: no skills before triggers and schedule; build them together. HQ review and HQ learns are their run-any-time partners in v1.
- **Notifications:** how a waiting gate reaches you on phone or PC.
- **Move HQ to a new server** (U20).
- **Map:** a picture of how the parts connect.
- **Phone** (owner, 2026-10-14): v1 is desktop only. Once the desktop version is good and in daily use, check and fix every page at phone width (same layout, narrower), and reach HQ from the phone over Tailscale (U2 from the phone, U19: use HQ from a new device), including opening agent sessions from the phone.
- **Settings on Home** (owner, 2026-10-15): global settings such as Theme and Text size, saved in `hq/home/settings`.
- **Color palette and dark mode** (owner, 2026-10-14): v1 keeps today's light colors (grey ground, white bars). Options (drawn once on the canvas, since removed): A now · B closer (ground #f8f8f6, bars #fdfdfc) · C one ground.
- **Maybe: `*` in data lines** (owner, 2026-10-14: skipped for now). `*` or `fitness/*` for read; write only inside the part's own domain (trusted sources still need your OK); never another domain's write, `started_by` or acts. The access card would show what it expands to.
- **Results in Ready for you** (owner, 2026-10-21: wanted, not now): some finished runs, e.g. a model skill's draft, could also show in Ready for you as a **Result** (Change · Done). Not in v1 (owner, 2026-10-21, step 14): when a run becomes a Result instead of going straight to History is decided then.
- **Maybe: a chat box** ("quick ask"): type a message in HQ and it opens a new terminal session with it. Dropped from v1 (owner, 2026-10-14): New session on the Agent page does the same with one more click.
- **Maybe: agent sessions in the Claude desktop app,** next to the terminal. Idea, untested: one small folder per agent whose settings name that agent (the link can only choose a folder), plus a start-up hook that tells HQ the session's ID. Costs: a second copy of each agent to keep in step, and two routes to test.
- **What each workflow step does** (owner, 2026-10-22, step 16b: wanted, later): one plain line per step (*split: starts one follow-up per person*), shown on its Steps row on the Workflow page and a run's Steps, instead of only who does it.
- **Workflows in toolkits** (owner, 2026-10-16): v1 toolkits hold agents and skills only.
- **Claude Code plugins and toolkits** (owner, 2026-10-16): import a plugin (e.g. from a marketplace) as a toolkit, so its agents and skills become bases a domain can turn on and make its own; and turn a plugin on directly in a domain, once HQ's lists and permission hook know how to treat its parts.
- **Keep a domain's version on an older base** while the others move on (in v1, a base change updates every version together).
- **Maybe: the HQ plugin for plain Claude Code** (HQ's MCP server + permission hook). Until it exists, HQ's permissions and record cover only runs HQ starts.
- **Backup** beyond definitions: the record and local-folder sources, copied nightly to a second place. Sources in Drive or a remote repo are already kept there. Secrets aren't backed up; you sign in again on a new PC.
- **One writer at a time** per local source, so two writes at once (phone and agent) can't lose an entry.
- **History for trusted local sources** (e.g. `budget`, `goals`): `history: git`, so a bad write can be undone. In v1 they use `history: none`.
- **Advisor panels** (owner, 2026-10-31): each domain keeps a small panel of people you'd want as advisors (finances: Dave Ramsey, Elon Musk; health, work, homestead: people you look up to there), each an agent that answers in that person's voice. Stuck on a decision, you ask *what would my advisors say?* and get a short reply from each.

##### 8 ✓ E*TRADE statements
*Passed 2026-10-28 · `step-23b-8`*

E*TRADE (Plaid's investments if covered, else statements) + the Roth's type.

**As built** (owner OK'd, 2026-10-26; passed, owner 2026-10-28, tag `step-23b-8`): the owner's 21 E*TRADE statements (Brokerage 12/2025–9/2026, Traditional IRA 2–9/2026, Roth IRA 5–9/2026) kept as documents through remember (runs #474–#494, by hand; a copy before it, `memory.before-23b-8.sqlite`): each PDF as is in `files/`, its card with the period's value, money in, markets in $ and about % (money in counted as mid-month), dividends, and each fund's value, cost and gain, plus a page map; never the full account number or address. Facts under new keys, never `balance-` (a past value would close today's Plaid one): `history-e-trade-<account>` (month-end values, money in, return, 2026 dividends) and `funds-e-trade-<account>` (each fund at 9/30 with cost and gain) (runs #495–#499); the Roth is a Roth IRA, all cash (run #500, closes #29).

**Check:** a new general session, *how has VGT done?* and *what's my return this year?* answer from the statements and say which

##### 11d ✓ Sprint history
*Passed 2026-10-28 · `step-23b-11d-3`*

11b's slice 2: ‹ › on the budget review to step back a sprint (before 10-26: totals only), a category opens its rows.

**Net worth too** (owner, 2026-10-28): budget and net worth are both kept by sprint, so each gets its own ‹ › to past sprints. They stay separate (sometimes you want only one), and there's no Sprint page that puts them together for now: a sprint may hold more later. The ‹ › lives in the block itself (the budget block, the networth block), so it works the same wherever the block shows: its run page and in a chat (see Chat in HQ › Charts and tables). Slices: 11d-1 budget, 11d-2 net worth, 11d-3 a budget category opens its rows.

**11d-1 ✓** (passed, owner 2026-10-28, tag `step-23b-11d-1`) **as built:** the budget skill puts every sprint from 0 to now into its one buckets block (each as it stands at that run); ‹ › steps through them, greyed at either end. The Rows section below stays the run's own sprint. A category opening its rows comes after.

**Check (11d-1):** run budget; on its page, ‹ goes to Sprint 0 (Oct 12 – Oct 25, done) and › back to Sprint 1; the same in a chat that runs it; fails if the arrows are missing, a step shows the wrong dates, or an older budget run no longer shows

**Header** (owner picked A from mockups, 2026-10-28): the title on the left, ‹ › together on the right, greyed at either end; the same on budget and net worth.

**11d-2 ✓** (passed, owner 2026-10-28, tag `step-23b-11d-2`) **as built:** net worth puts every sprint into its one networth block the same way, from Sprint 1 only: balances were first saved 10-25, so a Sprint 0 would miss what we own and read money sent to E*TRADE as a loss. Until Sprint 2 starts (11-09) both its arrows are greyed. A preview with test Sprint 0 numbers for both blocks showed how a past sprint looks (not saved anywhere).

**Check (11d-2):** run net-worth; its block has ‹ › on the title line (greyed for now); the test preview's ‹ shows a past sprint with its own Start · Now · Change

**11d-3 ✓** (passed, owner 2026-10-28, tag `step-23b-11d-3`) **as built:** each bucket in each sprint carries its rows (date · payee, amount; a refund negative), newest first; a bucket with rows shows ▾, a click opens them under its bar and again closes them, on its page and in a chat. A bucket with no rows has no ▾. First try (owner): the ▾ did nothing, since the browser kept its copy of fold.js from before (links were stamped when HQ started); HQ now stamps CSS and JS links with when a static file last changed.

**Check (11d-3):** run budget; Food opens its rows for Sprint 1, then ‹ to Sprint 0 and Food opens that sprint's rows; fails if the rows are another sprint's or a bucket's amounts don't add up to what it shows as spent
