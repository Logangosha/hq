// Statistics (HQ learns pieces 1 and 2, owner 2026-12-03): one listener on every page. It tells HQ which page you opened
// and how long it took, what you used and how long that took, what was on screen, how long you stayed, and that a page
// hit an error. Never what you type or read: hq/elements.py keeps only names HQ wrote itself. A test browser isn't counted.
(function () {
  if (navigator.webdriver) return;
  const embed = document.body.classList.contains('v-embed'), path = document.body.dataset.path || location.pathname;  // a page can say what it is, when its address can't (Improve HQ's lines)
  const born = performance.now(), seenAfter = new Set(), queue = [];
  const put = (e) => { queue.push(e); if (queue.length >= 20) flush(); };
  function flush() {
    if (!queue.length) return;
    const body = JSON.stringify({path, events: queue.splice(0)});
    if (!navigator.sendBeacon || !navigator.sendBeacon('/api/tracked', new Blob([body], {type: 'application/json'}))) {
      realFetch('/api/tracked', {method: 'POST', headers: {'Content-Type': 'application/json'}, body, keepalive: true}).catch(() => {});
    }
  }
  const realFetch = window.fetch.bind(window);
  setInterval(flush, 4000);

  // ---- what an element is: a few candidates, most exact first
  const ATTRS = ['act', 'c', 'v', 'go', 'm', 'view', 'zoom', 'one', 'newchat', 'say', 'form', 'n'];
  function saw(el, ev) {
    const out = [];
    if (el.dataset && el.dataset.track) out.push('track:' + el.dataset.track);
    ['on' + ev, 'onclick', 'onsubmit', 'onchange', 'oninput'].forEach((k) => {
      const code = el.getAttribute && el.getAttribute(k);
      if (code) (code.match(/(^|[^.\w])([A-Za-z_]\w*)\s*\(/g) || []).forEach((f) => {
        const n = f.replace(/^[^A-Za-z_]/, '').replace(/\s*\($/, '');
        if (n !== 'if' && n !== 'return') out.push('fn:' + n);
      });
    });
    ATTRS.forEach((k) => { if (el.dataset && k in el.dataset) { if (/^[-\w]{1,12}$/.test(el.dataset[k]) && k !== 'say' && k !== 'n') out.push('attr:data-' + k + '=' + el.dataset[k]); out.push('attr:data-' + k); } });
    if (el.tagName === 'FORM') {
      const u = new URL(el.getAttribute('action') || path, location.origin), d = el.querySelector('[name=do]');
      out.push('form:' + u.pathname + '|' + (d ? d.value : ''));
    }
    if (el.tagName === 'A' && el.hasAttribute('href')) {
      const u = new URL(el.href, location.href);
      if ([].includes.call(el.classList, 'v-si-x')) out.push('cls:v-si-x');
      out.push('to:' + (u.origin === location.origin ? u.pathname : 'outside'));
    }
    ['aria-label', 'title'].forEach((k) => { const v = el.getAttribute && el.getAttribute(k); if (v && v.length < 40) out.push('label:' + v); });
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName)) out.push('field:' + (el.name || ''));
    [].forEach.call(el.classList || [], (c) => out.push('cls:' + c));
    out.push('tag:' + el.tagName.toLowerCase());
    return out.slice(0, 24);
  }
  function area(el) {
    const out = [];
    for (let e = el; e && e !== document.body; e = e.parentElement) {
      if (e.dataset && e.dataset.sec) out.push('sec:' + e.dataset.sec);
      if (e.dataset && e.dataset.k) out.push('k:' + e.dataset.k);
      if (e.dataset && e.dataset.keep) out.push('keep:' + e.dataset.keep);
      if (e.id === 'side' || e.id === 'topbar') out.push('id:' + e.id);
      if (e.matches && e.matches('.hq-sec')) {
        const t = e.querySelector('.hq-sh-t');
        const n = t && [].filter.call(t.childNodes, (x) => x.nodeType === 3).map((x) => x.textContent).join('').trim();
        if (n && n.length < 40) out.push('title:' + n);
      }
    }
    return out.slice(0, 12);
  }

  // ---- how long a click takes: until HQ has answered what it asked for and drawn it; a click that leaves the page, until the next one is ready
  let going = null;  // the click being timed
  window.fetch = function (input, init) {
    const url = String((input && input.url) || input), quiet = /\/(events|api)(\/|\?|$)/.test(url);
    const g = !quiet && going && !going.done ? going : null;
    if (g) g.open++;
    const p = realFetch(input, init);
    if (!g) return p;
    const end = () => { g.open--; settle(g); };
    p.then((r) => { if (r.status >= 500) put({k: 'error', what: 'HQ answered with an error'}); end(); }, end);
    return p;
  };
  function settle(g) {
    if (g.open || g.done || g.leaving) return;
    clearTimeout(g.t);
    g.t = setTimeout(() => { if (g.open || g.done || g.leaving) return; g.done = true; put(Object.assign(g.e, {ms: Math.round(g.last - g.at)})); }, 80);
    requestAnimationFrame(() => requestAnimationFrame(() => { if (!g.done) g.last = performance.now(); }));
  }
  function used(el, ev, time, event) {
    const e = {k: 'use', area: area(el), saw: saw(el, ev)}, key = e.area.join() + e.saw.join();
    if (!seenAfter.has(key)) { seenAfter.add(key); e.after = Math.round(performance.now() - born); }
    if (!time) { put(e); return e; }
    if (going && !going.done) { going.done = true; put(going.e); }
    const g = going = {e, at: performance.now(), last: performance.now(), open: 0, done: false};
    setTimeout(() => {  // a link or a form that really leaves this page is timed until the next page is ready
      const link = el.tagName === 'A' && el.hasAttribute('href') && !el.hasAttribute('download') && el.target !== '_blank' && new URL(el.href, location.href).origin === location.origin;
      g.leaving = Boolean(event && !event.defaultPrevented && !embed && (link || el.tagName === 'FORM'));
      settle(g);
    }, 0);
    setTimeout(() => { if (!g.done) { g.done = true; put(g.e); } }, 30000);
    return e;
  }
  let lastClick = {form: null, at: 0};
  document.addEventListener('click', (ev) => {
    if (!ev.isTrusted || !ev.target.closest) return;
    const el = ev.target.closest('a[href],button,summary,[onclick],[role=button],[role=tab],[data-track]');
    if (!el || /^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName)) return;
    const form = el.form || (el.tagName === 'BUTTON' && el.closest('form'));
    if (form && el.tagName === 'BUTTON' && el.type === 'submit') {
      if (!el.getAttribute('onclick')) return;  // its form's submit counts it, once
      lastClick = {form, at: performance.now()};
    }
    used(el, 'click', true, ev);
  }, true);
  document.addEventListener('submit', (ev) => {
    if (!ev.isTrusted || (lastClick.form === ev.target && performance.now() - lastClick.at < 500)) return;
    used(ev.target, 'submit', true, ev);
  }, true);
  const typed = new WeakSet();
  const field = (ev) => { const el = ev.target; if (!ev.isTrusted || typed.has(el) || !el.matches || !el.matches('input,select,textarea')) return; typed.add(el); used(el, ev.type, false); };
  document.addEventListener('input', field, true);
  document.addEventListener('change', field, true);
  document.addEventListener('dragstart', (ev) => { const el = ev.target.closest && ev.target.closest('[draggable=true]'); if (el && ev.isTrusted) used(el, 'dragstart', false); }, true);
  document.addEventListener('drop', (ev) => { const el = ev.target.closest && ev.target.closest('[ondrop]'); if (el && ev.isTrusted) used(el, 'drop', false); }, true);

  // ---- the page: opened, how long it took, how long you stayed, what was on screen, its errors
  const nav = performance.getEntriesByType('navigation')[0];
  let from = '';
  try { from = document.referrer && new URL(document.referrer).origin === location.origin ? new URL(document.referrer).pathname : ''; } catch (e) {}
  if (!embed && !(nav && nav.type === 'reload') && from !== path) put({k: 'open'});
  if (!embed) {
    let was = null;  // the click on the last page that brought us here
    try { was = JSON.parse(sessionStorage.getItem('hqGoing') || 'null'); sessionStorage.removeItem('hqGoing'); } catch (x) {}
    const ready = () => setTimeout(() => {
      if (was && was.e) {
        const ms = Date.now() - was.at;
        if (ms >= 0 && ms < 60000) was.e.ms = Math.round(ms);
        realFetch('/api/tracked', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({path: was.path, events: [was.e]}), keepalive: true}).catch(() => {});
        was = null;
      }
      if (!nav || !nav.loadEventEnd) return;
      put({k: 'load', ms: Math.round(nav.loadEventEnd), after: Math.round(nav.responseEnd)});  // after: HQ's part of it
    }, 0);
    if (document.readyState === 'complete') ready(); else window.addEventListener('load', ready);
  }
  let shown = 0, tick = performance.now();
  const onScreen = new Map();
  setInterval(() => {
    const now = performance.now(), dt = now - tick;
    tick = now;
    if (document.hidden || embed || dt > 5000) return;
    shown += dt;
    document.querySelectorAll('[data-sec],[data-k],.hq-sec').forEach((el) => {
      const r = el.getBoundingClientRect();
      if (!r.height || r.bottom < 0 || r.top > innerHeight) return;
      const open = !el.hasAttribute('data-fold') || el.classList.contains('hq-op');
      if (!open || Math.min(r.bottom, innerHeight) - Math.max(r.top, 0) < Math.min(r.height, innerHeight) * .4) return;
      const a = area(el), key = a.join(), n = (onScreen.get(key) || 0) + dt;
      onScreen.set(key, n);
      if (n >= 3000 && n - dt < 3000) put({k: 'seen', area: a});
    });
  }, 1000);
  window.addEventListener('pagehide', () => {
    if (going && !going.done) {  // it left the page: the click took as long as the next page takes to come
      going.done = true;
      try { sessionStorage.setItem('hqGoing', JSON.stringify({path, e: going.e, at: Date.now() - (performance.now() - going.at)})); } catch (x) { put(going.e); }
    }
    if (shown >= 1000) put({k: 'stay', ms: Math.round(shown)});
    shown = 0;
    flush();
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden) flush(); });
  window.addEventListener('error', (ev) => {
    const at = String(ev.filename || '').split('/').pop().split('?')[0];
    put({k: 'error', what: /^[\w-]+\.js$/.test(at) ? at + ':' + ev.lineno : 'on the page:' + (ev.lineno || 0)});
  });
  window.addEventListener('unhandledrejection', () => put({k: 'error', what: 'a request failed'}));
})();
