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
