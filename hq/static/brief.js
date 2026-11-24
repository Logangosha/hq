// The morning brief (D2, owner 2026-11-23): today's list ticks in place (the save follows); the blocks are drawn again
// after a change, and every few seconds, so one the chat made shows (the ones it touched flash).
const brPost = (url, data) => fetch(url, {method: "POST", headers: {"x-hq-fetch": "1"}, body: new URLSearchParams(data)});
let brDay = document.getElementById("br-blocks").dataset.day, brSrc = document.getElementById("br-blocks").dataset.src;  // the week plan changes them
const brSaid = (t) => { document.getElementById("br-upd").textContent = t; };
let brLast = null;
fetch(brSrc).then((r) => r.text()).then((t) => { brLast = t.trim(); });
async function brRedraw(flash) {
  const html = (await (await fetch(brSrc)).text()).trim();
  if (html === brLast) return;
  brLast = html;
  const box = document.getElementById("br-blocks"), old = {};
  box.querySelectorAll("[data-k]").forEach((b) => { old[b.dataset.k] = b.innerHTML; });
  box.innerHTML = html;
  swShow();
  if (!flash) return;
  let changed = false;
  box.querySelectorAll("[data-k]").forEach((b) => {
    if (old[b.dataset.k] !== undefined && old[b.dataset.k] !== b.innerHTML) {
      changed = true; b.classList.add("v-br-flash"); setTimeout(() => b.classList.remove("v-br-flash"), 1200);
    }
  });
  if (changed) brSaid("updated " + new Date().toTimeString().slice(0, 5));
}
let brQueue = Promise.resolve();  // the list changes at once (owner, 2026-11-23: no lag); the saves follow one by one
function brPlan(data) {
  brQueue = brQueue.then(async () => {
    const r = await (await brPost("/d/general/plan", Object.assign({back: "/d/general/today"}, data))).json();
    if (!r.ok) brSaid(r.said);
  }).catch(() => brSaid("Couldn't save that: try again"));
  const mine = brQueue;
  mine.then(() => { if (mine === brQueue) brRedraw(false); });
}
function brTodoBox() {  // Today's checklist (made when the day had nothing yet)
  let box = document.getElementById("br-todo");
  if (!box) { const none = document.getElementById("br-none"); box = document.createElement("div"); box.className = "v-pl-box"; box.id = "br-todo"; none.replaceWith(box); }
  return box;
}
function brCount() {
  const all = document.querySelectorAll("#br-blocks .v-br-it"), done = document.querySelectorAll("#br-blocks .v-br-it.v-br-done");
  document.getElementById("br-count").textContent = done.length + " of " + all.length + " done";
}
function brTick(b) {  // a list item, a calendar event or Suzy's pick (kept as a tick for the day), or a sprint to-do
  const row = b.closest(".v-br-it"), on = b.dataset.to === "done", st = on ? "done" : "to do";
  row.classList.toggle("v-br-done", on);
  b.firstChild.textContent = on ? "check_box" : "check_box_outline_blank";
  b.dataset.to = on ? "to do" : "done";
  brCount();
  const k = row.dataset.kind;
  brPlan(k === "todo" ? {do: "todo", id: row.dataset.id, status: st}
         : k === "ref" ? {do: "item", title: row.dataset.title, day: brDay, ref: row.dataset.ref, status: st}
         : {do: "item", id: row.dataset.id, status: st});
}
function brDrop(b) {  // ✕ on any row (owner, 2026-11-23), after a quiet second tap: a list item or a calendar event off this
  // day's list (the calendar keeps it), Suzy's pick cleared, a sprint to-do's day taken off (it stays in the sprint)
  if (!b.classList.contains("v-br-sure")) {
    const was = b.innerHTML;
    b.classList.add("v-br-sure");
    b.textContent = "Remove?";
    setTimeout(() => { if (b.isConnected && b.classList.contains("v-br-sure")) { b.classList.remove("v-br-sure"); b.innerHTML = was; } }, 3000);
    return;
  }
  const row = b.closest(".v-br-it"), k = row.dataset.kind;
  row.remove();
  brCount();
  brPlan(k === "todo" ? {do: "todo", id: row.dataset.id, day: "-"}
         : k === "ref" && row.dataset.slot ? {do: "suzy", day: brDay, slot: row.dataset.slot, title: ""}
         : k === "ref" ? {do: "item", title: row.dataset.title, day: brDay, ref: row.dataset.ref, status: "dropped"}
         : {do: "item", id: row.dataset.id, status: "dropped"});
}
// Yesterday's leftovers (D4, owner 2026-11-23): Bring to today moves one onto today's list, Let go drops it; at once.
function brLeftDone(row) { const box = row.parentNode; row.remove(); if (!box.querySelector(".v-br-lo")) box.remove(); }
function brBring(b) {
  const row = b.closest("[data-id]"), t = row.firstChild.textContent;
  const day = document.getElementById("br-blocks").dataset.today || brDay;  // the day page: to today, whichever tab is open
  if (day === brDay) {
    const box = brTodoBox();
    const it = document.createElement("div");
    it.className = "v-pl-li v-br-it v-br-new";
    it.innerHTML = '<span class="hq-plain v-br-tick"><span class="hq-i" aria-hidden="true">check_box_outline_blank</span></span><span class="v-br-tx" style="flex:1"></span>';
    it.lastChild.textContent = t;
    box.appendChild(it);
  }
  brLeftDone(row);
  brCount();
  brPlan({do: "item", id: row.dataset.id, day: day});
}
function brLetGo(b) { const row = b.closest("[data-id]"); brLeftDone(row); brPlan({do: "item", id: row.dataset.id, status: "dropped"}); }
function brAdd(f) {
  const t = f.title.value.trim();
  if (!t) return false;
  const box = brTodoBox();
  const row = document.createElement("div");
  row.className = "v-pl-li v-br-it v-br-new";
  row.innerHTML = '<span class="hq-plain v-br-tick"><span class="hq-i" aria-hidden="true">check_box_outline_blank</span></span><span class="v-br-tx" style="flex:1"></span>';
  row.lastChild.textContent = t;
  box.appendChild(row);
  brCount();
  brPlan({do: "item", title: t, day: brDay});
  f.title.value = "";
  return false;
}
// Suzy's block (D3, owner 2026-11-23): one dropdown for each pick; the pick shows at once, the save follows.
function szOpen(b) {
  const dd = b.nextElementSibling, was = !dd.hidden;
  document.querySelectorAll("#br-blocks .v-sz-dd").forEach((d) => { d.hidden = true; });
  dd.hidden = was;
}
function szPick(o) {
  const row = o.closest("[data-slot]"), v = row.querySelector(".v-sz-v"), t = o.dataset.title;
  if (t && t !== "-") { v.innerHTML = ""; v.append(t); const tag = o.querySelector(".v-sz-t"); if (tag) v.append(tag.cloneNode(true)); }
  else if (o.dataset.title === "-") v.innerHTML = '<span class="v-sz-free">None</span>';  // kept free: the calendar doesn't fill it
  else v.innerHTML = '<span class="v-sz-none">Pick one</span>';
  o.closest(".v-sz-dd").hidden = true;
  row.classList.add("v-br-new");  // held until it's saved, so a redraw doesn't undo it
  if (row.dataset.day) { swSug = swSug.filter((x) => !(x.day === row.dataset.day && x.slot === row.dataset.slot)); row.classList.remove("v-sw-sug"); }
  brPlan({do: "suzy", day: row.dataset.day || brDay, slot: row.dataset.slot, title: t});  // Suzy's week: each row has its day
}
document.addEventListener("click", (e) => { if (!e.target.closest(".v-sz-row")) document.querySelectorAll("#br-blocks .v-sz-dd").forEach((d) => { d.hidden = true; }); });
const brBusy = () => document.querySelector("#br-blocks .v-br-new") || document.querySelector("#br-blocks .v-sz-dd:not([hidden])") || window.dyDragging
  || (document.activeElement && document.activeElement.closest && document.activeElement.closest("#br-blocks input, #br-blocks select"));  // typing or dragging on the day page
setInterval(() => { if (!document.hidden && !brBusy()) brRedraw(true); }, 5000);
// The week plan (owner, 2026-11-23): a sprint to-do picked on a day gets that day.
function wkSprint(s) {
  if (!s.value) return;
  const box = brTodoBox(), row = document.createElement("div");
  row.className = "v-pl-li v-br-it v-br-new";
  row.innerHTML = '<span class="hq-plain v-br-tick"><span class="hq-i" aria-hidden="true">check_box_outline_blank</span></span><span class="v-br-tx" style="flex:1"></span>';
  row.lastChild.textContent = s.options[s.selectedIndex].text.replace(/ \(\w{3}\)$/, "");
  box.appendChild(row);
  brCount();
  brPlan({do: "todo", id: s.value, day: brDay});
  s.options[s.selectedIndex].remove();
  s.selectedIndex = 0;
}
// Suzy's week, a block (owner, 2026-11-23): Plan with AI suggests picks for the empty ones (her rules checked by a
// script), shown dashed with why until Keep all; a redraw keeps them.
let swSug = [];
function swShow() {
  const bar = document.getElementById("sw-bar");
  if (!bar) return;
  document.querySelectorAll(".v-sw-cell.v-sw-sug").forEach((c) => c.classList.remove("v-sw-sug"));
  for (const x of swSug) {
    const c = document.querySelector(`.v-sw-cell[data-day="${x.day}"][data-slot="${x.slot}"]`);
    if (!c || !c.querySelector(".v-sz-none")) continue;
    const v = c.querySelector(".v-sz-v");
    v.innerHTML = "";
    v.append(x.title);
    if (x.why) { const w = document.createElement("span"); w.className = "v-sw-why"; w.textContent = x.why; v.append(w); }
    c.classList.add("v-sw-sug");
  }
  bar.hidden = !swSug.length;
  if (swSug.length) document.getElementById("sw-said").textContent = swSug.length + " suggested, her rules checked: keep them or change any";
}
async function swAsk(b) {
  b.disabled = true;
  const was = b.lastChild.textContent;
  b.lastChild.textContent = "Planning…";
  brSaid("Plan with AI: thinking (about half a minute)…");
  try {
    const sun = document.querySelector(".v-sw").dataset.sun;
    const r = await (await brPost("/suzy/week/suggest", {day: sun, ask: document.getElementById("sw-ask").value})).json();
    swSug = r.items || [];
    brSaid(swSug.length ? "" : (r.said || "Nothing to suggest: no empty ones"));
    if (r.left_out) brSaid(`Left out ${r.left_out} that broke her rules`);
  } catch (e) { brSaid("Plan with AI didn't answer: try again"); }
  const nb = document.getElementById("sw-ai");
  if (nb) { nb.disabled = false; nb.lastChild.textContent = was; }
  brLast = null;
  await brRedraw(false);
  swShow();
}
async function swKeep(b) {
  b.disabled = true;
  const picks = swSug.filter((x) => { const c = document.querySelector(`.v-sw-cell[data-day="${x.day}"][data-slot="${x.slot}"]`); return c && c.classList.contains("v-sw-sug"); });
  swSug = [];
  brSaid("Keeping…");
  const r = await (await brPost("/suzy/week/keep", {day: document.querySelector(".v-sw").dataset.sun, picks: JSON.stringify(picks)})).json();
  await brRedraw(false);
  brSaid(r.said);
}
function swDrop() { swSug = []; brLast = null; brRedraw(false); }
