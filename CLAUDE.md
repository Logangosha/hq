# HQ v1 — Instructions for Claude

The `decisions/` folder is the only document describing the system (start at `decisions/README.md`, one file per part). Read what applies before changing anything; the canvas (linked in `README.md`) shows how the pages look.

## How we build
- Follow `decisions/build-plan.md`: one step at a time, forward only. Never go back to an earlier step; steps can be split, the order stays.
- Each step ends with something the owner can see and try. The owner is QA: a step is checked off only on their OK, and only then does the next one start. If it fails, fix it inside the same step.
- Each step says how it's checked (what to look at, what would make it fail) plus the v1 tests it must pass.
- Thin slices, not layers: each step (and each piece inside it) adds a small bit of back end together with the bit of page that shows it, so the owner can try it at once. Never build all the back end first and wire up the pages later.
- Keep the Build plan checkboxes current. When the owner passes a step: tick its box, commit, tag the commit `step-N`. Record new decisions in the matching `decisions/` file as they're made. Keep `decisions/feature-todo.md` in step: a passed item leaves it, a new one goes in at its place in the order.
- **Safety net** (owner, 2026-11-06): every feature we build comes with a test that proves it still works, added to `hq/v1tests.py` in the same step. Tests run without AI wherever they can: you run them and read the result, nothing else. Where only an AI can do the thing, an AI test runs it and a script checks the result against what we expected (kept small, `--all`). For a small change, run only its own tests (`python -m hq.v1tests T45`; T1 always runs too). Ask the owner first, then run the whole fast set, `python -m hq.v1tests` (no AI, about 15 minutes as of 2026-11-21, run it in the background, in a scratch copy: never the owner's HQ or domains), after a few items are checked off and their new tests pass, and say it passed (owner, 2026-11-06).
- **Every feature is tracked** (owner, 2026-12-03): anything new you can click, open, type in or drag gets its name in `hq/elements.py` in the same step (T182 fails without it).
- The old HQ (branch `main`) is a reference only. Don't copy from it blindly and don't use its Work Items.

## How the owner works
- One thing at a time, top-down. A short plain summary with real examples, what you'd change, their OK, then the change. "Make all fixes, next" means go.
- Keep replies short; quote what matters instead of sending them to files. Give a recommendation, not a menu. Options are shown as a quick visual mockup; a structural change gets a before/after outline first.
- Anything that shows on a page starts as a quick visual in the chat, clickable where it helps. The owner goes to the real version only once you've agreed how it should look, so don't send them to HQ or the browser pane to see it before that; when they ask to preview, show the visual here.

## Ask first before
- Pushing, creating repos, or deleting anything.
- Touching real personal data (sample data until step 23).
- Never store passwords, keys or secrets in git.
