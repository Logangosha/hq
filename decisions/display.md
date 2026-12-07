# HQ Decisions › Display

[All decisions](README.md)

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
  - **A domain page**, the same for every domain, HQ included: name and one line on top, then folding row sections: Ready for you · Running · Agents · Skills · Workflows · Schedules and watches · Toolkits · Data · History. Go here for the details.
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
- **What History records: workflow runs and skill runs** (and each schedule or watch firing, Started by that trigger). **Talking with an agent is not recorded:** no row, no page. One small exception: **starting a new session with an agent is recorded** (which agent, who started it, when, and the ID that reopens it), never the conversation. A session start shows in two places: on that agent's page (Sessions) and as a row in its domain's History table. **Sessions never show in Running** (owner, 2026-10-14): a session has no real end (any one can be resumed), so Running holds only the runs HQ drives, which start and finish; like Claude Code's own list of past sessions, History is where you go back to one. Either row reopens it in Claude Code. The row reads **agent · the session's name** ("part-manager · Let fitness-coach read goals"). The name is the one Claude Code gives the session; HQ reads it live from the session's file by its ID and never stores it. (owner, 2026-11-22, 12e-8j: a chat in HQ is renamed every 3 exchanges so its name stays up to date; HQ keeps that name in `data/chat-names.json`, used before Claude Code's own name; a name you gave it yourself always wins.) No name yet, or the session is gone: "Session with part-manager". What an agent *does* is: a skill it runs or a workflow it starts gets its own row, Started by that agent. An agent working a workflow step is part of that workflow's run (its Steps), never a row of its own. Maybe later: one agent asking another; keeping chats as a domain's own data if that domain wants it. Not in this version.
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
- **Map** (how the parts connect): built in 12b-2. **Triggers**: see Schedules and watches below.
- **Schedules and watches** (owner, 2026-11-15, picked from mockups in chat): a section of that name in **both places**, each with its own job.
  - **Each domain page** (after Workflows): only that domain's rows. A row: on (●) or off (○) · what it starts · when (*every day 06:00*, *every 5 min*) · next run, or last checked for a watch · from 12c-2 the last run and how it went (✓, failed, missed) or, for a watch, how many it has shown · from 12c-3 **Off**/**On** and **Run now**. A broken line (C20) is off, its reason in red on the row (*off: not a time HQ knows*), and its check waits in Ready for you as usual.
  - **Home** (after Running): the **big picture** of every domain. Four counts on top: schedules · watches · off · need a look (broken, or failed last time). **Coming up:** what's next, soonest first, with its domain. **By domain:** a subsection per domain with its count, closed by default, holding the same rows as that domain's page.

### Use cases on the canvas
The canvas uses four sample domains (owner, 2026-10-15): **HQ · Gauchat Finances** (personal money) **· CareATC** (my job) **· Sundance** (a Unity PC RPG). Every row on a domain page or Home opens its own filled page, on that domain's "details" canvas page; "Details: layers" shows one example per type, with its layers labelled.

| Use case | Where it shows |
|---|---|
| U1 Connector in use | CareATC › Ready for you › *Send reply to Dana* (email-reply › approve; sends through `gmail`) |
| U2 Skill | Gauchat Finances › add-transaction; Result *Added: coffee, $4.50* |
| U3 Agent | any Agent page and its Sessions: financial-adviser, careatc-assistant, sundance-dev, part-manager |
| U4 Workflow | HQ › work-item; History *#54 About pages* |
| U5 Trigger | Schedules and watches: the big picture on Home, each domain's own on its page |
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
