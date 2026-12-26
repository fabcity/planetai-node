/* Place: the kilometre round the node, cell by cell; what changed year on year; the map against the satellite; and what
   the map names. Every figure is the node's own. This file only draws. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id), { esc, num, say } = NX;
  const drawnBy = name => $(`nx-place-${name}`);
  const FINGER = 44, TEN_MINUTES = 6e5, FRAME_HALF = 600;
  const SHARES = { roof: 'under a roof', green: 'green cover', road: 'road', water: 'water', open: 'open ground' };
  const NO_MAP = 'This node has no map of the place yet. Whoever runs it fetches one with: <code>planetai run place refresh</code>';
  const NO_KEY = "The household's key opens this. Press unlock in the bar and type it.";
  const NO_SAT = 'No satellite count here yet.';
  const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  const st = { size: 'small', n: null, at: null, lay: 'cells', view: null, year: null, playing: 0, asked: '' };
  const got = { km: {}, frame: {}, paths: {}, pics: {}, earth: null, gaps: null, why: '', status: 0 };
  let built = false, drag = null, wanted = [];

  /* ---- honeycombs: so many hexagons `p` apart, packed from the middle outwards ---- */
  function clump(n, p) {
    const spots = [], k = Math.ceil(Math.sqrt(n)) + 3;
    for (let j = -k; j <= k; j++) {
      for (let i = -k; i <= k; i++) {
        const x = (i + (j & 1 ? .5 : 0)) * p, y = j * p * .866;
        spots.push([x, y, Math.hypot(x - p * .22, y - p * .13)]);
      }
    }
    const at = spots.sort((a, b) => a[2] - b[2]).slice(0, n), xs = at.map(c => c[0]), ys = at.map(c => c[1]);
    const mx = (Math.min(...xs) + Math.max(...xs)) / 2, my = (Math.min(...ys) + Math.max(...ys)) / 2;
    return { at: at.map(c => [c[0] - mx, c[1] - my]), w: Math.max(...xs) - Math.min(...xs) + p, h: Math.max(...ys) - Math.min(...ys) + p * 1.16 };
  }
  const corner = (x, y, r) => [0, 60, 120, 180, 240, 300].map(a => `${(x + r * Math.sin(a * Math.PI / 180)).toFixed(1)},${(y - r * Math.cos(a * Math.PI / 180)).toFixed(1)}`).join(' ');
  /* One honeycomb as a drawing; `size(i)` shrinks the hexagons that stand for less than a whole. */
  function comb(n, p, cls, size = () => 1) {
    if (!n) return '';
    const c = clump(n, p), r = p / Math.sqrt(3) * .88;
    const d = c.at.map(([x, y], i) => `M${corner(x, y, Math.max(1.6, r * size(i)))}Z`).join('');
    return `<svg class="nx-pl-hexes ${cls}" viewBox="${(-c.w / 2).toFixed(1)} ${(-c.h / 2).toFixed(1)} ${c.w.toFixed(1)} ${c.h.toFixed(1)}" width="${c.w.toFixed(0)}" aria-hidden="true"><path d="${d}"/></svg>`;
  }

  /* ---- asking ---- */
  const sig = () => `${NX.state.viewOnly}|${Math.floor(Date.parse((NX.data.layers || {}).as_of || 0) / TEN_MINUTES)}`;
  const soft = path => NX.get(path).catch(() => null);
  async function km(size) {
    try { got.km[size] = await NX.get('place/kilometre?cells=' + size); got.status = 0; }
    catch (e) { got.km[size] = null; got.status = e.status || 1; got.why = e.message; }
  }
  async function ask() {
    if (st.asked === sig()) return;
    st.asked = sig();
    got.frame = {}; got.paths = {};
    const [earth, gaps] = await Promise.all([soft('earth'), soft('place/gaps'), km(st.size)]);
    got.earth = earth; got.gaps = gaps;
    fill();
    years();
    await Promise.all([shape(st.lay === 'cells' ? 'buildings' : shapeOf(st.lay)), shape('roads'), ...UNDER.map(shape)]);
    drawnBy('legend').innerHTML = legend();
    paint();
  }
  const layers = () => ((NX.data.layers || {}).layers || []).filter(l => (l.drawing || {}).href && (l.drawing || {}).shape);
  const shapeOf = key => ((layers().find(l => l.key === key) || {}).drawing || {}).shape;
  async function shape(name) {
    if (!name || got.frame[name] !== undefined) return;
    got.frame[name] = null;
    try {
      if (name !== 'picture') got.frame[name] = await NX.get(`frame/${name}?sheet=1`);
      else {
        const p = await NX.get(`frame/${name}?sheet=1`, { as: 'picture' });
        if (globalThis.createImageBitmap) got.frame[name] = { image: await createImageBitmap(p.pixels), half: p.half };
      }
    } catch (e) { /* the node keeps none of it, or this screen may not ask */ }
  }

  /* ---- the cells ---- */
  const cells = () => ((got.km[st.size] || {}).list || []);
  const cell = n => cells().find(c => c.n === n);
  const box = ring => {
    const xs = ring.map(p => p[0]), ys = ring.map(p => p[1]);
    return { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) };
  };
  const mid = c => { const b = box(c.outline); return [(b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2]; };
  const whole = () => {
    const far = cells().flatMap(c => c.outline).reduce((a, p) => Math.max(a, Math.abs(p[0]), Math.abs(p[1])), 0);
    return { x: 0, y: 0, half: (far || 1000) * 1.02 };
  };
  const view = () => st.view || whole();
  const wide = () => drawnBy('plan').clientWidth || 560;
  const isKey = () => {
    const c = cells()[0];
    if (!c) return false;
    const b = box(c.outline), k = wide() / (2 * view().half);
    return Math.min(b.x1 - b.x0, b.y1 - b.y0) * k >= FINGER;
  };

  /* ---- the plan: the ground on a canvas, the cells over it ---- */
  const ring = (path, pts, shut) => { pts.forEach((p, i) => path[i ? 'lineTo' : 'moveTo'](p[0], -p[1])); if (shut) path.closePath(); };
  function pathsOf(name) {
    const data = got.frame[name];
    if (!data || data.image) return null;
    if (!got.paths[name]) {
      const fill = new Path2D(), line = new Path2D();
      (data.polygons || []).forEach(p => ring(fill, p, true));
      (data.lines || []).forEach(l => ring(line, l, false));
      got.paths[name] = { fill, line };
    }
    return got.paths[name];
  }
  const TONE = { houses: '--nx-ink', built: '--nx-ink', mixed: '--layer-built', green: '--layer-plants', water: '--layer-water' };
  const UNDER = Object.keys({ green: 1, water: 1 });   // drawn under the buildings, with the cells
  const HUE = { buildings: '--nx-ink', green: '--layer-plants', water: '--layer-water', streams: '--layer-water', contours: '--layer-ground' };
  function paint() {
    const cv = drawnBy('cv'), over = drawnBy('over'), v = view();
    over.setAttribute('viewBox', `${v.x - v.half} ${-v.y - v.half} ${2 * v.half} ${2 * v.half}`);
    if (!cv.getContext || !globalThis.Path2D) return;
    const w = wide(), dpr = Math.min(2, globalThis.devicePixelRatio || 1), g = cv.getContext('2d');
    if (cv.width !== Math.round(w * dpr)) cv.width = cv.height = Math.round(w * dpr);
    const css = getComputedStyle(cv), tone = name => css.getPropertyValue(name).trim();
    const k = (w * dpr) / (2 * v.half), thin = dpr / k;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, cv.width, cv.height);
    g.setTransform(k, 0, 0, k, (v.half - v.x) * k, (v.half + v.y) * k);
    const pic = got.frame.picture;
    if (st.lay !== 'cells' && shapeOf(st.lay) === 'picture' && pic && pic.image) {
      const h = pic.half || FRAME_HALF;
      g.drawImage(pic.image, -h, -h, 2 * h, 2 * h);
    }
    if (st.lay === 'cells') {
      g.globalAlpha = .3;
      for (const c of cells()) {
        if (!TONE[c.kind.key]) continue;
        const path = new Path2D();
        ring(path, c.outline, true);
        g.fillStyle = tone(TONE[c.kind.key]); g.fill(path);
      }
      g.globalAlpha = .55;
      for (const name of UNDER) {
        const under = pathsOf(name);
        if (under) { g.fillStyle = tone(HUE[name]); g.fill(under.fill); }
      }
      g.globalAlpha = 1;
    }
    const roads = pathsOf('roads');
    if (roads) { g.lineWidth = 1.2 * thin; g.strokeStyle = tone('--nx-mute'); g.stroke(roads.line); }
    const open = st.lay === 'cells' ? 'buildings' : shapeOf(st.lay), own = open !== 'roads' && pathsOf(open);
    if (own) {
      g.fillStyle = tone(HUE[open] || '--nx-ink'); g.strokeStyle = g.fillStyle; g.lineWidth = 1.2 * thin;
      g.fill(own.fill); g.stroke(own.line);
    }
    const mine = (got.frame.roads || got.frame.buildings || {}).outline;
    if (mine) {
      const path = new Path2D();
      mine.forEach(r => ring(path, r, true));
      g.lineWidth = 1.5 * thin; g.strokeStyle = tone('--nx-cyan'); g.stroke(path);
    }
  }
  const points = c => c.outline.map(p => `${p[0]},${-p[1]}`).join(' ');
  function overlay() {
    const list = cells();
    if (!list.length) return '';
    if (st.at == null || !cell(st.at)) st.at = st.n != null && cell(st.n) ? st.n : list[0].n;
    const held = st.n != null && cell(st.n);
    return list.map(c => `<polygon id="nx-place-cell-${c.n}" data-n="${c.n}" points="${points(c)}" role="button" tabindex="${c.n === st.at ? 0 : -1}" aria-pressed="${c.n === st.n}"`
      + ` class="nx-pl-hex${c.less ? '' : ' nx-pl-rim'}" aria-label="${esc(`Cell ${c.n}, ${say(c.kind)}`)}"></polygon>`).join('')
      + (held ? `<polygon class="nx-pl-held" points="${points(held)}" aria-hidden="true"></polygon>` : '');
  }
  function plan() {
    drawnBy('over').innerHTML = overlay();
    const k = got.km[st.size] || {}, edge = k.edge_m ? ` Each cell is ${num(k.edge_m)} m a side.` : '';
    drawnBy('how').textContent = !cells().length ? '' : (isKey() ? 'Press a cell to see what it holds.' : 'Press the plan to come closer. The arrow keys and Enter take a cell.') + edge;
    drawnBy('whole').hidden = !st.view;
    drawnBy('plan').classList.toggle('nx-pl-moves', !!st.view);
    paint();
  }

  /* ---- the layers laid over it, one at a time ---- */
  /* A card says how old the layer is, how it is known and what it is good for, each as the node says it. */
  const held = l => l.state !== 'absent';
  const known = l => (l.figure || {}).model ? 'model' : held(l) ? l.state : 'not held';
  const USE = { usable: 'usable', with_care: 'with care', not_yet: 'not yet' };
  function column() {
    const rows = layers(), groups = [...new Set(rows.map(l => l.group))];
    const key = (id, name, note, hue, use, gone) => `<button type="button" class="nx-pl-lay${gone ? ' nx-pl-gone' : ''}" data-lay="${esc(id)}" aria-pressed="${st.lay === id}"><i class="nx-pl-mark ${`nx-pl-hue-${esc(hue)}`}" aria-hidden="true"></i><span>${esc(name)}</span><small><em>${esc(note)}</em>${USE[use] ? `<em class="${'nx-pl-use-' + esc(use)}"><i aria-hidden="true"></i>${USE[use]}</em>` : ''}</small></button>`;
    return key('cells', 'The cells', 'filled by what each holds', 'cells')
      + groups.map(g => {
        const of = rows.filter(l => l.group === g);
        return `<h3 class="nx-pl-group"><span>${esc(g)}</span> <span>${num(of.filter(held).length)} of ${num(of.length)} held</span></h3>`
          + of.map(l => key(l.key, say(l.name), [say((l.time || {}).word), known(l)].filter(Boolean).join(' · '), l.drawing.shape, (l.usable || {}).word, !held(l))).join('');
      }).join('');
  }
  function legend() {
    const swatch = (tone, words) => `<li><i class="nx-pl-sw ${'nx-pl-' + esc(tone)}" aria-hidden="true"></i>${words}</li>`;
    const open = st.lay === 'cells' ? null : shapeOf(st.lay), l = layers().find(x => x.key === st.lay);
    const mine = open ? swatch(`hue-${open}`, esc(say(l.name)))
      : swatch('built', 'houses and built') + swatch('mixed', 'houses and open') + swatch('plants', 'planted') + swatch('wet', 'water') + swatch('hue-buildings', 'building');
    const credit = (got.frame[open || 'buildings'] || {}).credit || (l && (l.licence || {}).credit) || '';
    return `<ul class="nx-pl-legend">${mine}${swatch('way', 'road')}${swatch('hand', 'the cell in hand')}${swatch('own', "the node's cells")}</ul>${credit ? `<p class="nx-small">${esc([].concat(credit).join(' '))}</p>` : ''}`;
  }

  /* ---- the cell in hand ---- */
  const share = (c, key, words) => `<li><span>${words}</span><i class="nx-pl-bar ${'nx-pl-b-' + key}" aria-hidden="true"><i style="width:${Number(c.share[key]) || 0}%"></i></i><b>${num(c.share[key])} %</b></li>`;
  /* The ranked cells from least to most, as the node sorted them, and a mark where this one stands. */
  function line(values, at) {
    if (!values || at == null || values.length < 2) return '';
    const top = values[values.length - 1] || 1, x = i => 3 + i / (values.length - 1) * 270, y = v => 40 - v / top * 34;
    const pts = values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`);
    return `<svg class="nx-pl-rank" viewBox="0 0 276 44" aria-hidden="true"><path class="nx-pl-under" d="M${x(0)},40L${pts.slice(0, at + 1).join('L')}L${x(at).toFixed(1)},40Z"/><path class="nx-pl-run" d="M${pts.join('L')}"/><path class="nx-pl-base" d="M3,40.5H273"/><circle class="nx-pl-at" cx="${x(at).toFixed(1)}" cy="${y(values[at]).toFixed(1)}" r="3.4"/></svg>`;
  }
  const stat = (words, value, unit, key, c) => {
    const less = (c.less || {})[key], values = ((got.km[st.size] || {}).sorted || {})[key];
    return `<div class="nx-pl-stat"><dt>${words}</dt><dd><b>${num(value)}${unit ? `<small> ${unit}</small>` : ''}</b>${less == null ? '' : `${line(values, less)}<span>${num(less)} of the other cells have less</span>`}</dd></div>`;
  };
  function hand() {
    const c = st.n == null ? null : cell(st.n);
    if (!c) return '<p class="nx-lead">Press any cell on the plan to see what it holds.</p>';
    const less = c.less || {}, sat = (got.km[st.size] || {}).satellite_at;
    const why = c.less ? '' : c.inside < 50 ? 'Mostly outside the kilometre, so it has no rank.' : 'The map was not fetched for all of this cell, so it has no rank.';
    const under = [less.roof != null ? `${num(less.roof)} of the other cells have less under a roof.` : '', less.green != null ? `${num(less.green)} have less green.` : ''];
    return `<p class="nx-kick">The cell in hand</p><h3 class="nx-pl-no">Cell ${num(c.n)}</h3>
      <div class="nx-pl-pic nx-screen"><img id="nx-place-cellpic" alt="The ground inside cell ${num(c.n)}" hidden></div>
      <p class="nx-pl-kind">${esc(say(c.kind))}</p>${why ? `<p class="nx-small">${why}</p>` : ''}
      <button type="button" class="nx-go nx-pl-use" data-do="use">Use this cell</button>
      <dl>${stat('buildings on the map', c.map, '', 'map', c)}${sat ? stat('more only the satellite counts', c.only_satellite, '', 'only_satellite', c) : ''}
      ${stat('road', c.road_m, 'm', 'road_m', c)}${stat('path', c.path_m, 'm', 'path_m', c)}${stat('places the map names', c.names.length, '', 'names', c)}</dl>
      ${c.names.length ? `<p class="nx-small">${c.names.map(x => esc(x.name)).join(', ')}</p>` : ''}
      <ul class="nx-pl-shares">${Object.entries(SHARES).map(([k, w]) => share(c, k, w)).join('')}</ul>
      <p class="nx-small">${under.filter(Boolean).join(' ')}</p>`;
  }
  /* The cell's own drawing, asked with the household's key, which a plain <img> cannot send. */
  async function cellPic() {
    const n = st.n, size = st.size;
    if (n == null) return;
    const path = `place/kilometre/${size}/${n}.svg`;
    if (got.pics[path] === undefined) {
      try {
        const p = await NX.get(path, { as: 'picture' });
        got.pics[path] = globalThis.URL && URL.createObjectURL ? URL.createObjectURL(p.pixels) : '';
      } catch (e) { return; }
    }
    if (got.pics[path] && st.n === n && st.size === size) { const img = drawnBy('cellpic'); img.src = got.pics[path]; img.hidden = false; }
  }
  function inHand() { drawnBy('hand').innerHTML = hand(); cellPic(); }

  const address = to => { if (globalThis.history && history.replaceState) history.replaceState(null, '', to); };
  function take(n) {
    st.n = st.at = n;
    plan(); inHand();
    address(`#place/${st.size === 'small' ? 'cell' : 'street'}/${n}`);
    drawnBy(`cell-${n}`).focus();
  }
  function putDown() {
    const was = st.n;
    st.n = null;
    plan(); inHand(); address('#place');
    drawnBy(`cell-${was}`).focus();
  }
  /* The cell that lies that way, the nearest one and the straightest. */
  function step(dx, dy) {
    const from = cell(st.at);
    if (!from) return;
    const [x, y] = mid(from);
    let best = null, far = Infinity;
    for (const c of cells()) {
      const [a, b] = mid(c), along = (a - x) * dx + (b - y) * dy, off = Math.abs((a - x) * dy - (b - y) * dx);
      if (along > 10 && along + 2 * off < far) { far = along + 2 * off; best = c; }
    }
    if (!best) return;
    drawnBy(`cell-${st.at}`).setAttribute('tabindex', '-1');
    st.at = best.n;
    const el = drawnBy(`cell-${best.n}`);
    el.setAttribute('tabindex', '0'); el.focus();
    const v = view(), [a, b] = mid(best);
    if (st.view && (Math.abs(a - v.x) > v.half * .8 || Math.abs(b - v.y) > v.half * .8)) { st.view = { x: a, y: b, half: v.half }; paint(); }
  }
  function closer(n) {
    const [x, y] = mid(cell(n));
    st.view = { x, y, half: view().half / 2.5 };
    st.at = n;
    plan();
  }
  async function resize(to) {
    if (to === st.size) return;
    st.size = to; st.n = st.at = null; st.view = null;
    if (got.km[to] === undefined) await km(to);
    fill();
  }
  async function lay(to) {
    st.lay = to;
    drawnBy('lays').innerHTML = column(); drawnBy('legend').innerHTML = legend();
    await shape(to === 'cells' ? 'buildings' : shapeOf(to));
    drawnBy('legend').innerHTML = legend();
    paint();
  }

  /* How many cells are of each kind, each cell one hexagon in the colour it has on the plan. */
  function tally() {
    const k = got.km[st.size] || {}, kinds = k.kinds || [];
    if (!kinds.length) return '';
    return `<h3 class="nx-pl-group"><span>The kilometre in ${num(cells().length)} cells</span></h3><ul class="nx-pl-tally">${kinds.map(x =>
      `<li>${comb(x.n, x.n > 200 ? 8 : x.n > 20 ? 14 : 22, `nx-pl-k-${esc(x.key)}`)}<b>${num(x.n)}</b><span>${esc(say(x))}</span></li>`).join('')}</ul>`;
  }

  /* ---- use this cell ---- */
  const asked = () => layers().find(l => l.key === st.lay) || layers().find(l => l.drawing.shape === 'buildings') || layers()[0];
  async function use() {
    const c = cell(st.n), side = (got.km[st.size] || {}).edge_m, dialog = drawnBy('use');
    dialog.innerHTML = `<form method="dialog"><h2 class="nx-pl-no">Cell ${num(c.n)}, ${num(side)} m a side</h2>
      <p class="nx-note">Shapes only. No figure leaves with it.</p>
      <div class="nx-pl-keys"><button type="button" class="nx-tool" data-save="png">Picture (PNG)</button><button type="button" class="nx-tool" data-save="svg">Drawing (SVG)</button>
      <a class="nx-tool" href="#map/cell/${st.size}/${num(c.n)}" data-do="map">On the Map</a></div>
      <label class="nx-pl-ask">The request a program would send<textarea id="nx-place-request" readonly rows="6">Asking the node.</textarea></label>
      <div class="nx-pl-keys"><button type="button" class="nx-tool" data-do="copy">Copy the request</button><button class="nx-tool nx-shut" value="shut">Close</button></div>
      <p class="nx-small" id="nx-place-said" role="status"></p></form>`;
    dialog.showModal();
    const l = asked(), field = drawnBy('request');
    if (!l) { field.value = 'This node has no layer to ask for.'; return; }
    try {
      const r = await NX.get(`place/kilometre/${st.size}/${c.n}/request?layer=${encodeURIComponent(l.key)}&pack=${encodeURIComponent(l.pack || '')}`);
      field.value = r.text;
    } catch (e) { field.value = e.status === 401 || e.status === 403 ? NO_KEY : 'The node did not send it. Try again in a moment.'; }
  }
  async function save(kind) {
    const c = cell(st.n), side = (got.km[st.size] || {}).edge_m;
    try {
      const p = await NX.get(`place/kilometre/${st.size}/${c.n}.${kind}`, { as: 'picture' });
      if (!(globalThis.URL && URL.createObjectURL && document.createElement)) return;
      const a = document.createElement('a');
      a.href = URL.createObjectURL(p.pixels); a.download = `cell-${c.n}-${side}m.${kind}`; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch (e) { drawnBy('said').textContent = 'The node did not send it. Try again in a moment.'; }
  }
  async function copy() {
    const field = drawnBy('request');
    try { await navigator.clipboard.writeText(field.value); drawnBy('said').textContent = 'Copied.'; }
    catch (e) { if (field.select) field.select(); drawnBy('said').textContent = 'Selected. Copy it with your keys.'; }
  }
  const back = () => { if (st.n != null) drawnBy(`cell-${st.n}`).focus(); };
  const shutUse = () => { drawnBy('use').close(); back(); };

  /* ---- what changed, year on year ---- */
  const frames = () => (((got.earth || {}).imagery || {}).sentinel || []).slice().sort((a, b) => a - b);
  /* The year in hand is lit on the hectares too. */
  function lit() {
    for (const c of changes()) if (c.year_b - c.year_a === 1) drawnBy(`yb-${c.year_b}`).classList.toggle('nx-pl-inhand', c.year_b === st.year);
  }
  async function picture() {
    const y = st.year, path = `earth/frame.png?year=${y}&source=sentinel`;
    drawnBy('yearname').textContent = `The satellite, ${y}`;
    for (const x of frames()) drawnBy(`y-${x}`).setAttribute('aria-pressed', String(x === y));
    lit();
    if (got.pics[path] === undefined) {
      try { const p = await NX.get(path, { as: 'picture' }); got.pics[path] = globalThis.URL && URL.createObjectURL ? URL.createObjectURL(p.pixels) : ''; }
      catch (e) { got.pics[path] = ''; }
    }
    if (st.year !== y) return;
    const img = drawnBy('year');
    img.src = got.pics[path]; img.hidden = !got.pics[path]; img.alt = `The ground round the node from the satellite, ${y}`;
  }
  const showYear = y => { st.year = y; picture(); };
  const onward = by => { const f = frames(); showYear(f[(f.indexOf(st.year) + by + f.length) % f.length]); };
  function stop() {
    clearInterval(st.playing); st.playing = 0;
    const k = drawnBy('play');
    if (!k) return;                                  /* no year has been drawn yet, so there is no key */
    k.textContent = 'Play'; k.setAttribute('aria-pressed', 'false');
  }
  function play() {
    if (st.playing) return stop();
    if (still()) return onward(1);
    st.playing = setInterval(() => onward(1), 1500);
    drawnBy('play').textContent = 'Stop'; drawnBy('play').setAttribute('aria-pressed', 'true');
  }
  const changes = () => ((got.earth || {}).changes || []).filter(c => c.hectares_over_threshold != null);
  const ofGround = c => c.share_over_threshold == null ? '' : `, ${num(c.share_over_threshold * 100, 1)} % of the ground`;
  /* One hexagon is ten hectares, and a smaller one is what is left over. */
  function hectares(c) {
    const tens = c.hectares_over_threshold / 10, full = Math.floor(tens + 1e-9), rest = tens - full;
    const n = Math.max(1, full + (rest > 1e-9 ? 1 : 0));
    return `<li id="nx-place-yb-${c.year_b}"><b>${num(c.hectares_over_threshold)}</b>${comb(n, 15, 'nx-pl-ha', i => i < full ? 1 : Math.sqrt(rest))}<span>${c.year_b}</span></li>`;
  }
  function years() {
    const f = frames(), into = drawnBy('years-in'), rows = changes().filter(c => c.year_b - c.year_a === 1), long = changes().filter(c => c.year_b - c.year_a > 1).pop();
    stop();
    if (!f.length && !rows.length) { into.innerHTML = '<p class="nx-lead">No satellite years are kept here yet.</p>'; return; }
    if (st.year == null || !f.includes(st.year)) st.year = f[f.length - 1];
    const big = c => `<div class="nx-pl-big nx-pl-amber nx-pl-boxed"><b>${num(c.hectares_over_threshold)}<small> ha</small></b><span>changed between ${c.year_a} and ${c.year_b}${ofGround(c)}</span></div>`;
    const last = rows[rows.length - 1];
    into.innerHTML = `<div class="nx-pl-chg">${f.length ? `<div class="nx-pl-years">
      <p class="nx-pl-yn" id="nx-place-yearname"></p><div class="nx-pl-frame nx-screen"><img id="nx-place-year" alt="" hidden></div>
      <div class="nx-pl-keys nx-pl-each">${f.map(y => `<button type="button" class="nx-tool" id="nx-place-y-${y}" data-year="${y}" aria-pressed="false">${y}</button>`).join('')}</div>
      <div class="nx-pl-keys"><button type="button" class="nx-tool" data-do="back">Back</button><button type="button" class="nx-tool" id="nx-place-play" data-do="play" aria-pressed="false">Play</button><button type="button" class="nx-tool" data-do="on">Forward</button></div></div>` : ''}
      <div class="nx-pl-moved">${last ? `<div class="nx-pl-bigs">${big(last)}${long ? big(long) : ''}</div>
      <div class="nx-screen nx-pl-yscr"><ul class="nx-pl-ybars">${rows.map(hectares).join('')}</ul>
      <p class="nx-pl-foot"><span>One cell, ten hectares</span>${last.radius_m == null ? '' : `<span>within ${num(last.radius_m)} m</span>`}</p></div>
      <p class="nx-small">Ground that changed since the year before. A model reads it from the satellite. ${esc((got.earth || {}).attribution || '')}</p>`
      : '<p class="nx-lead">No change between years has been worked out here yet.</p>'}</div></div>`;
    if (f.length) picture(); else lit();
  }

  /* ---- the map against the satellite, and what the map names ---- */
  function compare() {
    const k = got.km[st.size], into = drawnBy('compare-in');
    const w = k.whole, missing = '<a class="nx-tool nx-pl-add" href="#map">Add what is missing</a>';
    if (!k.satellite_at || w.mapped_of_hundred == null) { into.innerHTML = `<p class="nx-lead">${NO_SAT}</p>${missing}`; return; }
    const n = w.mapped_of_hundred;
    const one = clump(100, 24);
    const hundred = one.at.map(([x, y], i) => `<polygon class="${i < n ? 'nx-pl-on' : 'nx-pl-sat'}" points="${corner(x, y, 12.4)}"/>`).join('');
    const untyped = got.gaps && got.gaps.untyped != null ? `<p class="nx-small">${num(got.gaps.untyped)} buildings on the map have no use written on them.</p>` : '';
    into.innerHTML = `<div class="nx-pl-vs"><svg class="nx-pl-comb" viewBox="${(-one.w / 2 - 2).toFixed(0)} ${(-one.h / 2 - 2).toFixed(0)} ${(one.w + 4).toFixed(0)} ${(one.h + 4).toFixed(0)}" role="img" aria-label="Of every hundred buildings the satellite counts, ${num(n)} are on the map too">${hundred}</svg>
      <div><div class="nx-pl-big"><b>${num(w.map)}</b><span>buildings on the map</span></div><div class="nx-pl-big nx-pl-amber"><b>${num(w.only_satellite)}</b><span>more that only the satellite counts</span></div>
      <p>Of every hundred buildings the satellite counts, ${num(n)} are on the map too. Each hexagon is one of that hundred.</p>${untyped}${missing}</div></div>`;
  }
  function named() {
    const k = got.km[st.size], into = drawnBy('names-in');
    const groups = k.names.filter(g => g.n), by = new Map();
    for (const g of groups) for (const p of g.places) by.set(p.cell, (by.get(p.cell) || 0) + 1);
    const none = k.empty.map(g => say(g.word));
    const list = none.length < 2 ? none.join('') : `${none.slice(0, -1).join(', no ')} and no ${none[none.length - 1]}`;
    const half = whole().half, edge = k.edge_m || half / 6;
    const beads = (c, many) => {
      const [x, y] = mid(c), p = edge * Math.min(.55, 1.3 / (Math.sqrt(many) + 1));
      return clump(many, p).at.map(([a, b]) => `<circle class="nx-pl-bead" cx="${(x + a).toFixed(0)}" cy="${(b - y).toFixed(0)}" r="${(p * .45).toFixed(0)}"/>`).join('');
    };
    const mini = cells().map(c => `<polygon class="${by.has(c.n) ? 'nx-pl-lit' : 'nx-pl-dim'}" points="${points(c)}"/>${by.has(c.n) ? beads(c, by.get(c.n)) : ''}`).join('')
      + `<circle class="nx-pl-circle" cx="0" cy="0" r="${Number(k.radius_m)}"/>`;
    into.innerHTML = `<div class="nx-pl-names"><div>
      <ul class="nx-pl-groups">${groups.map(g => `<li>${comb(g.n, 14, 'nx-pl-ink')}<b>${num(g.n)}</b><span>${esc(say(g.word))}</span></li>`).join('')}</ul>
      ${groups.length ? '' : '<p class="nx-lead">The map names no place here yet.</p>'}
      ${none.length ? `<p>The map names no ${esc(list)} here yet.</p>` : ''}
      <p class="nx-small">A hexagon is one place within the kilometre. In the drawing a lit cell holds places the map names, one bead each, as the map of ${NX.day(k.map_at)} has them.</p>
      ${groups.map(g => `<details><summary>${esc(say(g.word))}</summary><ul>${g.places.map(p => `<li><span>${esc(p.name)}</span> <button type="button" class="nx-tool nx-pl-go" data-n="${p.cell}">cell ${num(p.cell)}</button></li>`).join('')}</ul></details>`).join('')}
      </div><div class="nx-screen nx-pl-where"><svg class="nx-pl-mini" viewBox="${-half} ${-half} ${2 * half} ${2 * half}" role="img" aria-label="Where the named places are, cell by cell">${mini}</svg></div></div>`;
  }

  /* ---- the page ---- */
  /* The parts an address can name: the module each one is, and the words on its key. */
  const PART = { map: ['cells', 'cells'], years: ['years', 'years'], satellite: ['satellite', 'map and satellite'], names: ['names', 'names'] };
  /* On a narrow screen the lower parts start folded, each under one line of its own. The wide page shows them all. */
  const mod = (id, title, ix, inner) => `<section class="nx-mod" id="nx-place-${id}" aria-labelledby="nx-place-${id}-h"><h2 class="nx-mh"><span id="nx-place-${id}-h">${title}</span> <span class="nx-ix" aria-hidden="true">// MOD-0${ix}</span>${ix > 1 ? `<button type="button" class="nx-tool nx-pl-fold" id="nx-place-${id}-fold" data-fold="${id}" aria-expanded="false" aria-describedby="nx-place-${id}-sum">Open</button>` : ''}</h2>${ix > 1 ? `<p class="nx-small nx-pl-sum" id="nx-place-${id}-sum"></p>` : ''}<div class="nx-in">${inner}</div></section>`;
  function fold(id, open) {
    const key = drawnBy(`${id}-fold`);
    if (!key) return;
    drawnBy(id).classList.toggle('nx-pl-shut', !open);
    key.setAttribute('aria-expanded', String(open));
    key.textContent = open ? 'Shut' : 'Open';
  }
  function sums(k) {
    const n = k.satellite_at ? k.whole.mapped_of_hundred : null;
    drawnBy('years-sum').textContent = 'The satellite years, and the ground that changed.';
    drawnBy('satellite-sum').textContent = n == null ? NO_SAT : `Of every hundred buildings the satellite counts, ${num(n)} are on the map too.`;
    drawnBy('names-sum').textContent = 'The places the map names within the kilometre.';
  }
  function skeleton() {
    const root = $('nx-place-in');
    root.innerHTML = `<div class="nx-pl-top"><p class="nx-pl-meta" id="nx-place-meta"></p><a class="nx-go nx-pl-report" id="nx-place-report" href="/?layout=doors#place/report">Write a report</a></div>
      <nav class="nx-pl-nav" aria-label="Parts of this page">${Object.entries(PART).map(([part, [, words]]) => `<a class="nx-tool" href="#place/${part}">${words}</a>`).join('')}</nav>
      <p class="nx-lead" id="nx-place-none" hidden></p>
      <div class="nx-pl-mods" id="nx-place-mods">
      ${mod('cells', 'THE KILOMETRE, CELL BY CELL', 1, `<div class="nx-pl-grid"><aside class="nx-pl-lays" id="nx-place-lays" aria-label="The layers of the ground"></aside>
        <div class="nx-pl-mid"><p class="nx-small" id="nx-place-how"></p>
        <div class="nx-pl-plan nx-screen" id="nx-place-plan"><canvas id="nx-place-cv" aria-hidden="true"></canvas><svg id="nx-place-over" role="group" aria-label="The kilometre, cell by cell"></svg></div>
        <div class="nx-pl-keys"><button type="button" class="nx-tool" id="nx-place-small" data-size="small" aria-pressed="true">Block cells</button><button type="button" class="nx-tool" id="nx-place-street" data-size="street" aria-pressed="false">Street cells</button><button type="button" class="nx-tool" id="nx-place-whole" data-do="whole" hidden>The whole kilometre</button></div>
        <div class="nx-screen nx-pl-key" id="nx-place-legend"></div><div class="nx-pl-kinds" id="nx-place-tally"></div></div>
        <aside class="nx-pl-hand" id="nx-place-hand" aria-live="polite"></aside></div>`)}
      ${mod('years', 'WHAT CHANGED, YEAR ON YEAR', 2, '<div id="nx-place-years-in"></div>')}
      <div class="nx-pl-duo">${mod('satellite', 'THE MAP AGAINST THE SATELLITE', 3, '<div class="nx-pl-stack" id="nx-place-compare-in"></div>')}${mod('names', 'WHAT THE MAP NAMES', 4, '<div id="nx-place-names-in"></div>')}</div>
      </div><dialog class="nx-panel nx-pl-box" id="nx-place-use" aria-label="Use this cell"></dialog>`;
    for (const id of ['years', 'satellite', 'names']) fold(id, false);
    root.addEventListener('click', click);
    root.addEventListener('keydown', keys);
    drawnBy('use').addEventListener('close', back);
    const planEl = drawnBy('plan');
    planEl.addEventListener('pointerdown', e => { drag = st.view ? { x: e.clientX, y: e.clientY, at: view(), moved: false } : null; });
    planEl.addEventListener('pointermove', e => {
      if (!drag || drag.done) return;
      const m = 2 * drag.at.half / wide(), dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (!drag.moved && Math.hypot(dx, dy) < 6) return;
      drag.moved = true;
      st.view = { x: drag.at.x - dx * m, y: drag.at.y + dy * m, half: drag.at.half };
      paint();
    });
    for (const n of ['pointerup', 'pointercancel', 'pointerleave']) planEl.addEventListener(n, () => { if (drag) drag.done = true; });
    addEventListener('resize', () => { if (cells().length) plan(); });
  }
  function fill() {
    const k = got.km[st.size], none = drawnBy('none');
    const why = got.status === 401 || got.status === 403 ? NO_KEY : got.status === 404 ? esc(got.why)
      : got.status ? 'The node did not answer for the kilometre. This page asks again in a few minutes.' : k && !k.map_at ? NO_MAP : '';
    none.innerHTML = why; none.hidden = !why;
    drawnBy('mods').hidden = !!why;
    drawnBy('report').hidden = !!why;
    if (why || !k) return;
    drawnBy('meta').textContent = `The ground ${num(k.radius_m)} m round the node · map of ${NX.day(k.map_at)}`;
    drawnBy('small').setAttribute('aria-pressed', String(st.size === 'small'));
    drawnBy('street').setAttribute('aria-pressed', String(st.size === 'street'));
    if (k.sides) { drawnBy('small').textContent = `${num(k.sides.small)} m block`; drawnBy('street').textContent = `${num(k.sides.street)} m street`; }
    drawnBy('lays').innerHTML = column(); drawnBy('legend').innerHTML = legend(); drawnBy('tally').innerHTML = tally();
    plan(); inHand(); sums(k); compare(); named();
  }
  function click(e) {
    const moved = drag && drag.moved;
    drag = null;
    if (moved) return;
    const at = s => e.target.closest(s);
    const n = at('[data-n]'), l = at('[data-lay]'), s = at('[data-size]'), y = at('[data-year]'), d = at('[data-do]'), sv = at('[data-save]'), f = at('[data-fold]');
    const does = { use, copy, play, whole: () => { st.view = null; plan(); }, back: () => { stop(); onward(-1); }, on: () => { stop(); onward(1); }, map: () => drawnBy('use').close() };
    if (f) fold(f.dataset.fold, drawnBy(f.dataset.fold).classList.contains('nx-pl-shut'));
    else if (sv) save(sv.dataset.save);
    else if (d) does[d.dataset.do]();
    else if (l) lay(l.dataset.lay);
    else if (s) resize(s.dataset.size);
    else if (y) { stop(); showYear(Number(y.dataset.year)); }
    else if (n) {
      const which = Number(n.dataset.n), link = n.classList.contains('nx-pl-go');
      if (link || e.detail === 0 || isKey()) take(which); else closer(which);
      if (link) drawnBy('cells').scrollIntoView();
    }
  }
  const ARROWS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] };
  function keys(e) {
    if (e.key === 'Escape') {
      if (e.target.closest('dialog')) { e.preventDefault(); shutUse(); } else if (st.n != null) putDown();
      return;
    }
    const on = e.target.closest('polygon[data-n], [data-n]');
    if (!on || (on.classList && on.classList.contains('nx-pl-go'))) return;
    if (ARROWS[e.key]) { e.preventDefault(); step(...ARROWS[e.key]); }
    else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); take(Number(on.dataset.n)); }
  }

  /* #place/cell/12, #place/street/140 and #place/years open the same thing again. */
  async function goTo(rest) {
    const [what, n] = rest;
    await ask();
    if (what === 'cell' || what === 'street') {
      await resize(what === 'cell' ? 'small' : 'street');
      if (cell(Number(n))) take(Number(n));
    } else if (PART[what]) { fold(PART[what][0], true); drawnBy(PART[what][0]).scrollIntoView(); }
  }
  NX.door('place', {
    title: 'Place',
    open(section, rest) { if (!built) { skeleton(); built = true; } wanted = rest || []; if (got.km[st.size] !== undefined) goTo(wanted); },
    draw() {
      const first = got.km[st.size] === undefined && !st.asked;
      if (first) goTo(wanted); else ask();
    },
    close() { stop(); const d = drawnBy('use'); if (d.open) d.close(); },
  });
})();
