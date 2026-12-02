// The day page (owner, 2026-11-24): one page for the sprint, the week and the day. Each change is General's plan skill
// as you (brPlan, from brief.js), shown at once and the blocks drawn again. A day tab shows its day in place, no reload.
const dyBox = document.getElementById("br-blocks");
const dyAhead = {};  // each tab's blocks, fetched ahead once the page is up, so a tab shows at once
const dySrc = (d) => "/today/blocks" + (d === dyBox.dataset.today ? "" : "?day=" + d);
function dyFetchAhead() {
  document.querySelectorAll(".v-dy-tabs .v-wk-tab").forEach((t) => {
    if (t.dataset.day !== brDay) fetch(dySrc(t.dataset.day)).then((r) => r.text()).then((h) => { dyAhead[t.dataset.day] = h; });
  });
}
async function dyDay(a) {
  const d = a.dataset.day;
  document.querySelectorAll(".v-dy-tabs .v-wk-tab").forEach((t) => t.classList.toggle("v-wk-on", t === a));
  brDay = d; brSrc = dySrc(d); dyBox.dataset.day = d; dyBox.dataset.src = brSrc;
  history.replaceState(null, "", d === dyBox.dataset.today ? "/today" : "/today?day=" + d);
  if (dyAhead[d]) { brKeep(dyBox, dyAhead[d]); swShow(); }  // at once; then as HQ has it now
  await brRedraw(false);
  for (const k in dyAhead) delete dyAhead[k];
  dyFetchAhead();
  return false;
}
dyFetchAhead();
function dyWx(b) {  // the Weather section's day tabs
  const sec = b.closest("[data-sec]");
  sec.querySelectorAll("[data-wx]").forEach((t) => { t.classList.toggle("v-wk-on", t === b); t.setAttribute("aria-selected", t === b); });
  sec.querySelectorAll("[data-wxday]").forEach((d) => { d.hidden = d.dataset.wxday !== b.dataset.wx; });
}
async function dyDone(b) {  // Done planning (owner, 2026-11-24): the morning's steps are done; on a Sunday also the week's
  // Done planning (a plan run). The button goes, a quiet *Planned 7:42* stays: later looks have nothing to press.
  const was = b.outerHTML, now = new Date(), hint = b.nextElementSibling;
  const p = document.createElement("span");
  p.className = "v-pl-why v-dy-planned"; p.id = "dy-done";
  p.innerHTML = '<span class="hq-i" aria-hidden="true">check</span>';
  p.append("Planned " + now.getHours() + ":" + String(now.getMinutes()).padStart(2, "0"));
  if (b.dataset.week) brPlan({do: "week", day: dyBox.dataset.today, state: "done"});
  b.replaceWith(p); if (hint && hint.classList.contains("v-pl-why")) hint.hidden = true;
  try { await brPost("/today/done", {}); brSaid("Planned: it's out of Ready for you until tomorrow"); }
  catch (e) { p.outerHTML = was; if (hint) hint.hidden = false; brSaid("Couldn't save that: try again"); }
}
function dyFocus(f) {
  const t = f.focus.value.trim();
  if (!t) { f.focus.focus(); return false; }
  f.focus.blur();
  brPlan({do: "sprint", sprint: dyBox.dataset.sprint, focus: t});
  return false;
}
function dyAddOpen() {
  const f = document.getElementById("dy-add"), o = document.getElementById("dy-add-open");
  const sec = f.closest("[data-fold]"); if (sec && !sec.classList.contains("hq-op")) setFold(sec, true);  // the board's section opens with it
  f.hidden = false; if (o) o.hidden = true; f.title.focus();
}
function dyAdd(f) {  // a new sprint to-do, with the goal it serves
  const t = f.title.value.trim();
  if (!t) { f.title.focus(); return false; }
  const col = document.querySelector('.v-dy-board .v-pl-col[data-status="to do"]'), c = document.createElement("div");
  c.className = "v-pl-card v-br-new"; c.textContent = t; if (col) col.appendChild(c);
  brPlan({do: "todo", sprint: dyBox.dataset.sprint, title: t, goal: f.goal.value});
  f.title.value = "";
  return false;
}
function dyTodo(b, how) {  // the day's step: a sprint to-do set for yesterday and not done
  const row = b.closest("[data-id]");
  brLeftDone(row);
  brPlan(how === "done" ? {do: "todo", id: row.dataset.id, status: "done"}
    : {do: "todo", id: row.dataset.id, day: how === "today" ? dyBox.dataset.today : "-"});
}
// the board: drag a card to another column to change its status
let dyCard = null;
window.dyDragging = false;
document.addEventListener("dragstart", (e) => { const c = e.target.closest && e.target.closest(".v-dy-board .v-pl-card"); if (c) { dyCard = c; window.dyDragging = true; } });
document.addEventListener("dragend", () => { window.dyDragging = false; document.querySelectorAll(".v-dy-board .v-over").forEach((x) => x.classList.remove("v-over")); });
document.addEventListener("dragover", (e) => { const col = e.target.closest && e.target.closest(".v-dy-board .v-pl-col"); if (col && dyCard) { e.preventDefault(); col.classList.add("v-over"); } });
document.addEventListener("dragleave", (e) => { const col = e.target.closest && e.target.closest(".v-dy-board .v-pl-col"); if (col) col.classList.remove("v-over"); });
document.addEventListener("drop", (e) => {
  const col = e.target.closest && e.target.closest(".v-dy-board .v-pl-col");
  if (!col || !dyCard) return;
  e.preventDefault(); col.classList.remove("v-over");
  const c = dyCard; dyCard = null; window.dyDragging = false;
  if (c.dataset.status === col.dataset.status) return;
  c.classList.add("v-br-new"); col.appendChild(c);
  brPlan({do: "todo", id: c.dataset.id, status: col.dataset.status});
});
