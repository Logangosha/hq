# HQ Rebuild — Decisions

What HQ must do (use cases), what each component **needs** and **provides** (components), and where HQ stops and Claude Code takes over (boundaries).

The contract is what the component itself declares. What the environment supplies (the runner, the sandbox, the record) is listed separately, outside the contract.

The decisions are split into the files below (owner, 2026-10-28: one file had grown too big).

| File | Holds |
|---|---|
| [overview.md](overview.md) | Overview · Principles · Use cases |
| [components.md](components.md) | General · Agent · Skill · Connector · Workflow · Gate · Trigger · Domain · Domain data · Toolkit · Record |
| [checks.md](checks.md) | Checks C1–C18 |
| [how-v1-works.md](how-v1-works.md) | How each part was built in v1 (the permission hook, sessions and chat, gates, stops, restarts, toolkits, the tester, moving a domain …) |
| [boundaries.md](boundaries.md) | HQ and Claude Code · Runner |
| [display.md](display.md) | Design brief · Structure · Library · Views · Use cases on the canvas |
| [v1.md](v1.md) | v1 · v1 tests |
| [using-hq.md](using-hq.md) | Using HQ: the real domains |
| [build-plan.md](build-plan.md) | Build plan · v2 |
| [groups-and-domains.md](groups-and-domains.md) | Groups → domains → sections: finding and saving top-down, balance, the steps |
| [feature-todo.md](feature-todo.md) | What's not done yet, in the order we plan to do it |

## Contents
| Part | Sections |
|---|---|
| [Overview](overview.md#overview) | [What HQ is](overview.md#what-hq-is) · [Why rebuild](overview.md#why-rebuild) · [Success](overview.md#success) · [Changes](overview.md#changes-from-the-old-hq) · [Big picture](overview.md#the-big-picture) |
| [Principles](overview.md#principles) | |
| [Use cases](overview.md#use-cases) | [Components named](overview.md#components-named-in-the-use-cases) · [Actors](overview.md#actors) · [List](overview.md#use-case-list) · [Other requirements](overview.md#other-requirements) · [Open points](overview.md#open-points) |
| [Components](components.md#components) | [General](components.md#general) · [Agent](components.md#agent) · [Skill](components.md#skill) · [Connector](components.md#connector) · [Workflow](components.md#workflow) · [Gate](components.md#gate) · [Trigger](components.md#trigger) · [Domain](components.md#domain) · [Domain data](components.md#domain-data) · [Toolkit](components.md#toolkit) · [Record](components.md#record) · [Checks](checks.md#checks) |
| [Boundaries](boundaries.md#boundaries) | [HQ and Claude Code](boundaries.md#hq-and-claude-code) · [Runner](boundaries.md#runner) |
| [Display](display.md#display) | [Design brief](display.md#design-brief) · [Structure](display.md#structure) · [Library](display.md#library) · [Views](display.md#views) · [Use cases on the canvas](display.md#use-cases-on-the-canvas) |
| [v1](v1.md#v1) · [Using HQ](using-hq.md#using-hq) · [Build plan](build-plan.md#build-plan) · [v2](build-plan.md#v2-not-in-v1) | [v1 tests](v1.md#v1-tests) |
