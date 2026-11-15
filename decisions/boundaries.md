# HQ Decisions › Boundaries

[All decisions](README.md)

## Boundaries

### HQ and Claude Code
- **Claude Code is the engine.** It runs every agent and skill. Agents, skills, connectors (MCP), hooks and permissions are its files.
- **HQ is the window.** It shows every domain and part (how they connect, the Map: v2), and what's running or waiting, so no one has to read files. Views: Home and the domain pages, each part's page, each run's page, Ready for you, History (see Display).
- **HQ reads and controls, never edits.** Control means start, stop, pause, resume, decide a gate, or turn a schedule or watch on or off, or run it now. One exception, with no judgment in it: HQ builds each toolkit version's real file (base + version) into its domain's `.claude/` folder, from definitions you already OK'd (Toolkit). A change to a definition goes through HQ's `part-manager`: small ones with your OK, big ones through `part-rollout` (Principles › Changing parts). `work-item` is for code.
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

#### Schedules and watches
On a timer, the runner fires every due `schedule` trigger, once per due time, and looks at every due `watch` (Trigger › How schedules and watches run). If the server was off when one was due, it's **missed**: not fired later, just noted in the trigger's Status (owner, 2026-11-14, confirmed: HQ is meant to be always on; after the PC was off it carries on from the next time, no catch-up). A trigger that's off is skipped; on or off is kept in HQ's own data.

#### Human controls (U12, U17)
- **Pause:** the current step finishes, then the run holds.
- **Resume:** carries on from where it held.
- **Stop:** ends it now; the current step is cancelled; state `stopped`.
- **Send back to a step, with a comment:** that step runs again with the comment as its `comment` input, then the run follows its paths as normal. Later steps' outputs are replaced as they re-run. **Send-backs don't count against the loop limit**, which only stops agents bouncing work back and forth.
