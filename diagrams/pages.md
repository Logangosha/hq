# HQ pages, one level down

Every page is built from one library of parts ([Display](../decisions/display.md#display); mockups on the [Design canvas](https://claude.ai/artifact/Ua5mbQy7RSky1CtSC9na8J)).

```mermaid
flowchart LR
  Home[Home<br/>Ready for you · Running ·<br/>Connectors · Settings]
  Domain[Domain page<br/>Ready for you · Running · Agents ·<br/>Skills · Workflows · Data · History]
  Details[Details page<br/>one per part or run, by type]
  CC([Claude Code<br/>terminal])

  Home -- top bar --> Domain
  Home -- a row --> Details
  Domain -- a row --> Details
  Details -- New session · a past session --> CC
```

| Page | Shows | Buttons |
|---|---|---|
| Home | Everything across domains; view only | none |
| Domain page | One domain's parts, what's running and its history | none |
| Details page | Fixed sections from HQ, then the agent's part; the type decides which | Set by the type: OK/No, Stop/Resume, Run, Start, New session… |
