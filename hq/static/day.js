// The day page (owner, 2026-11-24): one page for the sprint, the week and the day. Each change is General's plan skill
// as you (brPlan, from brief.js), shown at once and the blocks drawn again. A day tab shows its day in place, no reload.
const dyBox = document.getElementById("br-blocks");
const dyAhead = {};  // each day's Days section, fetched ahead once the page is up, so a tab shows at once
const dySrc = (d) => "/today/blocks" + (d === dyBox.dataset.today ? "" : "?day=" + d);
const dyDaySrc = (d) => "/today/day?day=" + d;  // the Days section alone: about a quarter of the whole page (owner, 2026-12-06)
let dyRound = 0, dyWant = null;
const dyOld = new Set();  // days fetched before a change: still shown at once, fetched again behind
async function dyFetchAhead() {  // one at a time, nearest day first, so a click never waits behind them
  const round = ++dyRound, tabs = [...document.querySelectorAll(".v-dy-tabs .v-wk-tab")];
  const at = Math.max(0, tabs.findIndex((t) => t.dataset.day === brDay));
  tabs.sort((a, b) => Math.abs(tabs.indexOf(a) - at) - Math.abs(tabs.indexOf(b) - at));
  for (const t of tabs) {
    const d = t.dataset.day;
    if (d === brDay || (dyAhead[d] && !dyOld.has(d))) continue;
    if (dyWant) await dyWant;  // a day you clicked goes first
    try { const h = (await (await fetch(dyDaySrc(d))).text()).trim(); if (round === dyRound) { dyAhead[d] = h; dyOld.delete(d); } } catch (e) { return; }
    if (round !== dyRound) return;  // a change came: the next round fetches them again
  }
}
function dyStale() {  // after a change: what was fetched ahead may be old; it still shows at once, and is fetched again
  for (const k in dyAhead) dyOld.add(k);
  dyFetchAhead();
}
function dyPut(html) {  // swap in a day's Days section, open as it was
  const sec = dyBox.querySelector('[data-sec="days"]'), t = document.createElement("div");
  t.innerHTML = html;
  const n = t.querySelector('[data-sec="days"]');
  if (!sec || !n) return;
  const open = sec.classList.contains("hq-op");
  sec.replaceWith(n);
  setFold(n, open);
  swShow();
  brLast = null;  // the page is no longer what HQ last sent whole: the next redraw draws it
}
async function dyDay(a) {
  const d = a.dataset.day, sec = dyBox.querySelector('[data-sec="days"]');
  if (sec && brDay && !sec.classList.contains("v-dy-loading")) dyAhead[brDay] = sec.outerHTML;  // the day you leave shows at once when you come back
  document.querySelectorAll(".v-dy-tabs .v-wk-tab").forEach((t) => { t.classList.toggle("v-wk-on", t === a); t.toggleAttribute("aria-selected", t === a); });
  brDay = d; brSrc = dySrc(d); dyBox.dataset.day = d; dyBox.dataset.src = brSrc;
  history.replaceState(null, "", d === dyBox.dataset.today ? "/today" : "/today?day=" + d);
  if (dyAhead[d] && !dyOld.has(d)) { dyPut(dyAhead[d]); return false; }  // at once
  if (dyAhead[d]) dyPut(dyAhead[d]);  // at once, from before a change; HQ's now follows
  else if (sec) {  // loading: the tab is picked, the day below dims and says so until it's here
    sec.classList.add("v-dy-loading");
    const c = sec.querySelector(".v-count");
    if (c) c.textContent = "Loading " + a.querySelector("b").textContent + " " + a.querySelector("i").textContent + "…";
  }
  const got = fetch(dyDaySrc(d)).then((r) => r.text());
  dyWant = got.catch(() => {});
  try {
    const h = (await got).trim();
    dyAhead[d] = h; dyOld.delete(d);
    if (brDay === d) dyPut(h);  // never a day you've left (owner, 2026-12-06)
  } catch (e) {
    if (brDay === d) { if (sec) sec.classList.remove("v-dy-loading"); brSaid("Couldn't load that day: try again"); }
  }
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
