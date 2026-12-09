// After HQ restarts, every open page reloads once by itself (owner, 2026-12-09: *am I going to have to refresh every
// time?*): HQ says when it started (/api/started); when that changes, the page is old code. Never while you've typed
// something not yet sent (a message, an edit, a form), or while a message is on its way: it waits and reloads after.
(function () {
  const mine = document.body.dataset.started;
  if (!mine) return;
  const typing = () => [...document.querySelectorAll('input, textarea')].some((el) => el.type !== 'hidden' && el.type !== 'checkbox'
    && el.type !== 'radio' && el.value && el.value !== el.defaultValue);
  let stale = false;
  setInterval(() => {
    if (!stale) {
      fetch('/api/started', { cache: 'no-store' }).then((r) => r.json()).then((j) => { if (j.started && j.started !== mine) stale = true; }).catch(() => {});
    }
    if (stale && !typing() && !window.hqSending) location.reload();
  }, 5000);
})();
