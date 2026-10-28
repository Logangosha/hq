# A domain, one level down

What a domain holds and how its parts use each other. Example: **fitness**.

```mermaid
flowchart LR
  You([You])
  Agent[Agent<br/>fitness-coach]
  Skill[Skill<br/>log-workout]
  Workflow[Workflow<br/>weekly-plan]
  Gate{Gate<br/>approve}
  Source[(Source<br/>workouts)]
  Conn([Connector<br/>Drive])

  You -- session --> Agent
  You -- Run --> Skill
  You -- Start --> Workflow
  Agent -- runs --> Skill
  Agent -- starts --> Workflow
  Workflow -- step --> Agent
  Workflow -- step --> Gate
  Gate -- OK · No · Change --> You
  Agent & Skill -- read · write --> Source
  Source -. lives in .-> Conn
```

| Part | Is | Use it when |
|---|---|---|
| Skill | One job, done the same way each time (script or model) | "Log: run, 30 min" |
| Agent | Someone to talk to, with judgment across skills | "Plan around my sore knee" |
| Workflow | Steps, waits for you, can take days | The weekly plan, every Sunday |
| Gate | A stop for your OK | Before the plan is saved |
| Source | Data the domain owns: trusted, working or drafts | The workout log |
| Connector | A door to an outside service, kept by HQ | Drive, Gmail, GitHub |

An agent can also ask another agent, and a part may reach another domain only as that domain's files allow ([Crossing domains](../decisions/components.md#general)).
