# HQ Rebuild — Decisions

What HQ must do (use cases), what each component **needs** and **provides** (components), and where HQ stops and Claude Code takes over (boundaries).

The contract is what the component itself declares. What the environment supplies (the runner, the sandbox, the record) is listed separately, outside the contract.

## Contents
| Part | Sections |
|---|---|
| [Overview](#overview) | [What HQ is](#what-hq-is) · [Why rebuild](#why-rebuild) · [Success](#success) · [Changes](#changes-from-the-old-hq) · [Big picture](#the-big-picture) |
| [Principles](#principles) | |
| [Use cases](#use-cases) | [Components named](#components-named-in-the-use-cases) · [Actors](#actors) · [List](#use-case-list) · [Other requirements](#other-requirements) · [Open points](#open-points) |
| [Components](#components) | [General](#general) · [Agent](#agent) · [Skill](#skill) · [Connector](#connector) · [Workflow](#workflow) · [Gate](#gate) · [Trigger](#trigger) · [Domain](#domain) · [Domain data](#domain-data) · [Toolkit](#toolkit) · [Record](#record) · [Checks](#checks) |
| [Boundaries](#boundaries) | [HQ and Claude Code](#hq-and-claude-code) · [Runner](#runner) |
| [Display](#display) | [Design brief](#design-brief) · [Structure](#structure) · [Library](#library) · [Views](#views) · [Use cases on the canvas](#use-cases-on-the-canvas) |
| [v1](#v1) · [Using HQ](#using-hq) · [Build plan](#build-plan) · [v2](#v2-not-in-v1) | [v1 tests](#v1-tests) |

## Overview

### What HQ is
**A private control center, on a computer you own, where a household or small group builds, runs and trusts its own AI helpers.** Life is split into **domains** (work, fitness, finance, HQ itself). Each domain has its own **parts**: agents to talk to, skills that do one job, workflows that chain steps and wait for your OK, and the data they use. General-purpose agents and skills live in **toolkits** (a lawyer, a slideshow maker), which any domain can turn on and make its own. Claude Code does the work; HQ shows everything, runs what must keep going in the background, asks before anything irreversible, and writes down what happened.

- **In:** domains · your own parts in each · toolkits of shared parts · starting things by hand, from an agent or after other runs · approvals (gates) · who may touch what · the record · one web page to see and steer it all
- **Out:** a service for strangers (multi-tenant) · roles beyond "member" · its own AI engine (Claude Code is the engine) · a visual agent builder · chat between people · a code editor
- **Later (v2):** schedule and event triggers · the phone · notifications · palette and dark mode · workflows in toolkits and Claude Code plugins as toolkits (see [v2](#v2-not-in-v1))

### Why rebuild
- The old HQ grew faster than it was understood. This time every part is understood and written down here first.
- It was welded to GitHub (domain = repo, Work Item = Issue, done = merged PR, agents in Actions): slow, permission-heavy, and only for code.
- Code is one kind of work, not the only one. Someone who doesn't code should be able to use it.

### Success
- Logging an expense ("coffee, $4.50") takes under 10 s.
- HQ's page opens in under 1 s.
- The owner can explain every file.
- A new domain is running in minutes.
- Nothing irreversible happens without someone's OK.

### Changes from the old HQ
| Old | New |
|---|---|
| Domain = a GitHub repo | Domain = an area of life; a repo is one kind of data it may use |
| Everything is a Work Item (Issue) | Skills, agents and workflows; the Work Item is one workflow, for code |
| The lifecycle assumed code (PR, merge) | Workflows fit any output: a row, a PDF, an email, code |
| GitHub was the live store and trigger | Files and data on your computer; GitHub is a connector and a backup |
| Agents ran in GitHub Actions | Agents run in Claude Code on your computer |
| Permissions = GitHub tokens, apps, scopes | Each part lists what it may read, write and act on; HQ enforces it |
| Built for a coder | Usable by anyone, from one web page |
| Grew faster than it was understood | Every feature maps to a part and a use case |

**Kept from the old HQ:** done means proven · the builder doesn't grade its own work · a check names what would make it fail · the record is the memory · judgment calls get written down · the dashboard's look.

### The big picture
Six parts. Each arrow is the one way they talk. Inside views, one level down: [diagrams/](diagrams/).

```mermaid
flowchart LR
  You([You])
  Pages[HQ pages<br/>see · decide · start]
  Service[HQ service<br/>runner · gates · checks · record]
  CC[Claude Code<br/>runs agents and skills]
  Domains[(Domains<br/>parts + data)]
  Conn[Connectors<br/>Gmail · Drive · GitHub]

  You -- browser --> Pages
  You -- terminal sessions --> CC
  Pages -- start · stop · decide --> Service
  Service -- run a step --> CC
  CC -- may I? · start · ask --> Service
  Service -- read parts --> Domains
  CC -- read · write data --> Domains
  CC -- tools --> Conn
```

| Part | What it is | Details |
|---|---|---|
| **You** | Any member of the household; all are equals | [Use cases](#use-cases) |
| **HQ pages** | One web page: Home, a page per domain, a page per part and per run | [Display](#display) · [diagrams/pages.md](diagrams/pages.md) |
| **HQ service** | Always-on program on your PC: runs workflows, holds gates, checks files, keeps the record, answers every "may I?" | [Runner](#runner) · [diagrams/hq-service.md](diagrams/hq-service.md) |
| **Claude Code** | The engine: every agent and skill is a Claude Code file and runs there | [HQ and Claude Code](#hq-and-claude-code) |
| **Domains** | A folder per area of life: its parts and its data. Some parts are its own versions of toolkit parts (generic agents and skills kept in HQ) | [Domain](#domain) · [Toolkit](#toolkit) · [diagrams/domain-parts.md](diagrams/domain-parts.md) |
| **Connectors** | Doors to outside services (MCP servers), with your logins | [Connector](#connector) |

## Principles
- **Blended with Claude Code.** Anything HQ does can also be done in Claude Code with its agents and skills. HQ is where you see everything, plus what needs a background service: polling, workflows that wait for days, the gate inbox. Early parts (e.g. a first `agent-builder` agent) may be made directly in Claude Code until HQ can make them itself.
- **Workflows are readable step lists, not code.**
- **Use the lightest part that does the job:**
  - Script skill: the same job every time, no AI (log "coffee, $4.50").
  - Model skill: the same job, with a little judgment (draft an email).
  - Agent: a conversation, or judgment across several skills (fitness coach).
  - Workflow: several steps, a wait for a human, or a run on a schedule or event (weekly plan).
- **Changing parts: two speeds, both through HQ.** HQ's `part-manager` agent and its `add-part`, `change-part` and `remove-part` skills change definitions in any domain. The part manager picks the speed; if unsure, big; you can always ask for big.
  - **Big** if it adds or removes a part, or changes what a part can reach (data line), start or be started by (`skills`, `agents`, `workflows`, `started_by`), accept (a skill's inputs or checks) or skip (`pre_approved`), how a workflow flows (steps, paths, gate choices) or what a trigger watches. Goes through `part-rollout`: proven by a separate tester, then your review.
  - **Small** otherwise (wording, personality, a number, a schedule time, the model): the skill shows you the draft and check results in the `small-change` rule gate; your OK makes it live.
  - **Toolkits follow the same rule:** creating or removing a toolkit, turning one on or off in a domain, and changing a base are always big. Customizing a domain's version is big or small like any part.
- **A session is for talking it out** (owner, 2026-10-23): a chat costs far more than starting a workflow or a skill directly, because every step of it resends its whole context (session 508: one line, six steps, about 45k context each time, $0.32). When you know what you want, start the workflow or skill directly (Run, Start); keep a session for when it needs talking through.
- **Write once, use in many domains.** A general agent or skill goes in a **toolkit**. A domain turns the toolkit on and gets its own version of each part, adding what it needs (personality, data, skills) but never rewriting the original. Changing an original reaches every domain's version, after every one is re-tested. See **Toolkit**.
- **Propose → OK → apply.** An agent proposes a draft; you OK it; a general skill applies it (`add-part`, `save-doc`), not a new skill per workflow.
- **Storage is per source, not one way for everything.**
  - Definitions (agents, skills, workflows…) are in git, pushed to a private remote repo.
  - Each source says where it lives and how it keeps history: git for a code domain, Drive for leases.
  - Local data lives in its domain's `data/` folder, excluded from git. A source's `where` is relative to its domain (`data/transactions.json`), never a server path.
  - How a source stores its data (JSON, CSV, a sheet…) is chosen by whoever builds it and written in the source file.
  - The record is one SQLite database, the same for every domain: who or what did what, when. It is not change history.

## Use cases
One use case per component, drafted by the owner. Answers Open question 3 of `blueprint.md`.

### Components named in the use cases
Domain · Connector · Skill · Agent · Workflow · Trigger · Gate · Record · Domain data · Toolkit

Artifacts are a source with history, under **Domain data** (R4). Access control is covered by **General**, the Agent lists and **Gate** (R1–R3).

### Actors
| Actor | Who / what |
|---|---|
| Member | The owner or the owner's wife (same role) |
| Clock | Schedule triggers |
| Outside system | Gmail, GitHub, Drive…: sends events, is reached through connectors |

Agents are inside HQ, not actors. Outside people using HQ: edge case, out for now.

### Use case list
Ordered from setup to everyday use. Each one must be expressible with the components; later they become the tests for v1.

| # | Component | Steps |
|---|---|---|
| U9 | Domain | ① I create a work domain. ② I add what I know about my job. ③ I make an agent for it (U11). ④ The agent uses that data to help me understand my work. |
| U13 | Connector + secret | ① "Add my work Gmail." ② An HQ Work Item adds the Gmail connector if new. ③ I sign in once. ④ The `work-email` source is added to the work domain. ⑤ Proof: an allowed agent reads one email from it; an agent without access is denied. |
| U11 | Create or change a building block | ① "I want a fitness coach." ② I talk it through with HQ's part manager. ③ It's big (a new part), so it goes through `part-rollout`: drafted, checked, test-run by a separate tester as proof. ④ I review it, and it's written into the fitness domain. ⑤ Skills, workflows, triggers, permissions and domains are made the same way. ⑥ Who may use what (skills, agents, sources) is part of the block, and changes the same way. |
| U2 | Skill | ① "Add: coffee, $4.50", from chat with an agent or straight from my phone. ② The skill checks the input. ③ It adds the entry to the transaction history, in under 10 s. ④ Remove and update work the same way. |
| U3 | Agent | ① I talk to my fitness coach. ② It knows my data and goals. ③ It writes this week's workout plan. ④ It logs my workouts using my skills. ⑤ It can start workflows. |
| U15 | Agent asks agent | ① The goals coach wants to ask the finance agent "Are we on track to save $X?" ② The finance agent is on its list, so it asks me once. ③ I OK it; no more asking this session. ④ The finance agent answers from its own data, within limits. ⑤ The exchange is recorded. |
| U5 | Trigger | ① Manual: I click a button or ask an agent. ② Schedule: once a day. ③ Event: an email arrives or a GitHub label is added. ④ Each skill, agent and workflow lists its triggers in its contract. |
| U4 | Workflow | ① I start a Work Item. ② Requirements → verification → plan → build → QA. ③ Each step is an agent that hands its output to the next. ④ It ends at my review. |
| U12 | Workflow control | ① A Work Item waits at my review. ② I can pause, resume, or restart it from a chosen step. |
| U6 | Gate | ① Something irreversible is about to happen, or a workflow reaches review. ② It stops and asks me. ③ I approve or reject. ④ It continues or stops. |
| U1 | Connector in use | ① "Email my coworker that the report is late." ② The work agent drafts it. ③ I click OK. ④ It sends through the email connector. |
| U7 | Record | ① Every skill run, agent action and workflow step is written down. ② Who, inputs, outcome, what happened. ③ I can look back at any of it. |
| U16 | See what needs me | ① I open HQ. ② I see everything waiting on me. ③ I deal with it from there. |
| U17 | A run stops or fails | ① On Sunday, `weekly-plan` starts, but the Drive login has expired. ② The run stops at `plan` and says why. ③ I fix the login. ④ I resume it, pause it, or send it back to any earlier step with my comment, which that step sees. |
| U18 | Remove a building block | ① "Remove the old meal-planner agent," or a skill, workflow, gate, trigger, source, connector or whole domain. ② Removing is big, so it goes through `part-rollout`. ③ `remove-part` lists everything that still names it (C1). ④ The part manager fixes those references (judgment: what replaces it?). ⑤ After my review it's gone; its past runs stay in the record. Nothing is left behind (owner, 2026-10-22, step 17b): removing a local source also deletes its data file, and removing a domain deletes everything HQ made in its folder, its data included, and the folder once it's empty. The review lists that data by name and size, never its content, and warns that it can't be brought back; to keep it, say No and move it first. Removing a connector also removes its logins. |
| U19 | Use HQ from a new device *(v2)* | ① I add HQ to a new phone or laptop. ② It reaches the same HQ on my home server. ③ Everything works the same as on my other devices. |
| U20 | Move HQ to a new server *(v2)* | ① My server is failing; I set up a new one. ② Definitions come from the private remote; the record and local folders from the backup. ③ I sign in to each connector again. ④ Runs that were waiting carry on. ⑤ My phone and laptop now reach the new server. |
| U22 | Use a toolkit in a domain | ① "Gauchat Finances needs a lawyer." ② The `legal` toolkit has one, so the part manager turns `legal` on there: big, through `part-rollout`. ③ The lawyer is usable there as is: it works from what I tell it and asks when it needs more. ④ The tester runs it in the domain; I review. ⑤ The lawyer now shows in the domain's Agents like any other agent; its sessions, runs and History belong to Gauchat Finances. ⑥ Later I make it more specific: Saul Goodman style (a small change), and read access to my reports (a big one). Only this domain's lawyer changes. ⑦ Turning `legal` off later lists anything in the domain that still uses it first; past runs stay in the record. |
| U23 | Make, change or remove a toolkit | ① "Make a slides toolkit: a skill that turns a report into a slideshow." ② The part manager drafts a generic base with no data of its own; the tester proves it on sample data; I review; it shows on Home › Toolkits. ③ Changing a base is big: every domain's version is re-checked and re-tested, and the review lists each domain; on my OK, all of them update together. ④ A toolkit can be removed only once no domain has it on. |
| U21 | A non-code workflow: weekly plan | ① Every Sunday at 18:00, `weekly-plan` starts. ② The coach reads my workouts and goals and writes next week's plan. ③ I look at it and say "less running." ④ The coach revises; I OK it. ⑤ It's saved to `fitness/plans`, where the coach and I see it all week. |

### Other requirements
Always true, everywhere; not stories. Each is a v1 test, like the use cases.

| # | Must always be true | Delivered by |
|---|---|---|
| R1 | An agent is never offered a source missing from its data line. *(The coach never sees work email.)* | Agent · General › access card |
| R2 | A write or act outside an agent's data line is denied, with the reason, and recorded. *(The coach writes to the handbook: denied.)* | Agent · Record |
| R3 | An act waits at a gate unless a step gate in the run covers it or it's pre-approved. *(The family agent's school reply waits for an OK.)* | Gate · C6 |
| R4 | A source whose place keeps old versions shows them. *(Last year's lease is still there after an edit.)* | Domain data › History |
| R5 | A run waiting at a gate survives a restart and resumes at the same step. *(A Work Item waits 3 days at review; the PC reboots; it's still at review.)* | Workflow › Environment |

### Open points
| # | Point | Proposal |
|---|---|---|
| P1 | Domain has no use case of its own. | U9 covers it: creating the work domain. |
| P3 | How does a workflow start? | **Decided:** only by a trigger. A workflow is not a skill and needs no skill to start it. The runner gives agents a built-in "start workflow" tool (a manual trigger), checked against the workflows that agent may start. Contracts must spell this out. |
| P4 | What is domain data? (R4, U9) | **Decided** (storage: see Principles › Storage and the finance example under **Domain data**): everything that belongs to the domain, wherever it lives. It is a list of named **sources**, each with: where (a local folder, or through a connector: Drive, Gmail label, repo) · kind (trusted / working / drafts, see **Domain data**) · git or not. Only you or a gate adds to `trusted`; agents write to `working` and `drafts`. Local sources are plain folders (easy to move later). Only definitions are always in git. |
| P5 | What does access control point at? | **Decided:** named sources. Each source has one home domain; its `domain.md` says where it is. Agent files use names only (`workouts: write`, `finance/transactions: read`). Domains organize, they aren't walls: an agent sees nothing by default, only what its file lists, from any domain. It writes to its own domain's sources; to change another domain's data it asks that domain's agent. |
| P4b | Git for data sources | **Decided:** see **Storage is per source** in Principles. Definitions are in git; a data source uses git only if its domain wants it (e.g. code), and is then its own repo that HQ just knows the location of. |
| P6 | Permissions | **Decided.** The agent file lists everything it may use (**Agent**). Levels read / write / act / run; unlabeled tool = act (**Connector**). Every act has a gate; pre-approvals only in the agent's `pre_approved` block (**Gate**, **Agent**). `run` is sandboxed to a local source's folder. A skill can't reach further than the agent running it. Workflows can't grant access. People get an "are you sure?" on an act, never a denial. Definitions are sources; any change to one is an act: live only after human review, never approved by the agent that made it, never pre-approved. Enforced by tool list + one `check_permission` hook. |
| P7 | Connectors and secrets | **Decided:** a connector (usually an MCP server) is defined once, as a Claude Code MCP entry, and reused by any domain. **Claude Code holds the sign-ins** (2026-10-14): a browser sign-in (Gmail, Drive) is stored by Claude Code; a key or token comes from Windows Credential Manager on the HQ PC through the entry's settings. Never in git or a domain folder. **HQ never touches a login;** it only reads and shows each connector's health. **One login per connector:** two Gmail accounts are two connectors (`gmail-work`, `gmail-personal`). |
| P8 | Household members | **Decided:** everything is shared; no private sources. Members are trusted equals (the owner and the owner's wife). The record notes who started each run. |
| P9 | Agent asks agent (U15) | **Decided:** an agent may ask only agents on its list. First ask in a session needs my OK (in a session, a yes in its terminal: 23b slice 19b); then no more asking that session. The first ask opens the `first-ask` rule gate (Gate › Types). In a workflow run, the first ask waits in Ready for you; later asks in that run don't. Chains are allowed (giving access implies it). Budget: see **Budgets nest** in General. |
| P10 | Display: what people see and use | **Decided** (2026-10-14): see [Display](#display) and its Views; mockups on the Design canvas. Phone, palette and dark mode: v2. How outputs are shown back (text, files, graphs, images: output types), and what a person can see, use and reach from the interface. Parked from the Workflow input/output work. |

## Components

### General
- **You can steer anything that runs.** Every agent, skill and workflow provides **Control** (at least start and stop) and **Status** (what it is doing now).
- **Show what you did.** Every agent, skill and workflow provides a **Result**: what it made, plus what it did to get there, in a form you can look at.
- **Crossing domains: read freely, change through the owner.**
  - **Read:** anything can read another domain's source, if its own file lists it.
  - **Change:** only things that live in a domain may change its data. From outside, there are two ways in: call one of its **skills**, or ask one of its **agents**. Either one must list the caller in `started_by`.
  - **Neither:** a domain with no skill or agent that lists the caller can't be changed by it. You add one to allow it.
  - **Definitions are the exception.** Only HQ's part tools change definitions, in any domain, always with your OK (Principles › Changing parts). Data still follows the rules above.
  - **Each part knows its access.** At the start of every run, HQ gives an agent or skill its **access card**: what it can read, write and act on, and which skills, agents and workflows it can start, including in other domains. HQ builds the card from the files, so it's always current. Anything not on the card is denied, with the reason.
- **Budgets nest.** A run counts against its own budget and every budget above it (the chat session or workflow run that started it, and any agent that asked). The tightest one wins. **A chat you start yourself has no HQ budget** (only your Claude plan's limit); a budget applies when an agent or a workflow starts the run.
  - Past a workflow run's (or an agent-started chat's) budget: it pauses and opens the `over-budget` rule gate: Stop or Extend.
  - Past a skill's budget: it fails, and its caller sees why.
  - No monthly cap: HQ runs on a Claude subscription, which has its own usage limits.
- **Failures.** Three kinds:
  - **A blip** (Drive doesn't answer): retries by itself, up to 3 tries, waiting longer each time; each try is recorded. **An act never retries** (a timed-out send may have gone out): it stops and asks.
  - **Needs a human** (login expired, over budget, input fails a check): the run stops at that step with the reason and waits in "what needs me" (U16). It never gives up on its own.
  - **A "no" that's part of the job** (QA fails the build): not a failure; it's an outcome with a path.
  - **When a run stops, you're just another step, and it's still a conversation.** You answer with a comment and say where it goes: back to the step that stopped (default, e.g. after signing in to Drive again), any earlier step, or the start. That step gets your comment (U17). On the Stopped page: **Send back to** + **Comment**, then **Try again** or **Stop run**.
  - **In a chat:** the agent tells you the reason in plain words, and may try another way using only what's on its lists.
  - **No `failed` paths in workflows.** Every failure stops the run the same way; paths are for real outcomes (ok/no, pass/fail).
- **One kind of user: `human`.** Both users are equals with no distinction (P8). Contracts say `human`, never a named person.
- **One interface.** Phone and PC are the same interface on different devices. Nothing is phone-only or PC-only.
- **Three example threads.** Each part's example 1, 2 and 3 belong together:

| # | Agent | Skill | Connector | Use cases |
|---|---|---|---|---|
| 1 | `work-agent` | `draft-email` | `gmail-work` | [U9](#use-case-list) · [U1](#use-case-list) · [U13](#use-case-list) · [U5](#use-case-list) |
| 2 | `fitness-coach` | `log-workout` | `drive` | [U3](#use-case-list) · [R1](#other-requirements) · [R4](#other-requirements) |
| 3 | `builder` | `post-stage-comment` | `github` | [U4](#use-case-list) · [U11](#use-case-list) · [U6](#use-case-list) |

### Agent

A persona with a purpose. It does work for you using only what it has been given.

#### Needs (contract)
| Need | What it is |
|---|---|
| Identity | Name, home domain, `description` (its purpose: one field, read by Claude Code and shown by HQ as Purpose), personality |
| Model | Which model runs it |
| Skills | The skills it may run |
| Agents | The agents it may ask |
| Workflows | The workflows it may start, through the runner's built-in start-workflow tool (P3). Each must list the agent in `started_by` |
| Web | `web: read` lets it read pages and search (WebFetch, WebSearch); nothing is ever filled in or sent. Without it, no web (owner, 2026-10-25, 23b slice 18) |
| Data and abilities | Named sources, each with its levels (read, write, act, run) written as a list on one line, e.g. `work/work-email: [read, send]`. It gets only the levels it lists. `run` = run commands, sandboxed to that source's folder; local folder sources only (P6; sandbox details later). Its own domain's sources: any level. Other domains' sources: read only. Connectors sit behind sources and are never listed here. |
| Pre-approved | Acts it may do without a gate, each with a condition (who, what or how much), e.g. `work/work-email: { send: { to: [human] } }`. Only acts already on its data line. Its skills get the same skip. Changes to definitions can never be pre-approved |
| Started by | Everything that may start it, listed. Written as in **Trigger** |
| Budget | Its limits per session: asks and tokens. See **Budgets nest** |

These lists are its permissions. Anything not listed is denied.

To change another domain's data, it calls that domain's skill or asks one of its agents, which must be on its `skills` or `agents` list (see **Crossing domains**).

#### Modes
One component, two ways to run. Both keep a personality: it's how the agent knows what it is.

| | Chat | Worker |
|---|---|---|
| Started by | `human` or another agent | A workflow step |
| Gets its job from | The conversation | The step's `input` |
| Hands back | Replies, and a Result | The step's `output` |
| Budget | None when you start the chat; per session when another agent starts it | Per step, within the workflow's budget |

An agent with no `human` in `started_by` is worker-only, like `builder`. One with both, like `fitness-coach`, runs as a worker when a step starts it.

#### Provides
| Provides | What it is |
|---|---|
| Work | It does what you ask by chatting, running its skills, asking its agents, starting its workflows and using its data and abilities. Nothing beyond its lists. |
| Control | Start a session (New session); pause, resume or stop only the runs HQ drives (a worker step, an ask). Your terminal session is yours to end |
| Status | Its **Running**: what it's doing in HQ now (a workflow step, another agent's request). Sessions aren't tracked |
| Result | What it made, plus what it did to get there, shown to you |

#### Examples
**1. work-agent**
```yaml
name: work-agent
domain: work
description: Help me understand and keep up with my job
model: opus
skills: [draft-email, send-email]
agents: []
workflows: [email-reply]
data:
  work/job-notes: [read]
  work/work-email: [read, send]   # through gmail-work; send is act: waits at a gate (U1)
pre_approved:
  work/work-email: { send: { to: [human] } }   # emailing us skips the gate
started_by:
  - human
budget: { asks: 3, tokens: 500k }
```

**2. fitness-coach**
```yaml
name: fitness-coach
domain: fitness
description: Know my goals, plan my week, log my workouts
model: sonnet
skills: [log-workout]
agents: []
workflows: []
data:
  fitness/workouts: [read, write]  # a sheet in drive
  fitness/goals: [read]
  # work/work-email not listed: never offered (R1)
started_by:
  - human
  - workflow: { name: weekly-plan, step: plan }
budget: { asks: 3, tokens: 200k }
```

**3. builder**
```yaml
name: builder
domain: hq
description: Build a Work Item's change, following its plan (U4)
personality: A careful builder. Follows the plan, meets every requirement, never grades its own work
model: opus
skills: [post-stage-comment]
agents: []
workflows: []
data:
  hq/work-items: [read, write]     # Issues, through github
  hq/definitions: [read, write, run]   # live only after human review (U11); run = tests, builds
started_by:
  - workflow: { name: work-item, step: build }   # worker-only: no human
budget: { asks: 0, tokens: 1M }    # per step
```

#### From a toolkit
An agent can come from a toolkit (see **Toolkit**). It's still an agent. The base is generic and works out of the box; a domain makes it its own by adding to it.

**As a toolkit base:** written once, in `hq/toolkits/<toolkit>/<name>.md`
| Need | What it is |
|---|---|
| Identity | Name, `toolkit:` (instead of `domain:`), `description`, personality |
| Model, Skills, Agents | As for any agent. Skills and agents from the same toolkit |
| Data | None. It works from what you tell it or hand it, and asks when it needs more |
| Budget | A starting budget; a domain's version may change it |

**As a domain's version:** when a domain turns the toolkit on, each agent in it is ready to use in that domain as is. Making it more specific is adding to it, in `<domain>/toolkits/<toolkit>/<name>.md`; HQ builds base + additions into `.claude/agents/<name>.md`
| Need | What it is |
|---|---|
| From | `<toolkit>/<agent>`: the base. Everything the base says is kept |
| Name | Its name in this domain; the base's if left out |
| Domain | The domain it belongs to |
| Adds | Anything an agent has, added to the base's: personality and instructions after the base's; this domain's sources (or other domains', read only), skills and agents on top of the base's. It never removes what the base says (C16) |
| Model · Budget | Optional: replace the base's |
| Started by · Pre-approved | As for any agent; `started_by` is `[human]` if left out |

**comedian** (a base, in the `fun` toolkit)
```yaml
name: comedian
toolkit: fun                         # a base: kept in hq/toolkits/fun/
description: Make people laugh: jokes, roasts, funny takes on anything
personality: Quick, playful, a little cheeky
model: haiku
skills: []
agents: []
budget: { asks: 2, tokens: 50k }     # a starting budget
# no data: it jokes about whatever you tell it. In any domain with `fun` on, you can start it as is
```

**comedian** (CareATC's version)
```yaml
from: fun/comedian                   # the base; everything it says is kept
domain: careatc                      # keeps the name comedian
personality: Business-friendly; never at a coworker's expense            # added after the base's
data:                                # this domain's sources, as for any agent
  careatc/job-facts: [read]          # so its jokes are about our work
  careatc/org-chart: [read]
# no model or budget: keeps the base's. Started by: you (the default)
```

**financial-adviser** (Gauchat Finances' version of `financial-planning/planner`)
```yaml
from: financial-planning/planner
name: financial-adviser
domain: gauchat-finances
personality: Risk-averse; never moves money
model: opus                          # replaces the base's sonnet
data:
  gauchat-finances/budget: [read]
  gauchat-finances/transactions: [read, write]
  gauchat-finances/goals: [read, write]     # trusted: each write needs your OK
  gauchat-finances/net-worth: [read]
  gauchat-finances/reports: [read]
  gauchat-finances/drafts: [read, write]
skills: [add-transaction, categorize]       # added to the base's budget-check
agents: [lawyer, careatc/careatc-assistant]
started_by:
  - human
  - workflow: { name: monthly-report, step: summarize }
budget: { asks: 3, tokens: 300k }    # replaces the base's
```

#### Environment (not in the contract)
Runner · command sandbox · record.

### Skill

One defined job you can repeat, like "add a transaction". It has no personality and no chat, and it does the job the same way every time.

#### Needs (contract)
| Need | What it is |
|---|---|
| Identity | Name, home domain, `description` (its purpose, as for agents) |
| Inputs | What it takes, and the checks it runs on them. Each input has a **kind** (short text `text` · long text `long-text` · number with unit `number` · date or time `date` · pick one `pick-one` · pick from a list `pick-list` · yes/no `yes-no` · file `file`; Display › Skills), a label, required or optional, a starting value, and the message shown when its check fails |
| Steps | How it does the job: `model` (a model follows written instructions, for jobs that need judgment) or `script` (code with no model: fast, free, the same every time). A script is `run.py` in the skill's folder and never touches data: it gets the inputs (and the sources it may read) and returns actions, e.g. add a row to `transactions`, or a message per input that's wrong; HQ checks each action against the skill's data line and the source's shape, then does it, all or nothing (owner, 2026-10-19). A model skill runs the same way (step 9): a short Claude Code run (`claude -p`) with no tools, given the instructions, inputs and readable sources; it replies with a result for you (about.md format, `## Summary` first) and the same actions; its tokens are recorded against its budget |
| Model | `model` steps only: which model runs it |
| Budget | `model` steps only: tokens per run. See **Budgets nest** |
| Outputs | What it returns, or what it changes |
| Data and abilities | The sources it touches, each with a level. Its own domain's sources: any level. Other domains' sources: read only. |
| Skills | The other skills it may call. Each one uses its own data list and must list the caller in `started_by`. No loops, at most 3 levels deep (C11). |
| Started by | Everything that may start it, listed. Written as in **Trigger** |

A skill is one of the two ways another domain can change this domain's data: an outside agent or workflow listed in its `started_by` can run it, and it makes the change with its own access (see **Crossing domains**).

#### Provides
| Provides | What it is |
|---|---|
| Control | Run it with an input, or stop a run in progress |
| Status | Queued, running, waiting (stopped, needs you), done or stopped. No failed state (General › Failures) |
| Result | Its outputs, plus what it did, shown to you |

#### Examples
**1. draft-email**
```yaml
name: draft-email
domain: work
description: Write an email draft for me to OK (U1)
inputs:
  to:    { kind: text, check: "a known contact" }
  about: { kind: long-text }
steps: model
model: sonnet
budget: { tokens: 50k }            # per run
outputs: a draft in work-email
data:
  work/work-email: [read, write]   # through gmail-work; write = create a draft, never send
  work/job-notes: [read]
skills: []
started_by:
  - agent: work-agent                # sub-call
  - workflow: { name: email-reply, step: draft }
```

**2. log-workout**
```yaml
name: log-workout
domain: fitness
description: Record one workout (U3)
inputs:
  date:     { kind: date, default: today, check: "not in the future" }
  activity: { kind: pick-one, options: [run, lift, bike, swim] }
  minutes:  { kind: number, unit: min, check: "more than 0" }
steps: script
outputs: a new row in workouts
data:
  fitness/workouts: [write]        # a sheet in drive
skills: []
started_by:
  - human                            # "Add: run, 30 min" from any device (U2)
  - agent: fitness-coach             # sub-call
```

**3. post-stage-comment**
```yaml
name: post-stage-comment
domain: hq
description: Write a step's result on the Work Item, so the Issue is the memory (U4)
inputs:
  work_item: { kind: number, check: "an open Work Item" }
  stage:     { kind: text, check: "matches the Work Item's stage label" }
  result:    { kind: long-text }
steps: script
outputs: the new comment
data:
  hq/work-items: [write]           # through github
skills: []
started_by:
  - agent: builder                   # sub-call
```

**send-email** (also in thread 1)
```yaml
name: send-email
domain: work
description: Send an approved draft (U1)
inputs:
  draft: { kind: pick-list, from: work/work-email, check: "a draft that still exists" }
steps: script
outputs: the sent message
data:
  work/work-email: [send]          # act: covered by approve, else send-email-check
skills: []
started_by:
  - agent: work-agent                # "email Sam" in a chat
  - workflow: { name: email-reply, step: send }
```

**merge-pr** (also in thread 3)
```yaml
name: merge-pr
domain: hq
description: Merge a Work Item's PR once review says OK (U4)
inputs:
  work_item: { kind: number, check: "its PR is open and the review gate said OK" }
steps: script
outputs: the merged PR
data:
  hq/definitions: [act]            # merge; covered by the review gate
skills: []
started_by:
  - workflow: { name: work-item, step: merge }
```

#### From a toolkit
A skill can come from a toolkit (see **Toolkit**). It's still a skill: generic in the base, ready to use in any domain that turns the toolkit on, and made more specific by adding to it.

**As a toolkit base:** written once, in `hq/toolkits/<toolkit>/<name>.md`
| Need | What it is |
|---|---|
| Identity | Name, `toolkit:` (instead of `domain:`), `description` |
| Inputs, Steps, Model, Budget, Outputs, Skills | As for any skill. Skills from the same toolkit |
| Data | None. It works on what it's handed and hands back what it makes |

**As a domain's version:** ready to use as is; making it more specific is adding to it, in `<domain>/toolkits/<toolkit>/<name>.md`; HQ builds base + additions into `.claude/skills/<name>/`
| Need | What it is |
|---|---|
| From | `<toolkit>/<skill>`: the base. Everything it says is kept, including its inputs and checks |
| Name | Its name in this domain; the base's if left out |
| Domain | The domain it belongs to |
| Adds | Input choices and defaults (a theme), this domain's sources, skills. It never removes an input or loosens a check (C16) |
| Model · Budget | Optional: replace the base's |
| Started by | As for any skill; `[human]` if left out |

**make-slideshow** (a base, in the `slides` toolkit)
```yaml
name: make-slideshow
toolkit: slides
description: Turn a report or an outline into a slideshow
inputs:
  from:  { kind: file, check: "a report or an outline" }
  theme: { kind: pick-one, options: [plain], default: plain }
steps: model                         # each slide made as an image, then a script combines them
model: sonnet
outputs: a slideshow file, handed back
```

**make-slideshow** (Gauchat Finances' version)
```yaml
from: slides/make-slideshow          # its inputs and checks are kept
domain: gauchat-finances
inputs:                              # adds a choice and a default; can't remove an input
  from:  { kind: pick-list, from: gauchat-finances/reports }
  theme: { options: [gauchat-finances], default: gauchat-finances }   # plain charts, green and grey
data:
  gauchat-finances/reports: [read]
  gauchat-finances/drafts: [write]   # saves the slideshow here
started_by: [human, agent: financial-adviser]
```

### Connector

The bridge to an outside service, usually an MCP server. Defined once (a Claude Code MCP entry) and shared by every domain. Agents and skills never touch it directly; they go through sources. It belongs to no domain, so crossing domains doesn't apply to it; the rules apply to the sources behind it.

#### Needs (contract)
| Need | What it is |
|---|---|
| Identity | Name, and the service it reaches |
| How to run it | The MCP server's command or URL |
| Login | Exactly one. Claude Code holds it (browser sign-in), or it's a key from Windows Credential Manager named in the entry's settings; never in git. HQ never handles it. A second account on the same service is a second connector |
| Tools | What it can do, each labeled read, write or act. An unlabeled tool counts as act. |
| Watchable | The tools a trigger can poll for "what's new since X" |

#### Provides
| Provides | To | What it is |
|---|---|---|
| Tools | Sources | Labeled actions on the outside service |
| Watchable | Triggers | A way to check for new things |
| Status | Humans | Whether it's running and each login works, e.g. "gmail-work: sign in again". A broken login breaks every source behind that connector |

#### Events
MCP doesn't push events. The **trigger** listens by polling a Watchable tool on a timer, remembers where it left off, and fires on anything new. Webhooks can be added later for services that offer them, without changing the contract.

#### Examples
**1. gmail-work** (behind `work/work-email`; a personal account would be its own connector, `gmail-personal`)
```yaml
name: gmail-work
service: Gmail
run: <MCP server, picked later>
tools:
  search: read
  read-message: read
  create-draft: write              # draft-email
  send: act                        # work-agent, after a gate
watchable: [search: newer than <time>]   # "an email arrives" (U5)
```

**2. drive** (behind `fitness/workouts`)
```yaml
name: drive
service: Google Drive
run: <MCP server, picked later>
tools:
  read-file: read
  list-versions: read              # old versions are kept (R4)
  append-row: write                # log-workout
  delete: act
watchable: [list-files: changed since <time>]
```

**3. github** (behind `hq/work-items` and `hq/definitions`)
```yaml
name: github
service: GitHub
run: <MCP server, picked later>
tools:
  read-issue: read
  comment: write                   # post-stage-comment
  add-label: write
  merge-pr: act                    # only after my review (U6)
watchable: [list-issue-events: since <time>]   # "a label is added" (U5)
```

### Workflow

A set of steps with paths between them. It can wait for days and pick up again where it stopped, even after a restart (R5).

#### Needs (contract)
| Need | What it is |
|---|---|
| Identity | Name, home domain, purpose |
| Steps | Each step has exactly one doer: an **agent** (Ask), a **skill** (Run) or a **gate** (Decide). Use a skill for a fixed job, an agent when it needs judgment or a conversation |
| Inputs | What a run takes when it starts, written like a skill's Inputs (kind, label, required, check). When you press Start, HQ asks for them; a trigger or agent hands them over. None: it starts with nothing |
| Input / output | Every step, gate included, lists its `input` and `output` by name. `input` picks named outputs from any earlier step, or the workflow's inputs. A gate's input is what it shows; its output is the human's comment |
| Paths | Each step's possible outcomes and where each one goes. This is what makes it modular: the flows can branch, loop back or end. |
| Started by | Everything that may start it, listed. Written as in **Trigger**. Nothing else can start it (P3) |
| Budget | Limits for the whole run: tokens, plus how many times a loop may repeat. See **Budgets nest** |

**One step can start many runs.** An agent starts one run per item with the start-workflow tool (P3), e.g. a daily `job-hunt` whose `job-finder` starts one `job-apply` run per job found. Each is a child run in the record.

**A step sees only its `input`.** Nothing else from the run reaches it: not other outputs, earlier chats or the record. Each name in `input` must be an output of an earlier step or one of the workflow's inputs (C9). An input whose step hasn't run yet (e.g. `comment` on the first pass) is empty.

There is no data row. A workflow can't grant access (P6): each step runs with only its own agent's or skill's reach. A step may be another domain's agent or skill only if it lists this workflow in `started_by`; any change it makes to its own domain's data is that domain changing itself.

#### Provides
| Provides | What it is |
|---|---|
| Control | Start a run with an input, pause, resume, stop, or restart from a chosen step (U12) |
| Status | Which step it's on and the path so far |
| Result | The final output, plus the path it took and each step's Result |

#### Environment (not in the contract)
The runner saves each run's state so it survives a restart (see **Runner**).

#### Examples
**1. email-reply**
```yaml
name: email-reply
domain: work
purpose: Answer an email with my OK before it goes out (U1)
inputs:
  message: { kind: pick-list, from: work/work-email, label: "Which email?" }
started_by:
  - human
  - agent: work-agent
  - event:                           # v2
      source: work/work-email
      new: message
      filter: "not sent from this inbox"
      input: message
      max: 10 per hour
budget: { tokens: 200k, loops: 2 }
steps:
  draft:   { skill: draft-email, input: [message, comment], output: [draft] }
  approve: { gate: approve, input: [draft], output: [comment] }
  send:    { skill: send-email, input: [draft] }
paths:
  draft:   { done: approve }
  approve: { ok: send, change: draft, no: end }
  send:    { done: end }
```

**2. weekly-plan**
```yaml
name: weekly-plan
domain: fitness
purpose: Have next week's plan ready every Sunday (U3)
inputs: {}                           # takes nothing: Start just starts it
started_by:
  - human                            # v1: you press Start
  - schedule: { every: Sunday, at: "18:00" }   # v2
budget: { tokens: 100k, loops: 1 }
steps:
  plan:  { agent: fitness-coach, input: [comment], output: [plan] }
  check: { gate: check, input: [plan], output: [comment] }
  save:  { skill: save-doc, input: [plan] }        # writes it to fitness/plans
paths:
  plan:  { done: check }
  check: { ok: save, change: plan }
  save:  { done: end }
```

**3. work-item**
```yaml
name: work-item
domain: hq
purpose: Turn a request into proven, reviewed work (U4)
inputs:
  issue: { kind: long-text, label: "What should it build?" }
started_by:
  - human
  - event:                           # v2
      source: hq/work-items
      new: label
      filter: "label is stage:requirements"
      input: issue
      max: 5 per hour
budget: { tokens: 3M, loops: 3 }
steps:
  requirements: { agent: requirements, input: [issue, comment], output: [r-list] }
  verification: { agent: verification, input: [r-list], output: [v-list] }
  plan:         { agent: planner, input: [r-list, v-list], output: [plan] }
  build:        { agent: builder, input: [plan, r-list, evidence], output: [pr] }
  qa:           { agent: qa, input: [pr, v-list], output: [evidence] }
  review:       { gate: review, input: [pr, evidence], output: [comment] }
  merge:        { skill: merge-pr, input: [pr] }
paths:
  requirements: { done: verification }
  verification: { done: plan, unclear: requirements }
  plan:         { done: build }
  build:        { done: qa }
  qa:           { pass: review, fail: build }
  review:       { ok: merge, no: requirements }   # with my comments
  merge:        { done: end }
```

**4. part-rollout**
```yaml
name: part-rollout
domain: hq
purpose: Make, change or remove a part the big way: proven, then reviewed (U11, U18)
inputs:
  request: { kind: long-text, label: "Which part, and what should change?" }
started_by:
  - human
  - agent: part-manager
budget: { tokens: 1M, loops: 3 }
steps:
  propose: { agent: part-manager, input: [request, comment], output: [draft, test-plan] }
  check:   { skill: check-parts,  input: [draft],             output: [check-results] }
  test:    { agent: tester,       input: [draft, test-plan],  output: [evidence] }
  review:  { gate: rollout-review, input: [draft, check-results, evidence], output: [comment] }
  apply:   { agent: part-manager, input: [draft] }        # calls add-part, change-part or remove-part
paths:
  propose: { done: check }
  check:   { pass: test, fail: propose }
  test:    { pass: review, fail: propose }
  review:  { ok: apply, change: propose, no: end }
  apply:   { done: end }
```
"I want a fitness coach": you talk it through with `part-manager`, which drafts `fitness-coach` and a test plan ("must read `fitness/workouts`; must be refused `work/work-email`"). `check-parts` runs C1–C17 with the draft added. `tester` runs the coach in test mode (reads real data, writes to a scratch copy, never acts) and records evidence; the proposer never grades its own work. You review; `rollout-review` covers the definition change, so `apply` doesn't ask again.

### Gate

A stop where a human decides. Every gate is a written file; there are no hidden gates. It waits until a human decides; there are no reminders and no timeouts.

#### Types
| Type | Opens | Used by |
|---|---|---|
| **Step** | When a workflow reaches it | A workflow step |
| **Action** | Every time a certain act is about to happen, in a chat or in a workflow (U6) | A source's act, e.g. `work/work-email: send` |
| **Rule** | When one of HQ's own rules needs a person: a run over its budget, an agent's first ask to another agent, a small part change | HQ itself; three built-in files in the HQ domain: `over-budget`, `first-ask`, `small-change` |

Everything you decide is a gate, and every gate is a file, whatever opens it.

#### Needs (contract)
| Need | What it is |
|---|---|
| Identity | Name, home domain, purpose |
| Type | `step`, `action` or `rule` |
| Used by | What uses it: `workflow: { name, step }` for a step gate, `source: { name, act }` for an action gate, or `rule: <name>` for a rule gate. It must match the workflow or source it names (C7) |
| Who decides | `human`: any user. Users are equals, with no distinction between them (P8). Never an agent: a judgment an agent can make is an agent step with paths (e.g. `qa: { pass: review, fail: build }`). A gate is where a human keeps control |
| Input | What the human sees before deciding, by name. For a step gate it must match the workflow step's `input`; for an action gate it comes from the act |
| Choices | The outcomes it offers. For a step gate, each one is a path in the workflow. For an action gate, always `ok` or `no`. For a rule gate, set by its rule (`over-budget`: stop · extend; `first-ask`: ok · no; `small-change`: ok · change · no) |
| Comment | Which choices require a note saying why. The note goes to the next step, so a rejection tells the agent what to fix (core rule 5). A note on any choice is always recorded |
| Covers | Step gates only, optional. Acts this OK also counts for in the same run, so the human isn't asked twice |

#### Rules
- **Every act has an action gate** (C6).
- **No double asks.** If a step gate in the run covers the act, the action gate stays quiet.
- **Pre-approvals skip the action gate**, from the agent's `pre_approved` block, e.g. `work/work-email: { send: { to: [human] } }`.
- A gate reads and changes no data. It shows only what it's handed, and it lives in the domain of what uses it (rule gates: HQ).
- **Its page says what each button does,** one line HQ writes from the gate's choices and the workflow's paths ("OK merges it · No sends it back to requirements, with your comment"). No extra field.

#### Provides
| Provides | What it is |
|---|---|
| Decide | The human's choice plus comment, handed to whatever is waiting |
| Status | Waiting since when; it waits in Ready for you (notifications: v2) |
| Result | Who decided what, when, and why. It goes to the record |

There is no Control. A gate doesn't run: stopping the workflow cancels it, and changing your mind later means restarting the workflow from a step.

#### Environment (not in the contract)
Ready for you shows every waiting gate. Notifications to phone or PC: v2.

#### Examples
**1. approve** (step) and **send-email-check** (action)
```yaml
name: approve
domain: work
type: step
used_by:
  - workflow: { name: email-reply, step: approve }
decides: human
input: [draft]
choices: { ok: send, change: draft, no: end }
comment: { change: required }
covers: [work/work-email: send]
```
```yaml
name: send-email-check
domain: work
type: action
used_by:
  - source: { name: work/work-email, act: send }
decides: human
input: [the email, who it goes to]   # from the act
choices: { ok: send, no: don't send }
comment: { no: optional }
```
In a chat, "email Sam" opens `send-email-check`. In `email-reply`, `approve` asks once and covers the send.

**2. check** (step)
```yaml
name: check
domain: fitness
type: step
used_by:
  - workflow: { name: weekly-plan, step: check }
decides: human
input: [plan]
choices: { ok: save, change: plan }
comment: { change: required }
```

**3. review** (step) and **merge-check** (action)
```yaml
name: review
domain: hq
type: step
used_by:
  - workflow: { name: work-item, step: review }
decides: human
input: [pr, evidence]
choices: { ok: merge, no: requirements }
comment: { no: required }
covers: [hq/definitions: merge]
```
```yaml
name: merge-check
domain: hq
type: action
used_by:
  - source: { name: hq/definitions, act: merge }
decides: human
input: [the change, its evidence]   # from the act
choices: { ok: merge, no: don't merge }
comment: { no: required }
```
Inside `work-item`, `review` asks once and covers the merge. Anywhere else, `merge-check` asks.

**4. over-budget** (rule; `first-ask` and `small-change` look the same)
```yaml
name: over-budget
domain: hq
type: rule
used_by:
  - rule: over-budget              # Budgets nest: a run past its budget pauses here
decides: human
input: [the run, what it used, its limit]   # from the rule
choices: { stop: end, extend: back to the paused step }
comment: { extend: "Extend by" }   # how much more
```

### Trigger

What starts an agent, skill or workflow. Every trigger has one shape: **when X, start the target with this input.**

#### Where triggers live
- **Listed in the target.** Each agent, skill and workflow has a `started_by` list naming everything that may start it. There is no separate trigger file, and no hidden or derived entries.
- **Seen in one place.** HQ loads every contract and shows all triggers together. That view is built on the fly, never stored.
- **Callers must match.** An agent's `skills`, `agents` and `workflows` lists, and a workflow's steps, must each appear in the target's `started_by` (C3).
- Changing a trigger is a definition change, small or big as in Principles › Changing parts (a new schedule time is small; what an event watches is big).

#### Needs (contract)
Each entry in `started_by` names exactly what starts it. **In v1 a trigger is just this list: `human`, `agent` or `workflow`;** `schedule` and `event` are v2. A run can also wait for others to finish first with `after` (Runner).

| Entry | What starts it | Fields |
|---|---|---|
| `human` | A user presses start or asks, on any device. Any user; there is no distinction between users | none |
| `agent: <name>` | That agent calls it as a sub-call | the agent's name |
| `workflow: { name, step }` | It runs as that step of that workflow | workflow name, step name |
| `schedule` *(v2)* | A time | `every` (a day, `day`, or `hour`) and `at` (a time) |
| `event` *(v2)* | Something new in a source | `source` (a named source), `new` (message, label, file, row), `filter` (what counts), `input` (what is handed over), `max` (fires per hour) |

#### Provides
| Provides | What it is |
|---|---|
| Fire | Starts its target with the input |
| Control *(v2)* | Turn a schedule or event on or off, or fire it now |
| Status *(v2)* | For a schedule or event: last checked, last fired, next run, last error |
| Result | Each fire and the run it started |

#### How schedule and event triggers run *(v2)*
Only these two need watching. The others wait for a user, an agent or a workflow.
- **Schedule:** the runner checks the clock on a timer and fires when the time comes.
- **Event:** on a timer, the runner calls the source's connector's Watchable tool, asks what's new since last time, applies the filter, and fires **once per new item**. It remembers where it left off.
- **Safe by default:**
  - **A trigger can't go around an agent's list.** It may watch a source only if whatever receives what it hands over can already read that source: for an agent or skill, itself; for a workflow, its first step. See C12. The source may be in another domain, since reading is allowed.
    - ✅ new email in `work/work-email` → `email-reply`, whose first step is `work-agent`, which reads `work/work-email`.
    - ❌ new email in `work/work-email` → a fitness workflow whose first step is `fitness-coach`, which can't read it (R1).
  - Past `max`, the fires wait.
  - Each fire is its own run; runs are parallel (see **Runner**).
  - If a check fails, Status shows the error and nothing fires.

#### Environment (not in the contract)
The runner's timer, and where each event trigger left off.

#### Examples
The full `started_by` lists are in the examples above. Schedule and event rows are v2.

| # | Target | Trigger |
|---|---|---|
| 1 | `email-reply` | `human`, `work-agent`, plus *(v2)* `event`: a new message in `work/work-email` not sent from it, input the message, at most 10 per hour |
| 2 | `weekly-plan` | `human`, plus *(v2)* `schedule`: every Sunday at 18:00 |
| 3 | `work-item` | `human`, plus *(v2)* `event`: the label `stage:requirements` is added in `hq/work-items` |

### Domain

One area of your life or work, like work, fitness or HQ. Domains organize things but they aren't walls (P5): an agent sees only what its own file lists, from any domain.

#### Needs (contract)
| Need | What it is |
|---|---|
| Identity | Name, purpose, location (a local folder on the HQ PC; it may be a git repo) |
| Belongs here | What work goes to this domain and what doesn't, so a request lands in the right place |
| Agents | The agents that live here |
| Skills | The skills that live here |
| Workflows | The workflows that live here |
| Gates | The gates that live here |
| Sources | The data this domain is home to, each named, e.g. `work/work-email`. Details under **Domain data** |
| About | `about.md` in its folder: what the domain's About page shows (Display › Structure) |
| Toolkits | The toolkits turned on here. Each part of each one has a version in this domain, listed with the domain's own agents and skills (see **Toolkit**) |

Each listed file's `domain:` must match (C2).

- **HQ's domain list** is the only place locations live: name → folder. Moving a domain changes one line. HQ is listed too; it's special only because it manages the others.
- **Names, not paths.** A part in your own domain is a bare name (`draft-email`). A part in another domain gets its prefix (`b/agent-2`).
- **What's out there:** HQ reads every listed domain on load and builds the catalog, never stored. People see all of it; an agent sees only its access card.

#### Changing another domain's data
Follows **Crossing domains** in General:
- **Read:** anyone whose file lists the source.
- **Change:** only through one of this domain's skills or agents that lists the caller in `started_by`. Use a skill for the same change every time, and an agent when it needs judgment.
- **Neither:** a domain that is only data can be read from outside but not changed. Add a skill or agent to allow it.

Example: `fitness-coach` logs a $40 gym membership by calling `finance`'s `add-transaction` skill, or by asking `finance-agent`. It never writes `finance/transactions` itself.

#### Provides
| Provides | What it is |
|---|---|
| Home | A place for its agents, skills, workflows, gates and sources |
| Sources | Its named data, for any agent whose file lists it |
| Status | What's running here, and what's waiting on a human |

There is no Control and no Result. A domain doesn't run; the things in it do.

#### Examples
**1. work**
```yaml
name: work
purpose: My job
location: domains/work
belongs_here: my job, coworkers, work email
not_here: personal email, money
agents: [work-agent]
skills: [draft-email, send-email]
workflows: [email-reply]
gates: [approve, send-email-check]
sources: [job-notes, work-email]
toolkits: []
```

**2. fitness**
```yaml
name: fitness
purpose: "Stay fit: workouts, goals and weekly plans"   # one line; shown under the name
location: domains/fitness
belongs_here: workouts, fitness goals, workout plans
not_here: food spending (finance)
agents: [fitness-coach]
skills: [log-workout, save-doc]
workflows: [weekly-plan]
gates: [check]
sources: [workouts, goals, plans, drafts]
```

**3. hq**
```yaml
name: hq
purpose: Build and change HQ itself
location: hq
belongs_here: changes to HQ and to any definition
not_here: the work itself in other domains
agents: [requirements, verification, planner, builder, qa, part-manager, tester]
skills: [post-stage-comment, merge-pr, add-part, change-part, remove-part, check-parts]
workflows: [work-item, part-rollout]
gates: [review, merge-check, rollout-review, over-budget, first-ask, small-change]   # the last three are rule gates
sources: [work-items, definitions]
toolkits: []          # HQ can turn toolkits on like any domain; the toolkits themselves are kept in hq/toolkits/
```

**4. gauchat-finances**
```yaml
name: gauchat-finances
purpose: "My money: budget, transactions, goals and net worth"
location: domains/gauchat-finances
belongs_here: my budget, spending, savings goals, net worth
not_here: work expenses (careatc)
agents: [financial-adviser, lawyer]          # both are this domain's versions of toolkit parts, listed like its own
skills: [add-transaction, update-balance, categorize, save-doc, budget-check, review-contract, make-slideshow]
workflows: [monthly-report]
gates: [report-review]
sources: [budget, goals, net-worth, reports, transactions, drafts]
toolkits: [financial-planning, legal, slides]
# the bases stay in hq/toolkits/<name>/; this domain's versions (customized or not) are files here, in toolkits/<name>/<part>.md
# e.g. toolkits/legal/lawyer.md holds only what this domain added (nothing, if it's used as is); HQ builds the full agent into .claude/agents/lawyer.md
```

#### What you know
"What I know about my job" (U9) is an ordinary source, e.g. `work/job-notes`, of kind **trusted**: only a human or a gate adds to it. There is no special facts field.

### Domain data

A named **source**: one piece of a domain's data, wherever it lives (P4). Agents and skills never point at a folder or service directly. They point at a source by name.

Files like leases or marketing materials (R4, artifacts) are a source too: a folder or Drive place with `history`, so old versions are kept.

#### Needs (contract)
| Need | What it is |
|---|---|
| Identity | Name, home domain, purpose (what's in it) |
| Where | A local folder, a connector plus a place (e.g. `gmail-work` · inbox), or a link (a URL) HQ can't read inside, e.g. Workday: still trusted, working or drafts like any source, no levels; its Source page links to it |
| Kind | Who may add to it. **Trusted:** every add, change or removal needs your OK: you do it yourself, or it passes a gate, e.g. the job handbook, the budget. **Working:** agents and skills may write, e.g. the workout log. **Drafts:** agents' scratch space. Promoting a draft = a skill or agent copies it into the real source; if that source is trusted, it passes a gate first (e.g. `weekly-plan`: the plan draft becomes `plans` after `check`) |
| Shape | What one item looks like: a row with fields, a file type, a message. Skills check against it |
| Levels | What read, write and act mean here, mapped to the connector's tools. Each act needs an action gate (see **Gate**) |
| History | Whether old versions are kept, and how: git, or the place's own history (R4). Only if available |
| Used by | Every agent and skill that may use it, with its levels |

`used_by` must match each agent's and skill's `data` list (C4). **Crossing domains** still applies: an agent or skill from another domain may only be listed with `read`.

**Toolkit versions** get data like any part: a toolkit base has none, and a domain's version lists this domain's sources on its data line (example 5).

#### Provides
| Provides | What it is |
|---|---|
| Read / Write / Act | Its levels, for everything listed in `used_by` |
| History | Old versions, if the place it lives offers them |

There is no Control, Status or Result. A source doesn't run, and whether it can be reached is its connector's Status.

#### Examples
**1. work-email**
```yaml
name: work-email
domain: work
purpose: My work inbox
where: { connector: gmail-work, place: inbox }
kind: working                      # agents may only create drafts
shape: message
levels:
  read: [search, read-message]
  write: [create-draft]
  act: [send]
history: none
used_by:
  work-agent: [read, send]
  draft-email: [read, write]
  send-email: [send]
```

**2. workouts**
```yaml
name: workouts
domain: fitness
purpose: Every workout I've done
where: { connector: drive, place: "Workouts" sheet }
kind: working
shape: { row: [date, activity, minutes] }
levels:
  read: [read-file]
  write: [append-row]
history: drive versions
used_by:
  fitness-coach: [read, write]
  log-workout: [write]
```

**3. work-items**
```yaml
name: work-items
domain: hq
purpose: Every Work Item, as GitHub Issues
where: { connector: github, place: Issues in the hq repo }
kind: working
shape: issue
levels:
  read: [read-issue]
  write: [comment, add-label]
history: github issue history
used_by:
  builder: [read, write]
  post-stage-comment: [write]
```

**4. A domain with local data: finance**

The source files (in git) describe the data; `data/` holds it (not in git).
```
domains/finance/
  domain.md
  .claude/agents/finance-agent.md
  .claude/skills/add-transaction/SKILL.md
  sources/          transactions.md · budget.md · goals.md
  data/             transactions.json · budget.json · goals.json
```
```yaml
# sources/transactions.md
name: transactions
domain: finance
purpose: Every expense and income
where: { folder: data/transactions.json }      # = <finance's location>/data/transactions.json
kind: working
shape: { row: [date, amount, category, note] }
history: none
used_by:
  add-transaction: [write]
  finance-agent: [read]
  goals/goals-coach: [read]                    # another domain: read only (C5)
```
`budget` and `goals` look the same, with `kind: trusted`. "Coffee, $4.50" from the Run button in HQ: `add-transaction` writes `finance/transactions`; the source file says `data/transactions.json`; HQ's domain list says where `finance` is. Move `finance` and only the domain list changes.

**5. budget** (used by a toolkit version)
```yaml
name: budget
domain: gauchat-finances
purpose: How much I plan to spend each month, by category
where: { sheet: "Gauchat Finances", tab: Budget }   # through drive, login drive-personal
kind: trusted
used_by:
  financial-adviser: [read]          # Gauchat Finances' version of the financial-planning planner
  budget-check: [read]               # a toolkit skill, used as is
  add-transaction: [read]            # for the categories
```

### Toolkit

A bundle of general-purpose agents and skills that any domain can turn on and make its own: a lawyer, a financial planner, a slideshow maker. Write once, use in many domains, without copying.

- **Kept in HQ's files** (`hq/toolkits/<name>/`) but belongs to no domain. Home lists every toolkit.
- **Used only through a domain.** A toolkit never runs by itself. A domain turns it on and gets its own **version** of every part in it, kept in the domain.
- **v1: agents and skills only.** Workflows in toolkits are v2.

#### Needs (contract)
**The toolkit** (`hq/toolkits/<name>/toolkit.md`)
| Need | What it is |
|---|---|
| Identity | Name, one-line purpose |
| Parts | Its base agents and skills |

Its parts have their own contracts, as a base and as a domain's version: see **Agent › From a toolkit** and **Skill › From a toolkit**.

- **Add, never rewrite.** A version adds to the base and may change its model and budget; it never removes what the base says: its instructions, skills or inputs (C16).
- **HQ builds the real file:** base + version, written into the domain's `.claude/agents/` or `.claude/skills/`, which Claude Code runs. Nobody edits it by hand; HQ rebuilds it whenever the base or the version changes (C17).
- **Then it's just a domain part.** It's listed with the domain's own agents and skills, follows **Crossing domains**, needs gates for its acts (C6), and its sessions, runs and History belong to the domain.

#### Changing toolkits
Everything goes through `part-manager` (Principles › Changing parts).

| What | Speed | What happens |
|---|---|---|
| Make a toolkit | Big | Draft the generic bases; the tester proves them on sample data; your review; it shows on Home |
| Turn it on in a domain | Big | Each part becomes usable in the domain as is; checks; the tester runs them there; your review |
| Make a version more specific | Big or small, as for any part | Personality, wording or model: small. Data, skills or `started_by`: big |
| Change a base | Big | Every domain's version is re-checked and re-tested; the review lists each domain and its result; on your OK all versions update together. If one fails, nothing changes until the base or that version is fixed |
| Turn it off in a domain | Big | Removes the domain's versions; the review lists what in the domain still uses them, which must change first; past runs stay in the record |
| Remove a toolkit | Big | Only once no domain has it on; the review lists who does |

#### Provides
| Provides | What it is |
|---|---|
| Parts | Generic agents and skills, for domains to turn on and make their own |
| Catalog | Home › Toolkits: every toolkit, its parts and which domains use it |

There is no Control, Status or Result: a toolkit doesn't run; a domain's versions do.

#### Examples
**1. legal**
```yaml
name: legal
purpose: General legal help: read contracts, explain terms, spot risks
parts: [lawyer, review-contract]     # base files in hq/toolkits/legal/
```

### Record

Everything that happened, written down (U7). Not a contract part: no file declares it. The runner writes to it for every run.

#### What's written
| Field | What it is |
|---|---|
| When | Start and end time |
| What | The agent, skill, workflow step, gate or trigger, by name; for a domain's version of a toolkit part, also the toolkit part it came from |
| Started by | The `started_by` entry that fired, plus which human or which parent run |
| Input | What it was given |
| Did | Each tool call and act, and which gate or pre-approval allowed it |
| Outcome | The result, the error, or "denied" with the reason |
| Cost | Tokens used, against which budgets |

Each entry links to its parent run, so a chain can be followed: a chat → the agent it asked → the skill that agent ran.

A toolkit version is recorded by its domain name, with where it came from: *What: `gauchat-finances/lawyer` (from `legal/lawyer`) · Started by: `financial-adviser` · Did: read `gauchat-finances/reports`*. Its History belongs to Gauchat Finances.

#### Rules
- **Append-only.** Nothing edits or deletes an entry, humans included.
- **Denials are written too,** so you can see what something tried to do (R2).
- **Humans read all of it.** Agents can't, unless it's a source on their data line; by default none has it.
- **Secrets are never written;** HQ never has them (Claude Code holds the logins).
- **Conversations are never written.** Talking with an agent leaves no entry; starting a session does (which agent, who, when, and its ID so it can be reopened). What an agent does through a skill or a workflow is written as that run.
- **In the interface, History is the record's view** (Display › Library). There is no separate Record page.

#### Provides
| Provides | What it is |
|---|---|
| Look back | Find any run by what, who, when or outcome |
| Trace | Follow one run through everything it started |

#### Environment
The runner writes it, to one SQLite database in HQ's own `data/` folder (HQ is a domain too), outside git.

### Checks

HQ checks every file when it starts and whenever a file changes. Checks are a background process, not a page: when nothing is broken you see nothing. A failed check shows up in **Ready for you**, with the file and the reason; it opens a **Stopped** page with no run (Display › Library), and leaves once the check passes. Only the broken part is blocked (calls denied, trigger off) until it's fixed; everything else keeps running.

| # | Check | Fails when (example) |
|---|---|---|
| C0 | **Every file can be read** (owner, 2026-10-18): its YAML parses | `job-facts.md` has `purpose: What I know about my job: role, team` (an unquoted colon) |
| C1 | **Every name points at something real** (Domain › Names, not paths) | `work-agent` lists `skills: [draft-email]`, but it was renamed `write-email` |
| C2 | **A file is what and where it says**: its `name:` matches the name it's listed and filed under, and its `domain:` the domain it's in (owner, 2026-10-19: name added) | `fitness`'s `domain.md` lists `log-workout`, but its file says `domain: work`; or `sundance-dev.md` says `name: game-helper` |
| C3 | **Both sides agree on who may start what** (Trigger › Callers must match) | `work-agent` lists `draft-email`, but `draft-email`'s `started_by` doesn't list `work-agent` |
| C4 | **Both sides agree on who may use a source, and how** | `fitness-coach` has `fitness/workouts: [read, write]`; `workouts`' `used_by` says `fitness-coach: [read]` |
| C5 | **Another domain's data is read-only** (General › Crossing domains) | `fitness-coach` lists `finance/transactions: [write]`; it must call finance's skill or agent |
| C6 | **Every act has an action gate** | `work-email` adds act `delete`, and no gate's `used_by` names `{ work/work-email, act: delete }` |
| C7 | **A step gate matches its workflow step**: the step exists, same `input`, same choices as the paths. **A rule gate matches its rule** (owner, 2026-10-21, step 14c): it lives in HQ, its `used_by` names its own rule, and it offers exactly that rule's choices | Gate `approve` shows `[draft]` but the step hands it `[draft, to]`; or the workflow adds path `later` the gate doesn't offer; or `over-budget` offers `[stop, later]` |
| C8 | **A pre-approval matches an act the agent has** | `pre_approved` names `send` but the data line has no `send`; names `write` (not an act); or names a definition change |
| C9 | **Step inputs exist**: each is an earlier step's output or one of the workflow's inputs | `send` asks for `signature`, which nothing outputs |
| C10 | **Every path goes somewhere**: each outcome leads to a step or `end`, and every step is reachable | `qa: { fail: rebuild }` with no `rebuild` step; `qa` can report `blocked` with no path; a `notify` step no path reaches |
| C11 | **No skill loops; at most 3 levels deep** | `add-transaction` → `categorize` → `add-transaction`; or A → B → C → D |
| C12 *(v2)* | **A trigger can't hand data to something that can't read it**: the target, or a workflow's first step, must read the watched source | A new email in `work/work-email` would start a workflow whose first step is `fitness-coach`, which can't read it |
| C13 | **Inputs make sense**: each skill or workflow input has a known kind, and a pick-list's `from` source exists and its owner can read it | `send-email` picks its draft `from: work/drafts`, which doesn't exist |
| C14 | **A toolkit base is generic** (Agent and Skill › From a toolkit): no sources on its data line, no `started_by`, `pre_approved` or gates, no workflows, and its skills and agents come from its own toolkit | `legal/lawyer` lists `gauchat-finances/reports: [read]`, or `skills: [add-transaction]` |
| C15 | **A version points at a real base, in a domain that has its toolkit on** | `careatc/comedian` says `from: fun/comedian`, but `careatc`'s `domain.md` doesn't list `fun` in `toolkits`; or `fun` has no `comedian` |
| C16 | **A version adds, never rewrites**: it may add anything (personality, instructions, skills, agents, sources, input choices). Of what the base already says, it may replace only the model and budget; it keeps the rest (instructions, skills, inputs, checks) | Gauchat Finances' `make-slideshow` drops the base's `from` input, or loosens its check |
| C17 | **A version's built file is current**: it equals base + version. If not, HQ rebuilds it before anything runs | the `legal/lawyer` base changed, but `gauchat-finances/.claude/agents/lawyer.md` still has the old text |
| C18 | **No login is written down** (owner, 2026-10-21; T14): nothing that looks like a key, token or password in the record, the repo or any domain folder (data included). Only where it is shows, never the login itself | `sundance/about.md` line 3 holds an Anthropic key (it starts `sk-ant-`) |

**The permission hook in v1** (owner, 2026-10-21; step 10). `hq/hook.py`, run by Claude Code in a domain's folder; HQ writes it into each domain that has agents, as `.claude/settings.local.json` (this PC's paths, never in git), every time HQ starts.
- **At session start** it hands the agent its access card as a short note: each source with its levels, the skills and agents it can start, and what it can never do.
- **Before every tool call** it checks the call against the card, built fresh from the files. On the card: allowed, and Claude Code doesn't ask again (the card is the permission). Not on it: denied, with the reason in plain words, e.g. *"financial-adviser can't change gauchat-finances/budget: its data line gives read only"*; a write that one of its skills can do says so (*"add to it with the add-transaction skill"*).
- **What the card covers so far** (local sources, file tools): read = Read, Grep, Glob on a source with read (any domain) or the agent's own domain files outside `data/`; write = Write, Edit on its own domain's sources with write; definitions are never changed this way; another domain's data never (*"only careatc's own parts change its data; run one of its skills or ask one of its agents"*); no commands, no other tools; the web only with `web: read` on the agent (WebFetch, WebSearch; 23b slice 18). A skill's `use:` line (how whoever starts it should use it) shows on the caller's card next to its inputs. Places where logins are kept (`~/.claude`, `.ssh`, `.env` and the like) are denied for every agent (T14).
- **A denial is recorded** (the tool and its target, never the content) and shows in the agent's domain's History with a red block icon; it opens a page with Status · Context · What it tried · Output ("Nothing changed"). History's What filter has Denied.
- **A session with no HQ agent** (plain Claude Code in the folder) is left alone. A hook that fails denies the call.

**Sessions and run_skill in v1** (owner, 2026-10-21; step 12).
- **New session** (Agent page) opens a new Windows Terminal window in the domain's folder running `claude --agent <agent> --session-id <id HQ picks>`. HQ records only that it started (a `session` entry: agent, you, when, the ID). It shows in the Agent page's **Sessions** (the History part, without the What filter) and in the domain's History, as *agent · name*: the name you gave it in Claude Code, else the one Claude Code made, read live from its file in `~/.claude/projects/`; until then *Session with agent*. Clicking either row reopens it: `claude --resume <id>` in a new terminal window; a session where nothing was said yet has nothing to resume, so it starts again under the same ID. A broken agent (a failed check) has no New session.
- **HQ's own tool server** lives inside HQ at `http://127.0.0.1:8765/mcp`; HQ writes it into each domain that has agents (`.mcp.json`, never in git) and turns it on there (`settings.local.json`). Its one tool so far, **`run_skill`** (skill by name, `domain/name` for another domain's, and its inputs), runs the skill exactly like Run: inputs checked (wrong ones go back to the agent to fix or ask), actions checked and written, the run recorded with Started by that agent. The access card lists the agent's skills with their inputs.
- **Talk to an agent** (owner, 2026-10-25, step 23b 3b: quicker than going to the agent's page): Home's first section, open, is one box: your message on top (it grows as you type, about 8 lines, then scrolls) and, inside the same box under it, a quiet row with the agent (agent icon, name, a list grouped by domain with each domain's icon; every agent you can chat with, none that's broken; front-door picked first) and Send on the right. Enter sends, Shift+Enter is a new line; an empty box says *Type a message first*. Send is New session with your message already sent: a new terminal with that agent, recorded as a session like any other (its Sessions, its domain's History); the message isn't recorded. Home comes back with the box empty. The message goes to Claude Code through `hq/say.py`, never through Windows Terminal's command line (it splits at `;` and fills in `%NAME%`). Chosen from mockups (owner): not chips or a list of agents (too much once there are many), not a picker or Send outside the box.
- **Chat in HQ** (owner, 2026-10-28, step 23b slice 22: stay in HQ, not a terminal). Home's Send, an agent's New session and a session's row open the session's **chat page** in HQ; *Open in terminal* still continues the same session in Claude Code. The page looks like a part's page with a few differences: the domain top bar, a back arrow, the session's title (Claude Code's name for it; *Session with general* until it has one) and under it *general · life · agent · chat*, its first part opening the agent's page. Each message is a block with *who · time* on top: yours tinted, on the right; the agent's white, on the left, in its own font. Under the reply box: *Asking other agents* (Don't ask · Ask once · Always ask) on the left, *Open in terminal* on the right, under Send. In the box: a paperclip (files) and a mic (your words fill the box; nothing is sent until you press Send); suggested replies sit above it. Chosen from mockups (owner): no extra top bar.
  - **How a message gets there:** HQ runs the agent as `claude -p` with stream-json in and out, in the domain's folder, with the same `--agent`, tools (`session_tools`), settings, environment, hook and access card as a terminal session, so a chat costs the same tokens. One process per open chat, kept while you talk. The reply reaches the page as it's written. Formatting, special blocks, the Yes/No card and voice are HQ's code, not the model's. Recorded as a session like before (your messages aren't recorded; Claude Code keeps them). Past messages are read from Claude Code's session file, like its name (22c). `hq/say.py` is gone: no message goes through a terminal's command line any more. Tried (2026-10-28): headless, AskUserQuestion is handed to HQ and the pick goes back, so the first ask's Yes/No works in the page.
  - **The blocks** (owner, 2026-10-28, chosen from a mockup): a chat is a back and forth of small blocks, each with its time. *Talk*: yours (tinted, right) and the agent's words (white, left, lists and bold); its words after something it did start a new block. *What it did* (22d): each tool call is its own small grey block in plain words, in order between its words, spinning while it runs: *Read life/memory*, *Searched transactions*, *Changed notes.md*, *Ran gauchat-finances/log-transaction*, *Asked financial-adviser*, *Started a workflow*, *Searched the web*, *Ran a command*; never a raw tool name. *Went wrong* (22d, red): a refusal with HQ's reason (*Couldn't …: its data line gives read only*), or *Something went wrong* with what Claude Code said. *Warnings* (22d, amber): an answer held back over a token budget, or a run or ask waiting for your OK in Ready for you. *Show* (22f, 22g): chart, table, file. *Needs you* (22e, 22h): the Yes/No card, a question with choices, suggested replies. *State* (22i): you stopped it, picked up again. HQ makes the blocks from what actually happened (the stream, or Claude Code's session file for past ones); only charts, tables, files and suggested replies are asked for by the agent in its reply, and HQ draws them.
  - **Suggested replies** (owner, 2026-10-28, step 23b slice 22e, chosen from a mockup): after a reply the agent may offer up to 3 short next replies (under about 6 words, in your voice), shown as buttons above the reply box; a click sends it at once; they go when you send anything or the next reply starts, and only the latest reply has them (past chats don't). Only chat sessions are asked for them (a note added to the agent's prompt in HQ's chat, never in a terminal): the agent ends its reply with `<suggest>` … `</suggest>`, one per line; HQ takes that out of its words and draws the buttons, so the raw text never shows.
  - **Charts and tables** (owner, 2026-10-28, step 23b slice 22f, chosen from a mockup, all three): ① a skill's own result under its step: when the agent runs a skill whose result has a chart (the budget's bars, net worth), HQ shows those blocks right under *Ran …*, drawn as on the run's page, from the run's record (never the agent's retelling); the same under *Asked …* when the asked agent ran such a skill while answering (owner, 2026-10-28: the budget review the adviser ran showed only in Ready for you); every *Ran …* and *Asked …* step opens its run. ② A table the agent writes (Markdown `|` rows) shows as a real table. ③ A chart the agent asks for: `<chart>` with JSON (`title`, `bars`: [label, number] pairs, optional `unit`) … `</chart>` in its reply; HQ draws plain bars in its own style, and while it's being written shows *Drawing a chart…*. Only chat sessions are told how (the same note as suggested replies).
  - **Files and voice** (owner, 2026-10-28, step 23b slice 22g: like Claude Code's box): the box's bottom row has **+** on the left (add files: photos, PDFs, text and CSV; dropping a file on the box works too) and the **mic** then **Send** on the right. Added files show as chips in the box (× takes one out) and in your block. A file goes *inside* your message (a photo as an image, a PDF or text file as a document), so the agent sees it directly: HQ saves no copy and no extra permission is needed; Claude Code keeps it with the session, so a past chat shows the chips too. The mic is the browser's speech recognition (it sends your voice to Microsoft or Google to turn it into words): your words fill the box, nothing sends until you press Send; press the mic again to stop. A *Wrote …* or *Changed …* step in the domain's folder opens that file on your PC.
  - **Asking other agents** (owner, 2026-10-28, step 23b slice 22h, chosen from a mockup): in the chat, an ask that needs your OK shows a **Yes/No card**: who wants to ask whom, and the exact question. It is HQ's own `first-ask` gate (so it also shows in Ready for you, and your choice is recorded in History), not Claude Code's AskUserQuestion, which is off in a headless chat. Yes or No decides the gate and sends your answer as your reply (*Yes, go ahead and ask.*), so the agent asks again or doesn't; picked while it's still replying, the answer waits until it's done. Under the box on the left, **Asking other agents:** *Don't ask me* (it asks its agents without checking with you) · *Ask me once* (default; today's rule: the first ask needs your Yes, then it's free for the rest of the chat; No: no asking in this chat) · *Ask me every time* (a card before every ask). The mode is per chat, kept in `data/chat-asks.json` (never in git). A terminal session keeps its one permission question (19b).
  - **Stop and picking up** (owner, 2026-10-28, step 23b slice 22i, chosen from a mockup): while the agent replies, Send is **Stop**; it stops that reply, keeps what it did so far and leaves *You stopped it* (if Claude Code doesn't stop within 5 s, its process ends). A chat with nothing said for **30 minutes** closes in the background (each open chat is a Claude Code program; this keeps them from piling up); the page stays. Your next message, or the first after an HQ restart, opens it again from Claude Code's file with everything it knew, under a *Picked up where you left off* line. A reopened chat shows *You stopped it* where Claude Code noted the stop. The back arrow, title and *general · life · agent · chat* stay at the top as you scroll; *Asking other agents* starts at the left under the box, as a dropdown, then **Model** (Opus · Sonnet · Haiku; it starts on the agent's own model): a pick is kept for that chat only, applies from your next message without losing what was said, and stays after an idle close or restart, *Open in terminal* on the right (owner, 2026-10-28).
  - **More JavaScript here:** the chat page needs more than a little (the reply as it's written, the box, voice); only this page.
- **Which agent is calling:** the permission hook stamps each `run_skill` call it allows with the agent, its domain and the session, signed with a key only HQ and the hook share (`data/hook.key`, never in git). A call without a good stamp is refused, so a plain Claude Code session can't run skills as an agent.
- **Claude Code's own Skill tool is denied** for HQ agents, with a reason pointing to `run_skill`: a skill always runs through HQ, so it's checked and recorded.
- **A skill runs with its own data line** (add-transaction writes transactions though financial-adviser only reads them); the agent needs only the skill on its list and the skill's `started_by` naming it. Sample for T13's last part: financial-adviser lists `careatc/draft-email`, whose `started_by` lists `gauchat-finances/financial-adviser`.

**Runs in the background** (owner, 2026-10-21; step 13a). Every skill run (Run, or an agent's `run_skill`) starts in the background, so no page ever waits for one.
- **The current-runs table** (Runner › What's saved) holds what's going; a run gets its ID when it starts and keeps it in the record (IDs can skip a number; that's fine). An agent's `run_skill` waits for its run to end before answering, but it still shows in Running meanwhile.
- **Running** on the domain page (after Ready for you; "Nothing running" when empty) and on Home (one group per domain): one spinning row per run, *skill · its first input* (e.g. *draft-email · Dana*), opening its run page. The **Skill page** has its own Running (that skill's runs). A **Skills** row spins while one of its runs is going; an **Agents** row spins while a run it started is going, in any domain.
- **Pages keep up by themselves:** each page asks HQ every 3 s what's going and reloads when a run starts or ends, keeping open sections open; never while you're typing in a form or a Run is being sent.
- **A run cut off by a stop of HQ** picks up when HQ starts again (step 15b, below).

**Workflows in v1** (owner, 2026-10-21; step 13b).
- **Files:** a workflow lives in its domain's `workflows/<name>.md` (front matter as in Workflow › Examples), listed in `domain.md`'s `workflows`. A step's agent or skill lists it back in `started_by` as `{ workflow: { name: follow-up, step: brief } }` (C1, C3). Checks C9 (each step input is a workflow input or an output of a step that can come before it) and C10 (every outcome leads to a step or `end`, every step has paths and can be reached) run with the others. Sample: CareATC `follow-up` (to, topic): **brief** (careatc-assistant) → **draft** (draft-email) → **approve** (gate) → **send** (send-email; step 14a).
- **The runner** moves a run along its paths in the background and saves where it is after every step (the current-runs table: step, outputs so far, steps taken, tokens used). A **skill step** runs like Run, with the step's input as the skill's inputs. An **agent step** runs the agent once, headless (`claude -p --agent`), in its own domain's folder, so the hook and its access card apply. It gets **only the tools its card can use** (owner, 2026-10-21): the file tools for local sources it reads (and Write, Edit for ones it writes), a connector's tools only those its sources' levels give, no other tool servers, no run_skill. Every turn resends the description of every tool it has, so this cut a follow-up run from 54k to 18k tokens; the hook still checks every call; it's told to do only its step (no skills, no writing: later steps do that) and replies with an outcome (one of the step's paths), a one-line summary and the step's outputs. Each step's run is recorded as a child of the workflow run (Part of run #N); children show on the run's page, not in History.
- **Limits:** the workflow's token budget counts every step; a step may come round `loops` more times; an agent step also stays within the agent's own budget. Past a budget it waits at over-budget (step 14c); a refusal, an outcome with no path or too many loops waits on a Stopped page (step 15a).
- **Pause · Resume · Stop** (Runner › Human controls) on the run's page. Pause shows **Pausing** at once (the working step finishes first, Resume is offered), then **Paused before <step>**. Stop ends the run at once: the working step's process is ended and writes nothing.
- **Pages:** a Workflows section on the domain page (a row spins while a run is going); the Workflow page (Status · What it is · What it takes · Steps · Running · Started by · Limits, with Start and its Input form); the workflow run page (Status · Steps, each linking to its run · Context with Cost · Input, and what the last step made: Summary, the draft). Running shows *workflow · first input · step*, or *· pausing / · paused*. History's What filter has Workflow.

**Step gates in v1** (owner, 2026-10-21; step 14a).
- **Files:** a gate lives in its domain's `gates/<name>.md` (front matter as in Gate › Examples), listed in `domain.md`'s `gates`. C7 checks both sides: the step's gate exists in the same domain and is `type: step`; its `used_by` names that workflow step; its `input` is the step's `input`; its `choices` are exactly the step's paths (and go where they go); `comment` names only its choices.
- **Waiting:** a run at a gate step shows as *waiting* in the current-runs table. It leaves Running and shows in **Ready for you** (domain page and Home, counted in the top bar) as *follow-up · Dana · approve*. Its run page is then the **Decision** page: Steps · Context (from, started by, waiting since) · what the gate shows, one section per input · the comment box (named after the choice that needs it) · one button per choice, OK on the right and primary · the line saying what each does, written from the choices and paths ("No ends the run · Change sends it back to draft, with your comment · OK goes on to send").
- **Deciding:** a choice that needs a comment and has none comes back, saying so. Your choice is the step's outcome, your comment its `comment` output; both are recorded as a child run of the workflow run (*You chose Change: mention the Friday deadline*), which its Steps link to. Stop cancels a waiting gate.
- **A loop back you choose at a gate doesn't count against `loops`:** the limit stops agents bouncing work, not you asking for changes.
- **A skill step's outputs:** output `draft` is the `## Draft` section of the skill's result; with no such section, the whole result.
- **YAML:** HQ reads only `true` and `false` as yes/no values, so a choice named `no` (or `on`, `off`, `yes`) stays a word.
- **Sample:** `send-email` (script) puts the OK'd email in CareATC's `outbox` (a local sample source: no real email goes out). In 14b, sending became an act behind an action gate (below).
- **Results in Ready for you:** not in v1 (owner, 2026-10-21). A gate already covers "look at this before it counts"; a finished run goes straight to History. See v2.

**Action gates and pre-approvals in v1** (owner, 2026-10-21; step 14b).
- **Acts live on sources** (`levels: { act: [send] }`) and are named on data lines like any level (`careatc/outbox: [send]`); C4 fails on a level that's neither read, write, run nor one of the source's acts. **HQ does the act, never the skill:** a skill returns it as an action, `{"act": {"source": "outbox", "act": "send", "row": {...}}}`, and HQ checks it (the source has it, the skill's data line gives it, the row fits the shape). On a local source an act adds its row to the source's file; sample: sending puts the email in CareATC's `outbox` (`data/outbox.json`), no real email.
- **Before an act HQ asks, in order:** a step gate you OK'd earlier in the same workflow run whose `covers` names it (*Allowed by your OK at approve (run #121) covers careatc/outbox: send*); else the starting agent's `pre_approved` for this case, every field it names matching one of its values (*careatc-assistant's pre-approval: careatc/outbox: send (to me@careatc.test)*); else the run **waits at the act's action gate**. An act with no action gate is refused (C6). What allowed it is written into the run's record and shows on its page (Output: Did · Allowed by).
- **Waiting at an action gate:** the run shows in Ready for you as *send-email · Dana · send-check*; its page is the Decision page with what the act will do (one section per gate input, from the act's row), the gate's choices as buttons and the line written from them ("No: don't send · OK: send"). OK does every action of the run; No writes nothing and the run ends *not done* with your comment.
- **An agent's `run_skill` answers at once when its run waits at a gate** ("Waiting for the person's OK at send-check (run #126)… nothing has happened yet"), so a session never hangs on you; the run carries on in the background after your choice.
- **C6:** every act on a source has an action gate in its domain whose `used_by` names it; an action gate names a real act and offers exactly ok and no. **C8:** a pre-approval names an act on the agent's data line that the source has (not read, write or run; never a definition change), and each field it matches on is in the source's shape. C1: each act a step gate `covers` exists.
- **Not yet:** connector acts in a session stay denied (the Gmail `inbox` stays read-only); a run waiting at an action gate when HQ restarts still waits there (step 15b).
- **Sample:** `send-check` (careatc) guards `careatc/outbox: send`; `approve` covers it, so follow-up asks once; careatc-assistant has `send-email`, reads `drafts`, has `send` on `outbox` and `pre_approved: careatc/outbox: { send: { to: [me@careatc.test] } }`.

**Rule gates in v1** (owner, 2026-10-21; step 14c).
- **Files:** HQ's rule gates live in the HQ domain's `gates/` and are listed in its `domain.md`: `over-budget`, `first-ask` and `small-change` (step 18a, below). C7 checks them (above).
- **over-budget:** a workflow run past its token budget, or one of its agent steps past the agent's own budget (the tightest one wins), no longer just stops: after the step that went over, it waits in Ready for you as *follow-up · Dana · over-budget*. Its Decision page shows the run (where it paused), what it used and its limit. **Stop** ends the run, nothing more done. **Extend** needs an amount in *Extend by* (e.g. `10k`): that limit grows by it and the run goes on to its next step; it asks again if it goes over again. Your choice is a step of the run (*over-budget · extend → approve*); the run's Cost shows the new limit (*13,298 tokens of 22k*). No gate file: it stops, as before. A skill over its own budget still fails, and its caller sees why.
- **Sample (T23):** follow-up's budget was 12k on purpose (brief alone uses 10k–36k), so every run paused at over-budget. Raised to 40k once T23 had passed (owner, 2026-10-22, step 16a). The budget is checked after each step, never in the middle of one, so a run can go past it by a whole step before it pauses.
- **ask_agent:** HQ's tool server's second tool (agent, question). The hook allows it for an agent on the asker's `agents` list and stamps it like `run_skill`; the asked agent's `started_by` must list the asker (C3). Claude Code's own Agent tool is denied, pointing to `ask_agent`. The access card lists who it can ask.
- **The first ask in a session** waits at `first-ask` in the asker's domain's Ready for you (*financial-adviser asks careatc-assistant · first-ask*): who asks, who it asks, the question; **No · OK**, optional comment. The tool answers at once ("waits at first-ask … ask again once they OK it"), so a session never hangs on you. **OK** lets that session ask agents on its list for the rest of the session without asking you; nothing is asked until the agent asks again. **No** means no asking in that session. The choice is recorded in the asker's domain's History (*You chose OK: financial-adviser may ask careatc-assistant this session*).
- **An ask** runs the asked agent once, headless, in its own domain's folder with only its card's tools (like a workflow agent step), within its own token budget (over it: the answer is held back and the asker is told why). It shows in Running while it works and is recorded in the asked agent's domain's History as *financial-adviser asked: …*, with the answer and the cost. It may run **its own skills** through `run_skill` (23b slice 21): the hook allows and stamps them like a session's, each recorded as started by the asked agent, and a review still waits in Ready for you; it saves or logs only when the question passes on your own words asking for it. Claude Code's MCP tool timeout is 11 minutes for every agent HQ starts (an ask may run 10), and the same ask repeated while it runs gets the first one's answer, so the work happens once. History's What filter has Ask and Decision.
- **Not yet:** asks from a workflow step (agent steps have no HQ tools), chains (the asked agent can't ask on), and the asker's `asks` limit (a chat you start has no HQ budget).
- **Sample (T22):** financial-adviser lists `careatc/careatc-assistant`; careatc-assistant's `started_by` lists `gauchat-finances/financial-adviser`.

**Stops in v1** (owner, 2026-10-21; step 15a).
- **A workflow step that fails never ends the run** (General › Failures: needs a human): refused (a failed check, a missing `run.py`, inputs that don't fit), an outcome with no path, more than its `loops`, Claude Code not answering, an HQ error. The run waits in **Ready for you** with a red row (*follow-up · Dana · send*); the step gets a cross in Steps.
- **Its page is the Stopped type:** Steps · **What went wrong** (HQ's plain reason) · Context (from, started by, waiting since, run); above the buttons, **Send back to** (Step: a Choice of the step that stopped, the default, and each earlier one back to the start) and a **Comment** (optional for the step that stopped, needed for an earlier one); **Stop run · Try again**, Try again on the right and primary.
- **Try again** runs the picked step again with your comment as its `comment` input (an agent step gets it in its input too), then the run follows its paths as normal; later steps' outputs are replaced as they re-run. It doesn't count against `loops`. **Stop run** ends it stopped, with the reason and your comment. Either choice is a step of the run (*you · try again → send*), recorded as a child run like a gate decision.
- **Still just ends:** your own Stop, and Stop at over-budget. A skill run on its own (Run, or an agent's `run_skill`) that is refused stays refused: its caller sees why.

**Restarts in v1** (owner, 2026-10-21; step 15b). When HQ starts, every run in the current-runs table picks up where it was (Runner › After a restart):
- **Waiting stays waiting, as it was:** at a gate step, at over-budget, on a Stopped page, at first-ask, or a skill run at an action gate (it saved what it will do, so nothing is redone: the draft you saw is the one that goes). Same "waiting since". **Paused stays paused**; a run that was pausing holds before the step it was on.
- **A step that was working starts over** from its beginning (a skill run on its own too, under the same ID); the loop count isn't raised twice. **An agent step picks up its saved Claude Code session** (HQ saves its ID before it starts; `claude -p --resume`, told HQ was restarted); with nothing saved yet it starts over.
- **In the middle of an act:** before HQ does an act it marks the run *acting* (what, on which source, which case). A run that comes back with the mark isn't redone: it waits on a Stopped page, *"HQ was restarted while send was doing send on careatc/outbox (to Dana). It may already have happened, so HQ didn't do it again: look at careatc/outbox first. Try again does it again"*; Steps shows the step *cut off*. A skill run on its own gets the same page with no Send back to: Try again runs it from the start (an act asks at its gate again), Stop run ends it.
- **An ask being answered** is recorded as stopped: the session that asked has lost its answer, so it asks again. A run already written down just before the stop only leaves the table.
- **Test only:** HQ started with `HQ_TEST_SLOW_ACT=20` (the `hq-slow-act` launch entry) makes each act take 20 s, so T20 can restart it mid-act.

**Starting with the PC in v1** (owner, 2026-10-21; step 15c). `python -m hq.startup` puts a small launcher, `HQ.vbs`, in the Windows Startup folder (written on the PC, never in git); when you sign in it runs `pythonw -m hq` in HQ's folder with no window, and HQ's output goes to `data/hq.log`. `python -m hq.startup remove` takes it out. A second start while HQ is running does nothing ("HQ is already running"), so the launcher and a hand start never clash. To stop the hidden HQ (e.g. to start a test copy): end `pythonw.exe` in Task Manager. The PC must be signed in for HQ to run. **Nothing HQ runs in the background opens a window** (owner, 2026-10-22): agent steps, model and script skills, asks and the connector check all start with no window; only New session and reopening a session open a terminal.

**Waiting on other runs in v1** (owner, 2026-10-22; step 16a). Runner › Waiting on other runs (`after`), built:
- **start_workflow:** HQ's tool server's third tool (workflow, its inputs, `after`: run numbers, `list`: the to-do list's name). The hook allows it for a workflow on the agent's `workflows` list and stamps it like `run_skill`; the workflow's `started_by` must list the agent (C3, now checked from the agent's `workflows` list too); a workflow with a failed check is refused. The access card lists the workflows it can start and their inputs. It answers at once with the run number, so the agent can chain the next run on it. **Sample:** careatc-assistant has `workflows: [follow-up]`, and follow-up's `started_by` lists it.
- **after** names runs that exist, so no circle can be made. Refused when set: a number that isn't a run, or a run that was stopped or refused ("it will never reach end"). A run whose blockers are all done starts at once. **Done** = written down as done and not refused (a follow-up you answered No at approve also reached `end`).
- **blocked:** the run sits in the current-runs table, not started. One watcher looks every second: when every run it's after is done it starts by itself; when one of them is stopped it is stopped too, recorded as *stopped: run #235 it was waiting on (follow-up · Dana) was stopped, so it can't start*, and so on down the chain. It survives a restart (the watcher picks it up). Its page is the Run type: Status *Blocked: waits for #235 follow-up · Dana to reach its end, then starts by itself*; Context adds After and To-do; **Pause** (it won't start until Resume) · **Stop** (it never starts, nor anything after it).
- **The to-do list:** the first `after` makes one, headed by the run it waits on and named by `list` (else that run's title); later runs join their blocker's list. A run named with `list` and no `after` joins the list of that name that's still going, else starts one. Each run keeps its list in the record.
- **A to-do list is a group, not an order** (owner, 2026-10-22, step 16b): its runs run side by side; `after` adds order only where it matters. **The agent decides when to group**, so you needn't say it: the tool tells it that when one request starts more than one run (a project, a batch: "do this, this and this") they all go on one list named after the request (*Onboarding project*), and a single run needs no list. From a session, that's how runs are grouped (a session isn't a run, so it can't be their parent); a workflow's fan-out is grouped under its run instead.
- **In Running:** a list is a subsection with a go arrow (canvas: Running), its runs numbered in order: *1 · follow-up · Dana · over-budget · waits for you*, *2 · follow-up · Sam · after 1* (lock icon). On a list, a run waiting on you also shows (it's in Ready for you too). On Home, a one-domain list is a subsection inside its domain's; lists that cross domains all go under **To-do**, each one step further in. Open subsections stay open when the page reloads.
- **To-do list page** (`/todo/<first run>`): Status (*1 of 2 done · 1 running*) · The list (done ones ticked; stopped ones have left it, History keeps them); **Pause** (running runs hold after their step, blocked ones don't start) · **Stop** (every run on it ends now; blocked ones never start).
- **To try it without a session:** a signed call to `/mcp` as careatc-assistant (`hq.mcp.sign`).

**One run starting many in v1** (owner, 2026-10-22; step 16b). Workflow › One step can start many runs, built:
- **A step says what it starts:** `starts: [follow-up]` on an agent step. Only that step gets HQ's start_workflow tool (and no other HQ tool); its agent is told to start the runs as the step asks, e.g. one per item. Checks: only an agent step can start runs, each workflow it names exists (C1) and is on the agent's `workflows` list (C3), whose `started_by` lists the agent (C3, as in 16a).
- **Child of the run:** HQ knows the call comes from that step by its saved Claude Code session, so each run it starts is recorded with that workflow run as its parent, and a call for a workflow the step doesn't start is refused. Each child is its own run, with its own budget (not counted in the parent's).
- **Where they show** (owner, 2026-10-22): unlike a step's own skill, agent and gate runs, a fan-out's runs outlive the step, so they show in **Running** and **History** as their own rows (Started by the agent). Their page's Context says *Part of run #278*; the parent's page has **Runs it started** (going ones as in Running, finished ones ticked).
- **Sample (T24):** CareATC `follow-up-all` (people, topic): one step, **split** (careatc-assistant, `starts: [follow-up]`), which starts one follow-up per person.

**Part skills in v1** (owner, 2026-10-22; step 17a). Made by hand in Claude Code (v1 › Bootstrap); remade through HQ in step 19.
- **HQ's parts:** `part-manager` (agent, sessions with you only), `check-parts` and `add-part` (script skills, started only by part-manager), the source `hq/definitions` and the action gate `part-check`. `change-part` and `remove-part` came in 17b (below).
- **A draft** is plain text, one block per file, each headed `=== <domain>/<path in its folder>`: every file the change touches, whole (a new skill's SKILL.md, its line in `domain.md`, the agent that lists it). Only definition files: `domain.md`, `about.md`, `.claude/agents/<name>.md`, `.claude/skills/<name>/SKILL.md` or `run.py`, `sources/`, `workflows/`, `gates/<name>.md`; never `data/` or HQ's settings. A domain not in `domains.yaml` is new: its draft holds its `domain.md`, it goes in `domains/<name>`, and HQ adds its folders and its line in `domains.yaml` when it's written (T1).
- **check-parts** runs C0–C18 on a copy of every domain's definition files with the draft applied, and lists only what the draft would newly break. Nothing is written.
- **add-part** needs at least one new file, checks the draft the same way (any failure goes back to part-manager, nothing is asked), then hands it to HQ as the act `add` on `hq/definitions`. **One draft, one OK:** the run waits at **part-check** in HQ's Ready for you (*add-part · Add domain fitness · part-check*). Its Decision page shows Change · **Files** (Library › change block: a new file whole in green, a changed one as what changes against now) · Checks; **No · OK**. On OK, HQ writes every file at once (the one act with no row: Runner); No writes nothing. From step 18a a small change waits at `small-change` instead; from 18b big ones go through `part-rollout`, and part-check stays only as the act's action gate (C6).
- **`hq/definitions`** (`where: { definitions: every domain }`, trusted, history git): read gives part-manager every domain's files outside `data/` (Read, Grep, Glob; a search over a folder holding any `data/` is refused: search a narrower one). Writing a definition directly stays denied for every agent. The source page has no Open: definitions change only through part-manager.
- **No one reads a domain's `data/` except through a source on their data line** (also tightened for every agent's own folder).
- **The hook leaves plain Claude Code alone before reading anything,** so building HQ in its own folder (which now has an agent, so it gets the hook and `.mcp.json`) never trips over it.
- **A script skill runs isolated** (`python -I`); HQ's own part skills add HQ's folder and the user's packages to their path to use `hq.drafts`.
- **Changing and removing (step 17b).** `change-part` takes a draft of files that already exist (nothing new, nothing removed, and something must change); its Decision page shows only the changed lines. `remove-part` takes a draft with remove blocks, a line with nothing under it: `=== remove careatc/.claude/skills/summarize-email` (a skill: its SKILL.md and run.py), `=== remove careatc/workflows/follow-up.md` (one file) or `=== remove fitness` (a whole domain; HQ itself can't be removed). Each failing C1 in check-parts is a file that still names the part (U18 ③); part-manager takes it out of each in the same draft, so one OK removes the part and fixes every reference. The Decision page shows removed files whole in red, a whole domain as the list of its files. **Nothing is left behind** (owner, 2026-10-22): removing a domain takes everything HQ made in its folder (definition files, HQ's settings, what Python built, its `data/`), its line in `domains.yaml`, every folder that's then empty, and the folder itself once nothing is left. Removing a local source also deletes its data file or folder. **Data goes only where you've seen it:** the Decision page lists it by name and size, never its content, in a red callout (*This also deletes fitness's data: data/workouts.json (3 KB, 42 rows). Data isn't in git, so it can't be brought back. To keep it, choose No and move it first*); one OK, no second gate, since data kept for a part that's gone would be a ghost. Files HQ didn't make (a code repo's `src/`, `.git/`, a README) stay, listed on the page as *not HQ's, kept*, and keep their folder. Past runs stay in History. When only a part is removed, the folders every domain has stay. `hq/definitions` has the acts add · change · remove, all waiting at part-check.
- **run_skill also takes `name` for `skill`:** part-manager called it that way first in both of the owner's sessions; the hook now passes it on as `skill`.

**Small changes in v1** (owner, 2026-10-22; step 18a). Principles › Changing parts, built:
- **Every change is checked first, small ones too** (owner, 2026-10-22): change-part runs C0–C18 on the draft before anything else, so a small change that would break something never reaches you; it goes back to part-manager with the reasons (*C4 · careatc-assistant lists source gauchat-finances/transactions, but transactions's used_by doesn't list careatc-assistant*). Small and safe: `small-change`. Small but it would break something: back to part-manager. Big: the tester too (18b).
- **HQ decides small or big, not part-manager:** a change is small only when it changes existing files' `title`, `icon`, `purpose`, `belongs_here`, `not_here`, `description`, `personality`, `model` or `budget`, or the text under the front matter (an About page, an agent's or skill's instructions). Anything else is big: a new or removed file, a script skill's `run.py`, or any other field (data line, skills, agents, workflows, `started_by`, inputs, `pre_approved`, steps, paths, choices, `used_by`, levels…). The Checks line on the page says which: *Small: it only changes careatc-assistant's personality* or *Big: it changes careatc-assistant's pre-approvals*.
- **small-change** (rule gate, HQ's `gates/`): change-part's act waits there when the change is small (*change-part · Make careatc-assistant's wording shorter · small-change*). The page is part-check's (Change · Files, only the changed lines · Checks); **No · Change · OK**. OK writes it; Change needs a comment; No and Change write nothing.
- **Your choice reaches the session:** a run an agent starts in a session keeps that session's ID; with the next message you type in that session, the hook (Claude Code's UserPromptSubmit) tells the agent what you chose at its run's gate and your comment, once (*Run #354 (change-part: Make careatc-assistant's wording shorter): the person chose Change at small-change, so nothing was written; make the change they ask and send it again. Their comment: "…"*). So after Change you just say "done" or "go on" in the session, and part-manager sends the fixed draft. Works for every agent's gated runs, not only part-manager's.
- **Change goes back on its own** (owner, 2026-10-22, step 18b: going back to the terminal to say "go on" was clunky). Change at small-change puts the run back in **Running** (*change-part · Make careatc-assistant's wording shorter · revising*; its page: *Making your change: Keep that it checks facts first…*). HQ runs part-manager once in the background, not in your session, with the draft and your comment; its new draft is checked again and comes back to small-change with the new lines. It must stay small and pass every check: part-manager gets two tries, then the run ends not done saying why. Your session hears only the end (OK, No, or that it couldn't be made), so it never redoes the change itself. Each try is recorded as a child of the run (*part-manager · Kept the shorter wording but made it say plainly that it checks the job facts first*, 5k tokens). **Your changes** (owner, 2026-10-22: it was hard to tell your comment had arrived): the run's page, at small-change, while revising and once done, lists each Change you chose and what part-manager said it did, whole (*1 · You: Make the personality line one short sentence · part-manager: Shortened careatc-assistant's personality line to one short sentence*); while it works, your latest comment shows with *working on it…*. If it read you wrong, your next Change can say so.
- **From 18b,** change-part refuses a big change: *this change is big (it changes careatc-assistant's pre-approvals), so it goes through part-rollout, not change-part*.

**part-rollout in v1** (owner, 2026-10-22; step 18b, split into b1 part-rollout without the tester · b2 the tester).
- **Files (HQ):** the workflow `part-rollout` (request): **propose** (part-manager; outputs change, draft, test-plan) → **check** (check-parts; pass or fail) → **review** (step gate `rollout-review`) → **apply** (script skill `apply-part`). A failed check goes back to propose with the check results; Change at review goes back to propose with your comment; No ends it. From b2 a **test** step (the tester) sits between check and review.
- **apply-part, not part-manager** (owner, 2026-10-22): writing a reviewed draft needs no judgment, so the last step is a script skill: it checks the draft once more, picks the act from it (remove if it removes anything, add if it adds anything, else change) and hands it to HQ; `rollout-review` covers `hq/definitions: add, change, remove`, so it isn't asked again. **add-part and remove-part are gone** (owner, 2026-10-22): anything new or removed is big, so only part-rollout adds or removes. HQ's part skills are now check-parts, change-part (small changes only) and apply-part.
- **In a session,** part-manager sends a small change with change-part and starts part-rollout (start_workflow) for a big one, with one input, request: everything agreed, in full, so propose can draft it alone. It shows in Running (*part-rollout · Add an agent budget-coach to Gauchat … · propose*) and waits in Ready for you at review.
- **propose** is part-manager once, headless, reading every domain's definition files (its card's read on `hq/definitions` now gives an agent step Read, Grep and Glob). It writes the draft (every file whole: the part, its line in domain.md, the other side of each link) and a test plan, one line each (*must read gauchat-finances/transactions · must be refused careatc/outbox · asked 'am I on budget this month?', answers…*). Sample: budget-coach, 35k tokens; after a Change, 26k.
- **The review page** (Decision type): Steps · Context · Change · Draft (as files: new whole in green, changed as what changes) · Check-results · Test-plan, one line each; **No · Change · OK** (*OK goes on to apply · Change sends it back to propose, with your comment · No ends the run*).
- **Big or small, plain to see** (owner, 2026-10-22): every definition change's page starts with **Size** (*Size: big · Big change: it adds gauchat-finances/.claude/agents/budget-coach.md. It goes through part-rollout: checked, then your review here* or *Size: small · Small change: only careatc-assistant's personality changes. It's checked; small changes need no tester*); the line under its title says *big change* or *small change*, and its Ready for you row ends in *big* (small-change already says it).
- **Your changes on part-rollout** too: each time it went back to propose (your Change at review, or a failed check) and what part-manager said it did then.
- **A skill step can end other than done:** the first word of its result's `## Outcome` section is its outcome (check-parts: pass or fail).
- **C9 with loops:** a step may take an output of a step on a loop back to it (propose takes check-results), empty on the first pass like comment.
- **Two new checks** (found when a draft added an agent no domain.md listed and still passed): **C2** fails a definition file that its domain.md doesn't list (*.claude/agents/budget-coach.md is there, but domain.md's agents doesn't list budget-coach, so HQ can't see it*); **C0** fails a data line that isn't `domain/source: [levels]` lines.

**The draft is written once** (owner, 2026-10-23; step 18c). part-rollout starts at **check** with the draft part-manager wrote in your session (it already has the context; a second, headless part-manager drafting again cost 40–70k on every run). Its inputs: request, change and draft (the last two optional). **propose** only fixes: a failed check, a failed test or your comment; started from HQ (Workflows › part-rollout › Start) with only a request, check finds *No draft yet* and propose writes it, as before. check-parts' outcome is fail, not a refusal, for no draft or a draft it can't read. Sample: removing new-quest with the session's draft, 17k tokens in all (tester 7k, HQ's tests 10k; before: 64–134k).

**A session is that agent and nothing more** (owner, 2026-10-23). A session HQ opens (New session, or reopening one) gets only what the agent's card gives, built the same way as its workflow steps: the file tools for the sources it may read (Write, Edit for ones it writes), a connector's tools only those its levels give, and of HQ's tools only run_skill (if it has skills), ask_agent (if it has agents) and start_workflow (if it has workflows). None of Claude Code's other tools, MCP servers, skills or plugins. For general Claude Code power, use Claude Code itself, outside HQ. **What an agent needs and can't do is a change to its card, through part-manager.** Measured on part-manager, one line: about 45k of context per step before, 7k after (it sees Glob, Grep, Read, run_skill, start_workflow), the same as its propose step; each back-and-forth then adds one step.

**Every agent gets its personality** (owner, 2026-10-23, step 20c: Gauchat's lawyer said nothing told it to sound like Saul Goodman). An agent's `personality` is in its file's front matter, which Claude Code doesn't hand the agent; only the text under it is its instructions. So no agent ever saw its personality (careatc-assistant's warmer one from 17b included). Now the note every agent gets when its session starts (the hook's SessionStart, before its access card; sessions, steps, asks and tests alike) begins *Your personality, as lawyer: … Speak and act this way throughout.*

**Nor your claude.ai connectors** (owner, 2026-10-23, step 20b: a lawyer session said it could see Gmail and Claude Docs). Claude Code loads the connectors of your claude.ai account even with `--strict-mcp-config`, so every agent HQ starts (sessions, steps, asks, revisions, model skills) gets `ENABLE_CLAUDEAI_MCP_SERVERS=false` (`access.agent_env`), unless its card reaches a source behind one of them (financial-adviser reads `inbox` through claude.ai Gmail; its other tools stay denied by `--disallowedTools`). Checked with `claude mcp list` in Gauchat Finances' folder: with it, only `hq` is left. Claude Code's own built-in tools that `--tools` can't remove (e.g. EndConversation) stay.

**Agents don't get HQ's CLAUDE.md** (owner, 2026-10-23): it's the build rules for whoever builds HQ, not for an agent working in HQ's folder. Every agent HQ starts (a session, a workflow step, an ask, a test, a small-change revision) gets Claude Code's `claudeMdExcludes` naming HQ's own CLAUDE.md (`data/agent-settings.json`, this PC's paths, outside git); a code domain's own CLAUDE.md still reaches its agents. Small saving (about 600 tokens a reply); most of what a session resends each reply (~37k, mostly cache reads) is Claude Code's own instructions and tools.

**Where to start a big change** (2026-10-23, from session 508 and runs #501/#511): a part-manager session (opus) that talks a change through costs about 235k tokens before it starts part-rollout, 212k of them cache reads of the same context each reply (about 23k new); the run after it, with its draft, 17k. Started from HQ with a clear request, there's no session: propose writes the draft (about 46k) and the run costs about 63k in all. So HQ's Start is cheaper when you know exactly what you want; a session is worth it when it needs talking through.

**The tester and HQ's tests in v1** (step 18b2, owner 2026-10-22; reshaped in 18c, owner 2026-10-23: *the agent comes up with the tests, HQ itself runs them*). part-rollout: check → **write-tests** (tester) → **run-tests** (HQ) → review → apply; propose when something needs fixing. run-tests: pass → review, fail → propose, bad → write-tests.
- **Why** (from the token stats, 2026-10-23): in 18b the tester ran its own tries and graded them; all five test failures so far were the plan or a gap in the tool, never the draft, and each cost a full re-propose (40–70k) plus another test. An AI reading HQ's own yes/no answers adds tokens, not proof.
- **tester** (HQ agent, sonnet, reads `hq/definitions`, started only by write-tests) writes the tests from **the request** first (what you asked for), then the draft (names and files); it never runs them, and the proposer never writes its own tests. At most 8 tests, at most two asks.
- **A test** is three lines: what a person reads, what HQ runs, what a failure means (owner, 2026-10-23: readable by HQ and by the person):
  ```
  1. must be refused skill new-quest
     run: reach sundance/sundance-dev · skill new-quest · refused
     if it fails: sundance-dev can still start new-quest; it wasn't taken out of its skills list
  ```
  What HQ runs: `reach <agent> · <source>: <level> · allowed|refused` and `reach <agent> · skill|agent|workflow <name> · allowed|refused` (HQ's permission check, no AI; a source behind a connector from the agent's data line); `missing <domain/name>` (the part is gone); `ask <agent> · "<what to say>" · expect …` (the agent once, headless; HQ checks `reads`, `doesn't read`, `refused`, `no writes`, `writes`, `answer has "…"`, `answer lacks "…"`: what it did, not how well it said it); `skill <domain/skill> · {inputs} · expect done|turned down|refused`.
- **run-tests** (HQ script skill, `timeout: 900`): one scratch copy of HQ's folder (code, every domain's definitions and data; not .git nor HQ's own data/) with the draft applied by the copy's own code, which writes the copy's own permission hooks; every test runs there; the copy is deleted. An agent in a test has its card's file tools only (no skills, asks, workflows or connectors); writes land in the copy; acts are never done (`HQ_TRIAL`); nothing reaches the real HQ, its record or a connector. Sample: five tests on removing new-quest, 13 s, 10k tokens (one ask).
- **Only what failed goes back** (owner, 2026-10-23): part-manager gets the failed tests, what HQ saw and what each failure means, then *Every other test passed (4)*; a test HQ can't read goes back to the tester (test-problems), who fixes only that and never weakens a test because the draft failed it.
- **The review page** shows **Test-results**: every test with ✓ or ✗ and what HQ saw, and under an ask the agent's answer in full, so you judge the tone; a failed run shows in Your changes (*2 · Tests: ✗ 5. …, Every other test passed (4)* then what part-manager changed).
- **A skill may run longer than 30 s** when its file says so (`timeout:`, at most 1800).

**Toolkits in v1** (owner, 2026-10-23; step 20, split into 20a make a toolkit · 20b turn it on and use it as is · 20c a version made more specific · 20d change a base · 20e turn off and remove).
- **Built and checked by hand, not through part-rollout** (owner, 2026-10-23): part-rollout is for the owner to use once v1 is done. The sample toolkits are written directly as files, like the other sample data, and each sub-step is checked in HQ's pages.
- **Where:** HQ's own folder, `toolkits/<name>/` (decisions' `hq/toolkits/` means HQ's folder, not the `hq/` code folder): `toolkit.md` (`name`, `purpose`, and its `agents` and `skills`, listed the way domain.md lists a domain's) and one file per base, `toolkits/<name>/<part>.md`, with `toolkit:` instead of `domain:`. Code: `hq/toolkits.py`.
- **Sample (20a):** `legal`: the agent `lawyer` (sonnet; no data, works from what it's told and asks for more; can start `review-contract`) and the model skill `review-contract` (input `contract`, long text; a short review handed back).
- **Pages (20a):** Home › **Toolkits** (puzzle piece, one row per toolkit) opens the Toolkit page: What it is · Parts (each base, *lawyer · base*, opening its base page) · Used by (the domains whose domain.md lists it; none: *No domain has it on yet*) · Context. A **base page** (`/toolkit/legal/lawyer`) shows only What it is · Can start (agents) or What it takes · Output (skills) · Data (*None of its own…*): no runs, no buttons.
- **Checks (20a):** a toolkit's failures show in HQ's Ready for you (toolkits are kept in HQ's files), named `legal/lawyer`: C0 (can't be read), C1 (toolkit.md lists a base with no file), C2 (a base file toolkit.md doesn't list; `name` or `toolkit` doesn't match), C13 (a base skill's input kinds) and **C14** (*legal/lawyer lists source gauchat-finances/budget, but a base has no data of its own; a domain adds its sources to its version*; also started_by, pre_approved, gates, workflows, and skills or agents from outside its toolkit).
- **Turning it on (20b):** the domain's domain.md lists the toolkit in `toolkits` and each part's name in `agents` or `skills`, like its own; its version of each part is `<domain>/toolkits/<toolkit>/<part>.md` (as is: just `from: legal/lawyer` and `domain:`). Sample: `legal` on in Gauchat Finances and CareATC, as is.
- **HQ builds base + version** (no AI) into `.claude/agents/<name>.md` or `.claude/skills/<name>/SKILL.md`, with a first line *Built by HQ from the legal toolkit's lawyer and this domain's toolkits/legal/lawyer.md. Don't edit it: change those.* and `from: legal/lawyer`. It's built on every round of checks, so before anything runs (C17); after that it's an ordinary agent or skill for sessions, runs, permissions, History and the tests. **Built files are kept in git** (a checkout has them, so Claude Code sees them without HQ running; changed from the proposal). A version whose base or itself fails a check isn't built (its old built file stays); a file there that HQ didn't build is never overwritten (C2).
- **Building:** the base's description, steps, outputs and instructions are kept; the version's personality and instructions come after the base's; its sources, skills, agents and workflows are added to the base's; its model and budget replace the base's; `started_by` is the version's, `[human]` if left out. A toolkit skill may also be started by its own toolkit's agents whose base lists it (so the lawyer can run review-contract, C3). The base's own skills and agents are named as the domain names its versions.
- **C15** (*legal is on in careatc, but careatc has no version of review-contract*; *lawyer says from: legal/lawyer, but careatc's domain.md doesn't turn on legal*; a toolkit that doesn't exist; a `from` that doesn't match its file). A version file domain.md doesn't list fails C2.
- **HQ has no versions in v1:** HQ's own folder holds the toolkits themselves, so `toolkits/` there is never read as versions.
- **Pages (20b):** a domain page's **Toolkits** section (between Workflows and Data) lists the toolkits it turned on (none: *No toolkits turned on*); each opens the domain's Toolkit page: What it is · Parts (*lawyer · as is* or *made more specific*, opening this domain's Agent or Skill page) · Context. A version's Agent or Skill page is the full page, its What it is starting with a link block *From the legal toolkit: lawyer* to the base page. Home's Toolkit page › Used by: *Gauchat Finances · lawyer, review-contract, as is*. Sample runs: review-contract on a lease in Gauchat Finances (#556) and on an employment agreement in CareATC (#557), each only in its own History.
- **A version made more specific (20c):** Gauchat Finances' `toolkits/legal/lawyer.md` adds a Saul Goodman personality (after the base's, joined with `;`), opus instead of sonnet, `gauchat-finances/budget: [read]` (budget's `used_by` lists lawyer, C4) and the skill `add-transaction` on top of review-contract (its `started_by` lists lawyer, C3), plus two lines of instructions after the base's. CareATC's lawyer is unchanged (sonnet, no data, only review-contract). HQ's permission check: Gauchat's lawyer may read budget and start add-transaction; CareATC's may do neither.
- **C16, a version adds, never rewrites:** a version may set `name`, `personality`, `model`, `budget`, `data`, `skills`, `agents`, `workflows` (agents), `inputs` (skills), `started_by`, `pre_approved` and instructions; any other field the base already has (its `description`, `steps`, `outputs`) fails (*review-contract sets description, but a version may replace only the model and budget; it keeps the base's description*). An input set to nothing is dropped (*review-contract drops the base's input contract; a version can only add to review-contract's inputs*); changing an input's kind, check or unit, or making it optional, fails too; new inputs, options and defaults are fine. **A version's skills and agents lists only add**, so it can't drop a base skill: that half of T31 can't happen by design. A version that fails C16, or whose base fails a check (C14), isn't built: its last built file stays as it was (T31: with legal/lawyer listing a source, a change to its text reached neither domain).
- **Changing a base (20d), without part-rollout** (owner, 2026-10-23): HQ keeps each base as you last OK'd it, in its own `data/toolkit-bases/<toolkit>/<part>.md` (not in git; on first start today's bases count as OK'd), and builds every domain's version from that copy. So editing `toolkits/legal/lawyer.md` reaches no domain: HQ's Ready for you shows *legal/lawyer base changed · review*. Its page: **Change** (the base, last OK'd → now) · **the base itself** (if it fails C14) · one section per domain that has the toolkit on: its checks (what would newly fail), HQ's reach tests from each of its versions of the toolkit's agents (no AI: may start each skill on its list, may read or write each source on its data line, is refused another domain's source) and what changes in its built files · **No · OK**. It's worked out each time the page opens, in a scratch copy of every domain's definition files where only this base is taken as OK'd. **OK** only when every domain passes: this base becomes the OK'd one and every domain's version is rebuilt with it in one round (all together). **No**: the base file goes back to what you last OK'd. If any domain fails, there's no OK (*Something would fail, so nothing can change yet: fix the base or that domain's version*) and nothing changes. Each choice is recorded in HQ's History as a decision (*legal/review-contract base change: No*). A domain's own version still changes at once (it isn't a base). Sample: *Neutral and precise* → *Precise* on the lawyer base passes in both domains; a review-contract base input `role` (text) failed C16 in CareATC only, whose version had added `role` as pick-one, and No put the base back.
- **Turning off and removing (20e), from buttons with a review first** (owner, 2026-10-23): a domain's Toolkit page has **Turn off**; Home's Toolkit page has **Remove** only once no domain has it on (Context: *Removed: here, once no domain has it on*). Each opens a review page (no AI), and nothing changes until OK: **Still uses it** (a workflow step done by one of its parts, an agent or skill that lists one, in any domain; for Remove, each domain that has it on): while anything's there, there's no OK and the toolkit stays (*Gauchat Finances › workflow lease-check: its step review is done by lawyer. Change that first…*) · **What goes** (the domain's versions and built files; for Remove, `toolkits/<name>/` and HQ's OK'd copies of its bases) · **HQ also changes** (the toolkit, agents and skills lines in domain.md, and the other side of each link: a source's used_by, a skill's started_by, as changed lines) · **Checks after** (worked out in a scratch copy; any failure means no OK) · **No · OK**. OK does it all at once and leaves no empty folder; past runs stay in History; each choice is recorded in the domain's History (Remove: HQ's). Sample: Gauchat Finances has the workflow `lease-check` (one step, done by its lawyer; the lawyer's version adds it to started_by), so legal can't be turned off there; CareATC's turn-off passes every check.
- **A pressed button shows it's working** (owner, 2026-10-23, 20e: Turn off took a few seconds and only the browser tab spun, so it could be pressed 20 times): every button on every page now spins its icon once pressed, and no button on the page takes another click until the next page is there (Run included; it no longer says *Sent* for a moment). Back to a kept page makes them work again. **lease-check** was removed again (owner) so legal can be turned off in Gauchat Finances too.

**Moving a domain in v1** (owner, 2026-10-23; step 21, T25). Why: a domain shouldn't have to live inside HQ's repo (Sundance's game code in its own repo; real domains from step 23 in their own folders). Move the folder, change its one line in `domains.yaml` (a full path like `sundance: C:/Users/Logan/Documents/Sundance` is fine), nothing else:
- **Already path-free:** HQ looks up each domain's folder in `domains.yaml` on every page and at every run step; a source's `where` is relative to its domain; the record stores domain names; the folder's `.claude/settings.local.json` and `.mcp.json` point at HQ, not at the folder, so they move with it and still work.
- **Old sessions reopen:** Claude Code files a session under the folder it was started in (`~/.claude/projects/<folder>/`) and resumes only those of the folder it runs in. So HQ finds a session's file by its ID wherever it is (its name still shows) and, when you reopen it (or a workflow step resumes after a restart), copies it under the new folder first. The old copy stays.
- **A wrong line shows:** C1 fails with where it looked, e.g. *domains.yaml says sundance is at C:/Users/Logan/Documents/Sundance, but there's no domain.md there*; the whole domain is blocked until it's fixed. No new check.
- **Move a domain only while nothing in it runs.** No guard for it in v1.
- The first New session in a new folder gets Claude Code's one-time *trust this folder?*; say yes. Runs in the background don't ask.

**All v1 tests together** (owner, 2026-10-23; step 22, split into 22a the tests HQ runs without AI · 22b the tests that need AI, then the full run). *One run* is one sitting, top to bottom, in your real HQ, so every result shows where you'd look (Ready for you, Running, History, the detail page). Built and checked by hand, not through part-rollout.
- **Throwaway domains** (removed after 22b; each run makes them again): Testbed and Testbed B (its other side, for crossing domains), plus a sample connector `testbed-mail`. Their parts live in `hq/testbed/`; each run copies them into `domains/` and adds their two lines to `domains.yaml` (T1), replacing what an earlier run left. Sample data only; git ignores them. Their past runs stay in History. Removed after 22b's full run.
- **The run:** `python -m hq.v1tests` (`--look` stops where a test waits for you, so you can look at it in HQ; Enter goes on). It prints each test with ✓ or ✗, what HQ saw and the page to open. It does what you'd click, and plays an agent the way Claude Code would: HQ's permission hook, then HQ's tool server. So it uses no AI. T6 and T20 restart HQ; it's left running hidden.
- **No AI (22a, 24 tests; passed):** T1, T2, T4–T9, T11–T14, T18–T21, T25–T28, T30–T33. T7 checks the permission only; the read through a real connector was step 11's (Gmail). T28 is without the tester, as at 20a.
- **Need AI (22b, 9 tests, once each, smallest model and budget that work):** T3, T10, T15, T16, T17, T22, T23, T24 (an agent step starting runs), T29. HQ runs five itself (`--ai`: T17, T22, T23, T24, T29, about 30k tokens; Testbed's parts for them are on haiku). The owner does four by hand in HQ, as they'd really be used: T3 a session, T15 a small change, T16 and T10 part-rollout adding and removing one agent. T29 asks each lawyer once through HQ's tester runner (a scratch copy, no draft) and runs review-contract once in each domain for History.
- **An agent sees each input as the form shows it** (owner, 2026-10-23; found in T3: helper couldn't log "buy eggs"). Its access card lists a pick-one's choices and an input's default, e.g. `category (pick-one: Housing, Groceries, …)`, `date (date, default today)`; HQ takes a choice in any case and keeps it as the skill spells it ("task" → Task); an input left out gets its default; a wrong choice is refused naming the choices (*pick one of: Idea, Task, Other*). For every skill and workflow, no skill file changes: the skill stays strict, HQ tells the agent the rule.
- **A reach test after a removal** (owner, 2026-10-23; found in T10, where part-rollout looped 3 times on a right draft, about 450k tokens): a part that's gone is refused everything, so `reach testbed/greeter · testbed/notes: read · refused` passes once greeter is removed; a skill's own reach can be tested too (`reach testbed/log-note · testbed/notes: write · allowed`, by its data line and skills list). The tester tests a removal with missing and reach only, no ask (an ask costs about 70k tokens, and a removal changes no behaviour).
- Adding a domain by copying its files (T1) also installs its permission hook, as HQ does when it adds one: without it a headless agent step's HQ tools are refused (found in T24, 2026-10-23).
- The sample `legal` toolkit is back from tag `step-20d` (on in Gauchat Finances and CareATC, Gauchat's Saul Goodman version), and on in Testbed, whose workflow `lawyer-flow` uses its lawyer (T33). Testbed's review-contract version says the base's input check again, so a base change that rewrites it fails C16 in Testbed only (T32's *if one fails, none change*).

**C6 at run time too.** The one `check_permission` hook (P6) sits before every tool call. An act pauses and opens its gate unless a step gate in the run covers it or the agent pre-approved it. An unlabeled connector tool counts as an act, so a new tool is gated before anyone labels it.

**No per-domain allow list.** An agent's data line already names every source it may see, in any domain; a domain it lists nothing from is invisible to it.

## Boundaries

### HQ and Claude Code
- **Claude Code is the engine.** It runs every agent and skill. Agents, skills, connectors (MCP), hooks and permissions are its files.
- **HQ is the window.** It shows every domain and part (how they connect, the Map: v2), and what's running or waiting, so no one has to read files. Views: Home and the domain pages, each part's page, each run's page, Ready for you, History (see Display).
- **HQ reads and controls, never edits.** Control means start, stop, pause, resume, decide a gate, or (v2) turn a schedule or event trigger on or off. One exception, with no judgment in it: HQ builds each toolkit version's real file (base + version) into its domain's `.claude/` folder, from definitions you already OK'd (Toolkit). A change to a definition goes through HQ's `part-manager`: small ones with your OK, big ones through `part-rollout` (Principles › Changing parts). `work-item` is for code.
- **Sessions are for agents.** A session is one Claude Code terminal session: start it in HQ (New session), reopen it from HQ (the agent's Sessions, a domain's History). Same permissions hook. A session started in plain Claude Code isn't seen by HQ (needs the HQ plugin: v2).
- **HQ adds only what Claude Code can't do:** workflows that wait for days and resume after a restart, event polling, and a gate inbox that outlives a session.
- **Where it runs:** on the owner's always-on PC. Phones reach the HQ web page over Tailscale (v2; v1 is desktop only).
- **GitHub is just a connector,** for domains that want it. HQ isn't built on it.

#### Each part in Claude Code
Agents and skills **are** Claude Code files, with HQ's fields added to the frontmatter: Claude Code reads what it knows, HQ reads the rest. One copy; open Claude Code in a domain's folder and its agents and skills are there. They live in the domain's `.claude/agents/` and `.claude/skills/`; gates, workflows and sources stay in HQ's own folders. A domain's toolkit versions are there too, as built files, so Claude Code sees them like any of the domain's agents and skills.

| HQ part | In Claude Code | What HQ adds |
|---|---|---|
| Agent | A subagent file (`.claude/agents/<name>.md`): instructions and personality in the body, `model` and tools in the frontmatter | Its lists (skills, agents, workflows, data, `started_by`, budget); the runner turns them into the tool list each run |
| Skill (model) | A `SKILL.md` (`.claude/skills/<name>/`), run as a short session with only the tools its data line allows | Inputs, checks, outputs, `started_by` |
| Skill (script) | Not Claude: the runner runs the script directly (fast, free); agents reach it as a tool | Same contract fields |
| Connector | An MCP server entry; Claude Code holds its one login | Each tool labeled read, write or act; HQ reads its health, never the login |
| Source | None; it decides which connector tools an agent gets (only those mapped to its levels) | All of it |
| Toolkit | None of its own: not a Claude Code plugin (a plugin can't be added to per domain). Bases are files in `hq/toolkits/`; each domain's version is built into that domain's `.claude/agents/` or `.claude/skills/` | The toolkit, its bases, each domain's version, and building base + version into one file (v2: import a Claude Code plugin as a toolkit; workflows in toolkits) |
| `check_permission` | One hook, run before every tool call | Levels, gates, pre-approvals; denials recorded |
| Access card | The allowed tool list, plus a short "what you can use" note in the agent's instructions | Built fresh from the files each run |
| start-workflow, ask-agent, run-skill | Tools from HQ's own MCP server | The runner behind them |
| Workflow, Gate, Trigger, Runner, Record | None | All of it |
| HQ from plain Claude Code | An HQ plugin: HQ's MCP server + the permission hook (maybe v2) | Same permissions and record, whichever way you come in |

### Runner
The always-on program on the HQ server that starts things, moves workflows from step to step, and keeps track.

#### Runs
A **run** is one start of something HQ drives: one skill call, one workflow from start to `end`, or an agent HQ starts (a worker step, or another agent's ask). Your own sessions are not runs; HQ only records that they started. Each run has an ID and a link to its parent run (a skill an agent called in a workflow step is a child of that step's run), so the record can trace a chain. A skill an agent runs in your session is a top-level run, started by that agent.

| State | Means | Example |
|---|---|---|
| **blocked** | Waiting for its `after` conditions | To-do item 2, waiting for item 1 to reach `end` |
| **queued** | Waiting for the subscription limit to reset | "Subscription limit reached; continues at 14:00" |
| **running** | A step is working | `draft-email` is writing |
| **waiting** | Waiting on a human: a gate, or a stop after a failure | The draft sits at `approve`; Drive needs a sign-in |
| **paused** | A human paused it | Sunday's weekly plan, paused |
| **done** | Reached `end` | The email was sent |
| **stopped** | A human ended it | You decided not to reply |

No "failed" end state: a failure goes to **waiting** (General › Failures).

#### Many at once
- **Runs are parallel.** Two emails → two `email-reply` runs side by side, each with its own state. A run never runs two of its own steps at once.
- **The Claude subscription's limit is the only cap.** When it's reached, the run (even mid-step) goes to **queued** with a note saying when the limit resets, and continues by itself where it left off once it does. New runs queue the same way. Not a failure, and it doesn't wait on a human.

#### Waiting on other runs (`after`)
A run can be started with `after:`, a list of conditions. It stays **blocked** until **all** are met, then starts by itself. This is how an ordered to-do list runs unattended.

```yaml
after:
  - run: 412          # wait until run 412 reaches end
  - run: 413          # several are fine; all must be done
# later types, not v1, same shape:
#  - delay: 1h        # an hour after the conditions above are met
#  - at: "21:00"      # not before 9 pm
```
```
1. Add the transactions source                running
2. Add the add-transaction skill   after 1    blocked
3. Add the budget page             after 2    blocked
4. Add the monthly report          after 2    blocked   ← 3 and 4 start together once 2 is done
```
- **v1 has one condition type, `run`.** New types (`delay`, `at`) are added without changing the shape.
- **Set by skills and agents** that start runs (the start-workflow tool takes `after`). Humans don't write it.
- **Done** = the run reached `end`. A Work Item reaches `end` only after review, so a chain of Work Items pauses at each review.
- **Across domains.** Run IDs are HQ-wide, so one to-do list can span domains. Whoever sets up the chain must be allowed to start each run (C3); only "done" passes between runs, never data.
- **A blocker that will never finish stops the chain.** If a run is stopped, every run waiting on it, and every run waiting on those, is stopped too and leaves the to-do list. The record keeps them.
- **No circles.** "A after B after A" is refused when set, with the reason.
- **The to-do list** is a view: each chain in order, what's running and what's next. Look only for now.

#### What's saved
After **every step finishes**: the step it's on, every step's outputs so far, human comments, loop count, budget used. Stored in the record's SQLite file, in a separate "current runs" table: the record is the history, this table is where everything is now.

#### After a restart
| The run was… | After restart |
|---|---|
| waiting, queued or paused | Unchanged (R5) |
| in the middle of a step | That step starts over from its beginning. If it was doing an **act**, it may already have happened: it goes to **waiting** and asks instead |
| an agent run (a worker step or an ask) | Picks up from its saved Claude Code session; only a reply cut off mid-way is lost. Your own terminal sessions are yours |

#### Schedules *(v2)*
On a timer, the runner fires every due `schedule` trigger, once per due time. If the server was off when one was due, it's **missed**: not fired later, just noted in the trigger's Status.

#### Human controls (U12, U17)
- **Pause:** the current step finishes, then the run holds.
- **Resume:** carries on from where it held.
- **Stop:** ends it now; the current step is cancelled; state `stopped`.
- **Send back to a step, with a comment:** that step runs again with the comment as its `comment` input, then the run follows its paths as normal. Later steps' outputs are replaced as they re-run. **Send-backs don't count against the loop limit**, which only stops agents bouncing work back and forth.

## Display
What people see and use (P10). Started from the old dashboard's look (the HQ design system, https://claude.ai/artifact/A3SMgTBteNhqsjTfbupLm3, left as it was). **The hand-off is this section plus the Design canvas** (https://claude.ai/artifact/Ua5mbQy7RSky1CtSC9na8J): this section says what and why, the canvas shows how it looks. The canvas's Library page holds every part, each on its own artboard; "Details: layers" has one filled example per detail type. The design system is not updated (owner, 2026-10-14): the builder makes the real parts straight from the canvas.

### Design brief
Every view is checked against these.

| | Owner's answer |
|---|---|
| Feel | Calm control room: quiet, neutral; color only when something needs you |
| Busyness | Depends on the page; lean to one line per thing, like the old HQ |
| First 5 seconds | Start something, and see what happened |
| Device | One layout for every screen; a phone is just a narrower viewport, never a separate design. **v1 is desktop only** (owner, 2026-10-14): get it running and useful on the PC first; the phone comes in v2 |

### Structure
- **Two kinds of page**, picked from the drop-down in the top bar:
  - **Home** (first in the list; HQ opens here): **only for viewing**, across all domains: **Talk to an agent** (one exception, owner 2026-10-25, step 23b 3b: see Sessions and run_skill in v1) · Ready for you · Running · Connectors · Toolkits (both belong to no domain). Settings: v2. Apart from Talk to an agent, nothing is started here and there is no History or Domains section (owner, 2026-10-14: keep History per domain for now, no all-domains view); things start and happen in the domains (things start from a domain's Agents, Skills and Workflows; History lives on domain pages; the top bar lists the domains).
  - **A domain page**, the same for every domain, HQ included: name and one line on top, then folding row sections: Ready for you · Running · Agents · Skills · Workflows · Toolkits · Data · History. Triggers: v2. Go here for the details.
- **Everything starts closed.** Every folding section, on every page, is closed on load; opening one closes the others.
- **One section header, everywhere** (Home, domain pages, About, any page): the open/close arrow, the section's icon, the title; optionally a count on the right, and a filter button at the far right when the section has one (History; Sessions on the Agent page). Same width and height on every page.
- **Subsections:** a section can fold its rows into groups, e.g. one per domain. A subsection header is smaller and indented: arrow · name · count. Closed by default; opening one closes the others.
- **Header**, the same on every page: the name, then one line from the domain's `purpose`. It shades on hover; clicking it opens the **About** page. No arrow after the name.
- **About is set by the domain, not by HQ.** Each domain keeps an About config, `about.md` in its folder; the HQ domain's is `hq/about.md`, like any other. **Home is not a domain** and has its own: `hq/home/about.md`, kept apart so Home and the HQ domain never share a file (Home's other files go in `hq/home/` too). It lists the About page's sections in order; each is a section header (title, icon) holding library content blocks. One rule: a **README** section always comes first, a text block saying what this domain is for. Everything after it is the domain's choice; for now every About page has only README. The page itself is the back arrow, the same header ("About" under the name), then those sections, all closed. No chat box.
  ~~~markdown
  ## README
  Stay fit: workouts, goals and weekly plans. ...
  ## Links {icon: link}
  ```hq-block
  {"type": "link", "label": "Workouts sheet", "to": "https://docs.google.com/...", "note": "Google Drive"}
  ```
  ~~~
  Plain text under a heading is a text block; anything else is an `hq-block`, the same format results use.
- The top bar's contents line up with the one column. It is one shared part: the domain list (Home first, then HQ, then each domain) is defined once. The list closes when you pick from it or click anywhere else.

### Library
**Every page is built from one library of parts.** Each part is defined once; every page uses it, so changing a part changes it everywhere. Pages only choose which parts, in what order. The library lives on the canvas's Library page, in four levels (names may change). **The canvas Library page is the full list; this table is a summary.**

| Level | What it is | Parts |
|---|---|---|
| **1 · Blocks** | The smallest parts | **Content blocks:** text · list · link · input · steps · status · key-value · callout · change · checks · chart · stats · runs · step list · parts (a toolkit's agents and skills, each with its own icon) (fields: `orchestration/blocks.md` on `main`; any other type there is added the first time it's used). **input** (`label`, `placeholder`): a text box the agent adds to ask for your words. **link** (replaces the old `file` block: opens a file, a source or a web page; fields `label`, `to`, optional `note` and `size`; `to` decides the kind: `https://…` = web page, opens in a new tab; `domain/source` = a source; anything else = a file in the domain, shown with its size and a download button. An old `file` block is read as a link). **Inputs:** button · text box · choice · text area · number box · date box · pick list · switch · file box. **Marks:** icon · fold arrow · go arrow · back arrow · count |
| **2 · Groups** | Made only of blocks | **Headers:** section header (fold arrow · icon · title · count) · subsection header (fold arrow · label · count) · page header (back arrow optional · name · line) · **Section** (section header + any blocks) · **Subsection** (subsection header + rows) · field · input form · action bar · table · filter panel · pager · **Rows:** one Row part, and the rows built on it: ready · run · connector · agent · skill · workflow · source · step |
| **3 · Wired sections** | Made only of groups and blocks, wired to their own data | Top bar · Ready for you · Running · Connectors · Agents · Skills · Workflows · Toolkits · Data · History |
| **4 · Templates** | Whole pages made of the levels above; content fills marked places | Details page (13 types: Decision · Stopped · Result · Run · Skill run · To-do list · About · Agent · Workflow · Skill · Source · Toolkit · Connector) |

- **Loose coupling.** Every part is one shared file, used by reference: a level is built only from the levels below it, and a page only picks parts and orders them. Change a part once and it changes everywhere.
- **Templates over one-offs.** When pages share a shape, they are one template, kept in the library as its 4th level. Shown alone, a template marks where its content goes.
  - **Details page:** back arrow · plain page header (title · one line) · **body** · action bar. Every item on Ready for you opens one. **The back arrow goes back to the page you came from,** like the browser's Back (owner, 2026-10-21, step 14a): a step's page goes back to its run, the run to History; to go to the domain, use the top bar. Opened directly (no HQ page before it), it goes to its own link. **A button that acts and comes back to the same page** (New session, reopening a session, Pause, Resume, Stop, a gate's choice) adds nothing to Back's history, so one Back still goes where you were (owner, 2026-10-21, step 14c).
  - **About** is a type of the Details page, not its own template: README is its fixed part, then what `about.md` lists; no buttons. A page header opens its own domain's About.
  - **Two parts and a button bar.** **Fixed:** set by the page's detail type; context that is always there, drawn live by HQ each time you open it, and only what is truly needed. **From the agent:** a **Summary** is required, then any library blocks the agent thinks you want, in the `about.md` format (`## Heading` = section, plain text = text block, an `hq-block` fence = any other block); none when no AI ran it. The agent picks the content, never the look; a new library block is usable at once; an unknown block type shows as text and is flagged. **Buttons:** set by the type, stuck to the bottom while you scroll, no box around them; a comment box sits with them when Change is one of them.
  - The agent may put **input** blocks (label + text box) in its part to ask for your words; what you type goes with the button you press.
  - **Detail types, by button group.** The type comes from what the thing is; a run's state only changes its Status line and which control button shows.

    | Button group | Buttons | Type | Fixed sections |
    |---|---|---|---|
    | Decide | The choices that decision offers (see below) | **Decision** | Steps (if from a workflow) · Context |
    | Fix | Stop run · Try again | **Stopped** | Steps or Context · What went wrong (the plain error, from HQ). Above the buttons (2026-10-14): **Send back to** (a pick list: the step that stopped, the default; any earlier step; the start) and a **Comment** (multi-line; optional for the stopped step, needed for an earlier one). Try again runs the picked step with the comment |
    | Fix (a failed check: no run) | Change · Check again | **Stopped** | Context (part, file and line, rule broken, what's blocked, when found) · What went wrong; no agent part |
    | Acknowledge | Change · Done | **Result** | Context · Output (links to what it made) |
    | Control | Pause/Resume · Stop | **Run** (workflow run, Work Item) | Status · Steps · Context · Runs it started (only if any) |
    | Control | Pause/Resume · Stop | **Skill run** | Status · Context · Input · Output |
    | Control | Pause/Resume · Stop | **To-do list** | Status (2 of 4 done) · The list |
    | None | — | **About** | README, then what `about.md` lists |
    | Start | New session | **Agent** | See Agents section below |
    | Start | Start | **Workflow** | See Workflows section below |
    | Start | Run (only if you can run it) | **Skill** | See Skills section below |
    | None | — | **Source** | See Data section below |
    | None | — | **Toolkit** | See Toolkits section below |
    | Fix | Sign in again or Restart (only when needed) | **Connector** | See Connectors below |

    **A Decision's buttons are flexible:** exactly the choices that decision offers, not a fixed set. A Work Item at review: No · OK. A weekly plan: Change · OK. An email about to go out: No · OK. A run over its limit: Stop · Extend. An agent asking to use another's data (fitness-coach wants to read goals): No · OK. A new or changed part ready for your OK (new skill log-workout): No · Change · OK. These are written, not drawn: the page is the same, only the buttons differ. One small line above the buttons says what each will do ("OK merges it · No sends it back to requirements, with your comment"), and the comment box names the button that needs a comment, or is absent when none does.

    **Context** = where it came from (domain › workflow › step, a skill, or a session) · who started it (you, an agent, a trigger) · when. **Status** = one line: state, why, since ("Queued: continues at 14:00"). **Change** always means: do it again, with my comment; HQ sends it to the step, the skill or the agent it came from. A finished run (History) opens its type with no buttons.
- **Two page headers:** linked (highlights on hover, opens About) and plain (no hover, no click; used with a back arrow).
- **The Library shows only parts in use.** A part is added when a page first needs it.
- **A wired section is just a section holding specific groups, wired to data.** Ready for you = section header (inbox, blue count) + ready-item rows, fed by everything waiting on you.
- A **section** is closed by default and never holds another section.
- **Ready item** row: kind icon · title · `›`. A click opens its page; whether you act on it or just read it shows there. Where and how long: later.
- **Ready for you on Home:** one subsection per domain. A done item leaves the list. A row's kind decides its detail type (Decision, Stopped, Result); a run row's *what* decides its type (Run, Skill run). A to-do subsection has a go arrow that opens its To-do list page; its fold shows the runs.
- **Rows are minimal:** icon · title · go arrow. No notes, times or verbs; the details are one click away. One shared **Row** part; Ready item and Run item only pick its icon.
- **Running:** top-level runs only (running · queued · blocked · paused); a run's children (an agent's skills, an agent's ask) show on its Details page; a fan-out's runs show there too and also in Running, as their own rows (owner, 2026-10-22, step 16b). Waiting on you is in Ready for you; done and stopped are in History. On Home, one subsection per domain.
  - **To-do lists live in Running.** One that stays in one domain is a subsection inside that domain's subsection (on the domain's own page, a subsection of Running); lists that cross domains all sit under one **To-do** subsection, each list its own subsection inside it (a depth-2 subsection: the same part, one step further in).
- **Toolkits section (Home and every domain page).** Home lists every toolkit; a domain page lists only the toolkits that domain has turned on (none: an empty section). A row is a puzzle piece and the toolkit's name. It opens the **Toolkit** detail type, no agent part, no buttons:
  - **From Home:** What it is · **Parts** (its base agents and skills, each with its kind's icon, opening its base page) · **Used by** (which domains have it on, and what each made more specific) · Context (where it's kept; changed through part-manager).
  - **From a domain:** What it is · **Parts** (each opening *this domain's* page for it, made more specific or not) · Context (turned on in this domain's `domain.md`).
  - **A base's page** is an ordinary Agent or Skill page showing only what it is: What it is · Can start (agents) or What it takes · Output (skills) · Data (none of its own). No runs and no buttons: a toolkit is used only through a domain.
  - **A domain's page for a toolkit part** is a full Agent or Skill page that describes that domain's version, no comparing with the base. The first row of What it is says where it came from and links to the base: *From the legal toolkit: lawyer*. In the domain's Agents and Skills its row looks like any other.
- **Connectors: Claude Code manages, HQ shows.** Claude Code keeps the config (`.mcp.json`), the sign-ins, the status and the permissions; HQ only reads them and shows them. No add or remove in the UI: adding a connector is a change to `.mcp.json`, made through `part-manager`. Home's **Connectors** section: one row per connector, the ones that need you first. **Health**, as Claude Code reports it: on (quiet) · needs sign-in (red) · failed to start (red) · off (grey). A row opens the **Connector** detail type: fixed Status · Logins · Tools (each with its read/write/act label) · Used by (the sources behind it) · Context (defined in, managed by); no agent part; button **Sign in again** when it needs sign-in, **Restart** when it failed to start, none otherwise. Each button just starts Claude Code's own flow.
  - **In v1** (owner, 2026-10-21, step 11): each connector has a file in HQ's `connectors/` folder (e.g. `connectors/gmail.md`): `name`, `service`, `account` (which account it's signed in to, e.g. `logangosha@gmail.com`, shown in Status, Logins and on its sources; owner, 2026-10-21), `mcp` (the name Claude Code lists it under, e.g. `claude.ai Gmail`), `login` (in words; never the login), `opens` (the service's address, for a source's Open button) and `tools`, each labelled read, write or act; a tool not listed counts as act. **Health** comes from `claude mcp list`, which HQ asks in the background every minute, so pages never wait for it. A source behind a connector says `where: { connector: gmail, place: inbox }` and maps its levels to tools (`levels: { read: [search_threads, get_thread] }`); checks: the connector exists and each listed tool exists with that label (C1, C4). The permission hook allows a connector tool only through a source on the agent's card whose levels give it; an act is always denied until gates.
- **Settings: v2** (owner, 2026-10-15: no function yet, so not drawn). Definitions are never settings: they stay files changed through `part-manager`, and Claude Code keeps its own settings.
- **Agents section (domain pages): only agents you can chat with.** Workers (only a workflow starts them) don't appear there; they show in their workflow's Steps, linking to their page. A row opens the **Agent** detail type (2026-10-14): fixed What it is · **Sessions** (your past sessions with it, newest first, each reopening in Claude Code; the same part as History: a table Session · Started by · When, 5 to a page, a filter button with search and Started by) · **Running** (only what it is actively doing in HQ now: a workflow step, another agent's request; else "Nothing running"; never a session) · Can start · Data · Started by · **Limits when others start it** (the file's budget always shows, noted "nothing else can start it yet" when only you can; then "Sessions with you: no HQ limit"; owner, 2026-10-17); **no Status** (a broken agent file is a failed check in Ready for you, and New session is off until it's fixed); no agent part; one button, **New session** (paper-and-pen icon; none for a worker). The agent's row in Agents spins only while something is in its Running. No Change button.
- **Workflows section (domain pages): every workflow in the domain.** A row (spinning while one of its runs is going) opens the **Workflow** detail type: fixed Status · What it is · **What it takes** · **Steps** · Running · Started by · Limits (no History: past runs are in the domain's History section); no agent part; one button, **Start**. Inputs work exactly like a skill's (2026-10-14): What it takes explains them, and the **Input** section in the button area, above Start, holds the form; a workflow that takes nothing has no form. A **Steps** row is one step as defined: who-does-it icon (worker · agent · skill · gate) · step name · who does it · where each outcome goes (`qa` · worker qa · pass → review · fail → build); it opens that part's page.
- **Skills section (domain pages): every skill in the domain,** the ones you can run yourself first. Two kinds, one page type: a plain bolt = you can run it (`human` in `started_by`); a circled bolt = only agents and workflows run it. A row opens the **Skill** detail type (one run of it stays **Skill run**): fixed Status · What it is · **What it takes** (each input and its rule) · Output · Running · Data · Started by · Limits (model skills only) (no History: past runs are in the domain's History section); no agent part.
  - **Running a skill:** one you can run also has, in the button area right above **Run**, an **Input** section holding its form: stacked rows, one input per line, label on the left. It starts **open** and folds by itself. A skill with no input shows only Run; one you can't run has no button area. **Pressing Run** (owner, 2026-10-20; step 13a, 2026-10-21): the button spins a moment ("Sent") and the Input clears; nothing locks. The run starts in the background and you land on its run page at once: Status is open and counts up ("Running · 12 s"), and the page turns into the finished run by itself. The run page should come up within a second (owner, 2026-10-21): a model skill goes straight to its running page (a refusal shows there); a script skill gets 0.8 s first, so an input mistake or a refusal still goes back to the form.
  - **Input kinds,** each a library part; the form picks the part from the input's kind: short text (Text box) · long text (Text area) · number with its unit (Number box) · date or time (Date box) · pick one of a few (Choice) · pick from a list (Pick list: one or several; options written in the skill's file or read live from a source; a search box when the list is long) · yes or no (Switch; ink, never a color) · a file (File box). Every input has a label, may be optional, may start with a value, and shows a failed check in red under itself.
- **Data section (domain pages): every source the domain is home to,** trusted first. **HQ is not where you view a domain's data:** it gives a high-level view and an easy way to go to it. A row's icon is the source's kind, i.e. who may add to it: **trusted** (you OK whatever goes in or changes: you add it yourself, or it passes a gate, like a plan saved after your OK) · **working** (agents and skills write) · **drafts** (agents' scratch space). A row opens the **Source** detail type: fixed What it is · Where it lives (and whether it can be reached) · What's in it (the shape, never the data) · What can be done (read, write, each act with its gate) · Used by · Old versions; no agent part, no Running or History; one button, **Open**, which goes to the data itself. `hq/work-items` holds HQ's own Work Items; another domain's Work Items are not part of that domain's Data.
- **What History records: workflow runs and skill runs** (and, with v2, triggers firing). **Talking with an agent is not recorded:** no row, no page. One small exception: **starting a new session with an agent is recorded** (which agent, who started it, when, and the ID that reopens it), never the conversation. A session start shows in two places: on that agent's page (Sessions) and as a row in its domain's History table. **Sessions never show in Running** (owner, 2026-10-14): a session has no real end (any one can be resumed), so Running holds only the runs HQ drives, which start and finish; like Claude Code's own list of past sessions, History is where you go back to one. Either row reopens it in Claude Code. The row reads **agent · the session's name** ("part-manager · Let fitness-coach read goals"). The name is the one Claude Code gives the session; HQ reads it live from the session's file by its ID and never stores it. No name yet, or the session is gone: "Session with part-manager". What an agent *does* is: a skill it runs or a workflow it starts gets its own row, Started by that agent. An agent working a workflow step is part of that workflow's run (its Steps), never a row of its own. Maybe later: one agent asking another; keeping chats as a domain's own data if that domain wants it. Not in this version.
- **History section (domain pages): finished workflow and skill runs,** done or stopped. It is a **table**, most recent first, **5 to a page**, with a pager under it: an icon for what it is (workflow · skill · session) · What · Started by · When (a stopped run says so there). The section header has a **filter button on the far right**; it opens a panel with a search box, **What** (any · workflow · skill · session) and **Started by** (anyone · you · an agent · a workflow · a trigger). A row opens that run's own page (Run, Skill run) with no buttons. Table, Filter panel and Pager are library parts for any long list; other sections keep the plain row.
- **A finished run's page (opened from History) is the same page as while it ran, with no buttons.**
  - **Run, done:** Status ("Done today at 14:20 · took 42 min") · Steps, all ticked · Context (from, started by, run number, and one line if it went back: "once: qa sent it back to build"); from the agent: Summary, then what it made (links) and its evidence (checks).
  - **Run, stopped:** Status says who stopped it, when and at which step; Steps show a cross on that step and the rest empty; Context carries your comment, so you can see later why you stopped it.
  - **Skill run, done:** Status · Context · Input (what it was given) · Output (what it did, with a link to where it went); no agent part for a script.
  - A session has no page: its row reopens it in Claude Code.
- **Details pages: every section starts closed,** and opening one closes the others, on the canvas examples too. One exception: a skill's Input section, in the button area.
- **Sessions live in Claude Code; HQ links to them.** HQ never builds a chat screen. **New session** (on the Agent page) starts a Claude Code session on the HQ PC with that agent (`--agent`, a name, and a session ID HQ picks), so HQ keeps its own list of sessions per agent. Going back = `claude --resume <id>` in a terminal window on the HQ PC (tested). **v1 uses the terminal only;** the desktop app is maybe v2 (its links can reopen a session and start a new one, but have no slot for the agent or the session ID). You reopen a session from the Agent page's **Sessions** table or from its History row; never from Running. **Phone: v2.**
- **One icon library:** every icon in use, what it means and where it shows, in one list in the library. A new icon is added there first.
- **Wired section About** = README section + the domain's About config.
- **Fixed layouts.** Top bar, header, then wired sections; HQ's own are the same on every domain page. A domain picks content blocks only in its own places (`about.md`; maybe a custom section, v2). No page builder.

### Views
What exists, all described under Library above: Home (Ready for you · Running · Connectors · Toolkits) · a domain page (Ready for you · Running · Agents · Skills · Workflows · Toolkits · Data · History) · the Details page in its thirteen types.

Settled as **not** pages of their own:
- **Record:** a domain's **History** section is how you see the record. No separate Record page.
- **Checks:** a background process. No page of its own; a failed check appears in Ready for you and opens a Stopped page with no run: Change (part-manager fixes the file, with your comment) · Check again.
- **Chat:** sessions open in Claude Code; HQ never shows a conversation.
- **Map** (how the parts connect) and **Triggers:** v2.

### Use cases on the canvas
The canvas uses four sample domains (owner, 2026-10-15): **HQ · Gauchat Finances** (personal money) **· CareATC** (my job) **· Sundance** (a Unity PC RPG). Every row on a domain page or Home opens its own filled page, on that domain's "details" canvas page; "Details: layers" shows one example per type, with its layers labelled.

| Use case | Where it shows |
|---|---|
| U1 Connector in use | CareATC › Ready for you › *Send reply to Dana* (email-reply › approve; sends through `gmail`) |
| U2 Skill | Gauchat Finances › add-transaction; Result *Added: coffee, $4.50* |
| U3 Agent | any Agent page and its Sessions: financial-adviser, careatc-assistant, sundance-dev, part-manager |
| U4 Workflow | HQ › work-item; History *#54 About pages* |
| U5 Trigger | v2: not drawn |
| U6 Gate | an act (*Send reply to Dana*), a trusted change (*Raise the homestead goal*), a run over its limit (Sundance › *write-patch-notes*) |
| U7 Record | each domain's History and its finished-run pages |
| U9 Domain | the four domains, their About pages; CareATC's job-facts, handbook and org-chart |
| U11 Change a building block | HQ › *careatc-assistant: let it read the org chart* (part-rollout › review) |
| U12 Workflow control | HQ › Running › *Work Item: search box in History* (paused) |
| U13 Connector + secret | Home › To-do › *Connect Teams* (hq → careatc); Home › Connectors |
| U15 Agent asks agent | Gauchat Finances › *financial-adviser wants to ask careatc-assistant* (first ask) |
| U16 See what needs me | Home › Ready for you (11 across four domains) |
| U17 A run stops | Gauchat Finances › *Monthly report stopped* (Send back to · Try again) |
| U18 Remove a building block | HQ › *Remove skill import-csv*; History › *Remove the fitness domain* |
| U19, U20 | v2: not drawn |
| U21 A non-code workflow | Gauchat Finances › monthly-report |
| U22 Use a toolkit in a domain | Gauchat Finances › Toolkits (financial-planning · legal · slides); its lawyer made more specific (Saul Goodman style, its reports); `budget-check` and `review-contract` used as is |
| U23 Make, change or remove a toolkit | Home › Toolkits: each toolkit's page (Parts · Used by), and its base pages |
| Also | a failed check (Sundance › *new-quest*), `after` (Sundance › *make-build 0.4.3*), a queued run (Finances › *groceries*), a link source (CareATC › Workday), an empty section (Sundance › Workflows) |

## v1
**Goal:** the core, general enough to build every domain from inside HQ. Specific domains (finance first) are built *in* HQ once v1 works.

- **Start from scratch:** a new branch in this repo with none of the old HQ in it: only `decisions.md`, `diagrams/`, README, CLAUDE.md and what the build plan adds. The old HQ stays on `main`, as a reference only: it isn't used to build the new one. Built step by step: see **Build plan**.
- **When you open HQ:** you see Home (Ready for you · Running · Connectors · Toolkits); the top bar goes to HQ or any domain.
- **What you see:** Home, a page per domain, and the 13 detail types, as in Display and the canvas. **Desktop only;** the phone is v2.
- **What you can do:**
  - Add a domain.
  - Add, change or remove parts in any domain (HQ included): agents, skills, workflows, gates, sources, connectors with their logins. Through `part-manager` at both speeds; `part-rollout` for big changes.
  - Make, change or remove toolkits (agents and skills only); turn one on or off in any domain, HQ included; make a domain's version more specific.
  - Run them: start a session with an agent (it opens in Claude Code), run a skill, start a workflow by hand or from an agent, decide gates, chain runs with `after`.
- **Underneath:** the runner (states, restart, `after`), the permission hook and access card, Checks C1–C17, the record, agents and skills as Claude Code files, and building each toolkit version (base + version) into its domain.
- **Bootstrap:** `part-manager` and the part skills are made directly in Claude Code; everything after is made through HQ. HQ's own code stays built by hand; its definition files change through HQ like any part (step 19 dropped, owner 2026-10-23).
- **Starting things:** by hand, from an agent, as a workflow step, or through `after`. Schedule and event triggers are v2.

### v1 tests
Each in a throwaway sample domain. **T1–T10 come first**: they're the most important and the first we run. T11–T27 follow. Each test also passes only if it shows right in HQ: Ready for you, Running, History and the detail page, as on the canvas.

| # | Test | Passes when |
|---|---|---|
| **T1** | Add a domain | It appears in the top bar's list; its folder and `domain.md` exist |
| **T2** | Add a script skill with inputs and run it | The form shows each input kind; it returns its output; the record shows the run |
| **T3** | Add an agent that uses that skill, and start a session with it | It runs the skill when asked |
| **T4** | That agent reaches beyond its list | Denied with the reason, and recorded (R1, R2) |
| **T5** | Add a workflow with a gate, and run it | It stops at the gate; sent back with a comment, the step sees it; OK'd, it ends |
| **T6** | Restart the server while T5 waits at the gate | Still waiting at the same step (R5) |
| **T7** | Add a connector, a login and a source; an agent reads from it | It reads; an agent without access is denied |
| **T8** | Chain 3 runs with `after`; stop the first | The rest are stopped and leave the to-do list |
| **T9** | Break a reference (rename a skill) | The failed check shows in Ready for you and opens a Stopped page with no run (Change · Check again); calls to it are denied |
| **T10** | Remove a part | `part-rollout` lists what used it; after review it's gone; its past runs stay in the record |
| T11 | An agent does an act | It stops at the action gate; nothing happens until you OK it (R3, C6) |
| T12 | The same act, pre-approved for that case | It goes through without a gate; the record names the pre-approval |
| T13 | Crossing domains: an agent in A reads B's source, then tries to write it | The read works; the write is denied; calling B's skill (which lists A) works (this part is checked in step 12, owner 2026-10-21: it needs an agent running skills through HQ) |
| T14 | Secrets | A login never appears in the record, git or any domain folder |
| T15 | A small change (an agent's wording) | You see the draft and check results; your OK makes it live, no tester |
| T16 | A big change (new agent) via `part-rollout` | A separate tester's evidence is shown at review; the proposer never grades itself |
| T17 | A model skill | It runs within its token budget |
| T18 | Pause, resume, stop a workflow run | Each does what Runner › Human controls says |
| T19 | A step fails (e.g. a bad login) | The run waits with the reason; after the fix, the Stopped page's Send back to + Comment → Try again carries on |
| T20 | Restart in the middle of an act | It isn't redone; it waits and asks |
| T21 | Two runs of the same workflow at once | Both run side by side, each with its own state |
| T22 | An agent asks another agent on its list | First ask needs your OK, later ones don't; the exchange is recorded (P9) |
| T23 | A run goes over budget | It pauses and asks to extend or stop |
| T24 | One agent starts many runs | Each is its own run, a child of the first in the record |
| T25 | Move the sample domain's folder; change one line in the domain list | Everything still works; no other file changed |
| T26 | Open Claude Code in the sample domain's folder | Its agents and skills are there |
| T27 | A domain's `data/` folder | Never committed to git |
| T28 | Make a toolkit with a generic agent and skill | The tester proves both on sample data; it shows on Home › Toolkits; its base pages have no runs and no buttons |
| T29 | Turn it on in two domains and use it as is | In each domain the agent is ready at once, works from what it's told and asks when it needs more; each domain's runs show only in that domain's History |
| T30 | Make one domain's version more specific (personality, a source, a skill, another model) | That domain's agent has all of it; the other domain's doesn't change |
| T31 | A version drops a base skill or input; a base lists a source | C16 or C14 fails, shown in Ready for you; nothing is built |
| T32 | Change a base | Every domain's version is re-checked and re-tested; your review lists each domain; on OK all built files update together; if one fails, none change |
| T33 | Turn a toolkit off in a domain while a workflow there uses its agent | The review lists the workflow; the toolkit stays on until that's changed; past runs stay in History |

Not tested on purpose: the subscription-limit queue (check it when it happens); triggers (v2).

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

**Where we are (2026-10-23):** steps 0–21 passed (19 dropped) and are tagged `step-0` … `step-12`, `step-13a`, `step-13b`, `step-14a`, `step-14b`, `step-14c`, `step-15a`, `step-15b`, `step-15c` (also `step-15`), `step-16a`, `step-16b` (also `step-16`), `step-17a`, `step-17b` (also `step-17`), `step-18a`, `step-18b1`, `step-18b`, `step-18c` (also `step-18`). Step 14 (Gates) was split into 14a step gates · 14b action gates and pre-approvals · 14c rule gates; step 15 (Stops and restarts) into 15a Stopped pages · 15b surviving a restart · 15c starting with the PC (owner, 2026-10-21); Results in Ready for you are v2. Step 16 is split into 16a waiting on other runs (T8) · 16b one run starting many (T24) (owner, 2026-10-22). Both passed. Step 17 is split into 17a adding parts (T1) · 17b changing and removing parts (owner, 2026-10-22); Both passed: through sessions with part-manager the owner added the sample domain Fitness and CareATC's `summarize-email` (17a), then made careatc-assistant warmer, removed summarize-email (its two mentions fixed in the same draft) and removed Fitness, leaving nothing behind (17b). Step 18 is split into 18a small changes (T15) · 18b part-rollout and the tester (T16) · 18c removing through part-rollout (T10) (owner, 2026-10-22). 18a passed: through a session with part-manager the owner made careatc-assistant's wording shorter, which waited at small-change with only the changed lines and the checks (T15). 18b's first part, b1, passed: through a session with part-manager the owner added budget-coach to Gauchat Finances by part-rollout (propose → check → review, one Change: a Dave Ramsey-style personality → apply, with no second ask). 18b2 passed too (T16): the owner added savings-coach to Gauchat Finances by part-rollout; the tester proved all six test-plan lines on the first try (reach for access, two asks for behaviour, about 28k tokens) and the review showed its evidence. 18c passed (T10): started from HQ with one line, part-rollout removed new-quest from Sundance (Used by: sundance-dev, domain.md, quests; the tester's 6 tests all passed when HQ ran them); its 4 past runs stay in Sundance's History. Along the way (owner, 2026-10-23): the tester writes the tests and HQ runs them; the draft is written once (part-rollout starts at check); a session is that agent and nothing more; a session is for talking it out. Step 19 is dropped (owner, 2026-10-23: see its row). Step 20 (Toolkits) is split into 20a make a toolkit · 20b turn it on and use it as is · 20c a version made more specific · 20d change a base · 20e turn off and remove, built and checked by hand, not through part-rollout (owner, 2026-10-23; see Toolkits in v1). 20a passed (tag `step-20a`): Home › Toolkits shows the sample `legal` toolkit, its page and base pages, and C14. 20b passed (tag `step-20b`): legal is on in Gauchat Finances and CareATC as is; HQ builds each domain's lawyer and review-contract; a lawyer session works from what it's told, and since 20b no agent sees the owner's claude.ai connectors unless its card needs one. 20c passed (tag `step-20c`): Gauchat's lawyer made more specific (Saul Goodman, opus, budget, add-transaction), CareATC's unchanged; C16; and every agent now gets its personality at session start. 20d passed (tag `step-20d`): a changed base waits in HQ's Ready for you, re-checked and re-tested in every domain; the owner OK'd the lawyer base's *Precise* (#565) and both built lawyers changed together. 20e passed (tag `step-20e`, also `step-20`): Turn off and Remove, each with a review first; the owner turned legal off in CareATC (#566) and, after lease-check was removed, in Gauchat Finances (#569; a No first, #568), then removed the legal toolkit from Home (#570). Their past runs stay in History. No toolkit is left; the sample `legal` can be brought back from tag `step-20d` for step 22. Step 21 passed (tag `step-21`): the owner moved Sundance out of HQ's repo and changed its one line; everything still worked, an old session reopened (HQ copies it under the new folder), and a wrong line fails C1 with where it looked (see Moving a domain in v1). Sundance is back at `domains/sundance`. Step 22 (All v1 tests, together) is split into 22a the tests without AI · 22b the tests with AI, then the full run (owner, 2026-10-23; see All v1 tests together). 22a passed (tag `step-22a`): `legal` is back from `step-20d`, and `python -m hq.v1tests` passed 24 of 24 in one run with no tokens, in the throwaway domains Testbed and Testbed B (runs #610–#641). 22b passed (tag `step-22b`, also `step-22`): every v1 test T1–T33 passed on 2026-10-23, five AI ones run by HQ, four by the owner in HQ, and the 24 without AI again on the final code; agents now see skill choices and defaults, and reach tests handle removed parts. Testbed is removed (its runs stay in History); `python -m hq.v1tests` brings it back for any later check. Step 23a passed (tag `step-23a`). 23b goes in slices, each passed by the owner: **1a passed** (tag `step-23b-1a`), **1b passed** (tag `step-23b-1b`), **2a passed** (tag `step-23b-2a`), **2b passed** (tag `step-23b-2b`), **2c passed** (tag `step-23b-2c`), **3 passed** (tag `step-23b-3`); the Capital One alert emails are deferred until there are real transactions to look at (owner, 2026-10-25); **3b passed** (tag `step-23b-3b`: Talk to an agent on Home); next: 4. **HQ now starts hidden when the owner signs in** (`pythonw -m hq`, output in `data/hq.log`): before starting a test copy with the `hq` launch entry, end that `pythonw.exe`; restart after code changes (auto-reload is off: it served stale code). `hq-slow-act` starts HQ with acts taking 20 s (T20). Write files UTF-8 with LF line endings.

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
| 23b | [ ] | **First real domain.** Gauchat Finances with your real finances, plus `life` and the `memory` toolkit (see Using HQ), built fresh *in* HQ, in thin slices, each checked by the owner before the next (owner, 2026-10-24): **1a** ✓ memory toolkit + the `memory` source kind + toolkit `run.py`, by hand (passed, owner 2026-10-24, tag `step-23b-1a`: hens 10 then 9 in the sample Memory test, recall now and as of yesterday, History shows the memory actions; Memory test removed, its runs stay in History) · **1b** ✓ `life` in `Documents/Life/life` + front-door, built by hand, not through part-manager (owner, 2026-10-24: part-manager later; passed, owner 2026-10-24, tag `step-23b-1b`) · **2a** ✓ gauchat-finances + filing across domains, by hand (passed, owner 2026-10-24, tag `step-23b-2a`; in `Documents/Life/gauchat-finances`; life's recall reads its memory, lines marked *gauchat-finances #3*) · **2b** ✓ the sheet as a reference + the owner's facts (one-time, by Claude Code: runs #23, #24; passed, owner 2026-10-24, tag `step-23b-2b`. Noted for later: a recall with only `used` shouldn't search, and front-door shouldn't look twice) · **2c** ✓ the adviser, named `financial-adviser` (owner), by hand (passed, owner 2026-10-24, tag `step-23b-2c`): its recall reads life's memory; front-door asks it for money judgment calls (first-ask gate) · **3** ✓ the `transactions` table + log-transaction + balances (passed, owner 2026-10-25, tag `step-23b-3`; owner, 2026-10-25: no budget and no reports yet; transactions are their own append-only list of purchases, refunds, income, adjustments and transfers, decoupled from any budget, which will only read it; balances are facts, not rows, read by the `balances` skill (owner, 2026-10-25; see Using HQ › Gauchat Finances); reports later, every 2 weeks rather than monthly, once HQ holds more facts) · **3b** ✓ Talk to an agent on Home (passed, owner 2026-10-25, tag `step-23b-3b`; see Sessions and run_skill in v1) · **4** tidy (owner, 2026-10-25: items 1–3 OK'd; the Roth's type put off): a recall with only `used` only marks them (no search lines back); front-door no longer has gauchat-finances/recall (its own recall already reads finances' memory; financial-adviser keeps it); the old sheet's budget facts #3–#24 moved to subject `old-sheet`, titles *Old sheet: …* (one time, by hand; a copy before it in finances' data), and financial-adviser reads them as how we spent before, not the plan (built, commit 4171d72; its check put off, owner 2026-10-25: *do the tidy part later*). **Making HQ really usable** (owner, 2026-10-25; free options only, every connector read-only, no key, password or account number in git or any file, the owner enters any secret himself; no triggers or schedules yet: the parts they'll start are built now and run by hand, triggers stay v2). Connect: **5** Capital One via Plaid (owner, 2026-10-25; Teller takes no new sign-ups, and Capital One doesn't email statements): Plaid's free *Trial* plan (10 bank logins, a removed one doesn't free its slot; for hobbyist use; read-only products only: transactions, balance, investments, statements). The owner signs up (website: his GitHub profile) and puts the client secret in Windows Credential Manager himself; he types the bank login only in Plaid's own window; each access token goes to Credential Manager too. **5a** a *Link a bank* page in HQ on localhost (Plaid Link, the bank's sign-in in a pop-up) + a `sync-bank` skill, run by hand, saving each account's balance as a `balance-<account>` fact (check: *how much is in checking?* gives the bank's number for today) · **5b** its new transactions into `transactions`, no duplicates (likely replaces the alert-email idea). **5 back on** (owner, 2026-10-25; put off for an hour while Plaid's Trial wasn't active): the Trial is on (*Free trial 0/10*, bank access automatic; *Get full access* is the paid plan, never used). Capital One **and E*TRADE** both through Plaid, behind **one `accounts` skill** agents call for any balance or holding; it says where each number came from and how fresh (*live from Capital One* · *as of the 09-30 statement*), so a source can change underneath without changing the agents. Capital One's own API is for business partners only. **5a as built** (owner OK'd the outline, 2026-10-25): the one lookup is a **connector**, not a skill: `plaid` (HQ's own small MCP server, `hq/plaid.py`, registered in Claude Code as `plaid-bank`, user scope), tool `accounts` (read: each linked account's name, last 4 and balance, asked of the bank now, *live from Capital One at …*), behind the source `gauchat-finances/bank`, read by financial-adviser and front-door (balances stays the fallback, and for cash). Keys only in Credential Manager (`hq-plaid`; `hq-plaid-item-<n>` per bank, user name the bank's name), read only by `hq/plaid.py` (`hq/creds.py`); the connector page's **Link a bank** starts `python -m hq.plaid link`, Plaid's own window on localhost:8766, and keeps the names linked in `data/plaid-links.json` (*n of 10 used*). Plaid is asked only for `transactions`. Linked 2026-10-25: Capital One, E*TRADE (5 accounts; the Roth is a Roth IRA) and **Kraken** (Plaid had it too; removed from Plaid 2026-10-25 for its own `kraken` connector: slice 7). **Saved, then Update** (owner, 2026-10-25: asking on every open was slow): the `update-accounts` script skill (started by you, front-door, financial-adviser) gets the bank source's rows asked through plaid (`hq.plaid rows`; HQ gets numbers, never keys) and saves each account as a `balance-<account>` fact (Capital One Checking and Savings under balances' keys, so balances still adds what was logged since; a changed number closes the old fact). The bank page shows the saved facts at once with an **Update** button; agents answer from balances with the date and run update-accounts when asked for *now*. **5a passed** (owner, 2026-10-25, tag `step-23b-5a`: front-door added up every account from that day's saved balances; the skill was then called update-balances) · **5b** transactions on the same Update (owner, 2026-10-25): the skill, renamed **`update-accounts`**, also adds each posted bank transaction of the last 90 days (what Plaid keeps for a link made without asking for more; 24 months would need a new link and a connection) not already in `transactions` (new field `bank_id`, Plaid's ID): purchase or refund, income, or transfer (Plaid's TRANSFER_*, e.g. *investment and retirement funds*, *crypto*), a category from Plaid's where clear (else other), Plaid's category in the note, `logged_by` update-accounts; a balance saved in the same run counts those rows as already in the bank's number. Pending ones wait until posted. Then **holdings**: the Link a bank page lists each linked non-bank account with *Allow investments* (Plaid update mode, `additional_consented_products: [investments]`: same connection, nothing new used); for those, update-accounts saves one `holdings-<account>` fact per account (*VTI $8,400 (40%) · …*). financial-adviser traces investing in transactions (TRANSFER_OUT_INVESTMENT_AND_RETIREMENT_FUNDS to Morgan Stanley = E*TRADE, TRANSFER_OUT_CRYPTO to Kraken) and reads the holdings facts; front-door asks it. Update also brings in, for accounts allowed investments, the money into or out of each one (Plaid investment transactions of type cash or transfer: deposits, contributions, dividends; not buys or sells), so each bank transfer can be matched to the account it landed in (owner, 2026-10-25: the weekly $150 + $375 to E*TRADE, and an IRA showing $0). E*TRADE reported the $150 as Traditional IRA contributions but not the $375 deposit, which showed only as weekly buys in the Individual Brokerage: so Update also saves one `investing-<account>` fact per account from its buys and sells of the last 90 days (*buys about $359 a week … VGT · GLD · QQQ · VTI · SPY; last buy 10-21*), and the adviser matches a transfer with no deposit to those buys. **5b passed** (owner, 2026-10-25, tag `step-23b-5b`: the adviser explained how much is invested, where and how). With Kraken and E*TRADE in through Plaid, **7 and 8 are done inside 5** (the Roth is a Roth IRA) · **6** ✓ bills and subscriptions (owner OK'd, 2026-10-25; passed, owner 2026-10-25, tag `step-23b-6`: a new session's *what are my bills?* lists the 6 saved bills and asks nothing): from the bank's 90 days already in transactions, no statements. A `find-bills` script skill (no tokens; reads transactions and memory, writes nothing; started by financial-adviser and front-door) lists what repeats: *steady* (same payee, about the same amount, a steady gap; several charges on one day are one, e.g. the water refill 4 × $3.10; two exact charges are enough, about the same needs three and most of that payee's charges; shops like groceries, restaurants, gas and superstores never count), insurance seen *once* (*how often?*), and monthly ATM cash (rent and utilities are paid in cash, owner). One-offs are never listed or asked about (owner: the tag agency, SQ LTRCON, a $130 transfer). Each line is new, saved or *changed* (over 5 % off), with its key `bill-<payee>`. *What are my bills?* → the adviser shows one list in our words, asks what an unclear one is, then "Save?"; on OK each is a fact through remember (subject budget, title *Bill: …*, text starting with the amount). Front-door now logs only cash: card and bank rows come in through update-accounts (first try, owner 2026-10-25: front-door asked the adviser, which as an asked agent can't run skills and guessed from the rows; a bill list is a lookup, so front-door runs find-bills itself and saves through gauchat-finances/remember; second and third tries: a saved bill came back with the bank's *how often?*, and Pikepass, which changes a lot, kept being asked about, so a saved bill now shows in our words with no question, and the *varies* rule is gone: tolls are spending, not a bill) · **17** ✓ a `routines` subject in life (owner OK'd, 2026-10-25; passed, owner 2026-10-25, tag `step-23b-17`): life's memory subjects are people, place, history, values, goals, **routines** (what we do regularly: daily, weekly, seasonal), misc; front-door's card says when to use it; #86 (*Saturdays*: Jimmy's Egg) and #87 (*Weekly cooking*) moved from misc to routines (one time, by hand; a copy before it, `life/data/memory.before-routines.sqlite`). Check: a new front-door session, tell it a routine → *Save? … (routines)*; *what do we do on Saturdays?* finds #86. Reminders and a daily plan need triggers: v2 · **18** ✓ front-door becomes **`general`** (owner OK'd, 2026-10-25; passed, owner 2026-10-25, tag `step-23b-18`): the one door to HQ, the only agent the owner talks to. Conversational about anything (work, people, a Zillow link), it gives its own view, then asks an expert when it needs one (*here's my take; let me ask the financial-adviser*) and gives both. It does lookups itself: recall across every domain, the finance skills, reading transactions (*I lost my card* → update-accounts, then the last days' rows, odd ones marked; it never acts on an account). Its card says `web: read` (new, below: reading pages and searching only), so it reads links itself and passes the adviser the numbers, since an asked agent can't run skills or read the web. The money rules moved off its card into each finance skill's new `use:` line (log only cash; balances; update before recent rows; bills: a saved line asks nothing), which HQ shows on the caller's card next to the skill's inputs, so any agent that starts the skill gets them. Renamed everywhere (`domain.md`, every `started_by`, the transactions source, Home's first pick); past sessions and History keep *front-door*. Gmail is handed on once 19 is built. Check: a new `general` session from Home: *what are my bills?* lists the 6 and asks nothing; *$5 cash at Walmart for diapers* logs it; *what do we do on Saturdays?* finds #86; a Zillow link gets its take, then the adviser's; *I think someone's using my card* runs Update and lists recent rows · **19** ✓ a **`gmail`** agent in life (owner OK'd, 2026-10-25; passed, owner 2026-10-25, tag `step-23b-19`): reads logangosha@gmail.com through the `gmail` connector behind a new source `life/gmail` (read: search_threads, get_thread, get_message, list_labels; get_message and list_labels relabelled read, every other tool still an act, so nothing is sent, drafted, labelled or deleted). general asks it (*anything from the school?*, *did a bill come by email?*) and gives its lines short, with *Save?* for anything worth keeping; a reply is written in chat for the owner to send. It's its own agent so an email's text (from anyone) reaches only one that can read and answer, never save, run or send; an email that tells the assistant to do something, or asks for a login, code or money, comes back as a warning; codes and numbers in an email are never repeated. First ask through HQ: run #268 (a count only). Check: ask general *any emails from Capital One this week?* → a short list, no raw email; *reply to the first one* → a draft in chat, nothing sent · **19b** ✓ (passed, owner 2026-10-25, tag `step-23b-19b`) the first ask's OK **in the terminal** (owner, 2026-10-25: going to Ready for you, then back to say *go on*, was too slow; then Claude Code's permission box was too noisy): at a session's first ask_agent call, HQ's hook sends the agent to show you one question, *Do you give general permission to ask gmail?* with **Yes · No** (Claude Code's AskUserQuestion, added to sessions that can ask), and reads your pick after it (a PostToolUse hook), so the answer is Claude Code's record of what you picked, never the agent's: a question sent with answers already filled in is refused. Yes is recorded as *You chose OK, in the session* at first-ask and the agent asks again at once; No as *You chose No, in the session*. A first ask with neither still waits in Ready for you, as before (P9). Tried by hand (2026-10-25, the hook fed made-up events): first ask → the question; a pick for another question, or answers filled in by the agent → refused or ignored; Yes → the next ask goes through. Check: a new general session, *any emails from Capital One this week?* → yes/no in the terminal → Yes → the answer, with *OK, in the session* in life's History · **19c** ✓ (passed, owner 2026-10-25, tag `step-23b-19c`) Send on Home brings the new terminal to the front, with focus (owner, 2026-10-25: it opened behind the browser): HQ watches for the new Windows Terminal window and brings it forward (`hq/desktop.py`, the same Alt trick as opening a file). · **20** ✓ *Get to know me*, before the budget (passed, owner 2026-10-25, tag `step-23b-20`: a new general session's *what do you know about me?* works) (owner, 2026-10-25: a budget, and HQ, need much more about us): one pass by hand per source, each a list of new facts the owner OKs before anything is saved (never account numbers, passwords, codes or others' private messages): past Claude sessions (the owner's own messages, plus the goals app file `LoganGoals.json` and journal they pointed to) → 24 facts saved through remember (runs #287–#310: 14 goals with dates, sprints and habits, Malachi's bite, the job choice, sewing, projects, three values; the net-worth milestones in finances); a ChatGPT recap the owner brought (`logan_digital_brain_v1.md`, his own export of what ChatGPT remembered) → 9 facts saved (runs #313–#321: how to talk to Logan, replacing *not settled yet*; ideas: dream house, earth-tube cooling, Dexter cattle; land wish; fun; in finances: yearly spending, the risk rule, the real-estate view; skipped: politics, health scores, passing ideas and ChatGPT's stale numbers), then 6 more in life (runs #322–#327: Alison's nickname, CareATC coworkers, Montessori, homestead extras and income ideas, fitness); the full ChatGPT export later, as its own pass; GitHub → 1 fact, *GitHub projects* (run #328: a line per repo worth knowing; tests, school work and helpers skipped; OKCTECHHELP is its own conversation later); Gmail → 7 facts (runs #329–#335, from the subject lines of about 200 emails, sent mail, receipts, job and money mail: the 2026 job search, Tinker hiring, Dr. Jicheng Fu, Polyface, Alison's email, Rosie Sockwell; in finances the USAA card, likely closed; skipped: codes, account and phone numbers, promos); a short interview → 5 facts (runs #336–#340: Brooklynn the cat, the insurance gap, Alison tells her own story; in finances coming costs and the Tinker commute). **Next, in this order** (owner, 2026-10-25; reordered by the owner the same day: **17** routines first, then **18** general, **19** Gmail, then 11, 11b, 11c, 11d, 9, 10, 12, 13, 15, 16): **11** ✓ a 2-week budget (passed, owner 2026-10-26, tag `step-23b-11`: general's *update and tell me how the budget's going* ran update-accounts then `budget`, and the bars waited in Ready for you; see Using HQ › Gauchat Finances › Budget), replacing the monthly update: sprints Monday to the second Sunday, the first 2026-10-26 – 11-08 (pay is every 2 weeks now; Tinker's may differ, the sprint stays); each limit = monthly × 12 / 26 (not halved); fixed bills counted but not watched, food, household, gas and fun watched; *update and tell me how the budget's going* pulls the bank and counts since the sprint began, nothing logged by hand · **11b** ✓ every dollar has a reason, and cash on hand (owner OK'd, 2026-10-26; grew from *cash on hand*; slice 1 passed, owner 2026-10-26, tag `step-23b-11b`; slice 2 moved to **11d**, after 11c, owner: *on to net worth*): every transactions row gets a **category**; only some are **buckets** with a limit (food, household, animals, vehicles, fun, unexpected), the rest are **tracked**, a total each sprint and no limit: *rent and utilities*, *bills*, *investing* (E*TRADE), *crypto* (Kraken), *cash on hand* (ATM), *income*, *moves* (our own money between our own accounts, inside E*TRADE too: never spending) and *cancelled* (a test row and its reversal). A category is set only when it's 100% sure (the slice-11 store list, Plaid's clear ones such as groceries, restaurants, gas, tolls, insurance, pet supplies, a hand-logged row's own category, a store you said *always* for); anything else is **?** and asked in the review. Rows are never edited: your answers go in their own append-only source `sorting` (which rows, the category, *always* for a store), read with transactions. **Cash:** every ATM withdrawal adds to cash (balances); about $650–800, or two the same day adding up to that, is asked (*09-26 ATM $820: rent and utilities?*): yes logs a cash purchase in that category (out of cash), *no* keeps it as cash; small ones are never asked. **The budget review** is the `budget` skill grown like a tidy: the bars, the tracked lines, the sprint's rows with their categories, then the questions, one per store (*Target ×10, $412: household?*); you answer in chat, answers saved on the rows, *always* makes the store sure. No splits (owner: not now). Slice 1: categories, the review and its questions, cash and rent. Slice 2 is now **11d** · **11c** ✓ net worth: the rest of what we own as facts (two cars about $5,000 each, silver about $1,000, things we could sell about $2,000) (owner OK'd, 2026-10-26; passed, owner 2026-10-26, tag `step-23b-11c`; general later named them *Van: 2006 Toyota Sienna* and *Truck: 2007 Ford Ranger*; Plaid's transaction list can lag its live balance by a day, so a swipe shows in checking's number before its row: wait, no paid refresh, owner): four facts in finances' memory, subject accounts, key `asset-<name>` (*Car 1*, *Car 2*, *Silver*, *Things we could sell*, text starting with our own estimate; runs #417–#420, by hand); a `net-worth` script skill (no tokens, reads only; started by you, general, financial-adviser) adds every `balance-<account>` fact (Capital One and cash counted as balances counts them, the rest as saved, with its date) + the `asset-` facts − debts (`debt`, `debt-<name>`; *none* is $0), and how each changed **this sprint**, since the end of the Sunday before it began (owner: we work in sprints; no milestone, no 30 days). Each run waits in Ready for you with a new **networth block** (owner picked it from mockups, 2026-10-26): the sprint and its day, the total and its change this sprint ($ and %), a bar split by account in shades of its group's color, then a table *Start · Now · Change · %* with Total on top, each group and each account in it. **Money moved to investing** (owner, 2026-10-26: never out of checking without showing up in investing): a bank transfer out to Morgan Stanley (E*TRADE) or Kraken counts under Investing as *On the way to E*TRADE* until that place's balance is saved on a later day, and a line *Moved this sprint: Checking → E*TRADE $375* says where it went (not spending; net worth unchanged by it). Capital One goes by the number the bank showed each day (it already holds card swipes that haven't posted, e.g. Target and Casey's on 10-26: checking −$121 this sprint, not before it), worked back through transactions before its first number (only rows in the bank's number: the bank's own and those logged after it, so the 10-25 test rows on savings don't count); cash through transactions; the rest through their closed facts, so memory's search got `history` (facts closed since too); a part with no number that far back counts as its first one (*since 10-25*), so a new fact is never a jump. Check: a new general session, *what's our net worth?* → the total (about $87.6k) and its change this sprint, and the run waiting in Ready for you shows the block · **11e** ✓ early rows (owner OK'd, 2026-10-26, before 11d; passed, owner 2026-10-26, tag `step-23b-11e`: Target $70.73 and Casey's $50.18 logged early, counted in household and vehicles at once; a net worth or budget run now opens first on its run page: Plaid's transaction list can lag a day or more behind the bank): a card purchase you tell general is logged as an early row on checking; the budget counts it at once and pairs it with the bank's own row when that comes in (same account and way, 1 day before to 7 after: the same amount and the only one each way is sure, and the bank's row takes your category; a near amount, within $2 or 20 %, is asked in the review: *match-12: … = … from the bank? (yes / no)*, saved in `sorting`); once paired yours counts nowhere. Balances and net worth unchanged: an early row counts until the next Update saves the bank's number, which already holds the swipe. Net worth's line was taken out (owner, 2026-10-26: only worth it as steps for each transaction). Not yet: an early row the bank never brings (asked after 10 days). Check: tell general *$45 at Casey's, van gas*: budget shows it in vehicles today; once the bank's row is in, it's counted once · **21** ✓ general hands money to the adviser (owner OK'd, 2026-10-26; passed, owner 2026-10-28, tag `step-23b-21`; owner: general had too many finance skills; each domain keeps its own data and rules, general stays small, and for a long money talk open the adviser from Home): an asked agent gets `run_skill` for its own skills (see Claude Code › An ask). general keeps only `gauchat-finances/remember` from finances (to file money facts it hears; its recall still reads finances' memory) and no longer reads transactions; every money question (balances, bills, budget, net worth, recent rows, logging cash, judgment calls) goes to financial-adviser, which gets `budget`. log-transaction, find-bills, budget and net-worth no longer list general in `started_by`, nor transactions in `used_by` (balances and update-accounts still do, to tidy). Cost: a money question through general is a second agent run, about a minute (the adviser runs update-accounts and budget each time). First try (2026-10-28): Claude Code gave up on ask_agent after 60 s and general asked again, so every run happened twice; fixed by the timeout and the shared ask. A newer run of the same skill that asks you to look (budget, net-worth) replaces the older one in Ready for you; the older stays in History. Check: a new general session, *how is the budget going and our net worth* → one ask, one each of update-accounts, budget and net-worth, at most one of each in Ready for you · **11d** sprint history (11b's slice 2): ‹ › on the budget review to step back a sprint (before 10-26: totals only), a category opens its rows · **11f** investment review (owner, 2026-10-26; to do, after 11d): a review of how our investments are doing (E*TRADE and Kraken: each account and holding, what we put in vs what it's worth, how it moved this sprint, against the risk rule) and whether something needs fixing (too much in one thing, money sitting uninvested, an account off its plan); details when we reach it · **22** chat in HQ (owner, 2026-10-28; see Sessions and run_skill in v1 › Chat in HQ), outside in: **22a** ✓ (passed, owner 2026-10-28, tag `step-23b-22a`) Home's Send opens the chat page, the reply as it's written. Check: from Home, *what do you know about me?* to general opens the chat page with your block, general's reply appears word by word in its block, and the session is in general's Sessions; fails if a terminal opens or the reply shows only at the end · **22b** ✓ (passed, owner 2026-10-28, tag `step-23b-22b`) reply in the page; the heading link and back; Send spins (Home, and in the chat until the reply is done), Home's box empty when you come back; a chat HQ closed (restart) picks up again on your reply · **22c** ✓ (passed, owner 2026-10-28, tag `step-23b-22c`) Sessions and History rows and New session open the chat page, past messages shown; *Open in terminal* (under Send). Check: a session from general's Sessions started in a terminal opens its chat page with its past messages as blocks (yours and general's, with their times), and a reply continues it; New session on general's page opens an empty chat page; *Open in terminal* opens the same session in a terminal (HQ's own copy of it closes first); fails if a row opens a terminal or past messages are missing · **22d** ✓ (passed, owner 2026-10-28, tag `step-23b-22d`; the first ask stays stuck in the chat until the Yes/No card, 22h: headless Claude Code turns AskUserQuestion off unless HQ answers it; owner kept the order) what it did as its own blocks (see Chat in HQ › The blocks): what it did, went wrong, warnings. Check: ask general something that makes it read its memory and ask financial-adviser; each shows as its own grey block in order between its words, spinning while it runs; something it isn't allowed shows as a red block with HQ's reason; a run waiting in Ready shows amber; reopening the chat from Sessions shows the same blocks; fails if a raw tool name shows, a refusal isn't red, or the blocks are missing from a past chat · **22e** ✓ (passed, owner 2026-10-28, tag `step-23b-22e`) suggested replies (see Chat in HQ › Suggested replies). Check: ask general something; up to 3 suggestions show above the box, and a click sends it as your reply; fails if the raw suggestion text shows in its block, more than 3 show, or they stay after you send · **22f** ✓ (passed, owner 2026-10-28, tag `step-23b-22f`) charts and tables (see Chat in HQ › Charts and tables). Check: ask general how the budget's going; the budget's bars show under its step (if it asks the adviser instead, the *Asked* step opens the adviser's run); ask for your food spending as a table, then as a chart: a real table, then bars; fails if raw `|` rows or chart JSON show, or a step doesn't open its run · **22g** ✓ (passed, owner 2026-10-28, tag `step-23b-22g`) files and voice (see Chat in HQ › Files and voice). Check: + adds a photo of a receipt; its chip shows in the box and in your block, and the agent reads it; the mic fills the box and sends nothing by itself; a *Wrote* step opens its file; fails if the agent can't see the file or speaking sends anything · **22h** ✓ (passed, owner 2026-10-28, tag `step-23b-22h`) the three asking modes and the Yes/No card (see Chat in HQ › Asking other agents). Check: ask general *Can you show me my budget please?*; a card shows who it asks and the question; Yes and the adviser's answer comes back; on *Ask me every time* a card shows on each ask; on *Don't ask me* no card; fails if the chat gets stuck, or Yes or No don't take effect · **22i** ✓ (passed, owner 2026-10-28, tag `step-23b-22i`) Stop; a chat picked up after an idle stop or HQ restart (see Chat in HQ › Stop and picking up). Check: ask for something long, press Stop: it stops, *You stopped it* shows, and your next message gets a reply; restart HQ, write in the chat: *Picked up where you left off*, and it still knows what was said; fails if Stop leaves the chat stuck or a picked-up chat forgets · **18** front-door renamed (*general*, or the owner's pick) and made a general helper: holds little itself, looks things up and hands work to other agents · **19** a Gmail agent the general helper hands email to · then 9, 10, 12, 13, 15–17. **14** becomes a **monthly review**, not a skill: once a month, a conversation about how we've used HQ and the last sprints, and what to tidy or improve; nothing built for it · **7** ✓ Kraken, its own **`kraken` connector** (owner OK'd, 2026-10-25; passed, owner 2026-10-26, tag `step-23b-7`: run #401 showed *Kraken: $3,496.31* and its 3 holdings, no error line): from run #220 on, Plaid's calls for Kraken failed on Plaid's side (*INTERNAL_SERVER_ERROR*), first its investments, then (run #396) its balance, so Kraken left Plaid (its link removed at Plaid, its `hq-plaid-item-3` key deleted; the plaid page keeps it as *removed*, since its slot isn't given back: 3 of 10 used). `kraken` is HQ's own small MCP server (`hq/kraken.py`, registered in Claude Code as `kraken`, user scope), tool `accounts` (read), with the owner's new read-only key as `hq-kraken` in Credential Manager (Query Funds only; ledgers and withdrawals refused). A connector file's new `rows: live` (beside plaid's `link:`) means a source behind it hands a skill its accounts asked now (`python -m hq.kraken rows`). The new source `gauchat-finances/kraken` is read by update-accounts: Kraken's balance is what its holdings are worth at Kraken's public dollar prices, saved under the same `balance-kraken` and `holdings-kraken` facts, *source: Kraken, through Kraken's own API*. Kraken's buys and deposits (an `investing-kraken` fact) need *Query Ledger Entries* on the key: later. Check: Update shows *Kraken: $3,4xx (was $3,465.93)* and *Kraken holdings: 3 positions*, no Kraken error line; the kraken connector page says On, its tool `accounts` read, used by gauchat-finances/kraken · **8** E*TRADE (Plaid's investments if covered, else statements) + the Roth's type. **As built** (owner OK'd, 2026-10-26): the owner's 21 E*TRADE statements (Brokerage 12/2025–9/2026, Traditional IRA 2–9/2026, Roth IRA 5–9/2026) kept as documents through remember (runs #474–#494, by hand; a copy before it, `memory.before-23b-8.sqlite`): each PDF as is in `files/`, its card with the period's value, money in, markets in $ and about % (money in counted as mid-month), dividends, and each fund's value, cost and gain, plus a page map; never the full account number or address. Facts under new keys, never `balance-` (a past value would close today's Plaid one): `history-e-trade-<account>` (month-end values, money in, return, 2026 dividends) and `funds-e-trade-<account>` (each fund at 9/30 with cost and gain) (runs #495–#499); the Roth is a Roth IRA, all cash (run #500, closes #29). Check: a new general session, *how has VGT done?* and *what's my return this year?* answer from the statements and say which · **9** iCloud calendar · **10** a photos drop folder. Runs by hand for now: **11** the finance update, monthly (replaces *every 2 weeks*): the owner runs it or asks the agent to · **12** financial-adviser: *lean FIRE* → financial independence. Improves itself: **13** clean as it goes (front-door spots duplicates and conflicts on entry) · **14** a regular tidy · **15** a *what I noticed about how you work* list, the owner OKs before saving · **16** suggest-domain · **17** a `routines` subject in life | 1a: in a test domain, remember *10 hens* then *9 hens*: recall shows 9 now and 10 as of yesterday, History shows the memory actions. 1b: tell life about Alison: it asks *save?*, recall finds it, nothing in HQ's git. 2a: *log $5 at Walmart* said to life lands in finances, started by front-door. 2b: counts and net worth match the sheet, goals in life, no account numbers. 2c: *can I afford a $3k sauna kit?* gives pros and cons, three cases, its numbers and how sure. 3: October's report matches the logs. 3b: on Home, *how much is in checking?* to front-door opens a terminal with it already sent and an answer coming; the session shows in front-door's Sessions; a long message grows the box, then scrolls. 4: one list to OK, nothing changes before; then the memory/recall base change OK'd in HQ's Ready for you, a money question to front-door shows one recall and a `used` recall with no Found lines, and *what's in the old budget?* answers with *Old sheet* lines. Then you use it for a week: log spending, the monthly report, a stop and a fix (U2 · U17 · U21). 5–17: each slice's check is written when we reach it |
| 24 | [ ] | **Shake-down** (owner, 2026-10-24). You add a few more domains as you like; what breaks gets fixed. First **24a** homestead (chickens, garden, Malachi, sauna, gear move from life), then **24b** family (owner, 2026-10-25) | You use HQ day to day with no open problems |
| 25 | [ ] | **Stable v1** (owner, 2026-10-24). `python -m hq.v1tests` brings its own test domains (today it leans on the sample CareATC and Gauchat, gone in 23a); every v1 test passes; the commit is tagged `v1.0`. Then v2 starts | The full test run passes on a fresh checkout; `git checkout v1.0` gives the stable version |

## v2 (not in v1)
Needed, but left out while prototyping.
- **Schedule and event triggers,** and the Triggers section on domain pages. v1 starts things by hand, from an agent, as a workflow step, or through `after`.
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
