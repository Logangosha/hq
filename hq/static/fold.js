// Folding sections: all start closed; opening one closes the others on the page.
function hqFold(btn) {
  const sec = btn.closest('[data-fold]');
  const open = !sec.classList.contains('hq-op');
  document.querySelectorAll('[data-fold].hq-op').forEach((s) => setFold(s, false));
  setFold(sec, open);
}
function setFold(sec, open) {
  sec.classList.toggle('hq-op', open);
  const btn = sec.querySelector('.hq-sh');
  btn.classList.toggle('v-sh-open', open);
  btn.setAttribute('aria-expanded', open);
  sec.querySelector('.v-fold').classList.toggle('v-open', open);
  sec.querySelector('.v-shwrap').classList.toggle('v-shwrap-open', open);
}

// Subsections fold the same way, inside their section.
function hqSubFold(btn) {
  const sub = btn.closest('[data-subfold]');
  const open = sub.querySelector('.v-subbody').hidden;
  sub.parentElement.querySelectorAll('[data-subfold]').forEach((s) => setSubFold(s, false));
  setSubFold(sub, open);
}
function setSubFold(sub, open) {
  sub.querySelector('.v-subbody').hidden = !open;
  const btn = sub.querySelector('.v-subh');
  btn.classList.toggle('v-sh-open', open);
  btn.setAttribute('aria-expanded', open);
  sub.querySelector('.v-fold').classList.toggle('v-open', open);
}

// The Input section in the button bar folds by itself, apart from the sections above.
function hqBarFold() {
  const sec = document.getElementById('inputsec');
  const open = !sec.classList.contains('hq-op');
  sec.classList.toggle('hq-op', open);
  sec.querySelector('.hq-sh').classList.toggle('v-sh-open', open);
  sec.querySelector('.v-fold').classList.toggle('v-open', open);
}

// History: filter (search, What, Started by), then 5 rows to a page.
const PER = 5;
function hqHistory(sec) {
  const f = sec.hqF || (sec.hqF = { what: 'Any', by: 'Anyone', q: '', page: 1 });
  const rows = [...sec.querySelectorAll('a.v-tr')];
  const hits = rows.filter((r) => (f.what === 'Any' || r.dataset.what === f.what) &&
    (f.by === 'Anyone' || r.dataset.by === f.by) && (!f.q || r.dataset.text.includes(f.q)));
  const pages = Math.max(1, Math.ceil(hits.length / PER));
  f.page = Math.min(Math.max(1, f.page), pages);
  rows.forEach((r) => { r.hidden = true; });
  hits.slice((f.page - 1) * PER, f.page * PER).forEach((r) => { r.hidden = false; });
  if (rows.length) sec.querySelector('.v-tbl-empty').hidden = hits.length > 0;
  const from = hits.length ? (f.page - 1) * PER + 1 : 0;
  sec.querySelector('[data-range]').textContent = from + '\u2013' + Math.min(hits.length, f.page * PER) + ' of ' + hits.length;
  sec.querySelector('[data-where]').textContent = 'Page ' + f.page + ' of ' + pages;
  const filtered = f.what !== 'Any' || f.by !== 'Anyone' || f.q;
  const btn = sec.querySelector('.v-shbtn');
  btn.classList.toggle('v-on', filtered || !sec.querySelector('.v-fp').hidden);
}
function hqFilter(btn) {
  const sec = btn.closest('[data-history]');
  if (!sec.classList.contains('hq-op')) hqFold(sec.querySelector('.hq-sh'));
  const fp = sec.querySelector('.v-fp');
  fp.hidden = !fp.hidden;
  hqHistory(sec);
}
function hqPick(btn) {
  const sec = btn.closest('[data-history]');
  btn.parentElement.querySelectorAll('.v-opt').forEach((b) => b.classList.toggle('v-on', b === btn));
  sec.hqF[btn.dataset.key] = btn.dataset.val; sec.hqF.page = 1; hqHistory(sec);
}
function hqHist(input) { const sec = input.closest('[data-history]'); sec.hqF.q = input.value.toLowerCase(); sec.hqF.page = 1; hqHistory(sec); }
function hqReset(btn) {
  const sec = btn.closest('[data-history]');
  sec.hqF = null; sec.querySelector('.v-fp-search input').value = '';
  sec.querySelectorAll('.hq-vrow').forEach((row) => row.querySelectorAll('[data-key]').forEach((b, i) => b.classList.toggle('v-on', i === 0)));
  hqHistory(sec);
}
function hqPage(btn, d) { const sec = btn.closest('[data-history]'); sec.hqF.page += d; hqHistory(sec); }
document.addEventListener('DOMContentLoaded', () => document.querySelectorAll('[data-history]').forEach(hqHistory));

// A button you press spins, and no button on the page takes another click until the next page is here (owner,
// 2026-10-23: Turn off and its OK take a few seconds, and nothing on the page showed it was working).
function hqBusy(form) {
  window.hqBusyNow = true;
  const btn = (window.event && window.event.submitter) || form.querySelector('.hq-btn-primary') || form.querySelector('.hq-btn');
  document.querySelectorAll('.hq-btn').forEach((b) => b.classList.add('hq-wait'));
  if (btn) {
    btn.setAttribute('aria-busy', 'true');
    const icon = btn.querySelector('.hq-i');
    if (icon) { icon.textContent = 'progress_activity'; icon.classList.add('hq-spin'); }
  }
}
window.addEventListener('pageshow', (e) => {  // Back to a page the browser kept: load it fresh, so no button still
  if (e.persisted) location.reload();          // spins and History and Running show what happened since (23b)
});

// More (23b): a skill's rarely used inputs, folded under the main ones.
function hqMore(btn) {
  const body = btn.nextElementSibling;
  body.hidden = !body.hidden;
  btn.setAttribute('aria-expanded', !body.hidden);
  btn.querySelector('.v-fold').classList.toggle('v-open', !body.hidden);
}

// Run (and a form's choices): the button spins until the next page is here, then the Input clears for the next one.
function hqRunning(form) {
  if (window.hqBusyNow) return false;
  window.hqSending = true;  // the page is on its way to the run page: don't reload it under the POST (hqPoll)
  hqBusy(form);
  setTimeout(() => form.reset(), 0);
  return true;
}

function hqStay(form) {
  // A button that acts and comes back to this page (New session, Pause, Stop, a gate's choice): send it in the
  // background and swap the page in place, so it adds nothing to Back's history and one Back goes where you were.
  if (form.dataset.sent) return false;
  form.dataset.sent = '1';
  hqBusy(form);
  const body = new URLSearchParams(new FormData(form));
  const btn = window.event && window.event.submitter;
  if (btn && btn.name) body.append(btn.name, btn.value);
  fetch(form.action, { method: 'POST', body }).then((r) => {
    if (r.redirected && new URL(r.url).pathname === location.pathname) { location.replace(r.url); return; }
    if (r.redirected) { location.assign(r.url); return; }
    return r.text().then((html) => {  // the same page again, saying what's missing (e.g. a comment)
      window.hqSending = false;
      try { sessionStorage.setItem('hqOpen:' + location.pathname, JSON.stringify(hqOpenSections())); } catch (e) {}
      // swap in the new body (this page's scripts are already loaded), then open its sections as a fresh load would
      document.body.replaceWith(new DOMParser().parseFromString(html, 'text/html').body);
      window.hqBusyNow = false;
      hqInit();
    });
  }).catch(() => { delete form.dataset.sent; HTMLFormElement.prototype.submit.call(form); });
  return false;
}

// Running (step 13a): every few seconds, ask HQ what's going. When a run starts or ends, reload the page so Running,
// the spinning rows and a run's page are current, keeping open sections open. Never while you're typing in a form.
function hqOpenSections() {
  return [...document.querySelectorAll('[data-fold].hq-op .hq-sh-t')].map((t) => t.textContent.trim()).concat(
    [...document.querySelectorAll('[data-subfold]')].filter((sub) => !sub.querySelector('.v-subbody').hidden)
      .map((sub) => 'sub:' + sub.querySelector('.v-subt').textContent.trim()));  // and open subsections (a to-do list)
}
function hqPoll() {
  fetch('/api/live').then((r) => r.json()).then((j) => {
    const typing = [...document.querySelectorAll('form input, form textarea')].some((el) => el.value && el.defaultValue !== el.value);
    if (j.ids !== document.body.dataset.live && !typing && !window.hqSending && !window.hqChat) {  // a chat keeps itself current
      try { sessionStorage.setItem('hqOpen:' + location.pathname, JSON.stringify(hqOpenSections())); } catch (e) {}
      location.reload();
    }
  }).catch(() => {});
}
setInterval(hqPoll, 3000);
document.addEventListener('DOMContentLoaded', () => hqInit());
function hqInit() {
  let open = [];
  try { open = JSON.parse(sessionStorage.getItem('hqOpen:' + location.pathname) || '[]'); sessionStorage.removeItem('hqOpen:' + location.pathname); } catch (e) {}
  document.querySelectorAll('[data-fold]').forEach((sec) => {
    if (sec.hasAttribute('data-open')) setFold(sec, true);  // e.g. a running run's Status: you see it at once
    if (open.includes(sec.querySelector('.hq-sh-t').textContent.trim())) setFold(sec, true);
  });
  document.querySelectorAll('[data-subfold]').forEach((sub) => {
    if (open.includes('sub:' + sub.querySelector('.v-subt').textContent.trim())) setSubFold(sub, true);
  });
  const tick = () => document.querySelectorAll('[data-since]').forEach((el) => {
    el.textContent = Math.max(0, Math.floor(Date.now() / 1000 - parseFloat(el.dataset.since))) + ' s';
  });
  tick(); setInterval(tick, 1000);
}

function hqBack() {
  // The back arrow: back to the last page you were on in HQ, like the browser's Back. Came from elsewhere: its own link.
  let fromHq = false;
  try { fromHq = document.referrer && new URL(document.referrer).origin === location.origin; } catch (e) {}
  if (fromHq && history.length > 1) { history.back(); return false; }
  return true;
}

// Talk to an agent (Home, 23b 3b): the box grows with your message; Enter sends, Shift+Enter is a new line; the
// agent list opens under its name and closes on a pick, Escape or a click elsewhere. Send opens the session's chat page
// in HQ (23b slice 22).
function hqTalkGrow(t) {
  t.style.height = 'auto';
  t.style.height = t.scrollHeight + 'px';
  t.style.overflowY = t.scrollHeight > t.clientHeight + 1 ? 'auto' : 'hidden';
  t.form.querySelector('.v-talk-e').hidden = true;
}
function hqTalkKey(e, form) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(form.querySelector('.v-talk-send')); }
}
function hqTalkSend(form) {
  if (!form.message.value.trim()) { form.querySelector('.v-talk-e').hidden = false; form.message.focus(); return false; }
  window.hqSending = true;  // on its way to the chat page: don't reload under it (hqPoll)
  hqBusy(form);  // Send spins until the chat page is here
  setTimeout(() => { form.message.value = ''; }, 0);  // and Back finds the box empty
  return true;
}
function hqTalkMenu(btn, open) {
  const menu = btn.parentNode.querySelector('.v-talk-menu');
  open = open === undefined ? menu.hidden : open;
  menu.hidden = !open;
  btn.setAttribute('aria-expanded', open);
}
function hqTalkPick(opt) {
  const form = opt.closest('form');
  form.agent.value = opt.dataset.agent;
  form.querySelector('.v-talk-name').textContent = opt.dataset.agent.split('/')[1];
  form.querySelectorAll('.v-talk-opt').forEach((o) => o.classList.toggle('v-on', o === opt));
  hqTalkMenu(form.querySelector('.v-talk-who'), false);
  form.message.focus();
}
document.addEventListener('click', (e) => {
  document.querySelectorAll('.v-talk-who[aria-expanded=true]').forEach((b) => { if (!b.parentNode.contains(e.target)) hqTalkMenu(b, false); });
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') document.querySelectorAll('.v-talk-who[aria-expanded=true]').forEach((b) => hqTalkMenu(b, false));
});

// The budget's ‹ › (23b slice 11d-1): the block holds every sprint; step to the one before or after, here or in a chat.
function hqSprint(btn, step) {
  const pane = btn.closest('.v-bk-pane'), next = step < 0 ? pane.previousElementSibling : pane.nextElementSibling;
  if (!next) return;
  pane.hidden = true;
  next.hidden = false;
}

// A budget category opens its rows for that sprint (23b slice 11d-3); again closes them.
function hqBucket(btn) {
  const items = btn.closest('.v-bk-row').nextElementSibling, open = items.hidden;
  items.hidden = !open;
  btn.setAttribute('aria-expanded', open);
}
