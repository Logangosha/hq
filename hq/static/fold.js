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

// Run: once sent, the Input locks and the button spins and counts until HQ answers with the next page.
function hqRunning(form) {
  form.classList.add('v-busy');
  form.querySelectorAll('input, textarea').forEach((el) => { el.readOnly = true; });
  const btn = form.querySelector('.hq-btn-primary');
  const t0 = Date.now();
  const show = () => { btn.innerHTML = '<span class="hq-i hq-spin" aria-hidden="true">progress_activity</span>Running… ' + Math.floor((Date.now() - t0) / 1000) + ' s'; };
  show();
  setTimeout(() => { btn.disabled = true; }, 0);
  form.hqTick = setInterval(show, 1000);
}
// Back to a page the browser kept from before Run: show the form as new, not still running.
window.addEventListener('pageshow', (e) => { if (e.persisted && document.querySelector('form.v-busy')) location.reload(); });
