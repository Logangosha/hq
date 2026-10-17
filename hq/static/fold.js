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
