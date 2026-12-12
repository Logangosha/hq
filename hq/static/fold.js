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
  if (sub.dataset.keep) { try { localStorage.setItem('hqKeep:' + sub.dataset.keep, open ? '1' : '0'); } catch (e) {} }  // as you left it (Our plan)
}
document.addEventListener('DOMContentLoaded', () => document.querySelectorAll('[data-subfold][data-keep]').forEach((s) => {
  try { if (localStorage.getItem('hqKeep:' + s.dataset.keep) === '1') setSubFold(s, true); } catch (e) {}
}));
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
    const noDrop = (x) => (x || '').replace(/ drop\d+/, '');
    if (j.ids !== document.body.dataset.live && noDrop(j.ids) === noDrop(document.body.dataset.live) && document.querySelector('.v-drop-list')) {
      hqDropRefresh();  // only the Drop changed: its rows, not all of Home (owner, 2026-12-01)
      return;
    }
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
  // Came back to this same page (Close or Open again posts, then lands here again): Back would only find this page
  // once more, so it takes its own link (owner, 2026-12-11).
  if (fromHq && document.referrer.split('#')[0] === location.href.split('#')[0]) return true;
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

// HQ review (owner, 2026-10-31): each line gets Do it, Keep or Talk (Talk opens a box for your words); nothing goes until
// Submit, which sends your answers and words as your reply in the chat. A line left unpicked comes back next time. On a run's page there's no chat to send to.
function hqReviewWhy(btn) {  // a line's why opens under it on tap (option E); the other open one closes (owner, 2026-10-31)
  const why = btn.parentNode.querySelector('.v-rv-why'), open = why.hidden;
  if (open) btn.closest('.v-rv').querySelectorAll('.v-rv-t[aria-expanded="true"]').forEach(hqReviewWhy);
  why.hidden = !open;
  btn.setAttribute('aria-expanded', open);
  btn.querySelector('.hq-i').textContent = open ? 'expand_more' : 'chevron_right';
}
function hqReviewPick(btn) {
  const rv = btn.closest('.v-rv');
  if (rv.dataset.sent) return;
  btn.closest('.v-rv-seg').querySelectorAll('button').forEach((b) => {
    b.classList.toggle('v-on', b === btn);
    const t = b.parentNode.querySelector('select');
    b.querySelector('.v-rv-l').textContent = b === btn && t ? b.dataset.c + ' · ' + t.selectedOptions[0].textContent : b.dataset.c;
  });
  const row = btn.closest('.v-rv-row'), c = btn.dataset.c;  // Fix: a box with the right value; Talk: saved for the end, with a note
  row.querySelectorAll('.v-rv-box').forEach((x) => { x.hidden = !(c === 'Fix' ? x.classList.contains('v-rv-fixbox') : c === 'Talk' && x.classList.contains('v-rv-talkbox')); if (!x.hidden) x.querySelector('input, textarea').focus(); });
  if (rv.classList.contains('v-rv-tk')) { rv.querySelector('.v-rv-sum').textContent = c; return; }
  const n = {}, picked = rv.querySelectorAll('.v-rv-seg .v-on');
  picked.forEach((b) => n[b.dataset.c] = (n[b.dataset.c] || 0) + 1);
  const left = rv.querySelectorAll('.v-rv-row').length - picked.length;
  rv.querySelector('.v-rv-sum').textContent = [['Do it', ' to do'], ['Fix', ' fix'], ['Keep', ' keep'], ['Talk', ' later']].filter((p) => n[p[0]]).map((p) => n[p[0]] + p[1]).concat(left ? [left + ' not picked'] : []).join(' · ');
}
function hqReviewAgain(sel) {  // a different time, from the menu on a picked button (owner, 2026-11-01)
  sel.parentNode.querySelector('.v-rv-l').textContent = sel.parentNode.querySelector('button').dataset.c + ' · ' + sel.selectedOptions[0].textContent;
}
const hqReviewTime = (b) => { const t = b.parentNode.querySelector('select'); return t ? t.value : ''; };
function hqReviewSend(rv, btn, text) {  // your answers go back as your reply; the block stays as you sent it
  const form = document.getElementById('say');
  if (!form || typeof hqChatSay !== 'function') { rv.querySelector('.v-rv-sum').textContent = 'Answer it in the chat it came from'; return; }
  form.message.value = text;
  rv.dataset.sent = '1';
  rv.querySelectorAll('input, textarea').forEach((t) => t.readOnly = true);
  rv.querySelectorAll('select').forEach((t) => t.disabled = true);
  rv.classList.add('v-rv-sent');
  btn.textContent = 'Sent';
  btn.disabled = true;
  hqChatSay(form);
}
// Balance (step 2i): each card starts on its suggestion; Submit has HQ do the OK'd ones, then sends what it did.
function hqBalancePick(op, ev) {
  const rv = op.closest('.v-rvb');
  if (rv.dataset.sent) return;
  const row = op.closest('.v-rvb-row');
  row.querySelectorAll('.v-rvb-op').forEach((o) => o.classList.toggle('v-on', o === op));
  row.dataset.on = op.dataset.c;
  const how = op.querySelector('.v-rvb-how');
  if (how && !(ev && ev.target === how)) how.focus();
}
function hqBalanceDone(rv, domain, done) {  // the block turns into what HQ did (owner, 2026-11-14)
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[c]);
  const box = document.createElement('div');
  box.className = 'hq-blk v-rv v-rvb v-rvb-done';
  box.dataset.domain = domain;
  box.dataset.sent = '1';
  box.innerHTML = '<div class="v-rvb-dh"><span class="hq-i" aria-hidden="true">check_circle</span>Done · balance of ' + esc(domain) + '</div>'
    + (done.length ? done.map((d) => '<div class="v-rvb-dr"><span class="hq-i" aria-hidden="true">' + esc(d.icon) + '</span><div><div>' + esc(d.text)
      + '</div><div class="hq-m">' + esc(d.sub) + '</div></div></div>').join('') : '<div class="hq-m">Nothing to change</div>');
  rv.replaceWith(box);
  return box;
}
function hqBalanceInto(sel) {
  const op = sel.closest('.v-rvb-op'), o = sel.selectedOptions[0];
  op.querySelector('.v-rvb-to').textContent = sel.value;
  const tn = op.querySelector('.v-rvb-tn');
  tn.textContent = (+tn.dataset.own) + (+o.dataset.n);
}
async function hqBalanceSubmit(btn) {
  const rv = btn.closest('.v-rvb');
  if (rv.dataset.sent) return;
  const items = JSON.parse(rv.querySelector('.v-rvb-data').textContent), domain = rv.dataset.domain;
  const rows = [...rv.querySelectorAll('.v-rvb-row:not(.v-rvb-plain)')];
  const choices = rows.map((r) => {
    const c = {section: items[+r.dataset.i].section, choice: r.dataset.on}, sel = r.querySelector('.v-rvb-into'), how = r.querySelector('.v-rvb-how');
    if (c.choice === 'merge' && sel) c.into = sel.value;
    if (c.choice === 'another' && how) c.how = how.value.trim();
    return c;
  });
  const empty = rows.find((r) => r.dataset.on === 'another' && !r.querySelector('.v-rvb-how').value.trim());
  if (empty) { empty.querySelector('.v-rvb-how').focus(); rv.querySelector('.v-rv-sum').textContent = 'Say how you\'d split ' + items[+empty.dataset.i].section; return; }
  if (!choices.length) return hqReviewSend(rv, btn, 'Balance of ' + domain + ': nothing to change · go on');
  const form = document.getElementById('say');
  if (!form) { rv.querySelector('.v-rv-sum').textContent = 'Answer it in the chat it came from'; return; }
  btn.disabled = true;
  btn.textContent = 'Doing it…';
  const r = await fetch(form.action.replace(/\/say$/, '/balance'), {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({domain, choices})});
  const got = await r.json().catch(() => ({}));
  if (!r.ok) { btn.disabled = false; btn.textContent = 'Submit'; rv.querySelector('.v-rv-sum').textContent = got.detail || 'Something went wrong'; return; }
  rv.querySelectorAll('.v-rvb-op input, .v-rvb-op select').forEach((b) => b.disabled = true);
  const again = got.said.some((x) => x.includes(' another way: '));
  hqBalanceDone(rv, domain, got.done || []);
  hqReviewSend(rv, btn, 'Balance of ' + domain + ': ' + got.said.join(' · ') + (again ? ' (HQ did the rest) · draw the card again for the one to split another way' : ' (HQ did it) · go on'));
}
const hqReviewQ = (s) => '"' + s.replace(/"/g, "'") + '"';
// The suggestion picked already (owner, 2026-11-06): each row starts on the agent's suggestion, so a Submit with nothing
// touched takes them all. Another button replaces it (You picked: Keep); tapping that one again goes back to the suggestion.
const HQ_RV = {keep: 'Keep', remove: 'Remove', change: 'Change', talk: 'Talk'};
function hqReviewChoose(btn) {
  const row = btn.closest('.v-rv-row'), rv = row.closest('.v-rv');
  if (rv.dataset.sent) return;
  const c = btn.dataset.c;
  row.dataset.on = c === row.dataset.on ? row.dataset.pick : c;
  const on = row.dataset.on;
  row.querySelectorAll('.v-rv-bt button').forEach((b) => b.classList.toggle('v-on', b.dataset.c === on));
  row.querySelector('.v-rv-time').hidden = !(on === 'keep' || on === 'change');
  row.querySelector('.v-rv-fixbox').hidden = on !== 'change';
  row.querySelector('.v-rv-talkbox').hidden = on !== 'talk';
  if (on === 'change' || on === 'talk') row.querySelector(on === 'change' ? '.v-rv-fix' : '.v-rv-say').focus();
  hqReviewShow(row);
}
function hqReviewShow(row) {  // the line under the title: the suggestion and why, or what you picked; with the time on Keep and Change
  const on = row.dataset.on, own = on === row.dataset.pick, sel = row.querySelector('.v-rv-time'), sg = row.querySelector('.v-rv-sg');
  const b = document.createElement('b');
  b.textContent = own ? 'Suggestion: ' + row.dataset.sug : 'You picked: ' + HQ_RV[on];
  const time = on === 'keep' || on === 'change' ? (sel.value === 'never' ? ' · don’t ask again' : ' · ask again in ' + sel.value) : '';
  sg.replaceChildren(b, (own ? ': ' + row.dataset.why : '') + time);
  const rv = row.closest('.v-rv'), moved = [...rv.querySelectorAll('.v-rv-pr')].filter((r) => r.dataset.on !== r.dataset.pick).length;
  rv.querySelector('.v-rv-sum').textContent = moved ? moved + ' changed from the suggestion' : 'Every suggestion is picked; Submit takes them';
}
function hqReviewSubmitPicks(rv, btn) {  // Review of general: Remove #140, #118 · Change #41 (1 year) "Goal: 4 kids" · Keep #22 (1 year) · Talk later #60 "note"
  const by = {remove: [], change: [], keep: [], talk: []};
  let empty = '';
  rv.querySelectorAll('.v-rv-pr').forEach((r) => {
    const on = r.dataset.on, ids = r.dataset.ids.split(' ').map((x) => '#' + x).join(' '), t = r.querySelector('.v-rv-time').value;
    const fix = r.querySelector('.v-rv-fix').value.trim(), said = r.querySelector('.v-rv-say').value.trim();
    if (on === 'change' && !fix) empty = empty || ids;
    by[on].push(on === 'change' ? ids + ' (' + t + ') ' + hqReviewQ(fix) : on === 'keep' ? ids + ' (' + t + ')' : on === 'talk' && said ? ids + ' ' + hqReviewQ(said) : ids);
  });
  if (empty) { rv.querySelector('.v-rv-sum').textContent = 'Type the line for ' + empty + ' first'; return; }
  const parts = [['Remove', by.remove], ['Change', by.change], ['Keep', by.keep], ['Talk later', by.talk]].filter((p) => p[1].length);
  hqReviewSend(rv, btn, 'Review of ' + rv.dataset.domain + ': ' + parts.map((p) => p[0] + ' ' + p[1].join(', ')).join(' · '));
}
// review auto (owner, 2026-11-06): what it did on its own, each with Undo (tap again: Redo); one button sends the undos
// and starts a plain review of what's left: *Undo auto review: general #140 · general #104 (now work #12) · then review*.
function hqReviewUndo(btn) {
  const rv = btn.closest('.v-rva');
  if (rv.dataset.sent) return;
  const row = btn.closest('.v-rva-row'), off = row.classList.toggle('v-rva-off');
  btn.textContent = off ? 'Redo' : 'Undo';
  const n = rv.querySelectorAll('.v-rva-off').length, w = +rv.dataset.waiting, go = rv.querySelector('.v-rv-foot button');
  go.textContent = [n ? 'Undo ' + n : '', w ? (n ? 'review the ' : 'Review the ') + w : ''].filter(Boolean).join(' and ') || 'Done';
}
function hqReviewAll(btn) {
  btn.closest('.v-rva').querySelectorAll('.v-rva-row[hidden]').forEach((r) => r.hidden = false);
  btn.parentNode.remove();
}
function hqReviewAutoGo(btn) {
  const rv = btn.closest('.v-rva');
  if (rv.dataset.sent) return;
  const undo = [...rv.querySelectorAll('.v-rva-off')].map((r) => r.dataset.domain + ' ' + r.dataset.ids.split(' ').map((x) => '#' + x).join(' ') + (r.dataset.new ? ' (now ' + r.dataset.new + ')' : ''));
  const w = +rv.dataset.waiting;
  const text = undo.length ? 'Undo auto review: ' + undo.join(' · ') + (w ? ' · then review' : '') : w ? 'review' : 'Auto review: nothing to undo';
  rv.querySelectorAll('.v-rva-undo').forEach((b) => b.disabled = true);
  hqReviewSend(rv, btn, text);
}
function hqReviewSubmit(btn) {  // Review of general: Do it #3 (archive it) · Do it #8 (take the date off; 1 year) · Fix #41 (3 months) "4 cows" · Keep #43 (1 year) · Talk later #109 "note" · Not picked #5
  const rv = btn.closest('.v-rv');
  if (rv.dataset.sent) return;
  if (rv.querySelector('.v-rv-pr')) return hqReviewSubmitPicks(rv, btn);
  const by = {'Do it': [], Fix: [], Keep: [], Talk: [], none: []};
  rv.querySelectorAll('.v-rv-row').forEach((r) => {
    const c = r.querySelector('.v-rv-seg .v-on'), k = c ? c.dataset.c : 'none', ids = r.dataset.ids.split(' ').map((x) => '#' + x).join(' '), t = c ? hqReviewTime(c) : '';
    const fix = r.querySelector('.v-rv-fix').value.trim(), said = r.querySelector('.v-rv-say').value.trim();
    by[k].push(k === 'Do it' ? ids + ' (' + r.dataset.do + (t ? '; ' + t : '') + ')' : k === 'Fix' ? ids + ' (' + t + ') ' + hqReviewQ(fix) : k === 'Keep' ? ids + ' (' + t + ')' : k === 'Talk' && said ? ids + ' ' + hqReviewQ(said) : ids);
  });
  if (!by['Do it'].length && !by.Fix.length && !by.Keep.length && !by.Talk.length) { rv.querySelector('.v-rv-sum').textContent = 'Pick one for a line first'; return; }
  const parts = [['Do it', by['Do it']], ['Fix', by.Fix], ['Keep', by.Keep], ['Talk later', by.Talk], ['Not picked', by.none]].filter((p) => p[1].length);
  hqReviewSend(rv, btn, 'Review of ' + rv.dataset.domain + ': ' + parts.map((p) => p[0] + ' ' + p[1].join(', ')).join(' · '));
}
function hqReviewTalk(btn) {  // Talk #41: Fix (3 months) "4 cows" · "what you said"
  const rv = btn.closest('.v-rv'), r = rv.querySelector('.v-rv-row');
  if (rv.dataset.sent) return;
  const c = r.querySelector('.v-rv-seg .v-on'), more = rv.querySelector('.v-rv-more').value.trim();
  if (!c && !more) { rv.querySelector('.v-rv-sum').textContent = 'Pick one, or say more first'; return; }
  const ids = r.dataset.ids.split(' ').map((x) => '#' + x).join(' ');
  const t = c ? hqReviewTime(c) : '';
  const pick = !c ? '' : c.dataset.c === 'Fix' ? 'Fix (' + t + ') ' + hqReviewQ(r.querySelector('.v-rv-fix').value.trim()) : c.dataset.c === 'Do that' ? 'Do that (' + r.dataset.do + (t ? '; ' + t : '') + ')' : 'Keep (' + t + ')';
  hqReviewSend(rv, btn, 'Talk ' + ids + ': ' + [pick, more && hqReviewQ(more)].filter(Boolean).join(' · '));
}

// The investment review: a month's bar shows that month's accounts under the chart (23b slice 11f).
function hqInvMonth(btn) {
  const box = btn.closest('.v-iv');
  box.querySelectorAll('.v-iv-bar').forEach(b => b.classList.toggle('v-iv-on', b === btn));
  box.querySelector('.v-iv-pick').textContent = btn.dataset.say;
}

// A budget category opens its rows for that sprint (23b slice 11d-3); again closes them.
function hqBucket(btn) {
  const items = btn.closest('.v-bk-row').nextElementSibling, open = items.hidden;
  items.hidden = !open;
  btn.setAttribute('aria-expanded', open);
}

// HQ's calendar (23b slice 9b): the block holds every event; it opens on 30 days from its start. Week · 30 days · Year pick how
// much it shows, ‹ › move by that much, Today goes back to today and 30 days; Year shows the 12 months, a month opens its list.
function hqCalInit(root) {
  (root || document).querySelectorAll('.v-cal[data-cal]').forEach((el) => {
    if (el.hqCal) return;
    const b = JSON.parse(el.dataset.cal);
    const day = (s) => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
    const add = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
    const mon = (d) => add(d, -((d.getDay() + 6) % 7));
    const fmt = (d, o) => d.toLocaleDateString('en-US', o);
    const label = (d) => fmt(d, {weekday: 'short', month: 'short', day: 'numeric'});
    const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
    const now = new Date(), today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const evs = b.events.map((e) => ({...e, d: day(e.date)}));
    const st = el.hqCal = {view: 'days', start: day(b.start)};
    const list = (a, z) => {
      const mine = evs.filter((e) => e.d >= a && e.d < z);
      if (!mine.length) return '<div class="hq-m v-cal-none">Nothing on</div>';
      let h = '', week = '';
      mine.forEach((e, k) => {
        if (k && mine[k - 1].date === e.date) return;
        const w = label(mon(e.d));
        if (st.view !== 'week' && w !== week) { h += '<div class="hq-m v-cal-wk">Week of ' + w + '</div>'; week = w; }
        const same = mine.filter((x) => x.date === e.date);
        h += '<div class="v-cal-day"><span class="v-cal-d">' + label(e.d) + (+e.d === +today ? '<span class="hq-m">today</span>' : '') + '</span><div>'
          + same.map((x) => '<div class="v-cal-e' + (x.kind ? ' v-cw-todo' + (x.kind === 'item' ? ' v-cw-item' : '') : '') + '"><span class="hq-m v-cal-t">'
              + (x.kind === 'item' ? '<span class="hq-i" aria-hidden="true">check_box_outline_blank</span>' : esc(x.time)) + '</span><span>' + esc(x.title)
            + (x.note ? ' <span class="hq-m">· ' + esc(x.note) + '</span>' : '') + '</span></div>').join('') + '</div></div>';
      });
      return h;
    };
    const draw = () => {
      el.querySelectorAll('[data-v]').forEach((x) => x.classList.toggle('v-cal-on', x.dataset.v === st.view || (x.dataset.v === 'days' && st.view === 'month')));
      const ttl = el.querySelector('.v-cal-ttl'), body = el.querySelector('.v-cal-body'), s = st.start;
      if (st.view === 'year') {
        const y = s.getFullYear();
        ttl.textContent = y;
        let h = '<div class="v-cal-yr">';
        for (let m = 0; m < 12; m++) {
          const n = evs.filter((e) => e.d.getFullYear() === y && e.d.getMonth() === m).length;
          h += '<button type="button" class="hq-plain' + (y === today.getFullYear() && m === today.getMonth() ? ' v-cal-cur' : '') + '" data-m="' + m + '">'
            + fmt(new Date(y, m, 1), {month: 'short'}) + '<br><span class="hq-m">' + (n ? n + ' event' + (n > 1 ? 's' : '') : '—') + '</span></button>';
        }
        body.innerHTML = h + '</div>';
        body.querySelectorAll('[data-m]').forEach((x) => { x.onclick = () => { st.view = 'month'; st.start = new Date(y, +x.dataset.m, 1); draw(); }; });
        return;
      }
      let a = s, z;
      if (st.view === 'week') { a = mon(s); z = add(a, 7); }
      else if (st.view === 'month') { a = new Date(s.getFullYear(), s.getMonth(), 1); z = new Date(s.getFullYear(), s.getMonth() + 1, 1); }
      else z = add(a, 30);
      ttl.textContent = st.view === 'month' ? fmt(a, {month: 'long', year: 'numeric'}) : label(a) + ' – ' + label(add(z, -1));
      body.innerHTML = list(a, z);
    };
    el.querySelectorAll('[data-v]').forEach((x) => { x.onclick = () => {
      st.view = x.dataset.v;
      if (st.view === 'days') st.start = today;
      draw();
    }; });
    el.querySelectorAll('[data-go]').forEach((x) => { x.onclick = () => {
      const n = +x.dataset.go, s = st.start;
      if (!n) { st.view = 'days'; st.start = today; }
      else if (st.view === 'year') st.start = new Date(s.getFullYear() + n, 0, 1);
      else if (st.view === 'month') st.start = new Date(s.getFullYear(), s.getMonth() + n, 1);
      else st.start = add(s, n * (st.view === 'week' ? 7 : 30));
      draw();
    }; });
    draw();
  });
}
document.addEventListener('DOMContentLoaded', () => hqCalInit());

// Step 2j: Archive or merge a domain (owner, 2026-11-14). One option on; a merge row's menu picks a section in any
// domain, or + new section, which shows a name box (its own name, or name-olddomain when that domain has it).
function hqArchivePick(op, ev) {
  const card = op.closest('.v-arc');
  if (card.dataset.sent) return;
  card.querySelectorAll('.v-rvb-op').forEach((o) => o.classList.toggle('v-on', o === op));
}
function hqArchiveTo(sel) {
  const card = sel.closest('.v-arc'), row = sel.closest('.v-arc-row'), box = row.querySelector('.v-arc-new');
  hqArchivePick(card.querySelector('.v-rvb-op[data-c="merge"]'));
  const [to, into] = sel.value.split('|');
  box.hidden = !!into;
  if (!into) {
    const t = JSON.parse(card.querySelector('.v-arc-data').textContent).find((x) => x.name === to);
    const s = row.dataset.s;
    box.value = t && t.sections.some((x) => x.name === s) ? s + '-' + card.dataset.domain : s;
    box.focus();
  }
}
async function hqArchiveSubmit(btn) {
  const card = btn.closest('.v-arc'), domain = card.dataset.domain, sum = card.querySelector('.v-rv-sum');
  if (card.dataset.sent) return;
  const choice = card.querySelector('.v-rvb-op.v-on').dataset.c;
  const body = {domain, choice};
  if (choice === 'merge') {
    const empty = [...card.querySelectorAll('.v-arc-row .v-arc-new')].find((b) => !b.hidden && !b.value.trim());
    if (empty) { empty.focus(); sum.textContent = 'Enter a name for ' + empty.closest('.v-arc-row').dataset.s + '’s new section'; return; }
    body.moves = [...card.querySelectorAll('.v-arc-row')].map((r) => {
      const [to, into] = r.querySelector('.v-arc-to').value.split('|');
      return into ? {section: r.dataset.s, domain: to, into} : {section: r.dataset.s, domain: to, new: r.querySelector('.v-arc-new').value.trim()};
    });
  }
  const form = document.getElementById('say');
  if (!form) { sum.textContent = 'Answer it in the chat it came from'; return; }
  btn.disabled = true;
  btn.textContent = 'Doing it…';
  const r = await fetch(form.action.replace(/\/say$/, '/archive'), {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  const got = await r.json().catch(() => ({}));
  if (!r.ok) { btn.disabled = false; btn.textContent = 'Submit'; sum.textContent = got.detail || 'Something went wrong'; return; }
  const box = hqBalanceDone(card, domain, got.done || []);
  box.querySelector('.v-rvb-dh').lastChild.textContent = 'Done · ' + domain;
  hqReviewSend(card, btn, 'Archive or merge ' + domain + ': ' + got.said + ' (HQ did it) · go on');
}
async function hqBringBack(btn) {
  btn.disabled = true;
  const r = await fetch('/d/' + encodeURIComponent(btn.dataset.domain) + '/bring-back', {method: 'POST'});
  const got = await r.json().catch(() => ({}));
  if (!r.ok) { btn.disabled = false; btn.textContent = got.detail || 'Something went wrong'; return; }
  location.reload();
}

// A plan page inside a chat (12d, owner 2026-11-16) says how tall it is: its frame grows to fit, no scrollbar.
window.addEventListener("message", (e) => {
  if (!e.data || !e.data.hqEmbed || e.origin !== location.origin) return;
  document.querySelectorAll("iframe.v-pl-frame").forEach((f) => { if (f.contentWindow === e.source) f.style.height = e.data.h + "px"; });
});

// The Tests block (owner, 2026-11-23): its filters, and while a test run goes it fetches itself every few seconds,
// keeping your filter and where you'd scrolled. When the run ends, Home reloads (its live signal changes) and it stops.
function hqTestsApply(b) {
  const f = b.dataset.filter || 'all';
  b.querySelectorAll('[data-f]').forEach((x) => x.classList.toggle('v-ts-on', x.dataset.f === f));
  b.querySelectorAll('[data-st]').forEach((r) => { r.hidden = f !== 'all' && r.dataset.st !== f; });
}
function hqTestsFilter(btn) { const b = btn.closest('[data-tests]'); b.dataset.filter = btn.dataset.f; hqTestsApply(b); }
setInterval(() => {  // every live one, each from its own source: Home's the progress file; a chat card's or run page's its run
  if (document.hidden) return;
  document.querySelectorAll('[data-tests][data-ended="0"]').forEach((was) => fetch(was.dataset.src || '/tests/block')
    .then((r) => r.text()).then((html) => {
      if (!was.isConnected) return;
      if (!html.trim()) { was.remove(); return; }
      const box = document.createElement('div');
      box.innerHTML = html;
      const now = box.querySelector('[data-tests]');
      now.dataset.filter = was.dataset.filter || 'all';
      const top = was.querySelector('.v-ts-rows')?.scrollTop || 0;  // none before the first test (owner, 2026-12-12)
      was.replaceWith(now);
      const rows = now.querySelector('.v-ts-rows');
      if (rows) rows.scrollTop = top;
      hqTestsApply(now);
    }).catch(() => {}));
}, 3000);
// Test runs in an item's chat (step 9, owner 2026-12-12: *it needs to stay in its place in chat*): each run is its own
// block, put where it started among the messages (each carries its time, data-when); a going one kept current, your
// filter kept; a later run is a new block under it, so an earlier one is still there when you scroll up.
(() => {
  const chat = document.getElementById('chat');
  if (!chat || !chat.dataset.testsSrc) return;
  new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => {
    if (n.nodeType === 1 && !n.dataset.when && chat.dataset.now) n.dataset.when = chat.dataset.now;
  }))).observe(chat, {childList: true});
  const fill = (box, key) => fetch(chat.dataset.testsSrc + '/' + key).then((r) => r.text()).then((html) => {
    const was = box.querySelector('[data-tests]'), top = was?.querySelector('.v-ts-rows')?.scrollTop || 0;
    box.innerHTML = html;
    const now = box.querySelector('[data-tests]');
    if (!now) return;
    now.dataset.filter = was?.dataset.filter || 'all';
    const rows = now.querySelector('.v-ts-rows');
    if (rows) rows.scrollTop = top;
    hqTestsApply(now);
  });
  const look = () => {
    if (document.hidden) return;
    fetch(chat.dataset.testsSrc).then((r) => r.json()).then((runs) => runs.forEach((t) => {
      let box = chat.querySelector('.v-chat-tests[data-key="' + t.key + '"]');
      if (!box) {
        box = document.createElement('div');
        box.className = 'v-chat-tests';
        box.dataset.key = t.key;
        box.dataset.when = t.started;
        const after = [...chat.children].find((c) => c !== box && +c.dataset.when > t.started);
        chat.insertBefore(box, after || null);
        fill(box, t.key);
      } else if (!t.ended || box.dataset.ended !== '1') {
        fill(box, t.key);
      }
      if (t.ended) box.dataset.ended = '1';
    })).catch(() => {});
  };
  setTimeout(look, 1500);  // after the chat's messages are drawn
  setInterval(look, 3000);
})();
function hqTestsOk(btn) {  // a finished v1-tests card in the chat: OK, so it leaves Ready for you (owner, 2026-11-24)
  btn.disabled = true;
  fetch(btn.dataset.ok, {method: 'POST'}).then(() => {
    btn.parentElement.outerHTML = '<div class="v-ts-ok hq-m"><span class="hq-i v-ok" aria-hidden="true">check</span>OK\'d · out of Ready for you</div>';
  }).catch(() => { btn.disabled = false; });
}

// Drop (Home, owner 2026-12-01): one board, the same on phone and laptop. Paste in the box (Ctrl+V or long-press),
// type, attach or drop files; Add sends them (POST /drop). Only the Drop's rows are fetched again (GET /drop/rows),
// after an add, a clear, a page turn, or when the other device changed the board, never all of Home (owner,
// 2026-12-01: *make the drop part faster*); a photo goes with a small preview the browser makes (about 20 KB), which
// is what its row shows. The rows: copy, open or save, give to an agent (a new chat with advisor), clear.
const hqDropFilesOf = new WeakMap();
function hqDropErr(form, text) {
  const e = form.querySelector('.v-talk-e');
  e.textContent = text || '';
  e.hidden = !text;
}
function hqDropShow(form) {
  const fs = hqDropFilesOf.get(form) || [], box = form.querySelector('.v-chips');
  box.replaceChildren();
  fs.forEach((f, i) => {
    const c = document.createElement('span');
    c.className = 'v-chip';
    if (/^image\//.test(f.type)) { const im = document.createElement('img'); im.className = 'v-chip-img'; im.alt = ''; im.src = URL.createObjectURL(f); c.appendChild(im); }
    c.appendChild(document.createTextNode(f.name));
    const x = document.createElement('button');
    x.type = 'button'; x.className = 'hq-plain v-chip-x'; x.setAttribute('aria-label', 'Remove ' + f.name);
    x.innerHTML = '<span class="hq-i" aria-hidden="true">close</span>';
    x.onclick = () => { fs.splice(i, 1); hqDropShow(form); };
    c.appendChild(x);
    box.appendChild(c);
  });
  box.hidden = !fs.length;
}
// A photo's preview: at most 240 px on its long side, JPEG; null when the browser can't draw it (e.g. HEIC on a PC),
// and the row then shows the photo itself.
function hqDropThumb(f) {
  if (!/^image\//.test(f.type)) return Promise.resolve(null);
  return new Promise((done) => {
    const im = new Image(), url = URL.createObjectURL(f);
    im.onload = () => {
      const k = Math.min(1, 240 / Math.max(im.naturalWidth, im.naturalHeight));
      const c = document.createElement('canvas');
      c.width = Math.max(1, Math.round(im.naturalWidth * k)); c.height = Math.max(1, Math.round(im.naturalHeight * k));
      const g = c.getContext('2d');
      g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height);
      g.drawImage(im, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url);
      c.toBlob((b) => done(b), 'image/jpeg', 0.75);
    };
    im.onerror = () => { URL.revokeObjectURL(url); done(null); };
    im.src = url;
  });
}
function hqDropAddFiles(form, list) {
  const fs = hqDropFilesOf.get(form) || [];
  const at = new Date(), hm = String(at.getHours()).padStart(2, '0') + String(at.getMinutes()).padStart(2, '0');
  [...list].forEach((f) => {
    if (f.size > 25 * 1048576) { hqDropErr(form, f.name + ' is over 25 MB'); return; }
    if (!f.name || /^image\.(png|jpe?g|gif|webp)$/i.test(f.name)) {  // a pasted picture has no name of its own
      f = new File([f], 'screenshot-' + hm + (fs.length ? '-' + (fs.length + 1) : '') + '.' + ((f.type.split('/')[1] || 'png').replace('jpeg', 'jpg')), {type: f.type});
    }
    f.hqThumb = hqDropThumb(f);  // made while you finish, ready by Add
    fs.push(f);
  });
  hqDropFilesOf.set(form, fs);
  hqDropShow(form);
}
function hqDropPick(input) { hqDropAddFiles(input.form, input.files); input.value = ''; }
function hqDropFiles(ev, form) {
  ev.preventDefault();
  form.classList.remove('v-over');
  if (ev.dataTransfer && ev.dataTransfer.files.length) hqDropAddFiles(form, ev.dataTransfer.files);
}
function hqDropPaste(ev, form) {
  const fs = [...((ev.clipboardData || {}).files || [])];
  if (!fs.length) return;  // words paste as words
  ev.preventDefault();
  hqDropAddFiles(form, fs);
}
function hqDropIdle(form) {
  window.hqSending = false;
  document.querySelectorAll('.hq-wait').forEach((b) => b.classList.remove('hq-wait'));
  form.querySelectorAll('[aria-busy]').forEach((b) => b.removeAttribute('aria-busy'));
  window.hqBusyNow = false;
}
// Brings the rows up to date in place: one page (3 rows), the section's count, and the live signal the page watches.
function hqDropRefresh(page) {
  const list = document.querySelector('.v-drop-list');
  if (!list) return Promise.resolve();
  return fetch('/drop/rows?page=' + (page || list.dataset.page || 1)).then((r) => {
    if (!r.ok) return;
    const count = r.headers.get('X-Count'), at = r.headers.get('X-Page');
    return r.text().then((html) => {
      list.innerHTML = html;
      list.dataset.page = at || 1;
      const c = list.closest('.hq-sec') && list.closest('.hq-sec').querySelector('.v-count');
      if (c && count !== null) c.textContent = count;
    });
  }).then(() => fetch('/api/live')).then((r) => r.json()).then((j) => { document.body.dataset.live = j.ids; }).catch(() => {});
}
function hqDropTurn(a) {
  hqDropRefresh(a.dataset.page);
  try { history.replaceState(null, '', a.dataset.page > 1 ? '/more/drop?drop=' + a.dataset.page : '/more/drop'); } catch (e) {}
  return false;
}
async function hqDropAdd(form) {
  const fs = hqDropFilesOf.get(form) || [];
  if (!form.text.value.trim() && !fs.length) { hqDropErr(form, 'Paste or type something first'); form.text.focus(); return false; }
  window.hqSending = true;
  hqBusy(form);
  const data = new FormData();
  data.append('text', form.text.value);
  for (let i = 0; i < fs.length; i++) {
    data.append('files', fs[i], fs[i].name);
    const t = await (fs[i].hqThumb || null);
    if (t) data.append('thumb' + i, t, 'thumb.jpg');
  }
  fetch('/drop', {method: 'POST', body: data}).then(async (r) => {
    if (!r.ok) throw new Error(((await r.json().catch(() => ({}))).detail) || 'HQ couldn’t add it');
    form.text.value = '';
    hqTalkGrow(form.text);
    hqDropFilesOf.set(form, []);
    hqDropShow(form);
    try { history.replaceState(null, '', '/'); } catch (e) {}
    return hqDropRefresh(1);
  }).then(() => hqDropIdle(form)).catch((e) => { hqDropIdle(form); hqDropErr(form, e.message); });
  return false;
}
function hqDropCopy(btn) {
  const text = btn.closest('.v-drop-r').querySelector('.v-drop-txt').textContent;
  const done = () => { btn.title = 'Copied'; btn.querySelector('.hq-i').textContent = 'check'; setTimeout(() => { btn.querySelector('.hq-i').textContent = 'content_copy'; btn.title = 'Copy'; }, 1500); };
  if (navigator.clipboard) navigator.clipboard.writeText(text).then(done); else {
    const t = document.createElement('textarea'); t.value = text; document.body.appendChild(t); t.select(); document.execCommand('copy'); t.remove(); done();
  }
}
function hqDropClear(btn) {
  const row = btn.closest('.v-drop-r');
  row.style.opacity = '.4';
  fetch('/drop/' + row.dataset.id + '/clear', {method: 'POST'}).then(() => hqDropRefresh());
}
function hqDropAgent(btn) {
  const row = btn.closest('.v-drop-r');
  window.hqSending = true;
  btn.querySelector('.hq-i').textContent = 'progress_activity';
  fetch('/drop/' + row.dataset.id + '/agent', {method: 'POST'}).then(async (r) => {
    if (!r.ok) throw new Error(((await r.json().catch(() => ({}))).detail) || 'HQ couldn’t start the chat');
    location.href = r.url;
  }).catch((e) => { window.hqSending = false; btn.querySelector('.hq-i').textContent = 'forward_to_inbox'; alert(e.message); });
}

// The sidebar (face-lift slice 2, owner 2026-12-01): the HQ button opens and closes it all the way; a laptop remembers it.
function hqSide() {
  const on = document.documentElement.classList.toggle('hq-side-on');
  document.querySelectorAll('.v-hqb').forEach((b) => b.setAttribute('aria-expanded', on));
  if (window.innerWidth >= 900 && !document.querySelector('.v-side-over')) { try { localStorage.setItem('hqSide', on ? '1' : '0'); } catch (e) {} }  // the chat's doesn't count
}
function hqSideAll(btn) {
  const shown = btn.textContent.trim() === 'Show less';
  document.querySelectorAll('.v-si-x').forEach((a) => { a.hidden = shown; });
  btn.textContent = shown ? 'Show ' + btn.dataset.n + ' more' : 'Show less';
}
// On the chat page the sidebar opens under the chat's header: keep its height in --hq-chat-h.
document.addEventListener('DOMContentLoaded', () => {
  const h = document.querySelector('.v-chat-hdr');
  if (!h) return;
  const s = () => document.documentElement.style.setProperty('--hq-chat-h', h.offsetHeight + 'px');
  s(); if (window.ResizeObserver) new ResizeObserver(s).observe(h);
});
