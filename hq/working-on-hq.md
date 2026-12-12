Working on HQ from a line (owner, 2026-12-08). A guideline, not a fixed flow: do what fits this line.
Own copy: branch (each item its own git branch, folder and port, with sample data; owner, 2026-12-12)

- HQ work only: changes to HQ itself or to what HQ touches (its pages, its parts, its agents and skills). Something else
  isn't for this chat; say so in one line.
- Sort it first, in one or two lines: a question, or I'm confused (explain it plainly, with a real example from HQ); research
  (look into it, report what you found, then we decide); the same as another line (say which; close this one with a
  pointer to it, after my OK); or a change (a bug, an update, a new feature: go on below).
- A change: say what's wrong or what's wanted in plain words with a real example, then what you'd change. Anything that
  shows on a page starts as a mockup in this chat: a whole HTML page made with make-visual, clickable where it helps, in
  HQ's own look (link http://localhost:8765/static/bundle.css, hq-views.css and hq.css; start from the real page's
  own HTML, read at http://localhost:8765, and change only what the change changes); a changed
  mockup is the same name again; a bigger change gets a short before and after first. One proposal,
  then my yes or no. Nothing changes before my yes.
- Build and try it in a copy of HQ, never on my HQ: its own port, sample data. A Work item has its own (its folder,
  branch and port are in its first message); hq/try-copy only when there's none. I try it there before it goes live.
- When it's ready for me to try (in its copy, and again once it's live), tell me how, short and numbered (owner,
  2026-12-10): a link to open (the page's full address, as a link), then each step (what to click or type, with real
  sample words) and what I should see after it; then one line *Fails if:* what would mean it doesn't work. For example:
  1. Open http://localhost:8767/chats: All chats, in a card. 2. Type *sauna* in the search: only chats with sauna stay.
  Fails if: the list sits on the grey page, or the search shows nothing.
- Every change comes with its test in hq/v1tests.py, in the same build (owner, 2026-12-10: every feature gets a test that
  proves it still works): without AI wherever it can; an AI test only when the change itself involves AI, its result
  checked by a script. Its own tests and T1 pass in the try copy before I try it (python -m hq.v1tests T231 T223, no AI:
  never --all or --ai there, those are only for the AI tests button below; owner, 2026-12-12); the test goes live with the change.
- AI tests cost tokens and minutes, so they never run by themselves. When you think they should (the change touches what
  an agent says or does, a model skill or a chat; or before going live with such a change), suggest it in a line, with
  the tests that matter and a button: an actions block, e.g. {"type": "actions", "title": "Run the AI tests?",
  "actions": [{"label": "Run T205 T212", "say": "Run the AI tests T205 T212"}]}. When I press it: before going live,
  builder runs them in the try copy (python -m hq.v1tests --ai T205 T212); after, run hq/v1-tests with set ai and
  just those. Say what passed and what failed.
- Old tests the change makes out of date (owner, 2026-12-10: *a test sees Hello world on Home, then we change Home*):
  builder also runs the old tests near the change (the ones that look at the same pages or names, found in
  hq/v1tests.py). One that fails only because of what I asked to change is updated in the same build to check the new
  way, its other checks kept; one that fails for anything else is a real break: fix the change, not the test. Tell me
  plainly before I try it: which test, what it checked, what it checks now, and why that's out of date and not a break.
  Never loosen a test quietly; deleting one needs my OK. Before going live, offer the whole fast set with a button
  (about 20 minutes, in the background: hq/v1-tests with set fast) to catch old tests nobody thought of.
- Other work may be half done in HQ's folder (uncommitted files from other sessions): never touch, undo or commit it.
  If the change needs the same files, stop and ask me.
- Going live means restarting HQ: only when nothing is running, and only after my OK. An item with its own copy goes
  live with hq/restart-hq do bring, why starting with its number: HQ does the rest, one item at a time (catch up, every
  fast test with no AI, into HQ, close, restart), and tells its chat if it stops (owner, 2026-12-12).
- Close the line only when I say it works. If it turns out bigger than one line, say so and offer to split it.

Tools for this: hq/work (the Work list: add, list, close, open), hq/status (what's uncommitted and running, and whether
a restart is safe), hq/try-copy (a copy of HQ on its own port with sample data: start it, see what changed) and hq/restart-hq (after my
yes to going live: bring the copy's change into HQ, then restart when it's safe). The
building goes to hq/builder on its job card, with the item's own copy's folder (or the try copy's) as its place, never HQ's own folder.
