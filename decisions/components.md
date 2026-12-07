# HQ Decisions › Components

[All decisions](README.md)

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
| 1 | `work-agent` | `draft-email` | `gmail-work` | [U9](overview.md#use-case-list) · [U1](overview.md#use-case-list) · [U13](overview.md#use-case-list) · [U5](overview.md#use-case-list) |
| 2 | `fitness-coach` | `log-workout` | `drive` | [U3](overview.md#use-case-list) · [R1](overview.md#other-requirements) · [R4](overview.md#other-requirements) |
| 3 | `builder` | `post-stage-comment` | `github` | [U4](overview.md#use-case-list) · [U11](overview.md#use-case-list) · [U6](overview.md#use-case-list) |

### Agent

A persona with a purpose. It does work for you using only what it has been given.

#### Needs (contract)
| Need | What it is |
|---|---|
| Identity | Name, home domain, `description` (its purpose: one field, read by Claude Code and shown by HQ as Purpose), personality |
| Model | Which model runs it |
| Skills | The skills it may run |
| Agents | The agents it may ask. `quiet_asks` (owner, 2026-12-02: *one front door that opens up to a bunch of other doors*): those of them it asks with no Yes/No card, e.g. advisor → financial-adviser for our numbers; every other ask still asks first |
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
MCP doesn't push events. A **watch** trigger listens by polling a Watchable tool on its `every`, remembers where it left off, and fires on anything new that matches. Webhooks can be added later for services that offer them, without changing the contract.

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
  - schedule: { every: Sunday, at: "18:00" }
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
- Changing a trigger is a definition change, small or big as in Principles › Changing parts. **Adding, changing or removing a schedule is small** (owner, 2026-11-15: it reaches nothing new; the part runs with its own data line, gates and pre-approvals, as by hand). Adding a watch, or changing what it watches, is big: it hands data over.
- **Made through part-manager** (owner, 2026-11-14), like any part change. **advisor knows part-manager:** when it notices something we keep doing by hand (*you check the budget every other Sunday*), it suggests a schedule or watch in one line and asks *Send this to part-manager?*; your yes hands part-manager the request, and part-manager makes it the usual way (your OK, or part-rollout for a big one).

#### One mechanism, set per trigger
(owner, 2026-11-14) Schedules and watches are one general mechanism, not a feature per use. What it starts can be anything a part can be: a reminder, a refresh, a check, a review, an action, a skill, an agent, a workflow. **Every choice below is made per trigger, never fixed for all:** how often, how a watch checks, what happens on a match, where the result shows, and what it may do without asking. Examples we want: the bank refresh every morning (quiet), the sprint check-in every other Sunday (shows in Ready for you), the season review, reminders, and a watch on a website (*look at Zillow every 5 minutes for a property like this; show me when one pops up*). Not wanted now: a daily plan (the sprint's *Two weeks* is the day-by-day view, owner 2026-11-16).

#### Needs (contract)
Each entry in `started_by` names exactly what starts it: `human`, `agent`, `workflow`, `schedule` or `watch` (moved into v1, owner 2026-11-06; `watch` was called `event`). A run can also wait for others to finish first with `after` (Runner).

| Entry | What starts it | Fields |
|---|---|---|
| `human` | A user presses start or asks, on any device. Any user; there is no distinction between users | none |
| `agent: <name>` | That agent calls it as a sub-call | the agent's name |
| `workflow: { name, step }` | It runs as that step of that workflow | workflow name, step name |
| `schedule` | A time | `every`, `at`, and the common fields below |
| `watch` | Something new in a source | `source`, `every`, `new`, `filter`, `check`, `on_match`, `max`, and the common fields below |

**`every`** (schedule and watch): `day` · a weekday (`Sunday`) · `hour` · `<n> minutes` (watches) · `<n> weeks` with `from: <date>`, the first day it's due (sprints: `every: 2 weeks, from: 2026-11-08`, the second Sunday of sprint 1). Seasons come with the season review (their dates are decided there). New kinds are added when a real trigger needs one, without changing the shape. **`at`**: a time, `"18:00"`; a watch has none.

**Watch fields:**
- `source`: a named source, as now. A **website is a source too**: a `web` source (a URL, read only), so a watch on Zillow goes through the same rules as one on Gmail (C12).
- `new`: what counts as one item (message, label, file, row, listing).
- `filter`: what counts as a match, in plain words or as a rule (*3+ beds, under $300k, within 30 miles*).
- `check`: how it looks, chosen per watch: `script` (fetch and compare, no tokens; the filter must be a rule; built in 12c-6: the part's own run.py answers `matches`, each a `key` and a `title`, and HQ shows each key once until it stops matching) · `ai` (an AI reads it each time, so any site works, slower and costly) · `both` (the script spots what's new, only new items go to an AI to judge the filter).
- `on_match`: `keep` (show each new match once, keep watching until turned off) or `stop` (show the first match, then turn itself off).
- `max`: AI looks or fires per hour; past it, they wait.

**Common fields** (schedule and watch):
- `input`: what it hands the target (a fixed text for a reminder, the matching item for a watch).
- `show`: where the result goes. `ready` (waits in Ready for you) or `quiet` (History only). Default: whatever the part does when you start it by hand. A run that fails always shows in Ready for you, quiet or not. Other places (the calendar, later notifications) are added when a real trigger needs one.
- **What it may do without asking** isn't a new field: it's the part's own gates and pre-approvals, which can name the schedule or watch as who started it. Something that matters little just does it; anything that matters waits at its gate, as by hand.

**Reminders** are a schedule on a small no-token `remind` skill whose input is the text, `show: ready` (or a calendar line, when we want that). In Ready for you a reminder shows its words with Done; the next time replaces an unread one (12c-5).

**An agent on a schedule** starts a new session with `input: { ask: "…", name: "…" }`: the ask is its first message, the name (optional) its title. By default it waits in Ready for you, opening that chat (12c-5).

#### Provides
| Provides | What it is |
|---|---|
| Fire | Starts its target with the input |
| Control | Turn a schedule or watch on or off, or run it now |
| Status | For a schedule or watch: last checked, last fired, next run, last error, missed times |
| Result | Each fire and the run it started |

#### How schedules and watches run
Only these two need watching. The others wait for a user, an agent or a workflow.
- **Schedule:** the runner checks the clock on a timer and fires when the time comes.
- **Watch:** on its `every`, the runner looks at the source (the connector's Watchable tool, or the web page), asks what's new since last time, applies the filter (by `check`), and fires **once per new match**. It remembers where it left off, so a match it already showed never comes back.
- **Missed times** (owner, 2026-11-14, confirmed): HQ is meant to be always on, but the PC may be off sometimes. A time that passed while HQ was off is **missed**: noted in Status, never caught up. When HQ starts again it simply carries on from the next time.
- **On and off** is control, not a definition change: kept in HQ's own data, not in the part's file (Boundaries › HQ reads and controls). A new trigger starts on.
- **Safe by default:**
  - **A trigger can't go around an agent's list.** It may watch a source only if whatever receives what it hands over can already read that source: for an agent or skill, itself; for a workflow, its first step. See C12. The source may be in another domain, since reading is allowed.
    - ✅ new email in `work/work-email` → `email-reply`, whose first step is `work-agent`, which reads `work/work-email`.
    - ❌ new email in `work/work-email` → a fitness workflow whose first step is `fitness-coach`, which can't read it (R1).
  - Past `max`, the fires wait.
  - Each fire is its own run; runs are parallel (see **Runner**).
  - If a check fails, Status shows the error and nothing fires.

#### Environment (not in the contract)
The runner's timer, each trigger's on or off, and where each watch left off.

#### Examples
The full `started_by` lists are in the examples above.

| # | Target | Trigger |
|---|---|---|
| 1 | `email-reply` | `human`, `work-agent`, plus `watch`: every 5 minutes, a new message in `work/work-email` not sent from it, `check: script`, input the message, at most 10 per hour |
| 2 | `weekly-plan` | `human`, plus `schedule`: every Sunday at 18:00 |
| 3 | `work-item` | `human`, plus `watch`: the label `stage:requirements` is added in `hq/work-items` |
| 4 | `update-accounts` | `human`, its agents, plus `schedule`: every day at 06:00, `show: quiet` |
| 5 | `check-in` (12d) | `human`, plus `schedule`: every 2 weeks from 2026-11-08 at 18:00, `show: ready` |
| 6 | a property search | `human`, plus `watch`: every 5 minutes, new listings in a `web` source (Zillow), `filter`: 3+ beds under $300k near us, `check: both`, `on_match: keep`, at most 10 AI looks an hour |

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
| Where | A local folder, a connector plus a place (e.g. `gmail-work` · inbox), or a link (a URL) HQ can't read inside, e.g. Workday: still trusted, working or drafts like any source, no levels; its Source page links to it. Or a **web page HQ can read** (`where: { web: <url> }`, owner 2026-11-14): read only, never logged in, so a watch can look at it (Trigger › Watch fields) |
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

A package of what a domain can use: general-purpose agents, skills, workflows and gates that any domain can turn on and make its own: a lawyer, a financial planner, a slideshow maker. Write once, use in many domains, without copying.

- **Kept in HQ's files** (`hq/toolkits/<name>/`) but belongs to no domain. Home lists every toolkit.
- **Used only through a domain.** A toolkit never runs by itself. A domain turns it on and gets its own **version** of every part in it, kept in the domain.
- **Workflows and gates too** (owner, 2026-12-07: *a toolkit is a package of functionality a domain uses*). A toolkit's workflow or gate is used **as is**: the domain's version only names it (`from:`, `domain:`), adds nothing, and HQ builds it into the domain's `workflows/` or `gates/`, where it runs as that domain's own. The Build toolkit is the first: `builder` (agent), `build` (workflow), `plan-review` (gate).

#### Needs (contract)
**The toolkit** (`hq/toolkits/<name>/toolkit.md`)
| Need | What it is |
|---|---|
| Identity | Name, one-line purpose |
| Parts | Its base agents, skills, workflows and gates |

Its parts have their own contracts, as a base and as a domain's version: see **Agent › From a toolkit** and **Skill › From a toolkit**.

- **Add, never rewrite.** A version adds to the base and may change its model and budget; it never removes what the base says: its instructions, skills or inputs (C16).
- **HQ builds the real file:** base + version, written into the domain's `.claude/agents/`, `.claude/skills/`, `workflows/` or `gates/`, where it runs. Nobody edits it by hand; HQ rebuilds it whenever the base or the version changes (C17).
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
| Parts | Generic agents, skills, workflows and gates, for domains to turn on and make their own |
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
