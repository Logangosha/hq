# HQ Decisions › Checks

[All decisions](README.md)

### Checks

HQ checks every file when it starts and whenever a file changes. Checks are a background process, not a page: when nothing is broken you see nothing. A failed check shows up in **Ready for you**, with the file and the reason; it opens a **Stopped** page with no run (Display › Library), and leaves once the check passes. Only the broken part is blocked (calls denied, trigger off) until it's fixed; everything else keeps running.

**Quick clicks** (owner, 2026-11-12): pages reuse the last round of checks until a file they read changes (edited, added, renamed or deleted), so a click no longer waits for every check (it was 5–6 s, up to 4 times a click). The record is checked for logins (C18) on every click, searching only runs that changed. A chat's poll and lookups skip the checks. **Check again** still reads everything (T51).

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
| C12 | **A trigger can't hand data to something that can't read it** (moved into v1, owner 2026-11-06): the target, or a workflow's first step, must read the watched source, a `web` source too | A new email in `work/work-email` would start a workflow whose first step is `fitness-coach`, which can't read it |
| C13 | **Inputs make sense**: each skill or workflow input has a known kind, and a pick-list's `from` source exists and its owner can read it | `send-email` picks its draft `from: work/drafts`, which doesn't exist |
| C14 | **A toolkit base is generic** (Agent and Skill › From a toolkit): no sources on its data line, no `started_by`, `pre_approved` or gates, no workflows, and its skills and agents come from its own toolkit | `legal/lawyer` lists `gauchat-finances/reports: [read]`, or `skills: [add-transaction]` |
| C15 | **A version points at a real base, in a domain that has its toolkit on** | `careatc/comedian` says `from: fun/comedian`, but `careatc`'s `domain.md` doesn't list `fun` in `toolkits`; or `fun` has no `comedian` |
| C16 | **A version adds, never rewrites**: it may add anything (personality, instructions, skills, agents, sources, input choices). Of what the base already says, it may replace only the model and budget; it keeps the rest (instructions, skills, inputs, checks) | Gauchat Finances' `make-slideshow` drops the base's `from` input, or loosens its check |
| C17 | **A version's built file is current**: it equals base + version. If not, HQ rebuilds it before anything runs | the `legal/lawyer` base changed, but `gauchat-finances/.claude/agents/lawyer.md` still has the old text |
| C18 | **No login is written down** (owner, 2026-10-21; T14): nothing that looks like a key, token or password in the record, the repo or any domain folder (data included). Only where it is shows, never the login itself | `sundance/about.md` line 3 holds an Anthropic key (it starts `sk-ant-`) |
| C19 | **Groups form a tree** (owner, 2026-11-12, step 2f; T52): in `groups.yaml` a group is inside one group at most, never inside itself or in a loop, and a domain is in one group only. A group it lists that doesn't exist is C1; a domain that isn't in domains.yaml is left out, as before | `jobs` is inside both `work` and `general` |
| C20 | **A schedule or watch says when, in words HQ knows** (owner, 2026-11-14; Trigger › Needs): `every` is a kind HQ knows (`day`, a weekday, `hour`, `<n> minutes`, `<n> weeks` with `from`), a schedule has an `at` it can read, a watch has a `source`, a `check` and an `on_match` it knows; `check: script` needs a filter written as a rule; a schedule's `input` gives every input its part needs (no default, not optional) and none it hasn't (owner, 2026-11-15, 12c-2). A broken one is off until fixed (only that trigger) | `update-accounts` says `every: Funday`, or a watch says `check: script` with the filter *a nice house* |

**C6 at run time too.** The one `check_permission` hook (P6) sits before every tool call. An act pauses and opens its gate unless a step gate in the run covers it or the agent pre-approved it. An unlabeled connector tool counts as an act, so a new tool is gated before anyone labels it.

**No per-domain allow list.** An agent's data line already names every source it may see, in any domain; a domain it lists nothing from is invisible to it.
