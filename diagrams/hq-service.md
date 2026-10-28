# HQ service, one level down

The always-on program on your PC. Five parts inside; the grey ones are the neighbours from [the big picture](../decisions/overview.md#the-big-picture).

```mermaid
flowchart LR
  Pages([HQ pages])
  CC([Claude Code])
  Files([Domains: files])

  subgraph Service[HQ service]
    Runner[Runner<br/>starts runs, moves steps,<br/>survives a restart]
    Gates[Gates<br/>wait for your OK]
    Guard[Permission check<br/>before every tool call]
    Checks[Checks<br/>C1–C12 on every file]
    Record[(Record<br/>who did what, when)]
  end

  Pages -- start · stop · pause --> Runner
  Pages -- OK · No · Change --> Gates
  Runner -- run a step --> CC
  CC -- may I? --> Guard
  CC -- start · ask · run --> Runner
  Runner -- reached a gate --> Gates
  Guard -- needs your OK --> Gates
  Checks -- read --> Files
  Runner & Guard -- write --> Record
  Gates & Checks -- Ready for you --> Pages
```

| Part | Does | Details |
|---|---|---|
| Runner | One run = one start of a workflow, skill or session; states blocked · queued · running · waiting · paused · done · stopped | [Runner](../decisions/boundaries.md#runner) |
| Gates | Hold a run until a person decides; show up in Ready for you | [Gate](../decisions/components.md#gate) |
| Permission check | One Claude Code hook: allowed, denied, or ask (a gate) | [HQ and Claude Code](../decisions/boundaries.md#hq-and-claude-code) |
| Checks | Read every file on start and on change; a broken part is blocked | [Checks](../decisions/checks.md#checks) |
| Record | One SQLite database; History shows it | [Record](../decisions/components.md#record) |
