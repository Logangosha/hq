// A sprint's to-dos (12d-2), shared by the sprint page and the check-in (12d-4): the panel, the Board and Two weeks,
// each change saved in the background and the card drawn again in place (no page reload).
let PL = document.querySelector(".v-pl"); const $ = id => document.getElementById(id);
window.hqChat = true;  // a plan page keeps itself current (each change redraws it), so HQ's every-3-seconds reload leaves it alone
let VIEW = "board", dragged = null;
function plFocus(on) { $("pl-focus-form").hidden = !on; const t = $("pl-focus-text"); if (t) t.hidden = on; if (on) $("pl-focus").focus(); }
function plOpen(card) {
  const p = $("pl-panel"); p.hidden = false; $("pl-err").hidden = true; $("pl-do").value = "todo";
  $("pl-status").innerHTML = "<option>to do</option><option>doing</option><option>waiting</option><option>done</option>";
  document.querySelectorAll(".v-pl-card").forEach(c => c.classList.toggle("v-sel", c === card));
  $("pl-pt").textContent = card ? "Change to-do" : "New to-do";
  $("pl-save").textContent = card ? "Save" : "Add"; $("pl-move").hidden = $("pl-drop").hidden = !card;
  const d = card ? card.dataset : {};
  $("pl-id").value = d.id || ""; $("pl-title").value = d.title || ""; $("pl-note").value = d.note || "";
  $("pl-status").value = d.status || "to do"; $("pl-day").value = d.day || "-";
  $("pl-goal").value = d.goal || ($("pl-goal").options[0] || {}).value || "none";
  p.scrollIntoView({block: "nearest"}); $("pl-title").focus();
}
function plClose() { $("pl-panel").hidden = true; document.querySelectorAll(".v-pl-card").forEach(c => c.classList.remove("v-sel")); }
function plSave() {
  if ($("pl-do").value === "todo" && !$("pl-title").value.trim()) { $("pl-err").hidden = false; $("pl-title").focus(); return false; }
  return true;
}
function plView(w) {
  VIEW = w; $("pl-board").hidden = w !== "board"; $("pl-weeks").hidden = w !== "weeks";
  document.querySelectorAll(".v-pl-view").forEach(b => b.classList.toggle("v-on", b.dataset.view === w));
}
function drop(el, key, field) {  // a column (status) or a day (day): drag a card onto it
  el.addEventListener("dragover", e => { e.preventDefault(); el.classList.add("v-over"); });
  el.addEventListener("dragleave", () => el.classList.remove("v-over"));
  el.addEventListener("drop", e => {
    e.preventDefault(); el.classList.remove("v-over");
    if (!dragged || dragged.dataset[field] === el.dataset[key]) return;
    dragged.style.opacity = ".5"; el.appendChild(dragged);
    plPost(new URLSearchParams({do: "todo", id: dragged.dataset.id, [field]: el.dataset[key]}));
  });
}
function bind() {  // after the page loads, and each time the card is drawn again
  PL = document.querySelector(".v-pl");
  if ($("pl-title")) $("pl-title").addEventListener("input", () => $("pl-err").hidden = true);
  if ($("pl-board")) plView(VIEW);
  document.querySelectorAll(".v-pl-card").forEach(c => c.addEventListener("dragstart", () => { dragged = c; }));
  document.querySelectorAll(".v-pl-col").forEach(col => drop(col, "status", "status"));
  document.querySelectorAll(".v-pl-day").forEach(day => drop(day, "day", "day"));
}
async function plPost(body, back, action) {
  let said = "";
  try { const r = await fetch(action || "/d/general/plan", {method: "POST", body, headers: {"x-hq-fetch": "1"}}); said = (await r.json()).said; }
  catch (e) { said = "That didn't go through: try again"; }
  await plDraw(back || PL.dataset.back, said);
}
async function plDraw(url, said) {  // draw the card again from HQ, in place: the page doesn't reload
  const html = await (await fetch(url)).text();
  const fresh = new DOMParser().parseFromString(html, "text/html").querySelector(".v-pl");
  if (!fresh) { location.href = url; return; }
  const open = {}; PL.querySelectorAll("details[data-k]").forEach(d => open[d.dataset.k] = d.open);  // folds stay as you left them
  fresh.querySelectorAll("details[data-k]").forEach(d => { if (d.dataset.k in open) d.open = open[d.dataset.k]; });
  const top = window.scrollY; PL.replaceWith(fresh); bind(); window.scrollTo(0, top);
  if (said) { const box = document.createElement("div"); box.className = "v-pl-said"; box.setAttribute("role", "status"); box.textContent = said;
    const old = PL.querySelector(".v-pl-said"); if (old) old.replaceWith(box); else PL.querySelector(".v-pl-head").after(box); }
}
document.addEventListener("submit", e => {
  const f = e.target; if (!f.closest || !f.closest(".v-pl") || f.classList.contains("v-take-bar")) return;  // the Advisor bar opens its chat itself
  e.preventDefault();
  const body = new URLSearchParams(new FormData(f, e.submitter));
  f.querySelectorAll("button").forEach(b => b.disabled = true);
  plPost(body, body.get("back") || null, f.action);
});
const esc = t => String(t || "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);
async function plSuggest(what, b) {  // the check-in's Suggest (AI, 12d-4): the next sprint's focus, or to-dos to Add
  const was = b.innerHTML; b.disabled = true; b.innerHTML = '<span class="hq-i" aria-hidden="true">hourglass_top</span>Thinking…';
  const box = $("pl-got-" + what); box.hidden = false;
  box.innerHTML = '<span class="v-pl-why">Looking at how it went, your season goals, calendar and money (about half a minute)…</span>';
  let got = {items: [], said: "Suggest didn't answer"};
  try {
    const r = await fetch("/d/general/plan/suggest", {method: "POST", body: new URLSearchParams({what, season: PL.dataset.season, sprint: PL.dataset.sprint})});
    got = await r.json();
  } catch (e) {}
  b.disabled = false; b.innerHTML = was;
  if (!got.items.length) { box.innerHTML = '<span class="v-pl-why">' + esc(got.said || "Nothing to suggest") + '</span>'; return; }
  const run = got.run ? ' · <a href="/d/general/run/' + got.run + '">its run</a>' : "";
  if (what === "lessons") {  // the season review's lessons: Save keeps one in What guides us
    box.innerHTML = '<div class="v-pl-why" style="margin:6px 0 4px">Suggested from the season' + run + ': Save keeps one</div>' + got.items.map((x, n) =>
      '<div class="v-pl-li" style="padding:4px 0;border:none"><span style="flex:1">' + esc(x.text) + '<div class="v-pl-why">' + esc(x.why)
      + '</div></span><button type="button" class="hq-btn v-row-btn" data-n="' + n + '">Save</button></div>').join("");
    box.querySelectorAll("[data-n]").forEach(el => el.onclick = () => {
      el.disabled = true;
      plPost(new URLSearchParams({text: got.items[+el.dataset.n].text}), null, "/d/general/review/" + PL.dataset.season + "/lesson");
    });
    return;
  }
  if (what === "sprint-focus") {
    box.innerHTML = '<span class="v-pl-why">Suggested from your data' + run + ': click one, then Save</span>' + got.items.map((x, n) =>
      '<button type="button" class="v-pl-chip" data-n="' + n + '" title="' + esc(x.why) + '">' + esc(x.text) + '</button>').join("");
  } else {
    box.innerHTML = '<div class="v-pl-why" style="margin:6px 0 4px">Suggested from your data' + run + ': Add puts one on the board</div>' + got.items.map((x, n) =>
      '<div class="v-pl-li" style="padding:4px 0;border:none"><span style="flex:1">' + esc(x.text) + (x.day ? ' <span class="v-pl-why">· ' + esc(x.day.slice(5)) + '</span>' : '')
      + '<div class="v-pl-why">' + esc(x.why) + '</div></span><button type="button" class="hq-btn v-row-btn" data-n="' + n + '">Add</button></div>').join("");
  }
  box.querySelectorAll("[data-n]").forEach(el => el.onclick = () => {
    const x = got.items[+el.dataset.n];
    if (what === "sprint-focus") { $("pl-focus").value = x.text; $("pl-focus").focus(); return; }
    el.disabled = true;
    plPost(new URLSearchParams({do: "todo", sprint: PL.dataset.sprint, title: x.text, goal: x.goal || "none", day: x.day || "-"}));
  });
}
bind();
