# HQ Decisions › Groups and domains

[All decisions](README.md)

(owner, 2026-11-06; talked through, not built yet. It starts after the [Safety net](feature-todo.md).)

## Why
General, finances, work and health each hold everything about their area, so each one keeps growing. To find something, an agent searches a whole domain at once, which costs context. Instead, HQ saves and finds **top-down**, a few small reads from high to low. It's pictured like a library, but built in plain data words.

## The levels
- **Group:** a name, a one-line summary and what it holds: domains, other groups, or both (owner, 2026-11-06: a group is a composite). Nothing else. It's what you see on Home and what an agent reads first. Today's four domains become groups: **General, Finances, Work, Health**. Later: Homestead, our business.
- **Domain:** something specific (*Tinker*, *Paycom*, *CareATC*, *Cactus Jacks* in Work). A domain *can* have agents, skills, workflows, toolkits and data; each is optional. About 100 domains, not thousands, and domains come and go.
- **Data:** each domain keeps its own small database, `memory.sqlite`, with the same `remember` and `recall`. Other data it has (bank rows, the calendar) keeps its own tables, each with a card saying what it holds and its columns.
- **Section:** today's *subject*, the one label each saved line gets from its domain's fixed list (general's: people, values, goals, place, routines, history, misc). Each section gets a one-line card and a live count from the database.
- **Line:** one saved memory.

```
Work                "my jobs"
  Tinker            "my job at Tinker: pay, schedule, people, documents"
    pay             "what I earn and when"        3 lines
```

## Finding and saving
- **Finding:** advisor reads the group cards, picks one, reads its domain cards, picks one, reads its section cards, then recalls in one section. *How much do I make at Tinker?* → Work → Tinker → pay.
- **Saving:** the same path top-down. When nothing fits, the *Save?* line suggests a new section or domain, and you OK it.
- **One home per line:** a CareATC document lives in the CareATC domain's documents section. *All my documents* is a search across domains, not a domain of its own. Other places point to a line and never copy it.

## Who reads and writes
**Advisor** runs every domain's `remember` and `recall` (true today for all four). A new domain gives advisor both automatically. A domain agent (finance, health, work …) is only for its judgment: you ask it, or advisor hands the question over.

## Balance
The counts on the cards make balance measurable. A section that's too big splits (general's *people*, 79 lines on 11-06), and a domain doing too many jobs splits (homestead out of general). Tiny ones merge, and a dead domain is archived, never deleted. HQ review suggests the change and you OK it; HQ learns spots it from use later.

## Groups inside groups (owner, 2026-11-06)
Why: picking 1 thing out of N takes about log(N) small choices; no design avoids that. So each read stays small and the tree gets deeper, never wider. With about 12 per level, 3 levels hold 1,728 domains and 4 hold 20,000+ (like Dewey's 10 → 100 → 1,000).

```
Work                      Groups: Jobs before · Domains: Tinker, Skills
  Jobs before             Domains: Paycom, CareATC, Cactus Jacks
    CareATC › pay         6 lines
```
*What did I earn at CareATC?* → Home → Work → Jobs before → CareATC → pay: five small reads. A group page shows its groups and its domains as two sections, with a breadcrumb (Home › Work).

### Limits (nudges: HQ review suggests, you OK)
| Level | Aim | Split above | Merge below |
|---|---|---|---|
| Entries in a group (groups + domains) | 3–10 | 12 | 2 |
| Sections in a domain | 3–10 | 12 | 2 |
| Lines in a section | up to 40 | 50 | 3 |
| Depth (groups inside groups) | 1–2 | 4 levels | — |
| A card's summary | 1 line | ~15 words | — |

- 12 cards ≈ 200 words, one glance; 50 lines are recalled whole, no search inside.
- Merging stops chains of one-item groups that add steps for nothing.
- Split by meaning (*Jobs before*, *Children*), never A–M or part 1/2. Splits move lines, never copy (one home per line).
- Search across everything comes later, as a shortcut; the tree stays the home.
- Built in 2f (groups inside groups, owner 2026-11-12: before the splits, so they land in their place once) and 2i (balance uses these numbers).

### 2a, as built (owner, 2026-11-06)
- `groups.yaml` beside `domains.yaml`: each group's title, summary and domains. A domain in no group shows under **Other**; HQ is in none.
- Home: a **Groups** section after Ready for you, closed at first; each row says how many domains and what's ready; **HQ** is its last row.
- A group's page (`/g/work`): back arrow to Home, its summary, a **Domains** section.
- The top bar is only Home, what's ready and a new chat: no page name and no menu (they'd grow with the domains). You get around from Home.
- A group's icon is its first domain's; domain pages keep their header link to About (no back arrow to the group).

### 2b, as built (owner, 2026-11-06)
- Sections live in **Data**, not a section of their own: a section is a label on lines in the domain's one `memory.sqlite`. Memory folds open (go arrow to its page) to one row per section: name · card · live count; it says *4 sections · 26 lines*.
- Cards: `sections:` in each `domain.md` (name: one line). Order: carded ones, then the rest of remember's subjects (card-less), then any subject only lines use. A section with no lines shows 0.
- Counts: lines not archived, read live (read only), never stored. A section's own page of lines: later.

### 2c, as built (owner, 2026-11-10)
- HQ's **look** tool: `look()` gives the groups, `look(group)` its domains, `look(domain)` its sections with card and live count, plus its other data. Cards only, never lines; stamped by the permission hook like HQ's other tools. Only an agent with a recall skill gets it (advisor today).
- Then one recall, in that section.
- In a chat, a turn's looks and recalls are one **Found in** chip, live while it works; it opens to each place's path and steps.

### 2d, as built (owner, 2026-11-12)
- **The Save tray:** what advisor would keep shows in the chat as a tray, outside its words: each line's **Where** (Group › domain › section) and **What**. One line opens as a full card (click its header to shrink it); several are compact rows with **Save all**, and opening one closes the others. A deep where or a long what is cut with … until opened. The tray (and the new-place card) is never the answer: the agent still says in words what it found (owner, 2026-11-13: gmail's crash-claim answer went only into a tray and never reached you; T49, T50).
- **Buttons:** edit (pick another section from a list of every section advisor can save to, change the words), ✕ (not saved, with **Undo** until your next message), ✓ (saved through that domain's remember, the row says *Saved to … #run*).
- **Picking the place:** advisor walks top-down with look, as when finding, then calls HQ's **offer_save** tool (up to 3 lines); HQ checks each line (a domain whose remember it can run, a section that's there or a new one with its card). A plain *save this* still saves at once with remember.
- **A new section:** offered with its one-line card (amber in the tray); your ✓ adds the card to domain.md's sections and the name to the domain's memory remember and recall versions, then HQ rebuilds them.
- **No domain fits:** the line goes to general's misc and the tray says *No good home yet: a new domain sauna in a new group Homestead*; making it is 2e.
- **What you decided** reaches advisor with your next message, once (saved where, or skipped: never offered again in that chat). *Update?* and *Remove?* stay one line in its words. A guide's frame shows in the tray (*What · guides us: dreams*).
- Fixed in the owner's check (2026-11-12, advisor.md in Life, outside git): recall is run with run_skill (advisor had
  tried a recall tool and got *No such tool*); a project with a budget, status or steps and no area of its own goes to
  misc with a new-home hint, even when a goal about it is saved (place is only where we live). Something already saved
  isn't offered again (the dogs, #195).

### 2e, as built (owner, 2026-11-12)
- **advisor proposes, you make it:** a new group, domain or section shows as a card under its reply (HQ's **offer_new** tool), outside its words: **Where**, its one-line **Card**, a domain's **Sections** (each with its card) and what advisor gets (*tinker/remember · tinker/recall*). Edit changes the name, card, group and sections; ✕ skips it (Undo until your next message); ✓ makes it. What you decided reaches advisor with your next message.
- **When:** you ask (*make a Tinker domain in Work*, *start a Homestead group*, *add a shots section to health*); or nothing fits something to save: a section when the domain fits, a domain (in a new group if none fits) when nothing does. For a new domain, advisor offers the line there once you've made it, or to misc if you didn't.
- **A group** is a name, title and card in groups.yaml; it shows on Home, empty until a domain goes in. **A section** gets its card in domain.md and its name in the memory toolkit's remember and recall, as in 2d.
- **A domain** gets its folder beside general (`Life/tinker`): domain.md with its card and sections, its own `memory.sqlite`, the memory toolkit (remember and recall), its line in domains.yaml and its place in its group. advisor gets its remember and recall, and general's recall reads it. No agents, skills or workflows of its own: those come later, by asking. If HQ's checks don't pass, everything is taken back out.
- Groups inside groups (Work › Jobs before) aren't in 2e: they're step 2f.

### 2f, as built (owner, 2026-11-13)
- **groups.yaml:** a group lists the groups inside it with `groups: [jobs]`, next to its `domains:`. A group is in one place only; listed in two, the first wins and C19 (*Groups form a tree*) shows the rest in Ready for you, as it does a loop; a group it lists that doesn't exist is C1.
- **Home** shows only the top groups; a row says what it holds (*1 group · 1 domain*). **A group's page** has **Groups** (when it has any) above **Domains**, and **← Home › Work** at the top, each part a link.
- **Finding and saving:** look() gives the top groups (with how many domains in all), look(group) its groups and its domains, and advisor goes down until it reaches a domain. The Save tray, edit's place list and the new-place card show the whole path: *Work › Jobs › tinker › pay*.
- **Making:** offer_new takes `parent` for a group inside a group (or a domain's new group); edit can move a new group to another group or to the top.
- Fixed in the owner's check: a card with a colon (*Our jobs: the one now, …*) broke groups.yaml and ✓ said *invalid json*; titles and cards are quoted now, a write that doesn't read back is put back, and an error reaches the card in words.

### 2g, as built (owner, 2026-11-13)
- **Every job is a domain** in Work › Jobs, even a small one (owner: they're all my jobs; more goes in later): Tinker (job, pay, hiring, schedule, people), CareATC (job, pay, schedule, contract, people), Paycom (job, pay, people), and UCO research, ODMHSAS, QualityLogic and Cactus Jacks (job, people). Made the 2e way: advisor got each one's remember and recall.
- **work** stays in Work for the career beyond any one job: the résumé, the job search, skills, education, projects. Its card says each job has its own domain in Jobs. A job's pay stays with the job (Tinker › pay), where you'd look for it.
- **The move** (`hq/moving.py`, for 2h too): each line is copied into its section with everything it had (kind, key, dates, uses, pin, its file) and `moved_from: work#4`; then the old line is archived with `moved_to: tinker#1`. A line already moved isn't moved again; a missing section or an archived line stops the move before anything changes.
- 12 lines moved, 3 doubles archived (`double_of`), the newer copy kept: work's 27 live lines are 12 in work and 12 in the jobs. Backups beside each file changed (`.before-2g`).

### 2h, as built (owner, 2026-11-13)
- **Two new groups.** Family: Us (alison, logan, children), Mom's side, Dad's side, Alison's mom's side, Alison's dad's
  side, Friends. Homestead: Compound, Animals, Garden, Homestead plans. 100 lines moved out of general (CareATC coworkers
  to careatc › people); 4 doubles and 1 out-of-date line archived. general keeps who we are, what we value and what has
  no home yet; its empty people and place sections are gone.
- **finances' accounts** re-sectioned within the domain: accounts, balances, statements, things (the move records `was_in`).
- **18 facts wrongly closed** by the old remember bug were reopened (`reopened` in extra).
- **Saving where it lives:** a line offered to general about someone another domain holds is turned back, naming that
  domain and section; `keep_here` lets a line about us as a whole stay (T54).
- **Finding:** see *Finding: top-down reads, search everywhere locates* above (T56). Backups beside each file changed
  (`.before-2h`, `.before-2h-fix`, `.before-reopen`, `.before-locate`).

### 2i Balance in HQ review, as built (owner, 2026-11-13; passed 2026-11-14)
- **When:** in plain *review* and *review everything*, once a domain's lines are done, before the next domain. *review
  everything* lists every section, keeps too. *review auto* never splits or merges: its block says how many sections wait.
- **What HQ flags** (hq/balancing.py): too big, over 60 current lines (a fact a newer one closed is history, not
  counted: balances had 205 lines, 15 current); too small, 1 or fewer after 60 days (a section HQ sees for the first
  time starts its 60 days then, so the new 2g/2h sections get time to grow). Keep as is puts one off for 180 days.
- **What advisor suggests:** split by a word its lines' titles share (each part a new section with a card), merge into
  the section whose card fits, or keep. HQ checks and counts it (*alpha 31 · beta 31*) and draws a card each.
- **The card** (owner, 2026-11-14: more detail, every option): the section, its count and why it's flagged (*too
  small: 1 line or fewer after 60 days*), what it holds (its card), its lines (a few, then *show all 62*), and every
  option, each saying what it does: Split it (the parts named and counted), Split it another way (you say how; advisor
  draws that card again, nothing changes yet), Merge it into (a menu of the domain's other sections, with the count it
  would reach), Keep as is (not asked for 6 months), Not now (asked next review). Advisor's pick starts selected, with
  a blue *Suggested* tag. Sections sit in their own bordered boxes, spaced apart, no shading.
- **Submit** has HQ do what you picked, moving lines the 2g way and updating the sections. HQ refuses a card it didn't
  draw, a split it didn't suggest, a merge into a section that isn't there, or another way without how (T57). Then the
  block turns into *Done · balance of gauchat-finances* (green), a row for each section saying what was done
  (*Split spending into alpha (31) and beta (31)*, *spending is gone*); HQ keeps it, so the chat shows it done later too.
- An error on a suggestion shows advisor the exact shape expected (it wrote `pick` and `parts` and took 4 tries).
- **HQ holds the step, not only the rules** (owner, 2026-11-13: in a try, advisor closed finances with 62 lines in
  spending and never showed the cards): hq/review won't close a domain that has flagged sections this review hasn't
  balanced yet; it says what's flagged and to run balance first (T57). A balance run isn't a review of the domain's
  lines: it doesn't mark the domain done or drop the saved Talk lines (it did, so the next review skipped finances).
- **Every domain is reviewed**, in the review block's order, not only the first four (advisor's rules said four).
- Fixed on the way: finances' update-accounts and balances skills saved new balances to accounts while 2h had moved
  the old ones to balances; they save to balances now. General's recall no longer reads other domains, so their
  memory sources no longer list it (C4 would have blocked them).

### 2j Archive or merge a domain, as built (owner, 2026-11-14; passed 2026-11-14)
- **One word, Archive** (owner, 2026-11-14): not retire.
- **Part of HQ review, not the domain's page** (owner, 2026-11-14). Once a domain's sections are balanced, a domain
  quiet for 90 days (nothing saved or read: no run there, no line used, domain.md unchanged) isn't done until
  hq/review draws its *Archive or merge* card (`archive` yes, advisor's `pick` and `why`); HQ holds the step as it does
  for balance. *archive paycom* to advisor draws the same card anytime. Never HQ or general (HQ needs them), an
  archived one, or one with a run going. *review auto* never archives.
- **The card:** the domain, its lines, the *quiet: nothing saved or read in 120 days* tag, what it holds, and four
  options, starting on advisor's (blue *Suggested*): Archive it, Merge it, Keep as is (not asked for 6 months), Not
  now (asked next review). Submit has HQ do it; only a card HQ drew can be answered, once. The card turns into *Done ·
  paycom* (green) and the reply goes to advisor: *Archive or merge paycom: Archived paycom (HQ did it) · go on* (T60).
- **Archive it:** `archived: <date>` in its domain.md (hq/archiving.py). It's gone from Home, its group, Talk, saving
  (offer_save refuses it) and review; nothing moves. Its lines stay: search everywhere still finds them, tagged
  *(archived)*, and its recall still reads them. Its page says *Archived November 14, 2026* with **Bring back**; its
  group's page has a folded *Archived* list, each with Bring back, which puts it back in its place.
- **Merge it:** each section with lines goes where its one menu says: any section of any other domain (grouped by
  domain, its own group's first), or *+ new section* in a domain (owner: into several domains, one menu, kept short).
  HQ starts each on a section of the same name, else a new one. A new section shows a name box: its own name, or
  *login-paycom* when that domain has it already (a section is one lowercase word); a taken or empty name is refused.
  HQ makes the new sections (its card along), moves the lines the 2g way, then archives the empty domain; its folder
  and database stay. Its page shows what was done under Bring back.

### Finding: top-down reads, search everywhere locates (owner, 2026-11-13)
- Two ways to find, one section read at a time. Top-down when the question points to a place: look → group → domain →
  section, then that domain's recall with its subject. Search everywhere when it doesn't (a name, a thing) or top-down
  found nothing: look with words says where lines are (group › domain › section, how many, a title or two), never the
  lines; then read the best place. Why: reading every domain's lines gets noisy as lines grow; locating doesn't.
- General's plain recall reads only general's own lines (its data line lists general/memory only).
- The chat's Found in chip: one row per step (a search, a read, a look); a step that found lines opens to where they
  are, groups as folders holding domains as books, each with how many lines. Header: Found in N domains · M steps (T56).

## Steps
Each one adds its own tests to the safety net.

| Step | Adds | Check |
|---|---|---|
| ✅ 2a Groups | the four groups, each holding today's domain with a summary line; Home shows groups (mockup first); nothing moves | Home shows 4 groups, and one opens to its domain (passed 2026-11-06, T45) |
| ✅ 2b Section cards | a card and a live count for each subject, on the domain page | Work: *jobs 15 · skills 7 · projects 2 · education 2* (passed 2026-11-06, T47) |
| ✅ 2c Finding top-down | advisor walks group → domain → section → recall | the Tinker pay question answered in a few small reads, with the path shown (passed 2026-11-10, T48) |
| ✅ 2d Saving top-down | remember picks the path; a new section or domain suggested when nothing fits | something new is told, and where it would go is shown (passed 2026-11-12, T49) |
| ✅ 2e A new domain, easily | *make a Tinker domain in Work* creates the database, sections, and advisor's remember and recall; also a new group or section | Tinker shows under Work (passed 2026-11-12, T50) |
| ✅ 2f Groups inside groups | a group holds groups and domains (groups.yaml `groups:`); a group's page shows both, with Home › Work at the top; look, the Save tray and the new-place card walk and show every level; offer_new makes a group inside a group; groups.yaml that isn't a tree shows in Ready for you (owner, 2026-11-12: before the splits, so they land in their place once) | Work shows a Jobs group, Jobs opens under Home › Work, and advisor finds a line through it (passed 2026-11-13, T52; your Jobs made in Work, its domains come with 2g) |
| ✅ 2g Split Work | a sketch with the real lines, then the move into a domain for every job (owner, 2026-11-13: all seven, even small ones) in Work › Jobs (copy first, old lines archived) | nothing lost or doubled (passed 2026-11-13, T53) |
| ✅ 2h Split General | the same for General; a look at finances' *accounts* (244 lines) | *people* spread into its new domains (passed 2026-11-13, T54, T56; T55 with AI) |
| ✅ 2i Balance in HQ review | a section too big, too small or in the wrong place → split, merge or move, which you OK | *review* suggests a real one (passed 2026-11-14, T57) |
| ✅ 2j Archive or merge a domain | archive or merge a domain, keeping its data, asked in HQ review | a test domain archived, its lines still found (passed 2026-11-14, T60) |
