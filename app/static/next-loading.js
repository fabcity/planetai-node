/* The drawing shown while the node is asked: a pile of sheets, one for each layer it names, beside a list of their
   names. Until the answer is in it is the plain pile of next.html, moved by next-loading.css alone, and characters come
   down through its open place. Once the node's answer for a layer is in, they fall on its sheet and lie there until the
   page's own drawing of it takes over, from the ground up; a sheet with no answer gets none. When all are read the pile opens
   out, and each sheet, line, square and name steps to its place on Now; on another tab the pile leaves first and the page
   comes up after it. It plays on the first asking, after a token is typed, when a person presses `Ask the node again` and
   when the network comes back to a silent page; asked again, the page's own pile first steps out to the middle. It is
   decoration: the page under it is drawn as usual, and a press, a key or a scroll shows it. A poll never plays it. */
const NXLoad = (() => {
  const { esc, say, caps } = NX;
  const REST = 2, WHOLE = 4, LAND = 7, SHOW = 4, CUT = 5;   /* ticks: a sheet's climb, opening out, stepping to the page, the cards, shutting */
  const SLOW = 5000, SILENT = 8000, LATE = 2000;      /* said at five and eight seconds; how long past the hold a drawing is waited for */
  const IN = 5;                                       /* ticks: the plain pile becoming the node's own */
  const FALL = 3, APART = 1, LIE = 1;                 /* characters: ticks to come down from the sheet above, between the first and the last, lying there */
  const OUT = 5, STEP = 60;                           /* the steps out of the page to the middle, when the node is asked again */
  const { TICK, A, B, SHEET, lift, ease, drawing } = NXPile;
  const KEPT = ['health', 'layers', 'issues'];
  const first = document.getElementById('nx-load'), plain = first.cloneNode(true);   /* in the page already; the copy is for asking again */
  const CHARS = [...plain.querySelectorAll('.nx-load-s')].map(e => [...e.querySelectorAll('i')].map(c => c.outerHTML).join(''));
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

  /* ---- the pile. Its shape is in next-pile.js ---- */
  const tall = n => NXPile.tall(n);
  const even = n => Array.from({ length: n }, (_, i) => (n > 1 ? i * tall(n) / (n - 1) : 0));

  const svg = inside => `<svg class="nx-load-svg" viewBox="${-A} ${-B} ${2 * A} ${2 * B}" aria-hidden="true" focusable="false"><path class="nx-plate" d="${SHEET}"/>${inside}<path class="nx-edge" d="${SHEET}"/></svg>`;

  function start() {
    if (run) return;
    if (document.hidden || NX.recording()) return first.remove();
    const there = first.isConnected, root = there ? first : plain.cloneNode(true), one = c => root.querySelector('.nx-load-' + c), all = c => [...root.querySelectorAll('.nx-load-' + c)];
    const back = one('back'), scr = one('scr'), stage = one('stage'), said = one('say'), p = one('p');     /* the pile is drawn on the dark screen, on paper too */
    one('late').remove();                             /* the scripts are here */
    const lead = [0, 1, 2].map(() => el('nx-load-line', stage));
    const stop = new AbortController(), opt = { signal: stop.signal, passive: true };
    /* the hold counts from when the drawing was first seen, and the node is asked from now */
    const paint = there && performance.getEntriesByType('paint')[0], t0 = Date.now();
    run = { t0, seen: paint ? t0 - performance.now() + paint.startTime : t0, root, stage, back, scr, said, p, read: all('read'), came: new Set(), lead, stop, sheets: all('s'), rows: [], layers: null, f: 0, q: 0, phase: 'open', step: 0 };
    for (const name of ['click', 'keydown', 'wheel', 'touchmove', 'resize', 'hashchange']) addEventListener(name, end, opt);
    addEventListener('scroll', () => { if (!(run.scrolled && !scrollY)) end(); }, opt);      /* its own step to the top is nobody's scroll */
    root.addEventListener('pointerdown', ev => ev.preventDefault());     /* focus stays where it was */
    document.addEventListener('visibilitychange', () => { if (document.hidden) end(); }, opt);
    if (!there) document.body.append(root);
    draw();
    run.id = setInterval(tick, TICK);
  }
  function end() {
    if (!run) return;
    const r = run; run = null;
    clearInterval(r.id); r.stop.abort(); r.root.remove();
    for (const row of r.rows) row.classList.remove('nx-load-off');
    if (r.held) focusBack();
  }
  /* to the key that was pressed, where the page still shows it, or else to the heading */
  function focusBack() {
    const key = $('#nx-again'), to = !key.hidden ? key : $('.nx-door:not([hidden]) h1') || $('#nx-head');
    if (!to.hasAttribute || !to.hasAttribute('tabindex')) to.setAttribute('tabindex', '-1');
    to.focus({ preventScroll: true });
  }

  /* asked again from the page: its own pile steps out of its place to the middle, and the asking starts from there */
  function again(stale) {
    if (run) return;
    const held = document.activeElement === $('#nx-again'), stack = $('#nx-stack');
    const box = stack && !$('#nx-now').hidden ? rect(stack) : null;
    start();
    if (!run) return;
    Object.assign(run, { again: true, skip: !!stale, held });
    if (!box) return;                                 /* no pile on this tab */
    const seen = box.width && box.top >= 0 && box.top <= innerHeight * .75;
    if (seen && holding() && ((NX.data.layers || {}).layers || []).length) stepOut(box); else top();
  }
  function top() {
    if (!scrollY) return;
    run.scrolled = true; scrollTo({ top: 0, behavior: 'instant' });
  }
  /* The exact way of `land`, backwards. What the page knew leaves its sheets from the sky down on the way. */
  function stepOut(box) {
    const r = run;
    clearInterval(r.id);
    parts([...NX.data.layers.layers].reverse());
    r.white = true; r.phase = 'ask'; r.f = 0;
    r.layers.forEach((l, i) => read(i));
    draw();                                           /* where each thing stands in the middle */
    places(box);
    r.phase = 'out'; r.step = 0;
    show(r.said, false); place(1); r.back.style.opacity = 0;
    r.id = setInterval(stepping, STEP);
  }
  function stepping() {
    const r = run, n = r.layers.length, step = ++r.step;
    const many = Math.max(3, Math.ceil(n / OUT));                 /* three a step, more where the pile is too tall for that */
    for (let i = n - 1 - (step - 1) * many; i >= 0 && i > n - 1 - step * many; i--) {
      r.got[i] = false; r.sheets[i].innerHTML = svg(''); r.sheets[i].className = 'nx-load-s wait';
      r.marks[i].className = 'nx-load-q'; r.cut[i] = true;
    }
    place(1 - ease(step / OUT)); r.back.style.opacity = step < OUT ? ease(step / OUT) : '';      /* the page goes under as the pile comes out */
    if (step < OUT) return;
    clearInterval(r.id);
    r.phase = 'ask'; show(r.said, true); top();
    for (const list of [r.sheets, r.names, r.marks]) list.forEach(e => show(e, true));
    draw();
    r.id = setInterval(tick, TICK);
  }

  /* the layers are in: a sheet and a line of the list for each, the ground first */
  function begin(now) {
    const r = run, layers = [...(NX.data.layers.layers || [])].reverse(), n = layers.length, short = !!$('#nx-now').hidden;
    r.short = short; r.hold = short ? 0 : holding(); r.still = !holding();
    if (!n || r.still) return end();
    const rest = (2 * WHOLE + IN + LIE + 1) * TICK;
    r.from = { scr: rect(r.scr), said: rect(r.said), sheets: r.sheets.map(rect), named: !!r.layers, chars: r.sheets.map(standing) };   /* wherever it stands now, it goes on from there */
    r.phase = 'open'; r.at = now + IN * TICK;
    r.dur = short ? Math.max(1, Math.min(n, 2 * WHOLE) - LIE - 1) * TICK : Math.max(Math.min(n * REST * TICK, r.hold - rest), r.hold - (now - r.seen) - rest);
    r.ahead = Math.min(3, FALL * TICK * (n - 1) / r.dur);   /* they set out as the place opens, and land while it is */
    parts(layers);
    /* the characters already there stay on a layer with an answer; on any other they go in the same step that names it */
    layers.forEach((l, i) => { if (r.from.chars[i] && l.figure && drawing(l)) scatter(i, r.from.chars[i]); });
  }

  /* ---- the characters. Each stands `h` over its sheet, 1 being the sheet above, and is seen as far as `o`.
     Those of the plain pile keep the height they had, `own`, in half-widths ---- */
  function standing(sheet) {
    const a = sheet.offsetWidth / 2, list = [...sheet.querySelectorAll('i')];
    return list.length ? list.map(c => { const now = getComputedStyle(c), m = new DOMMatrix(now.transform); return { h: 1, own: Math.max(0, -m.f / a), o: +now.opacity, lie: m.b !== 0 }; }) : null;
  }
  function scatter(i, was) {
    const r = run;
    r.sheets[i].insertAdjacentHTML('beforeend', CHARS[i % CHARS.length]);
    r.chars[i] = [...r.sheets[i].querySelectorAll('i')].map((e, j) => ({ e, h: 1, o: 0, ...(was && was[j]) }));
    r.chars[i].forEach(c => stand(c, 0));
  }
  const stand = (c, gap) => { c.e.style.setProperty('--h', (c.h * (c.own === undefined ? gap : c.own)).toFixed(3)); c.e.style.opacity = c.o.toFixed(2); c.e.classList.toggle('lie', !!c.lie); };
  /* One step down for all that are on their way. On a sheet with an answer they gather and lie; anywhere else they go out. */
  function fall(gap) {
    const r = run;
    r.chars.forEach((list, i) => {
      if (!list) return;
      const at = r.got[i] || r.phase !== 'open' ? -1 : r.fell[i];           /* steps since this sheet began to fill; none where the node has not answered, or the drawing is there */
      if (at >= 0) r.fell[i]++;
      r.sheets[i].style.setProperty('--a', px(r.sheets[i].offsetWidth / 2));
      list.forEach((c, j) => {
        if (at >= 0 && c.o < 1) { if (at < j % (APART + 1)) return; Object.assign(c, { o: 1, h: 1, lie: false, own: undefined }); }
        else if (c.h > 0) c.h = c.h < 1.1 / FALL ? 0 : c.h - 1 / FALL;
        else c.lie = true;
        if (!(at >= 0)) c.o = Math.max(0, c.o - .34);
        stand(c, gap(i));
      });
      if (!(at >= 0) && list.every(c => !c.o)) { list.forEach(c => c.e.remove()); r.chars[i] = null; }
    });
  }
  function parts(layers) {
    const r = run;
    r.root.classList.remove('first');
    for (const list of [r.sheets, r.names, r.marks, r.rules]) (list || []).forEach(e => e.remove());
    r.layers = layers; r.cut = [];
    r.sheets = layers.map(l => { const e = el('nx-load-s wait', r.stage); e.dataset.layer = l.key; e.dataset.colour = l.colour; e.innerHTML = svg(''); return e; });
    const part = (cls, l) => { const e = el(cls, r.stage); e.dataset.colour = l.colour; return e; };
    r.names = layers.map(l => { const e = part('nx-load-n', l); e.textContent = caps(say(l.name)); return e; });
    r.marks = layers.map(l => part('nx-load-q', l));
    r.rules = layers.map(l => part('nx-load-line', l));
    r.got = layers.map(() => false);
    r.chars = []; r.fell = [];
    r.pos = [];
  }

  /* a sheet the node has answered for takes its drawing */
  function read(i) {
    const r = run, l = r.layers[i], inside = drawing(l);
    if (inside === null) return false;
    r.got[i] = true; r.sheets[i].firstElementChild.outerHTML = svg(inside); r.sheets[i].dataset.gone = l.figure ? '' : '1';
    r.marks[i].dataset.gone = r.sheets[i].dataset.gone;
    return true;
  }

  /* the characters first, where there is a figure to place; then, once they lie, the drawing */
  function fill(i) {
    const r = run, l = r.layers[i];
    if (r.fell[i] === undefined) {
      if (!l.figure || !drawing(l)) return read(i);
      r.fell[i] = 0;
      if (!r.chars[i]) scatter(i);
      return true;
    }
    return r.fell[i] > FALL + APART + LIE && read(i);
  }

  const say2 = line => { if (run.p.textContent !== line) { run.p.textContent = line; $('#nx-say').textContent = line; } };

  function tick() {
    const r = run, now = Date.now(), past = now - r.seen, asked = now - r.t0;
    if (!r.layers || r.phase === 'ask') {
      if (!r.answered) {
        if (asked >= SILENT) say2('The node is slow to answer. This page goes on asking.');
        else if (asked >= SLOW) say2('Still asking the node.');
        return draw();
      }
      if (NX.state.phase !== 'ready' || !NX.data.layers) return end();
      r.p.textContent = '';                           /* the wait is over; what the page itself says is written already */
      begin(now);
      if (run !== r) return;
    } else if (NX.state.phase !== 'ready' || !NX.data.layers) return end();
    const n = r.layers.length;
    if (r.phase === 'open') {
      const way = (now - r.at) / r.dur, prog = Math.max(0, Math.min(1, way));
      r.in = Math.min(1, 1 + (now - r.at) / (IN * TICK));
      if (r.in === 1) r.from = null;
      r.f = prog * (n - 1);
      for (let i = 0, taken = 0; i < n && taken < 3; i++) if (!r.got[i] && (i <= way * (n - 1) + r.ahead || past >= r.hold) && fill(i)) taken++;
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
    const r = run;
    r.read.forEach((e, i) => { e.dataset.in = r.came.has(KEPT[i]) ? '1' : ''; });
    if (!r.layers) return;                            /* the plain pile stands by its own stylesheet */
    const n = r.layers.length, L = layout(n), q = r.from ? ease(Math.max(0, r.in || 0)) : 1, on_way = (was, to) => (r.from ? { ...to, ...lerp(was, { ...was, ...to }, q) } : to);
    put(r.scr, on_way(r.from && r.from.scr, { left: L.x, top: L.y, width: L.W, height: L.H }));
    put(r.said, L.side ? { left: L.x + L.W + L.gap, top: L.y + L.H - 150, width: L.words, height: 150 } : { left: L.x, top: L.y + L.H + 22, width: L.W, height: 'auto' });
    const whole = r.phase !== 'open', flat = even(n);
    const y = whole ? lift(n, r.f).map((v, i) => v + (flat[i] - v) * r.q) : lift(n, r.f);
    const box = i => ({ left: L.cx - L.a, top: L.base - y[i] * L.k - B * L.k, width: 2 * L.a, height: 2 * B * L.k });
    r.sheets.forEach((e, i) => { put(e, on_way(r.from && r.from.sheets[Math.min(i, r.from.sheets.length - 1)], box(i))); });
    /* the way down is the room under the sheet above; over the top one, as far as the edge of the screen */
    fall(i => (i < n - 1 ? (y[i + 1] - y[i]) * L.k : box(i).top - L.y) / L.a);
    r.lead.forEach(e => show(e, false));
    const on = whole || r.from || r.phase === 'ask' ? -1 : Math.round(r.f), tx = L.cx + L.a + 2 * L.go;
    r.sheets.forEach((e, i) => { e.className = 'nx-load-s' + (r.got[i] ? '' : ' wait') + (i === on ? ' on' : ''); });
    for (let i = 0; i < n; i++) {
      const row = L.list - (n > 1 ? i * L.pitch : 0), mine = r.rules[i], q = Math.min(7, Math.max(4, L.line - 6));
      const type = L.line < 16 ? { fontSize: Math.max(8, L.line - 2), lineHeight: L.line.toFixed(1) + 'px' } : { fontSize: '', lineHeight: '' };
      r.names[i].className = 'nx-load-n' + (r.got[i] || r.white ? ' got' : '') + (i === on ? ' on' : '');
      r.marks[i].className = 'nx-load-q' + (r.got[i] ? ' got' : '') + (i === on ? ' on' : '');
      put(r.names[i], { left: tx + 14, top: row - Math.min(16, L.line) / 2, maxWidth: L.room, ...type });
      put(r.marks[i], { left: tx, top: row - q / 2, width: q, height: q });
      put(mine, { left: L.cx + L.a + 1, top: row, width: tx - L.cx - L.a - 1, height: 1.25 });
      show(mine, whole && r.q === 1);
      if (r.from) for (const e of [r.names[i], r.marks[i]]) show(e, r.from.named);       /* a name comes once its place stands still */
      else if (r.phase === 'open') for (const e of [r.names[i], r.marks[i]]) show(e, true);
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
  /* where each sheet, name and card edge stands on the page; none for a layer that is folded away there */
  function places(box) {
    const r = run, stack = $('#nx-stack');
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
    r.stack = box;
  }
  /* between the middle (q 0) and the page (q 1): the screen, the sheets, the names, the card edges and the lines */
  function place(q) {
    const r = run, now = lerp(r.box, r.stack, q);
    put(r.scr, now);                                  /* the page stays covered meanwhile, so nothing of it is cut by the screen passing */
    r.to.forEach((t, i) => {
      if (!t) return;
      const from = r.pos[i], sheet = lerp(from.sheet, t.sheet, q), mark = lerp(from.mark, t.mark, q);
      put(r.sheets[i], sheet); put(r.names[i], { ...lerp(from.name, t.name, q), maxWidth: 'none', fontSize: '', lineHeight: '' }); put(r.marks[i], mark);
      const x0 = sheet.left + sheet.width, y0 = sheet.top + sheet.height / 2;
      put(r.rules[i], { left: x0, top: y0, width: Math.max(0, mark.left - x0), height: 1.25 });
      show(r.rules[i], mark.left > x0 && !r.cut[i]);
    });
  }
  function leave() {
    const r = run, stack = $('#nx-stack'), to = stack && !r.short ? rect(stack) : null;
    r.step = 0;
    if (!to || !to.height || to.top > innerHeight) { r.phase = 'shut'; return; }
    places(to);
    show(r.said, false);
    r.phase = 'land';
  }
  function land() {
    const r = run;
    place(ease(++r.step / LAND));
    if (r.step < LAND) return;
    r.rows = [...$('#nx-stack').querySelectorAll('.nx-lay')];
    for (const row of r.rows) row.classList.add('nx-load-off');
    const { left, top, width, height } = r.stack, x = [left, left + width].map(px), y = [top, top + height].map(px);
    r.back.style.clipPath = `polygon(evenodd, 0 0, 100% 0, 100% 100%, 0 100%, 0 0, ${x[0]} ${y[0]}, ${x[0]} ${y[1]}, ${x[1]} ${y[1]}, ${x[1]} ${y[0]}, ${x[0]} ${y[0]})`;
    r.scr.remove(); r.rules.forEach(e => e.remove());
    r.phase = 'show'; r.step = 0;
  }
  /* the page comes up around the pile, the cards appear from the ground up, and what stood in for them goes as each arrives */
  function reveal() {
    const r = run, step = ++r.step;
    if (step > SHOW) return end();
    r.back.style.opacity = 1 - step / SHOW;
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
      r.scr.style.opacity = r.stage.style.opacity = 1 - q;      /* the drawing is gone before the page is seen: no box lies on its heading */
      if (q === 1) show(r.said, false);
      return;
    }
    if (step > WHOLE + CUT) return end();
    r.root.style.opacity = 1 - (step - WHOLE) / CUT;
  }

  NX.on('came', what => { if (run && !run.skip) run.came.add(what); });       /* asked again, what it had before is not an answer */
  NX.on('data', () => { if (!run) return; if (run.skip) run.skip = false; else run.answered = true; });
  NX.on('again', again);
  /* A node that shut its readings is asked again with the token a person typed: the one other time they are asked for. */
  document.getElementById('nx-unlock').addEventListener('submit', () => {
    if (NX.state.phase === 'refused' && (document.getElementById('nx-admin').value.trim() || document.getElementById('nx-act').value.trim())) again();
  });
  start();
  return { end, small: NXPile.small };
})();
