# HQ Decisions › Overview, principles and use cases

[All decisions](README.md)

## Overview

### What HQ is
**A private control center, on a computer you own, where a household or small group builds, runs and trusts its own AI helpers.** Life is split into **domains** (work, fitness, finance, HQ itself). Each domain has its own **parts**: agents to talk to, skills that do one job, workflows that chain steps and wait for your OK, and the data they use. General-purpose agents and skills live in **toolkits** (a lawyer, a slideshow maker), which any domain can turn on and make its own. Claude Code does the work; HQ shows everything, runs what must keep going in the background, asks before anything irreversible, and writes down what happened.

- **In:** domains · your own parts in each · toolkits of shared parts · starting things by hand, from an agent or after other runs · approvals (gates) · who may touch what · the record · one web page to see and steer it all
- **Out:** a service for strangers (multi-tenant) · roles beyond "member" · its own AI engine (Claude Code is the engine) · a visual agent builder · chat between people · a code editor
- **Later (v2):** the phone · notifications · palette and dark mode · workflows in toolkits and Claude Code plugins as toolkits (see [v2](build-plan.md#v2-not-in-v1))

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
Six parts. Each arrow is the one way they talk. Inside views, one level down: [diagrams/](../diagrams/).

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
| **HQ pages** | One web page: Home, a page per domain, a page per part and per run | [Display](display.md#display) · [diagrams/pages.md](../diagrams/pages.md) |
| **HQ service** | Always-on program on your PC: runs workflows, holds gates, checks files, keeps the record, answers every "may I?" | [Runner](boundaries.md#runner) · [diagrams/hq-service.md](../diagrams/hq-service.md) |
| **Claude Code** | The engine: every agent and skill is a Claude Code file and runs there | [HQ and Claude Code](boundaries.md#hq-and-claude-code) |
| **Domains** | A folder per area of life: its parts and its data. Some parts are its own versions of toolkit parts (generic agents and skills kept in HQ) | [Domain](components.md#domain) · [Toolkit](components.md#toolkit) · [diagrams/domain-parts.md](../diagrams/domain-parts.md) |
| **Connectors** | Doors to outside services (MCP servers), with your logins | [Connector](components.md#connector) |

## Principles
- **Blended with Claude Code.** Anything HQ does can also be done in Claude Code with its agents and skills. HQ is where you see everything, plus what needs a background service: polling, workflows that wait for days, the gate inbox. Early parts (e.g. a first `agent-builder` agent) may be made directly in Claude Code until HQ can make them itself.
- **Workflows are readable step lists, not code.**
- **Use the lightest part that does the job:**
  - Script skill: the same job every time, no AI (log "coffee, $4.50").
  - Model skill: the same job, with a little judgment (draft an email).
  - Agent: a conversation, or judgment across several skills (fitness coach).
  - Workflow: several steps, a wait for a human, or a run on a schedule or event (weekly plan).
- **Changing parts: two speeds, both through HQ.** HQ's `part-manager` agent and its `add-part`, `change-part` and `remove-part` skills change definitions in any domain. The part manager picks the speed; if unsure, big; you can always ask for big.
  - **Big** if it adds or removes a part, or changes what a part can reach (data line), start or be started by (`skills`, `agents`, `workflows`, `started_by`; a schedule line aside, see Small), accept (a skill's inputs or checks) or skip (`pre_approved`), how a workflow flows (steps, paths, gate choices) or what a trigger watches. Goes through `part-rollout`: proven by a separate tester, then your review.
  - **Small** otherwise (wording, personality, a number, the model, or adding, changing or removing a schedule: owner, 2026-11-15, a schedule reaches nothing new and the part's own gates still apply; a watch stays big): the skill shows you the draft and check results in the `small-change` rule gate; your OK makes it live.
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
| P10 | Display: what people see and use | **Decided** (2026-10-14): see [Display](display.md#display) and its Views; mockups on the Design canvas. Phone, palette and dark mode: v2. How outputs are shown back (text, files, graphs, images: output types), and what a person can see, use and reach from the interface. Parked from the Workflow input/output work. |
