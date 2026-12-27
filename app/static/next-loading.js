/* The drawing shown while the node is asked for the first time: a pile of sheets, one for each layer it names, beside a
   list of their names. A sheet takes the page's own drawing once the node's answer for that layer is in, from the ground
   up. When all are read the pile opens out, and each sheet, line, square and name steps to its place on Now. It is
   decoration: the page under it is drawn as usual, and a press, a key or a scroll shows it. A poll never plays it. */
const NXLoad = (() => {
  const { esc, say, caps } = NX;
  const TICK = 1000 / 12, REST = 2, WHOLE = 4, LAND = 7, SHOW = 4, CUT = 5;   /* ticks: a sheet's climb, opening out, stepping to the page, the cards, shutting */
  const SLOW = 5000, SILENT = 8000, LATE = 2000;      /* said at five and eight seconds; how long past the hold a drawing is waited for */
  const A = 175, B = 66.5, SHEET = `M0 ${-B}L${A} 0L0 ${B}L${-A} 0Z`, MID = 'M0.0 -3.0L2.6 -1.5L2.6 1.5L0.0 3.0L-2.6 1.5L-2.6 -1.5Z';
  const READS = ['the node', 'its layers', 'its readings'], KEPT = ['health', 'layers', 'issues'];
  let run = null;

  const $ = s => document.querySelector(s);
  const el = (cls, into) => { const e = document.createElement('div'); e.className = cls; if (into) into.append(e); return e; };
  /* placed by a transform, so nothing under or beside it counts as having moved */
  const px = v => (typeof v === 'number' ? v.toFixed(1) + 'px' : v);
  const put = (e, box) => {
    const { left, top, ...rest } = box;
    if (left !== undefined) e.nxX = left;
    if (top !== undefined) e.nxY = top;
    for (const [k, v] of Object.entries(rest)) e.style[k] = px(v);
    e.style.transform = `translate(${px(e.nxX || 0)}, ${px(e.nxY || 0)})`;
  };
  const show = (e, is) => { e.style.visibility = is ? '' : 'hidden'; };
  const holding = () => { const t = String(getComputedStyle(document.documentElement).getPropertyValue('--motion-asking-hold')).trim(), n = parseFloat(t) || 0; return /ms$/.test(t) ? n : n * 1000; };
  const lerp = (a, b, q) => Object.fromEntries(Object.keys(b).map(k => [k, a[k] + (b[k] - a[k]) * q]));
  const ease = x => x * x * (3 - 2 * x);

  /* ---- the pile. y counts up from the ground sheet's middle, in the sheet's own units. The sheets near the open one, f, stand apart. ---- */
  const SHUT = 9, OPEN = [104, 46, 15];
  const lift = (n, f) => { const y = [0]; for (let i = 0; i < n - 1; i++) { const d = Math.abs(i - f), k = Math.floor(d), a = OPEN[k] || 0, b = OPEN[k + 1] || 0; y.push(y[i] + SHUT + a + (b - a) * (d - k)); } return y; };
  const tall = n => Math.max(0, ...Array.from({ length: n * 3 }, (_, i) => lift(n, i / 3)[n - 1]));
  const even = n => Array.from({ length: n }, (_, i) => (n > 1 ? i * tall(n) / (n - 1) : 0));

  /* the page's own drawing of a sheet, without pictures; nothing while the node's shapes are still on their way */
  function drawing(l) {
    if (l.more) return '';
    const inside = NXStack.face(l);
    if (NXStack.waits(l)) return null;
    return inside.replace(/<clipPath[\s\S]*?<\/clipPath>/g, '').replace(/<image\b[^>]*>(<\/image>)?/g, '') + (l.figure ? `<path class="nx-mid" d="${MID}"/>` : '');
  }
  const svg = inside => `<svg class="nx-load-svg" viewBox="${-A} ${-B} ${2 * A} ${2 * B}" aria-hidden="true" focusable="false"><path class="nx-plate" d="${SHEET}"/>${inside}<path class="nx-edge" d="${SHEET}"/></svg>`;

  function start() {
    if (run || document.hidden || NX.recording()) return;
    const root = el('nx-load'), back = el('nx-load-back', root), scr = el('nx-load-scr nx-screen', root);
    const stage = el('nx-load-stage nx-screen', root);     /* the pile is drawn on the dark screen, on paper too */
    root.setAttribute('aria-hidden', 'true');
    const said = el('nx-load-say', root), h = el('nx-load-h', said), p = el('nx-load-p', said), reads = el('nx-load-reads', said);
    h.textContent = 'Asking the node';
    const read = READS.map(w => { const e = el('nx-load-read', reads); e.textContent = w; return e; });
    const lead = [0, 1, 2].map(() => el('nx-load-line', stage));
    const stop = new AbortController(), opt = { signal: stop.signal, passive: true };
    run = { t0: Date.now(), root, stage, back, scr, said, p, read, lead, stop, sheets: [el('nx-load-s wait', stage)], rows: [], layers: null, f: 0, q: 0, phase: 'open', step: 0 };
    run.sheets[0].innerHTML = svg('');
    for (const name of ['click', 'keydown', 'wheel', 'touchmove', 'scroll', 'resize', 'hashchange']) addEventListener(name, end, opt);
    root.addEventListener('pointerdown', ev => ev.preventDefault());     /* focus stays where it was */
    document.addEventListener('visibilitychange', () => { if (document.hidden) end(); }, opt);
    document.body.append(root);
    draw();
    run.id = setInterval(tick, TICK);
  }
  function end() {
    if (!run) return;
    const r = run; run = null;
    clearInterval(r.id); r.stop.abort(); r.root.remove();
    for (const row of r.rows) row.classList.remove('nx-load-off');
  }

  /* the layers are in: a sheet and a line of the list for each, the ground first */
  function begin(now) {
    const r = run, layers = [...(NX.data.layers.layers || [])].reverse(), n = layers.length, short = !!$('#nx-now').hidden;
    r.layers = layers; r.short = short; r.at = now; r.hold = short ? 0 : holding(); r.still = !holding();
    if (!n || r.still) return end();
    r.dur = short ? n * TICK : Math.max(n * REST * TICK, r.hold - (now - r.t0) - 2 * WHOLE * TICK);
    r.sheets[0].remove();
    r.sheets = layers.map(l => { const e = el('nx-load-s wait', r.stage); e.dataset.layer = l.key; e.dataset.colour = l.colour; e.innerHTML = svg(''); return e; });
    const part = (cls, l) => { const e = el(cls, r.stage); e.dataset.colour = l.colour; return e; };
    r.names = layers.map(l => { const e = part('nx-load-n', l); e.textContent = caps(say(l.name)); return e; });
    r.marks = layers.map(l => part('nx-load-q', l));
    r.rules = layers.map(l => part('nx-load-line', l));
    r.got = layers.map(() => false);
    r.pos = [];
  }

  /* a sheet the node has answered for takes its drawing */
  function read(i) {
    const r = run, l = r.layers[i], inside = drawing(l);
    if (inside === null) return false;
    r.got[i] = true; r.sheets[i].innerHTML = svg(inside); r.sheets[i].dataset.gone = l.figure ? '' : '1';
    r.marks[i].dataset.gone = r.sheets[i].dataset.gone;
    return true;
  }

  const say2 = line => { if (run.p.textContent !== line) { run.p.textContent = line; $('#nx-say').textContent = line; } };

  function tick() {
    const r = run, now = Date.now(), past = now - r.t0;
    if (!r.layers) {
      if (!r.answered) {
        if (past >= SILENT) say2('The node did not answer. This page asks it again by itself.');
        else if (past >= SLOW) say2('Still asking the node.');
        return draw();
      }
      if (NX.state.phase !== 'ready' || !NX.data.layers) return end();
      begin(now);
      if (run !== r) return;
    } else if (NX.state.phase !== 'ready' || !NX.data.layers) return end();
    const n = r.layers.length;
    if (r.phase === 'open') {
      const prog = Math.min(1, (now - r.at) / r.dur);
      r.f = prog * (n - 1);
      for (let i = 0, taken = 0; i < n && taken < 3; i++) if (!r.got[i] && (i <= Math.round(r.f) || past >= r.hold) && read(i)) taken++;
      if (prog === 1 && (r.got.every(Boolean) || past >= r.hold + LATE) && past >= r.hold - WHOLE * TICK) r.phase = 'whole';
      return draw();
    }
    if (r.phase === 'whole') {
      r.q = Math.min(1, r.q + 1 / WHOLE);
      draw();
      return r.q === 1 && past >= r.hold ? leave() : undefined;
    }
    if (r.phase === 'land') return land();
    if (r.phase === 'show') return reveal();
    return shut();
  }

  /* ---- where everything stands ---- */
  function layout(n) {
    const w = innerWidth, h = innerHeight, side = w >= 900 || (w >= 640 && w > h), big = w >= 1800, small = w < 560, mid = w < 900;
    const lab = small ? 112 : big ? 330 : mid ? 160 : 226, words = big ? 450 : mid ? 200 : 340, px = small ? 12 : 28, py = side && h < 500 ? 12 : 24, gap = big ? 56 : mid ? 20 : 36, under = 176, line = big ? 24 : 16;
    const top = tall(n) + 2 * B, room = (side ? h * (h < 500 ? .94 : .86) : h - under - 54) - 2 * py;
    const a = Math.max(40, Math.min(side ? (w - 64 - words - gap - 2 * px - lab) / 2 : (w - 32 - 2 * px - lab) / 2, room / top * A, big ? 300 : 200)), k = a / A;
    /* the names keep a line each: where the pile is too low for that, the list runs a little past it */
    const span = n > 1 ? Math.max(tall(n) * k, Math.min(room - line, (n - 1) * line)) : 0, pitch = n > 1 ? span / (n - 1) : line;
    const W = 2 * a + 2 * px + lab, H = Math.max(top * k, span + line) + 2 * py, x = side ? (w - W - gap - words) / 2 : (w - W) / 2;
    const y = side ? (h - H) / 2 : Math.max(16, Math.min((h - H - 22 - 76) / 2, h - H - 22 - under));
    const base = y + H - py - B * k - (H - 2 * py - top * k) / 2, go = small ? 7 : big ? 34 : mid ? 12 : 24;
    return { k, a, x, y, W, H, side, words, gap, cx: x + px + a, base, go, pitch, list: base + (span - tall(n) * k) / 2, line: Math.min(line, pitch), room: px + lab - 2 * go - 20 };
  }
  /* a line of up to three parts, from a sheet's corner to a name's square */
  function lead(parts, x0, y0, x1, y1, bend) {
    const [one, two, three] = parts;
    put(one, { left: x0, top: y0, width: bend - x0, height: 1.25 });
    put(two, { left: bend, top: Math.min(y0, y1), width: 1.25, height: Math.abs(y1 - y0) });
    put(three, { left: bend, top: y1, width: Math.max(0, x1 - bend), height: 1.25 });
  }
  function draw() {
    const r = run, n = r.layers ? r.layers.length : 1, L = layout(n);
    put(r.scr, { left: L.x, top: L.y, width: L.W, height: L.H });
    put(r.said, L.side ? { left: L.x + L.W + L.gap, top: L.y + L.H - 150, width: L.words, height: 150 } : { left: L.x, top: L.y + L.H + 22, width: L.W, height: 'auto' });
    r.read.forEach((e, i) => { e.dataset.in = NX.data[KEPT[i]] ? '1' : ''; });
    const whole = r.phase !== 'open', flat = even(n);
    const y = !r.layers ? [0] : whole ? lift(n, r.f).map((v, i) => v + (flat[i] - v) * r.q) : lift(n, r.f);
    const box = i => ({ left: L.cx - L.a, top: L.base - y[i] * L.k - B * L.k, width: 2 * L.a, height: 2 * B * L.k });
    r.sheets.forEach((e, i) => { put(e, box(i)); });
    r.lead.forEach(e => show(e, false));
    if (!r.layers) return;
    const on = whole ? -1 : Math.round(r.f), tx = L.cx + L.a + 2 * L.go;
    r.sheets.forEach((e, i) => { e.className = 'nx-load-s' + (r.got[i] ? '' : ' wait') + (i === on ? ' on' : ''); });
    for (let i = 0; i < n; i++) {
      const row = L.list - (n > 1 ? i * L.pitch : 0), mine = r.rules[i], q = Math.min(7, Math.max(4, L.line - 6));
      const type = L.line < 16 ? { fontSize: Math.max(8, L.line - 2), lineHeight: L.line.toFixed(1) + 'px' } : { fontSize: '', lineHeight: '' };
      r.names[i].className = 'nx-load-n' + (r.got[i] ? ' got' : '') + (i === on ? ' on' : '');
      r.marks[i].className = 'nx-load-q' + (r.got[i] ? ' got' : '') + (i === on ? ' on' : '');
      put(r.names[i], { left: tx + 14, top: row - Math.min(16, L.line) / 2, maxWidth: L.room, ...type });
      put(r.marks[i], { left: tx, top: row - q / 2, width: q, height: q });
      put(mine, { left: L.cx + L.a + 1, top: row, width: tx - L.cx - L.a - 1, height: 1.25 });
      show(mine, whole && r.q === 1);
      r.pos[i] = { sheet: box(i), name: { left: tx + 14, top: row - Math.min(16, L.line) / 2 }, mark: { left: tx, top: row - q / 2, width: q, height: q } };
      if (i === on) {
        r.lead.forEach(e => { e.dataset.colour = r.layers[i].colour; show(e, true); });
        lead(r.lead, L.cx + L.a, L.base - y[i] * L.k, tx - 1, row, L.cx + L.a + L.go);
      }
    }
    r.box = { left: L.x, top: L.y, width: L.W, height: L.H };
  }

  /* all read: to the places on Now where they are shown, or else the pile shuts and the names go with it */
  const rect = e => { const b = e.getBoundingClientRect(); return { left: b.left, top: b.top, width: b.width, height: b.height }; };
  function leave() {
    const r = run, stack = $('#nx-stack'), to = stack && !r.short ? rect(stack) : null;
    r.step = 0;
    if (!to || !to.height || to.top > innerHeight) { r.phase = 'shut'; return; }
    const found = sel => new Map([...stack.querySelectorAll(sel)].map(e => [e.dataset.layer, e]));
    const plates = found('.nx-plate[data-layer]'), keys = found('button.nx-key[data-layer]');
    r.to = r.layers.map(l => {
      const plate = plates.get(l.key), key = keys.get(l.key);
      if (!plate || !key) return null;
      const card = rect(key), name = rect(key.querySelector('.nx-kn') || key);
      return { sheet: rect(plate.closest('svg')), name: { left: name.left, top: name.top }, mark: { left: card.left, top: card.top, width: 4, height: card.height } };
    });
    r.to.forEach((t, i) => { if (!t) for (const e of [r.sheets[i], r.names[i], r.marks[i]]) show(e, false); });
    r.rules.forEach(e => show(e, false));
    show(r.said, false);
    r.stack = to; r.phase = 'land';
  }
  function land() {
    const r = run, q = ease(++r.step / LAND), to = r.stack;
    const now = lerp(r.box, to, q);
    put(r.scr, now);
    r.back.style.clipPath = `inset(${now.top.toFixed(1)}px ${(innerWidth - now.left - now.width).toFixed(1)}px ${(innerHeight - now.top - now.height).toFixed(1)}px ${now.left.toFixed(1)}px)`;
    r.to.forEach((t, i) => {
      if (!t) return;
      const from = r.pos[i], sheet = lerp(from.sheet, t.sheet, q), mark = lerp(from.mark, t.mark, q);
      put(r.sheets[i], sheet); put(r.names[i], { ...lerp(from.name, t.name, q), maxWidth: 'none', fontSize: '', lineHeight: '' }); put(r.marks[i], mark);
      const x0 = sheet.left + sheet.width, y0 = sheet.top + sheet.height / 2;
      put(r.rules[i], { left: x0, top: y0, width: Math.max(0, mark.left - x0), height: 1.25 });
      show(r.rules[i], mark.left > x0);
    });
    if (r.step < LAND) return;
    r.rows = [...$('#nx-stack').querySelectorAll('.nx-lay')];
    for (const row of r.rows) row.classList.add('nx-load-off');
    r.back.remove(); r.scr.remove(); r.rules.forEach(e => e.remove());
    r.phase = 'show'; r.step = 0;
  }
  /* the cards appear from the ground up, and what stood in for them goes as each arrives */
  function reveal() {
    const r = run, step = ++r.step;
    if (step > SHOW) return end();
    const some = (list, i) => i >= Math.floor((step - 1) * list.length / SHOW) && i < Math.floor(step * list.length / SHOW);
    [...r.rows].reverse().forEach((row, i, all) => { if (some(all, i)) row.classList.remove('nx-load-off'); });
    r.layers.forEach((l, i) => { if (some(r.layers, i)) for (const e of [r.sheets[i], r.names[i], r.marks[i]]) e.remove(); });
  }
  function shut() {
    const r = run, n = r.layers.length, step = ++r.step;
    if (step <= WHOLE) {
      const q = step / WHOLE, L = layout(n), from = even(n), to = lift(n, -9);
      from.forEach((v, i) => put(r.sheets[i], { top: L.base - (v + (to[i] - v) * q) * L.k - B * L.k }));
      r.layers.forEach((l, i) => { if (i >= n * (1 - q)) for (const e of [r.names[i], r.marks[i], r.rules[i]]) show(e, false); });
      return;
    }
    if (step > WHOLE + CUT) return end();
    r.root.style.clipPath = `inset(${(step - WHOLE) * 100 / CUT}% 0 0 0)`;
  }

  NX.on('data', () => { if (run) run.answered = true; });
  /* A node that shut its readings is asked again with the token a person typed: the one other time they are asked for. */
  document.getElementById('nx-unlock').addEventListener('submit', () => {
    if (NX.state.phase === 'refused' && (document.getElementById('nx-admin').value.trim() || document.getElementById('nx-act').value.trim())) start();
  });
  start();
  return { end };
})();
