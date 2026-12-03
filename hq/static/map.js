// The map (step 12b-2, owner 2026-11-14): drawn from the files each time.
// Information: cards, left to right; 2 open at most at each level (opening a third closes the one opened first; a domain
// opens its memory too). Access: services outside HQ on the left, agents next to them, the information cards on the
// right; click an agent and arrows show what it can change and read; click a card or a service and they show who reaches it.
// Scroll to zoom, drag to move.
(function () {
  const svg = document.getElementById("hqmap");
  if (!svg) return;
  const tree = JSON.parse(document.getElementById("hqmapdata").textContent);
  const acc = JSON.parse(document.getElementById("hqaccessdata").textContent);
  const info = document.getElementById("hqmapinfo");
  const NS = "http://www.w3.org/2000/svg";
  const COL = 150, ROW = 30, W = 136, H = 24;
  const KIND = {group: "Group", domain: "Domain", memory: "Source", source: "Source", section: "Section of memory"};
  const AGENT = "#7F77DD", GREY = "#888780", CHANGE = "#D85A30", READ = "#1D9E75";

  const all = {};
  (function walk(nodes, parent, colour, level) {
    nodes.forEach(n => {
      n.parent = parent; n.colour = n.colour || colour; n.level = level; all[n.id] = n;
      if (n.children) walk(n.children, n, n.colour, level + 1);
    });
  })(tree.groups, null, null, 0);
  const agents = acc.agents, byAgent = {};
  agents.forEach(a => byAgent[a.id] = a);

  const open = new Set(), order = {};
  const key = n => n.kind === "group" ? "group" + n.level : n.kind;
  function close(n) { open.delete(n.id); (n.children || []).forEach(close); }
  function toggle(n) {
    if (open.has(n.id)) { close(n); return null; }
    const k = key(n); order[k] = (order[k] || []).filter(id => open.has(id) && id !== n.id);
    let shut = null;
    if (order[k].length >= 2) { shut = all[order[k].shift()]; close(shut); }
    open.add(n.id); order[k].push(n.id);
    if (n.kind === "domain") { const m = (n.children || []).find(c => c.kind === "memory"); if (m) open.add(m.id); }
    return shut;
  }

  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const a in attrs) e.setAttribute(a, attrs[a]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function text(parent, x, y, s, cls) { const t = el("text", {x, y, "dominant-baseline": "central", class: "hq-map-t " + (cls || "")}, parent); t.textContent = s; return t; }

  function icon(g, kind, c) {
    if (kind === "group") el("rect", {x: 4, y: -5, width: 14, height: 10, rx: 2, fill: c}, g);
    if (kind === "domain") el("rect", {x: 6, y: -5, width: 10, height: 10, fill: c, "fill-opacity": .65}, g);
    if (kind === "memory" || kind === "source") {
      el("path", {d: "M5 -4v8a6 2.5 0 0 0 12 0v-8", fill: c}, g);
      el("ellipse", {cx: 11, cy: -4, rx: 6, ry: 2.5, fill: c, "fill-opacity": .5}, g);
    }
    if (kind === "section") el("circle", {cx: 11, cy: 0, r: 4, fill: c, "fill-opacity": .55}, g);
    if (kind === "agent") el("circle", {cx: 11, cy: 0, r: 6, fill: AGENT}, g);
    if (kind === "cat") el("circle", {cx: 11, cy: 0, r: 3, fill: c}, g);
    if (kind === "skill") el("rect", {x: 5, y: -6, width: 12, height: 12, rx: 3, fill: c, "fill-opacity": .8}, g);
    if (kind === "outside") el("rect", {x: 4, y: -4, width: 14, height: 8, rx: 4, fill: "none", stroke: GREY, "stroke-dasharray": "2 2"}, g);
  }

  function label(n) {
    let t = n.name;
    if (t.length > 17) t = t.slice(0, 16) + "…";
    const kids = n.children || [];
    if (kids.length) t += open.has(n.id) ? " ▾" : " ▸ " + kids.length;
    else if (n.kind === "section") t += " · " + n.lines;
    return t;
  }

  function card(parent, x, y, w, kind, colour, title, sub, onclick, hover) {
    const h = sub ? 34 : H;
    const g = el("g", {transform: `translate(${x},${y})`, class: "hq-map-card" + (onclick ? " hq-map-open" : "")}, parent);
    el("rect", {x: 0, y: -h / 2, width: w, height: h, rx: 6, fill: "#fff"}, g);
    el("rect", {x: 0, y: -h / 2, width: w, height: h, rx: 6, fill: kind === "outside" ? "none" : colour,
                "fill-opacity": kind === "group" ? .2 : kind === "agent" ? .15 : .08, stroke: colour,
                "stroke-width": kind === "group" || kind === "agent" ? 1.2 : .6, "stroke-dasharray": kind === "outside" ? "3 2" : "none"}, g);
    icon(g, kind, colour);
    text(g, 24, sub ? -7 : 0, title, kind === "group" || kind === "agent" ? "hq-map-b" : kind === "section" ? "hq-map-s" : "");
    if (sub) text(g, 24, 8, sub, "hq-map-s hq-map-small");
    if (hover) el("title", {}, g).textContent = hover;
    if (onclick) g.dataset.track = "map-node";
    if (onclick) g.addEventListener("click", () => { if (!moved) onclick(); });
    return g;
  }

  function arrow(parent, x1, y1, x2, y2, how) {
    const back = x2 < x1 ? 3 : -3, m = (x1 + x2) / 2;
    el("path", {d: `M${x1} ${y1}C${m} ${y1},${m} ${y2},${x2 + back} ${y2}`, fill: "none", "stroke-width": 1.6, "marker-end": "url(#hqmar)",
                stroke: how === "w" ? CHANGE : how === "r" ? READ : GREY, "stroke-dasharray": how === "w" ? "4 3" : "none"}, parent);
  }

  // the information cards, from x0; returns each visible card's place
  function cards(lines, layer, x0, onpick) {
    const rows = [];
    (function walk(nodes) { nodes.forEach(n => { rows.push(n); if (open.has(n.id) && n.children) walk(n.children); }); })(tree.groups);
    const pos = {};
    rows.forEach((n, i) => {
      const x = x0 + n.level * COL, y = 20 + i * ROW;
      pos[n.id] = {x, y};
      if (n.parent && pos[n.parent.id]) {
        const p = pos[n.parent.id];
        el("path", {d: `M${p.x + 11} ${p.y + H / 2}V${y}H${x}`, fill: "none", stroke: n.colour, "stroke-opacity": .45}, lines);
      }
      card(layer, x, y, W, n.kind, n.colour, label(n), null, () => onpick(n), KIND[n.kind] + ": " + n.name);
    });
    return {pos, rows: rows.length, right: x0 + Math.max(...rows.map(n => n.level)) * COL + W};
  }

  let view = "info", sel = null, box = [0, 0, 760, 420], fitted = null;
  function setBox(b) { box = b; svg.setAttribute("viewBox", b.join(" ")); }
  function begin() {
    svg.textContent = "";
    el("defs", {}, svg).innerHTML = '<marker id="hqmar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M1 1L9 5L1 9" fill="none" stroke="context-stroke" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></marker>';
    return [el("g", {}, svg), el("g", {}, svg), el("g", {}, svg)];
  }
  function finish(w, h) {
    fitted = [0, 0, Math.max(760, w + 16), Math.max(300, h)];
    svg.style.height = Math.min(900, Math.max(320, fitted[3] * svg.clientWidth / fitted[2])) + "px";
  }
  const pathOf = n => { const p = []; for (let x = n; x; x = x.parent) p.unshift(x.name); return p.join(" › "); };
  const within = (id, n) => { for (let x = all[id]; x; x = x.parent) if (x === n) return true; return false; };

  function drawInfo() {
    const [lines, , layer] = begin();
    const c = cards(lines, layer, 8, n => pickInfo(n));
    finish(c.right, 20 + c.rows * ROW + 10);
  }
  function pickInfo(n) {
    const shut = (n.children || []).length ? toggle(n) : null;
    redraw();
    let t = `<b>${KIND[n.kind]}</b> · ${pathOf(n)}`;
    if (n.kind === "memory") t += ` · ${n.children.length} sections · ${n.lines} lines`;
    if (n.kind === "section") t += ` · ${n.lines} lines` + (n.card ? ` · ${n.card}` : "");
    if (n.kind === "source" && n.purpose) t += ` · ${n.purpose}`;
    if (shut) t += ` · closed ${shut.name} to keep 2 open`;
    info.innerHTML = t + rowsLink(n);
  }
  const rowsLink = n => n.rows ? ` · <a class="hq-map-go" href="${n.rows}">See its rows →</a>` : "";

  const OX = 8, OW = 112, AX = 150, AW = 176, IX = 380;
  function drawAccess() {
    const [arrows, lines, layer] = begin();
    const c = cards(lines, layer, IX, n => pickNode(n));
    const H2 = Math.max(20 + c.rows * ROW + 10, 60 + agents.length * 56, 60 + acc.outside.length * 50);
    const ay = i => 36 + i * Math.max(56, (H2 - 72) / Math.max(1, agents.length - 1 || 1));
    const oy = i => 46 + i * Math.max(50, (H2 - 92) / Math.max(1, acc.outside.length - 1 || 1));
    const apos = {}, opos = {};
    acc.outside.forEach((o, i) => {
      opos[o] = oy(i);
      card(layer, OX, oy(i), OW, "outside", GREY, o, null, () => pickOut(o), "Outside HQ: " + o);
    });
    agents.forEach((a, i) => {
      apos[a.id] = ay(i);
      const g = card(layer, AX, ay(i), AW, "agent", AGENT, a.name, "in " + a.domain, () => pickAgent(a), a.about);
      if (sel && sel.agent && sel.agent !== a.id) g.setAttribute("opacity", .35);
    });
    const land = target => {  // where an arrow to a target lands: its card, or the nearest open card above it
      if (target.startsWith("out:")) return {x: OX + OW, y: opos[target.slice(4)], out: true};
      for (let n = all[target] || all[target.split("/")[0]]; n; n = n.parent) if (c.pos[n.id]) return {x: c.pos[n.id].x, y: c.pos[n.id].y};
      return null;
    };
    const draw = (a, r) => {
      const to = land(r.target); if (!to) return;
      arrow(arrows, to.out ? AX : AX + AW, apos[a.id] + 6, to.x, to.y, r.how);
    };
    if (sel && sel.agent) {
      const a = byAgent[sel.agent], seen = {};
      a.reach.forEach(r => { const to = land(r.target); if (!to) return; const k = to.x + ":" + to.y; if (!seen[k] || r.how === "w") seen[k] = r; });
      Object.values(seen).forEach(r => draw(a, r));
      a.asks.forEach(b => { if (apos[b] == null) return;
        el("path", {d: `M${AX + AW} ${apos[a.id] + 12}C${AX + AW + 40} ${apos[a.id] + 12},${AX + AW + 40} ${apos[b]},${AX + AW + 3} ${apos[b]}`,
                    fill: "none", stroke: GREY, "stroke-width": 1.6, "marker-end": "url(#hqmar)"}, arrows); });
    }
    if (sel && sel.hits) sel.hits.forEach(([a, r]) => draw(a, r));
    finish(c.right, H2);
  }
  function pickAgent(a) {
    sel = sel && sel.agent === a.id ? null : {agent: a.id};
    redraw();
    if (!sel) { info.textContent = "Click an agent to see what it can change and read."; return; }
    const ch = a.reach.filter(r => r.how === "w" && !r.target.startsWith("out:")).length, rd = a.reach.filter(r => r.how === "r" && !r.target.startsWith("out:")).length;
    const outs = a.reach.filter(r => r.target.startsWith("out:")).map(r => r.target.slice(4));
    info.innerHTML = `<b>${a.name}</b> · agent in ${a.domain}` + (a.about ? ` · ${a.about}` : "") +
      ` · can change ${ch} and read ${rd} sources` + (outs.length ? ` · uses ${outs.join(", ")}` : "") +
      (a.asks.length ? ` · can ask ${a.asks.map(x => x.split("/")[1]).join(", ")}` : "") + ". Open a group to see where each arrow lands." +
      ` <a class="hq-map-go" href="#" data-one="${a.id}">See all it can do →</a>`;
    info.querySelector("[data-one]").addEventListener("click", e => { e.preventDefault(); showOne(a.id); });
  }
  function who(test) {
    const hits = [], words = [];
    agents.forEach(a => {
      const rs = a.reach.filter(r => test(r.target)); if (!rs.length) return;
      const w = rs.some(r => r.how === "w");
      hits.push([a, {target: rs[0].target, how: w ? "w" : "r"}]);
      words.push(`${a.name} can ${w ? "change" : "read"} it (through ${[...new Set(rs.flatMap(r => r.via))].join(", ")})`);
    });
    return [hits, words];
  }
  function pickNode(n) {
    const shut = (n.children || []).length ? toggle(n) : null;
    const [hits, words] = who(t => within(t, n) || (n.kind === "domain" && t.startsWith(n.id + "/")));
    sel = {hits: hits.map(([a, r]) => [a, {target: n.id, how: r.how}])};
    redraw();
    info.innerHTML = `<b>${KIND[n.kind]}</b> · ${pathOf(n)} · ` + (words.length ? words.join(" · ") : "no agent reaches it") + (shut ? ` · closed ${shut.name} to keep 2 open` : "") + rowsLink(n);
  }
  function pickOut(o) {
    const [hits, words] = who(t => t === "out:" + o);
    sel = {hits};
    redraw();
    info.innerHTML = `<b>Outside HQ</b> · ${o} · ` + (words.length ? words.join(" · ") : "no agent uses it");
  }

  // Slice 3, one agent's reach: a card tree of what it can ask, which skills it can run, what it can change and read,
  // and what outside HQ it uses, each saying through which skill. A thing in 3 or more domains is one card.
  let one = null;
  const domName = id => id.split("/")[0], partName = id => id.split("/").slice(1).join("/");
  function grouped(list, many) {  // [{dom, name, via}] -> cards: a name in 3+ domains is one card, the rest by domain
    const byName = {}, out = [];
    list.forEach(x => (byName[x.name] = byName[x.name] || []).push(x));
    const done = new Set();
    const wide = {};  // names over the same 3+ domains share one card (remember, recall · 21 domains)
    Object.keys(byName).filter(n => byName[n].length >= 3).forEach(n => {
      const k = byName[n].map(x => x.dom).sort().join(",");
      (wide[k] = wide[k] || []).push(n);
      byName[n].forEach(x => done.add(x));
    });
    Object.values(wide).forEach(ns => {
      const xs = ns.flatMap(n => byName[n]);
      out.push({title: ns.join(", "), sub: `${byName[ns[0]].length} domains` + many(xs), colour: GREY});
    });
    const byDom = {};
    list.filter(x => !done.has(x)).forEach(x => (byDom[x.dom] = byDom[x.dom] || []).push(x));
    Object.entries(byDom).forEach(([dom, xs]) => out.push({title: xs.map(x => x.name).join(", "), sub: dom + many(xs), colour: (all[dom] || {}).colour || GREY}));
    return out;
  }
  function drawOne() {
    const [arrows, , layer] = begin();
    const a = byAgent[one];
    const via = xs => { const v = [...new Set(xs.flatMap(x => x.via || []).map(r => r.includes("/") ? partName(r) : r))]; return v.length ? " · through " + v.join(", ") : ""; };
    const cats = [];
    if (a.asks.length) cats.push(["Can ask", "a", a.asks.map(id => ({title: partName(id), sub: "in " + domName(id), colour: AGENT, kind: "agent", go: id}))]);
    if (a.runs.length) cats.push(["Can run skills", "a", grouped(a.runs.map(r => ({dom: domName(r), name: partName(r)})), () => "").map(c => ({...c, kind: "skill"}))]);
    const local = a.reach.filter(r => !r.target.startsWith("out:")).map(r => ({dom: domName(r.target), name: partName(r.target), via: r.via, how: r.how}));
    const ch = grouped(local.filter(r => r.how === "w"), via), rd = grouped(local.filter(r => r.how === "r"), via);
    if (ch.length) cats.push(["Can change", "w", ch.map(c => ({...c, kind: "source"}))]);
    if (rd.length) cats.push(["Can read", "r", rd.map(c => ({...c, kind: "source"}))]);
    const outs = a.reach.filter(r => r.target.startsWith("out:"));
    if (outs.length) cats.push(["Outside HQ it uses", "r", outs.map(r => ({title: r.target.slice(4), sub: via([r]).slice(3), colour: GREY, kind: "outside"}))]);
    let y = 30; const rows = [];
    cats.forEach(c => { const y0 = y; y += c[2].length * 42; rows.push([c, y0, y]); y += 14; });
    const h = Math.max(260, y + 10), ay = h / 2 - 10;
    card(layer, 8, ay, 170, "agent", AGENT, a.name, "in " + a.domain, null, a.about);
    rows.forEach(([c, y0, y1]) => {
      const cy = (y0 + y1 - 42) / 2 + 17;
      arrow(arrows, 178, ay + 6, 220, cy, c[1]);
      card(layer, 220, cy, 140, "cat", GREY, c[0]);
      c[2].forEach((it, i) => {
        const iy = y0 + 17 + i * 42;
        arrow(arrows, 360, cy, 400, iy + 4, c[1]);
        const t = it.title.length > 44 ? it.title.slice(0, 43) + "…" : it.title, sub = it.sub.length > 56 ? it.sub.slice(0, 55) + "…" : it.sub;
        card(layer, 400, iy, 330, it.kind, it.colour, t, sub || null, it.go ? () => showOne(it.go) : null, it.title + " · " + it.sub);
      });
    });
    finish(740, h);
  }
  function showOne(id) {
    one = id; view = "one"; sel = null;
    document.querySelectorAll("[data-view]").forEach(x => x.classList.toggle("hq-map-on", x.dataset.view === "one"));
    document.querySelectorAll("[data-key]").forEach(k => k.hidden = k.dataset.key !== "one");
    pickerFill();
    redraw();
    const a = byAgent[id];
    info.innerHTML = `<b>${a.name}</b> · agent in ${a.domain}` + (a.about ? ` · ${a.about}` : "") + ". Hover a card for all of it; click an agent it can ask to see that one.";
  }
  function pickerFill() {
    const p = document.getElementById("hqmappick"); if (!p) return;
    p.hidden = view !== "one"; p.textContent = "";
    agents.forEach(a => { const b = document.createElement("button"); b.type = "button"; b.className = "hq-map-btn" + (a.id === one ? " hq-map-on" : "");
      b.textContent = a.name; b.addEventListener("click", () => showOne(a.id)); p.appendChild(b); });
  }

  function redraw() { (view === "info" ? drawInfo : view === "one" ? drawOne : drawAccess)(); setBox(fitted); }
  document.querySelectorAll("[data-view]").forEach(b => b.addEventListener("click", () => {
    if (b.dataset.view === "one") { showOne(one || (agents.find(a => a.name === "advisor") || agents[0]).id); return; }
    view = b.dataset.view; sel = view === "access" && agents.length ? {agent: (agents.find(a => a.name === "advisor") || agents[0]).id} : null;
    pickerFill();
    document.querySelectorAll("[data-view]").forEach(x => x.classList.toggle("hq-map-on", x === b));
    document.querySelectorAll("[data-key]").forEach(k => k.hidden = k.dataset.key !== view);
    redraw();
    if (sel && sel.agent) { const a = byAgent[sel.agent]; sel = null; pickAgent(a); }
    else info.textContent = "Click a group to open it.";
  }));

  // zoom and move
  function zoom(f, cx, cy) {
    const [x, y, w, h] = box, nw = Math.min(fitted[2] * 3, Math.max(120, w * f)), nh = nw * h / w;
    cx = cx == null ? x + w / 2 : cx; cy = cy == null ? y + h / 2 : cy;
    setBox([cx - (cx - x) * nw / w, cy - (cy - y) * nh / h, nw, nh]);
  }
  function point(e) { const r = svg.getBoundingClientRect(); return [box[0] + (e.clientX - r.left) * box[2] / r.width, box[1] + (e.clientY - r.top) * box[3] / r.height]; }
  svg.addEventListener("wheel", e => { e.preventDefault(); const [cx, cy] = point(e); zoom(e.deltaY > 0 ? 1.15 : 1 / 1.15, cx, cy); }, {passive: false});
  let drag = null, moved = false;
  svg.addEventListener("pointerdown", e => { drag = {x: e.clientX, y: e.clientY, box: box.slice()}; moved = false; });
  window.addEventListener("pointermove", e => {
    if (!drag) return;
    const r = svg.getBoundingClientRect(), dx = (e.clientX - drag.x) * box[2] / r.width, dy = (e.clientY - drag.y) * box[3] / r.height;
    if (Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) > 4) moved = true;
    if (moved) setBox([drag.box[0] - dx, drag.box[1] - dy, box[2], box[3]]);
  });
  window.addEventListener("pointerup", () => { drag = null; setTimeout(() => { moved = false; }, 0); });
  document.querySelectorAll("[data-zoom]").forEach(b => b.addEventListener("click", () => {
    const z = b.dataset.zoom; if (z === "fit") setBox(fitted); else zoom(z === "in" ? 1 / 1.3 : 1.3);
  }));

  redraw();
})();
