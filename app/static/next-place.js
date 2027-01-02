/* Place: what changed year on year; the kilometre round the node, cell by cell; the map against the satellite; what the
   node does not know yet; what the map names; and for a visitor the reading of the place. Each reader gets them in their
   own order. Every figure is the node's own. This file only draws. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id), { esc, num, say } = NX;
  const drawnBy = name => $(`nx-place-${name}`);
  const FINGER = 44, TEN_MINUTES = 6e5, FRAME_HALF = 600;
  const SHARES = { roof: 'under a roof', green: 'green cover', road: 'road', water: 'water', open: 'open ground' };
  const NO_MAP = 'This node has no map of the place yet. Whoever runs it fetches one with: <code>planetai run place refresh</code>';
  const WORKING = 'The node is working out the kilometre from its map. The first time takes longer than the rest of the page.';
  const RENUMBERED = "The map's radius has changed, so the node numbered its cells again. Find yours on the new drawing.";
  const NO_SAT = 'No satellite count here yet.';
  const WAIT = '<p class="nx-pl-wait"><nx-pile data-v="key"></nx-pile>Asking the node.</p>';

  const st = { size: 'small', n: null, at: null, lay: 'plan', view: null, year: null, playing: 0, asked: '' };
  const got = { plan: null, km: {}, frame: {}, paths: {}, pics: {}, earth: undefined, gaps: null, reading: undefined, no: {} };   /* no: the sizes the node did not give, each with its status and why */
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

  /* ---- who is reading, and what they came for ---- */
  const together = () => (NX.data.layers || {}).kind === 'community';
  const reader = () => (NX.state.viewOnly ? 'visitor' : together() ? 'admin' : 'home');
  const PARTS = ['reading', 'years', 'cells', 'satellite', 'gaps', 'names'];
  const ORDER = { home: ['years', 'cells', 'satellite', 'gaps', 'names'], admin: ['satellite', 'gaps', 'cells', 'years', 'names'], visitor: ['reading', 'years', 'gaps'] };
  const OPEN = { home: ['years'], admin: ['satellite', 'gaps'], visitor: ['reading', 'years'] };   /* on a narrow screen; the cells never fold */
  const NAME = { reading: 'Reading', years: 'Years', cells: 'Cells', satellite: 'Satellite and map', gaps: 'Not known yet', names: 'Names' };
  const FOOT = { home: ['What did it do to the house?', 'what your own sensors measured, on Data'], admin: ['Is it good enough?', 'how good each reading is, on Data'], visitor: ['Use this data', 'the figures to take with you, on Data'] };
  const ASK = { earth: 'earth', reading: 'place/reading', gaps: 'place/gaps', plan: 'place/kilometre/plan' };
  const asks = () => (who !== 'visitor' ? ['earth', 'reading', 'gaps', 'plan'] : together() ? ['earth', 'reading'] : ['earth']);
  const seen = new Set();   /* what the node has answered for, or failed to once */
  let who = '', linked = '';
  const any = () => got.km[st.size] || got.km.small || got.km.street;
  /* A part with nothing to show leaves the page, and the numbers close up. */
  function there(id) {
    const rules = (got.reading || {}).rules || {}, k = any();
    if (id === 'reading' || id === 'gaps') return asks().includes('reading') && (!seen.has('reading') || ((id === 'gaps' ? rules.blind : rules.sections) || []).length > 0);
    if (id === 'satellite' || id === 'names') return k ? !!k.map_at : !seen.has('km');
    return true;
  }
  function lineUp() {
    const list = ORDER[who].filter(there), pair = list.includes('satellite') && list.includes('gaps');
    for (const id of ORDER[who]) drawnBy(id).hidden = !list.includes(id);
    list.forEach((id, i) => { drawnBy(`${id}-ix`).textContent = `// MOD-0${i + 1}`; });
    for (const id of ['satellite', 'gaps']) drawnBy(id).classList.toggle('nx-pl-half', pair);
    const links = list.length < 2 ? '' : list.map(id => `<a class="nx-tool" href="#place/${id === 'cells' ? 'map' : id}">${NAME[id]}</a>`).join('');
    if (links !== linked) { linked = links; drawnBy('nav').innerHTML = links; }   /* written only when it changes, so a link keeps its focus */
    const paper = drawnBy('report'), k = any();
    paper.hidden = who === 'visitor' ? !got.reading : !(k && k.map_at);
    paper.href = who === 'visitor' ? '?layout=report#place' : '?layout=report';            /* a key opens the whole report */
  }
  /* What the key brought leaves the page with it. */
  function leave() {
    waits.clear();
    Object.assign(got, { km: {}, no: {}, plan: null, gaps: null, frame: {}, paths: {}, moved: false });
    for (const name of ['km', 'plan', 'gaps']) seen.delete(name);
    if (!together()) { got.reading = undefined; seen.delete('reading'); }
    if (st.n != null && location.hash.startsWith('#place')) address('#place');
    Object.assign(st, { size: 'small', n: null, at: null, view: null, lay: 'plan' });
    empty();
    for (const name of ['lays', 'tally', 'hand', 'over', 'legend', 'inview', 'compare-in', 'names-in', 'none', 'meta']) drawnBy(name).innerHTML = '';
    drawnBy('cv').width = 0;
    drawnBy('grid').hidden = drawnBy('none').hidden = true;
  }
  function arrange() {
    if (reader() === who) return;
    who = reader();
    if (who === 'visitor') leave();
    for (const id of PARTS) {
      if (!ORDER[who].includes(id)) drawnBy(id).hidden = true;
      else if (id !== 'cells') fold(id, OPEN[who].includes(id));
    }
    drawnBy('end').before(...ORDER[who].map(drawnBy));
    drawnBy('title').textContent = together() ? 'The ground around the node' : 'The ground around the house';
    drawnBy('foot').innerHTML = `<b>${FOOT[who][0]}</b><small>${FOOT[who][1]}</small>`;
    drawnBy('key').hidden = who !== 'visitor';
    drawnBy('key').textContent = together() ? 'Whoever looks after this node has its key, and sees the kilometre here cell by cell too.' : "Whoever holds the household's key sees the kilometre here too, cell by cell.";
    years(); reading(); unknown(); find();
    if (who !== 'visitor') { compare(); named(); }
    lineUp();
  }

  /* ---- asking ---- */
  const sig = () => `${reader()}|${Math.floor(Date.parse((NX.data.layers || {}).as_of || 0) / TEN_MINUTES)}`;
  const waits = new Map();   /* the sizes asked for and not yet here, each with its request */
  function km(size) {
    if (NX.state.viewOnly) return Promise.resolve(false);           /* the kilometre is not a visitor's to ask for */
    const on = waits.get(size);
    if (on) return on.answer;                                       /* one request at a time */
    const mine = {};
    mine.answer = read(size, () => waits.get(size) === mine).finally(() => { if (waits.get(size) === mine) waits.delete(size); });
    waits.set(size, mine);
    if (!got.km[size]) fill();                                      /* the first answer is slow: say so until it lands */
    return mine.answer;
  }
  async function read(size, wanted) {
    const path = 'place/kilometre?cells=' + size;
    const [k, e] = await NX.get(path).then(v => [v], no => [null, no]);
    if (!wanted()) return (waits.get(size) || {}).answer || false;   /* asked again since: that answer is the one */
    const missed = !!e && (!e.status || e.status >= 500);
    if (missed && got.km[size]) return true;                        /* the one it sent before stays */
    const no = e ? { status: e.status || 1, why: e.message } : null;
    if (e && (e.status === 401 || e.status === 403)) {
      got.km = {}; got.no = { small: no, street: no };              /* the household's figures, of either size, leave the page with the key */
      return missed;
    }
    const was = any();
    const moved = k && was && was.radius_m !== k.radius_m;
    if (moved) { got.km = {}; renumbered(); }
    got.km[size] = k; got.no[size] = no;
    if (moved) for (const other of [...waits.keys()]) if (other !== size) { waits.delete(other); km(other); }   /* asked for under the old radius: ask again */
    return missed;
  }
  let running = null;   /* the round under way, so whoever asks meanwhile waits for the same answers */
  let rounds = 0;       /* each round's own number: the same key state can come round again */
  function ask() {
    if (st.asked !== sig()) { st.asked = sig(); running = asking(++rounds); }
    return running;
  }
  /* Each part is drawn as its own answer lands; none waits for the slowest. */
  function landed(name) {
    seen.add(name);
    arrange();
    if (name === 'earth') { years(); find(); }
    else if (name === 'reading') { reading(); unknown(); }
    else if (who !== 'visitor') { if (name === 'gaps') compare(); else { fill(); find(); } }
    lineUp();
  }
  async function asking(mine) {
    arrange();
    const lost = await Promise.all([...asks().map(async name => {
      const [value, not] = await NX.kept(ASK[name], got[name]);
      if (mine !== rounds) return false;                            /* a newer round went out meanwhile: what this one holds is older */
      arrange();
      if (!asks().includes(name)) return false;                     /* the key has gone since */
      got[name] = value;
      if (name === 'plan' && !not) { got.frame = {}; got.paths = {}; }
      landed(name);
      return not;
    }), who === 'visitor' ? false : km(st.size).then(not => { if (mine === rounds) landed('km'); return not; })]);
    if (mine !== rounds) return running;
    got.late = lost.some(Boolean);
    if (got.late) st.asked = 'late';                                /* so the next round asks again, whatever the hour */
    drawnBy('late').textContent = got.late ? NX.LATE : ''; drawnBy('late').hidden = !got.late;
    if (who === 'visitor') return;
    await shape(framed());
    if (who === 'visitor') return;
    drawnBy('legend').innerHTML = legend();
    paint();
  }
  const whole_ = () => st.lay === 'plan' || st.lay === 'cells';
  /* The layers the plan's own answer draws over the whole circle; any other is asked of its own drawing. */
  /* The plan's streams are the rivers on the map. The layer that draws streams is where rain runs over the ground: its own drawing. */
  const apart = name => name === 'streams';
  const covered = name => !apart(name) && (got.plan || {})[name] !== undefined && got.plan[name] !== null;
  const framed = () => { const open = whole_() ? null : shapeOf(st.lay); return open && !covered(open) ? open : null; };
  const layers = () => ((NX.data.layers || {}).layers || []).filter(l => (l.drawing || {}).href && (l.drawing || {}).shape);
  const shapeOf = key => ((layers().find(l => l.key === key) || {}).drawing || {}).shape;
  /* A picture with no square is cut to the cells the node holds, with paper round them. It does not say where they run:
     any other drawing does, and the plan knows the node's own cell. */
  async function edges(held) {
    let missed = false;
    for (const name of new Set(layers().map(l => l.drawing.shape))) {
      if (name === 'picture') continue;
      if (held === got.frame) await shape(name);
      const { outline } = held[name] || {};
      if (outline && outline.length) return outline;
      if (held[name] === undefined) missed = true;
    }
    if (missed) throw new Error('no drawing came to say where the cells run');   /* the picture is asked for again with it */
    return got.plan ? [got.plan.cell.outline] : null;
  }
  const coming = new WeakMap();                                     /* each round's drawings on their way, so two that need one wait for the same */
  const unread = new Set();                                         /* the drawings asked for and not yet here */
  function shape(name) {
    const held = got.frame, on = coming.get(held) || {};            /* a newer round starts a new one */
    coming.set(held, on);
    if (!name || held[name] !== undefined) return on[name];
    const answer = on[name] = fetchShape(name, held);
    unread.add(answer); answer.finally(() => unread.delete(answer));
    return answer;
  }
  const onItsWay = name => unread.has((coming.get(got.frame) || {})[name]);
  async function fetchShape(name, held) {
    held[name] = null;
    try {
      if (name !== 'picture') held[name] = await NX.get(`frame/${name}?sheet=1`);
      else {
        const p = await NX.get(`frame/${name}?sheet=1`, { as: 'picture' });
        if (!globalThis.createImageBitmap) return;
        const image = await createImageBitmap(p.pixels);
        held[name] = { image, half: p.half, outline: p.half ? null : await edges(held) };
      }
    } catch (e) {
      /* A refusal stands: the node keeps none of it, or this screen may not ask. A fault is asked again. */
      if (!e.status || e.status >= 500) delete held[name];
    }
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
    return { x: 0, y: 0, half: Math.max(far, (got.plan || {}).radius_m || 0) * 1.02 || 1020 };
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
  /* What the plan draws, from the ground up. A line has a width in screen pixels, an area is filled. */
  const DRAW = {
    green: { tone: '--layer-plants', alpha: .42, words: 'green ground', mark: 'veg' },
    water: { tone: '--layer-water', alpha: .7, words: 'water', mark: 'water' },
    streams: { tone: '--layer-water', line: 1.6, words: 'stream', mark: 'stream' },
    roads: { tone: '--nx-mute', line: 1.6, words: 'road', mark: 'road' },
    paths: { tone: '--nx-mute', line: .7, words: 'path', mark: 'path' },
    buildings: { tone: '--nx-ink', words: 'building on the map', mark: 'roof' },
    only_satellite: { tone: '--satellite-only', words: 'building only the satellite sees', mark: 'sat' },
  };
  const has = key => (((got.plan || {})[key]) || []).length > 0;
  function planPath(key) {
    if (!got.paths[key]) {
      const path = new Path2D(), line = !!DRAW[key].line;
      for (const thing of got.plan[key] || []) if (line) ring(path, thing, false); else thing.forEach(r => ring(path, r, true));
      got.paths[key] = path;
    }
    return got.paths[key];
  }
  /* A layer the plan's answer does not hold, from its own drawing. */
  function framePath(name) {
    const data = got.frame[name];
    if (!data || data.image) return null;
    const key = `frame ${name}`;
    if (!got.paths[key]) {
      const fill = new Path2D(), line = new Path2D();
      (data.polygons || []).forEach(p => ring(fill, p, true));
      (data.lines || []).forEach(l => ring(line, l, false));
      got.paths[key] = { fill, line };
    }
    return got.paths[key];
  }
  const TONE = { houses: '--nx-ink', built: '--nx-ink', mixed: '--layer-built', green: '--layer-plants', water: '--layer-water' };
  const HUE = { contours: '--layer-ground', streams: '--layer-water' };
  const KINDS = { houses: 'houses and built', built: 'houses and built', mixed: 'houses and open', green: 'planted', water: 'water' };
  /* What a view of the plan draws, in its order: everything, or one layer with the roads under it. */
  function drawn() {
    if (whole_()) return Object.keys(DRAW).filter(has);
    const open = shapeOf(st.lay), mine = open === 'buildings' ? Object.keys({ buildings: 1, only_satellite: 1 }) : open === 'roads' ? Object.keys({ roads: 1, paths: 1 }) : [open];
    const under = Object.keys({ roads: 1, paths: 1 }).filter(k => !mine.includes(k));
    return [...under, ...mine.filter(k => DRAW[k] && !apart(k))].filter(has);
  }
  function paint() {
    const cv = drawnBy('cv'), over = drawnBy('over'), v = view();
    over.setAttribute('viewBox', `${v.x - v.half} ${-v.y - v.half} ${2 * v.half} ${2 * v.half}`);
    marks(v);
    if (!cv.getContext || !globalThis.Path2D) return;
    const w = wide(), dpr = Math.min(2, globalThis.devicePixelRatio || 1), g = cv.getContext('2d');
    if (cv.width !== Math.round(w * dpr)) cv.width = cv.height = Math.round(w * dpr);
    const css = getComputedStyle(cv), tone = name => css.getPropertyValue(name).trim();
    const k = (w * dpr) / (2 * v.half), thin = dpr / k;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, cv.width, cv.height);
    g.setTransform(k, 0, 0, k, (v.half - v.x) * k, (v.half + v.y) * k);
    const pic = got.frame.picture;
    if (!whole_() && shapeOf(st.lay) === 'picture' && pic && pic.image) {
      if (pic.outline) {
        const b = box(pic.outline.flat()), own = new Path2D();
        pic.outline.forEach(r => ring(own, r, true));
        g.save(); g.clip(own); g.drawImage(pic.image, b.x0, -b.y1, b.x1 - b.x0, b.y1 - b.y0); g.restore();
      } else {
        const h = pic.half || FRAME_HALF;
        g.drawImage(pic.image, -h, -h, 2 * h, 2 * h);
      }
    }
    if (st.lay === 'cells') {
      g.globalAlpha = .34;
      for (const c of cells()) {
        if (!TONE[c.kind.key]) continue;
        const path = new Path2D();
        ring(path, c.outline, true);
        g.fillStyle = tone(TONE[c.kind.key]); g.fill(path);
      }
    }
    for (const key of drawn()) {
      const how = DRAW[key];
      g.globalAlpha = st.lay === 'cells' ? (how.alpha || 1) * .7 : how.alpha || 1;
      if (how.line) { g.lineWidth = how.line * thin; g.strokeStyle = tone(how.tone); g.stroke(planPath(key)); }
      else { g.fillStyle = tone(how.tone); g.fill(planPath(key), 'evenodd'); }
    }
    g.globalAlpha = 1;
    const open = framed(), own = open && framePath(open);
    if (own) {
      g.fillStyle = tone(HUE[open] || '--nx-ink'); g.strokeStyle = g.fillStyle; g.lineWidth = 1.2 * thin;
      g.fill(own.fill); g.stroke(own.line);
    }
    const plan = got.plan;
    if (!plan) return;
    g.lineWidth = 1.2 * thin; g.strokeStyle = tone('--nx-mute');
    g.setLineDash([4 * thin, 4 * thin]);
    g.beginPath(); g.arc(0, 0, plan.radius_m, 0, 2 * Math.PI); g.stroke();
    g.setLineDash([]);
    const mine = new Path2D();
    ring(mine, plan.cell.outline, true);
    g.lineWidth = 2.2 * thin; g.strokeStyle = tone('--nx-cyan'); g.stroke(mine);
    if (!whole_()) return;
    g.fillStyle = tone('--nx-ground'); g.lineWidth = 1.8 * thin;
    for (const p of plan.places || []) {
      g.beginPath(); g.arc(p.at[0], -p.at[1], (w < 450 ? 2.8 : 4) * thin, 0, 2 * Math.PI); g.fill(); g.stroke();
    }
  }
  /* The words laid over the plan: the node's own cell by name, and the scale. */
  /* Whether the label above the node's cell would lie over the cell in hand, all in hundredths of the plan. */
  function inTheWay(left, top, at) {
    const held = st.n == null ? null : cell(st.n), mine = drawnBy('mine'), frame = drawnBy('plan');
    if (!held) return false;
    const wide = mine.offsetWidth / frame.clientWidth * 100 || 50, tall = mine.offsetHeight / frame.clientHeight * 100 || 5;
    const b = box(held.outline), [x0, y0] = at([b.x0, b.y1]), [x1, y1] = at([b.x1, b.y0]);
    return x1 > left - wide / 2 && x0 < left + wide / 2 && y1 > top - tall * 1.3 && y0 < top;
  }
  function marks(v) {
    const plan = got.plan, mine = drawnBy('mine'), scale = drawnBy('scale');
    mine.hidden = scale.hidden = drawnBy('north').hidden = !plan;
    if (!plan) return;
    const at = p => [(p[0] - v.x + v.half) / (2 * v.half) * 100, (v.y - p[1] + v.half) / (2 * v.half) * 100];
    const own = box(plan.cell.outline), [x, y] = at([(own.x0 + own.x1) / 2, own.y1]), below = at([0, own.y0])[1];
    mine.textContent = `the node's cell, ${num(plan.cell.edge_m)} m a side`;
    mine.hidden = x < 0 || x > 100 || y < 0 || y > 100;
    const left = Math.min(56, Math.max(44, x)), top = Math.max(8, y);
    /* The label sits above the node's own cell, or under it when the cell in hand is above. */
    const under = !mine.hidden && inTheWay(left, top, at);
    mine.classList.toggle('nx-pl-under-cell', under);
    mine.setAttribute('style', `left:${left.toFixed(1)}%;top:${(under ? Math.min(92, below) : top).toFixed(1)}%`);
    const metres = [500, 200, 100, 50].find(m => m <= v.half) || 50;
    scale.textContent = `${metres} m`;
    scale.setAttribute('style', `width:${(metres / (2 * v.half) * 100).toFixed(2)}%`);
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
    const any = cells().length, key = any && isKey();
    drawnBy('how').textContent = !any ? '' : key ? 'Press any cell on the map' : 'Press the map to come closer';
    drawnBy('how2').textContent = !any ? '' : key ? 'to see its figures and what you can take from it.' : 'Then press a cell. The arrow keys and Enter take one too.';
    drawnBy('whole').hidden = !st.view;
    drawnBy('plan').classList.toggle('nx-pl-moves', !!st.view);
    views();
    paint();
  }
  /* Which view is on: the two keys under the plan, the legend and the line that names it. */
  function views() {
    for (const v of ['plan', 'cells']) drawnBy(`view-${v}`).setAttribute('aria-pressed', String(st.lay === v));
    drawnBy('legend').innerHTML = legend();
    const k = got.km[st.size] || {}, l = layers().find(x => x.key === st.lay);
    const name = st.lay === 'plan' ? 'the plan' : st.lay === 'cells' ? 'the cells by what each holds' : say((l || {}).name);
    drawnBy('inview').innerHTML = cells().length ? `<b>In view</b> <span>${esc(name)}</span> <span>${num(cells().length)} cells, ${num(k.edge_m)} m a side</span>` : '';
  }

  /* ---- the layers laid over it, one at a time ---- */
  /* A card says how old the layer is, how it is known and what it is good for, each as the node says it. */
  const held = l => l.state !== 'absent';
  const known = l => (l.figure || {}).model ? 'model' : held(l) ? l.state : 'not held';
  const USE = { usable: 'usable', with_care: 'with care', not_yet: 'not yet' };
  function column() {
    const rows = layers(), groups = [...new Set(rows.map(l => l.group))];
    const key = (id, name, note, hue, use, gone) => `<button type="button" class="nx-pl-lay${gone ? ' nx-pl-gone' : ''}" data-lay="${esc(id)}" aria-pressed="${st.lay === id}"><i class="nx-pl-mark ${`nx-pl-hue-${esc(hue)}`}" aria-hidden="true"></i><span>${esc(name)}</span><small><em>${esc(note)}</em>${USE[use] ? `<em class="${'nx-pl-use-' + esc(use)}"><i aria-hidden="true"></i>${USE[use]}</em>` : ''}</small></button>`;
    return key('plan', 'The plan', 'everything the node has drawn', 'cells')
      + groups.map(g => {
        const of = rows.filter(l => l.group === g);
        return `<h3 class="nx-pl-group"><span>${esc(g)}</span> <span>${num(of.filter(held).length)} of ${num(of.length)} held</span></h3>`
          + of.map(l => key(l.key, say(l.name), [say((l.time || {}).word), known(l)].filter(Boolean).join(' · '), l.drawing.shape, (l.usable || {}).word, !held(l))).join('');
      }).join('');
  }
  /* Each mark looks like what it names on the plan, and only what is drawn now is listed. */
  const SIGN = {
    roof: '<rect x="3" y="3" width="8" height="8"/>', sat: '<rect x="3" y="3" width="8" height="8"/>',
    veg: '<path d="M2 5L6 1L12 4L11 11L5 13L1 9Z"/>', water: '<path d="M2 8C2 3 7 1 10 3S13 11 8 12S2 12 2 8Z"/>',
    stream: '<path d="M1 10C4 2 8 12 13 4"/>', road: '<path d="M1 11L13 3"/>', path: '<path d="M1 11L13 3"/>',
    place: '<circle cx="7" cy="7" r="3.6"/>', own: '<path d="M7 1L12.5 4V10L7 13L1.5 10V4Z"/>', hand: '<path d="M7 1L12.5 4V10L7 13L1.5 10V4Z"/>',
    circle: '<circle cx="7" cy="7" r="5.6"/>', houses: '<path d="M7 1L12.5 4V10L7 13L1.5 10V4Z"/>', mixed: '<path d="M7 1L12.5 4V10L7 13L1.5 10V4Z"/>',
    planted: '<path d="M7 1L12.5 4V10L7 13L1.5 10V4Z"/>', wet: '<path d="M7 1L12.5 4V10L7 13L1.5 10V4Z"/>', layer: '<rect x="2" y="2" width="10" height="10"/>',
  };
  const sign = (of, words, hue) => `<li><svg class="nx-pl-sign ${'nx-pl-m-' + of}${hue ? ' ' + 'nx-pl-hue-' + esc(hue) : ''}" viewBox="0 0 14 14" aria-hidden="true">${SIGN[of]}</svg><span>${words}</span></li>`;
  const FILLS = { houses: 'houses', built: 'houses', mixed: 'mixed', green: 'planted', water: 'wet' };
  const LEFT = { buildings: 'buildings', only_satellite: 'buildings only the satellite sees', roads: 'stretches of road', paths: 'stretches of path',
    green: 'patches of green', water: 'patches of water', streams: 'streams', places: 'named places' };
  function legend() {
    const plan = got.plan, l = layers().find(x => x.key === st.lay), signs = [];
    if (st.lay === 'cells') {
      const seen = new Set();
      for (const c of cells()) if (FILLS[c.kind.key] && !seen.has(FILLS[c.kind.key])) { seen.add(FILLS[c.kind.key]); signs.push(sign(FILLS[c.kind.key], KINDS[c.kind.key])); }
    }
    const shown = drawn(), told = Object.keys({ buildings: 1, only_satellite: 1, green: 1, water: 1, streams: 1, roads: 1, paths: 1 });
    for (const key of told.filter(k => shown.includes(k))) signs.push(sign(DRAW[key].mark, DRAW[key].words));
    if (!whole_() && l && (framed() && got.frame[framed()])) signs.push(sign('layer', esc(say(l.name)), shapeOf(st.lay)));
    if (plan) {
      if (whole_() && has('places')) signs.push(sign('place', 'place with a name on the map'));
      signs.push(sign('own', `the node's cell, ${num(plan.cell.edge_m)} m a side`));
    }
    if (st.n != null && cell(st.n)) signs.push(sign('hand', 'the cell in hand'));
    if (plan) signs.push(sign('circle', `${num(plan.radius_m)} m around the node`));
    const left = Object.entries((plan || {}).left_out || {}).map(([key, n]) => `${num(n)} ${LEFT[key] || esc(key)}`);
    const credits = whole_() ? layers().filter(x => shown.includes(x.drawing.shape) && !apart(x.drawing.shape)) : [l || {}];
    const credit = [...new Set(credits.flatMap(x => [(x.licence || {}).credit, (got.frame[x.drawing && x.drawing.shape] || {}).credit].flat()).filter(Boolean))];
    const when = (got.km[st.size] || {}).map_at;
    return `<ul class="nx-pl-legend">${signs.join('')}</ul>`
      + (l && onItsWay(framed()) ? `<p class="nx-pl-one"><nx-pile data-v="one" data-layer="${esc(l.key)}"></nx-pile>Asking the node for this layer.</p>` : '')
      + (left.length ? `<p class="nx-small">Not all of it is drawn. Left out here: ${left.join(', ')}.</p>` : '')
      + `<p class="nx-small nx-pl-credit">${when ? `Map of ${NX.day(when)}. ` : ''}${esc(credit.join(' '))}</p>`;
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
    if (!c) return '<p class="nx-lead">Press any cell on the map to see what it holds.</p>';
    const less = c.less || {}, sat = (got.km[st.size] || {}).satellite_at;
    const why = c.less ? '' : c.inside < 50 ? 'Mostly outside the kilometre, so it has no rank.' : 'The map was not fetched for all of this cell, so it has no rank.';
    const under = [less.roof != null ? `${num(less.roof)} of the other cells have less under a roof.` : '', less.green != null ? `${num(less.green)} have less green.` : ''];
    return `<p class="nx-kick">The cell in hand</p><h3 class="nx-pl-no">Cell ${num(c.n)}</h3>
      <div class="nx-pl-pic nx-screen">${cellPic(c)}</div>
      <p class="nx-pl-kind">${esc(say(c.kind))}</p>${why ? `<p class="nx-small">${why}</p>` : ''}
      <button type="button" class="nx-go nx-pl-use" data-do="use">Use this cell</button>
      <dl>${stat('buildings on the map', c.map, '', 'map', c)}${sat ? stat('more only the satellite counts', c.only_satellite, '', 'only_satellite', c) : ''}
      ${stat('road', c.road_m, 'm', 'road_m', c)}${stat('path', c.path_m, 'm', 'path_m', c)}${stat('places the map names', c.names.length, '', 'names', c)}</dl>
      ${c.names.length ? `<p class="nx-small">${c.names.map(x => esc(x.name)).join(', ')}</p>` : ''}
      <ul class="nx-pl-shares">${Object.entries(SHARES).map(([k, w]) => share(c, k, w)).join('')}</ul>
      <p class="nx-small">${under.filter(Boolean).join(' ')}</p>`;
  }
  /* The cell in hand, drawn whole from the shapes of the plan, with a little of what lies round it. */
  function cellPic(c) {
    const b = box(c.outline), wide = Math.max((b.x1 - b.x0), (b.y1 - b.y0) * 1.6) * 1.18, tall = wide / 1.6;
    const x = (b.x0 + b.x1) / 2 - wide / 2, y = (b.y0 + b.y1) / 2 - tall / 2;
    const near = ring => { const r = box(ring); return r.x1 > x && r.x0 < x + wide && r.y1 > y && r.y0 < y + tall; };
    const trace = ring => `M${ring.map(p => `${p[0]} ${-p[1]}`).join('L')}`;
    const layer = ([key, how]) => {
      const d = ((got.plan || {})[key] || []).map(thing => how.line ? (near(thing) ? trace(thing) : '')
        : (near(thing[0]) ? thing.map(r => `${trace(r)}Z`).join('') : '')).join('');
      return d ? `<path data-mark="${how.mark}" d="${d}"/>` : '';
    };
    return `<svg id="nx-place-cellpic" viewBox="${x.toFixed(1)} ${(-y - tall).toFixed(1)} ${wide.toFixed(1)} ${tall.toFixed(1)}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="The ground inside cell ${num(c.n)}">${Object.entries(DRAW).map(layer).join('')}<polygon class="nx-pl-c-cell" points="${points(c)}"/></svg>`;
  }
  function inHand() { drawnBy('hand').innerHTML = hand(); }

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
    if (NX.state.viewOnly) return;
    if (to === st.size && got.km[to]) return;
    if (to !== st.size) { st.size = to; st.n = st.at = null; st.view = null; }
    if (!got.km[to]) await km(to);   /* nothing held, a refusal included: asked again when pressed */
    fill();
  }
  async function lay(to) {
    st.lay = to;
    drawnBy('lays').innerHTML = column();
    const sent = shape(framed());
    views();                                          /* the legend says the layer is on its way */
    await sent;
    views();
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
  let opened = 0;   /* each opening of the box has its own number: an answer for another one is dropped */
  function empty() {
    opened++;
    const d = drawnBy('use');
    if (d.open) d.close();
    d.innerHTML = '';
  }
  /* A cell's number holds for one radius. With another, the cell in hand and the box that names it are of other ground. */
  function renumbered() {
    empty();
    if (st.n != null && location.hash.startsWith('#place')) address('#place');
    st.n = st.at = st.view = null;
    drawnBy('names-in').innerHTML = WAIT;                           /* its keys name the old cells */
    got.moved = true;
  }
  function askAnew() {
    renumbered(); got.km = {};                                      /* the node says they are old, so neither size stays */
    waits.clear(); st.asked = ''; fill();
    ask();
  }
  const under = () => `radius=${got.km[st.size].radius_m}`;
  const asked = () => layers().find(l => l.key === st.lay) || layers().find(l => l.drawing.shape === 'buildings') || layers()[0];
  async function use() {
    const c = cell(st.n), side = (got.km[st.size] || {}).edge_m, dialog = drawnBy('use'), mine = ++opened;
    dialog.innerHTML = `<form method="dialog"><h2 class="nx-pl-no">Cell ${num(c.n)}, ${num(side)} m a side</h2>
      <p class="nx-note">The drawing holds shapes, a scale bar and the credits. The picture lays the same drawing over the satellite when the node has it. Neither carries the cell's figures.</p>
      <div class="nx-pl-keys"><button type="button" class="nx-tool" data-save="png">Picture (PNG)</button><button type="button" class="nx-tool" data-save="svg">Drawing (SVG)</button>
      <a class="nx-tool" href="#map/cell/${st.size}/${num(c.n)}" data-do="map">On the Map</a></div>
      <label class="nx-pl-ask">The request a program would send<textarea id="nx-place-request" readonly rows="6">Asking the node.</textarea></label>
      <div class="nx-pl-keys"><button type="button" class="nx-tool" data-do="copy">Copy the request</button><button class="nx-tool nx-shut" value="shut">Close</button></div>
      <p class="nx-small" id="nx-place-said" role="status"></p></form>`;
    dialog.showModal();
    const l = asked(), field = drawnBy('request');
    if (!l) { field.value = 'This node has no layer to ask for.'; return; }
    try {
      const r = await NX.get(`place/kilometre/${st.size}/${c.n}/request?layer=${encodeURIComponent(l.key)}&pack=${encodeURIComponent(l.pack || '')}&${under()}`);
      if (mine === opened) field.value = r.text;
    } catch (e) {
      if (mine !== opened) return;
      if (e.status === 409) { askAnew(); return; }
      field.value = 'The node did not send it. Try again in a moment.';
    }
  }
  async function save(kind) {
    const c = cell(st.n), side = (got.km[st.size] || {}).edge_m, mine = opened;
    try {
      const p = await NX.get(`place/kilometre/${st.size}/${c.n}.${kind}?${under()}`, { as: 'picture' });
      if (!(globalThis.URL && URL.createObjectURL && document.createElement)) return;
      const a = document.createElement('a');
      a.href = URL.createObjectURL(p.pixels); a.download = `cell-${c.n}-${side}m.${kind}`; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch (e) {
      if (mine !== opened) return;
      if (e.status === 409) askAnew(); else drawnBy('said').textContent = 'The node did not send it. Try again in a moment.';
    }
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
  const MISSING = "The node did not send this year's picture. Press the year to ask again.";
  function shown(url, said) {
    const img = drawnBy('year');
    img.hidden = !url;
    if (url) img.src = url; else img.removeAttribute('src');
    drawnBy('yearsaid').textContent = said;
  }
  const developing = new Map();   /* the years asked for and not yet here, so pressing one again waits for the same picture */
  function develop(path) {
    if (!developing.has(path)) {
      developing.set(path, NX.get(path, { as: 'picture' })
        .then(p => { got.pics[path] = globalThis.URL && URL.createObjectURL ? URL.createObjectURL(p.pixels) : ''; })
        .catch(() => { /* asked again the next time the year is wanted */ })
        .finally(() => developing.delete(path)));
    }
    return developing.get(path);
  }
  async function picture() {
    const y = st.year, path = `earth/frame.png?year=${y}&source=sentinel`;
    drawnBy('yearname').textContent = `The satellite, ${y}`;
    for (const x of frames()) drawnBy(`y-${x}`).setAttribute('aria-pressed', String(x === y));
    lit();
    if (got.pics[path] === undefined) {
      shown('', '');                                                /* the year before is not this one */
      await develop(path);
    }
    if (st.year !== y) return;
    drawnBy('year').alt = `The ground round the node from the satellite, ${y}`;
    drawnBy('year').onerror = () => {                               /* it came, and it is no picture */
      if (st.year !== y || !got.pics[path]) return;
      URL.revokeObjectURL(got.pics[path]);
      delete got.pics[path];
      stop(); shown('', MISSING);
    };
    if (!got.pics[path]) stop();
    shown(got.pics[path], got.pics[path] ? '' : MISSING);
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
    if (NXPile.still()) return onward(1);
    st.playing = setInterval(() => document.hidden || onward(1), NXPile.BEAT / 2);   /* nothing goes by while nobody looks */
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
    if (got.earth === undefined) { into.innerHTML = seen.has('earth') ? '<p class="nx-lead">The node did not answer for the years. This page asks again in a few minutes.</p>' : WAIT; return; }
    if (!f.length && !rows.length && !long) { into.innerHTML = '<p class="nx-lead">No satellite years are kept here yet.</p>'; return; }
    if (st.year == null || !f.includes(st.year)) st.year = f[f.length - 1];
    const big = c => `<div class="nx-pl-big nx-pl-amber nx-pl-boxed"><b>${num(c.hectares_over_threshold)}<small> ha</small></b><span>changed between ${c.year_a} and ${c.year_b}${ofGround(c)}</span></div>`;
    const last = rows[rows.length - 1];
    into.innerHTML = `<div class="nx-pl-chg">${f.length ? `<div class="nx-pl-years">
      <p class="nx-pl-yn" id="nx-place-yearname"></p><div class="nx-pl-frame nx-screen"><img id="nx-place-year" alt="" hidden></div>
      <p class="nx-small" id="nx-place-yearsaid" role="status"></p>
      <div class="nx-pl-keys nx-pl-each">${f.map(y => `<button type="button" class="nx-tool" id="nx-place-y-${y}" data-year="${y}" aria-pressed="false">${y}</button>`).join('')}</div>
      <div class="nx-pl-keys"><button type="button" class="nx-tool" data-do="back">Back</button><button type="button" class="nx-tool" id="nx-place-play" data-do="play" aria-pressed="false">Play</button><button type="button" class="nx-tool" data-do="on">Forward</button></div></div>` : '<p class="nx-note">No satellite pictures of the years are kept here yet.</p>'}
      <div class="nx-pl-moved">${last || long ? `<div class="nx-pl-bigs">${last ? big(last) : ''}${long ? big(long) : ''}</div>
      ${last ? `<div class="nx-screen nx-pl-yscr"><ul class="nx-pl-ybars">${rows.map(hectares).join('')}</ul>
      <p class="nx-pl-foot"><span>One cell, ten hectares</span>${last.radius_m == null ? '' : `<span>within ${num(last.radius_m)} m</span>`}</p></div>` : ''}
      <p class="nx-small">${last ? 'Ground that changed since the year before. ' : ''}A model reads it from the satellite. ${esc((got.earth || {}).attribution || '')}</p>`
      : '<p class="nx-lead">No change between years has been worked out here yet.</p>'}</div></div>`;
    if (f.length) picture(); else lit();
  }

  /* ---- the finding at the top: what changed here, or how well the land is known ---- */
  function find() {
    const into = drawnBy('find'), PILE = '<nx-pile data-v="key"></nx-pile>', k = any();
    let said = '';
    if (who === 'admin') {
      const n = k && k.satellite_at && k.whole ? k.whole.mapped_of_hundred : null;
      said = !seen.has('km') ? PILE : n != null ? `<b>${num(n)} of every hundred</b> buildings the satellite counts are on the map too.` : k && k.map_at ? NO_SAT : '';
    } else if (!seen.has('earth')) said = PILE;
    else if (got.earth !== undefined) {
      const c = changes().filter(x => x.year_b - x.year_a === 1).pop() || changes().pop(), ha = c && c.hectares_over_threshold;
      said = c ? (ha > 0 ? `<b>${num(ha)} ${ha === 1 ? 'hectare' : 'hectares'}</b> of ground changed here between ${c.year_a} and ${c.year_b}${c.share_over_threshold == null ? '' : `, ${num(c.share_over_threshold * 100, 1)} % of it`}.`
        : `The satellite saw no ground change here between ${c.year_a} and ${c.year_b}.`)
        : frames().length ? 'No change between years has been worked out here yet.' : 'No satellite years are kept here yet.';
    }
    into.innerHTML = said; into.hidden = !said;
  }

  /* ---- the reading of the place, and what the node does not know yet ---- */
  function reading() {
    const into = drawnBy('reading-in'), R = got.reading, on = t => (t ? `, ${NX.day(t)}` : '');
    if (!ORDER[who].includes('reading') || !asks().includes('reading')) { into.innerHTML = ''; return; }
    if (!seen.has('reading')) { into.innerHTML = WAIT; return; }
    if (!R || !R.rules) { into.innerHTML = ''; return; }
    const wrote = (R.written || {}).sections || {};
    const by = R.written && R.by && R.by.model ? `Written by a language model on ${R.by.where} (${R.by.model}) from the node's figures${on(R.written_at)}. The node checked its numbers.`
      : `Written by this node from its own figures${on(R.facts_at)}.`;
    into.innerHTML = `<div class="nx-pl-read">${(R.rules.sections || []).map(x => [x.heading, wrote[x.id] ? [wrote[x.id]] : x.lines || []]).filter(x => x[1].length).map(([h, says]) => `<section><h3>${esc(h)}</h3>${says.map(t => `<p>${esc(t)}</p>`).join('')}</section>`).join('')}</div>
      <p class="nx-small">${esc(by)}${(R.credits || []).length ? ` ${R.credits.map(esc).join(' · ')}` : ''}</p>`;
  }
  function unknown() {
    const into = drawnBy('gaps-in'), list = ((got.reading || {}).rules || {}).blind || [];
    if (!asks().includes('reading')) { into.innerHTML = ''; return; }
    if (!seen.has('reading')) { into.innerHTML = WAIT; return; }
    const fills = g => (who === 'visitor' || !g.command ? '' : /^planetai /.test(g.command) ? `<code>${esc(g.command)}</code>` : `<span>${esc(g.command)}</span>`);
    into.innerHTML = list.length ? `<ul class="nx-pl-gaps">${list.map(g => `<li><b>${esc(g.what)}</b>${fills(g)}</li>`).join('')}</ul>` : '';
    drawnBy('gaps-sum').textContent = list.length === 1 ? 'One thing the node does not know yet.' : `${num(list.length)} things the node does not know yet.`;
  }

  /* ---- the map against the satellite, and what the map names ---- */
  function compare() {
    const k = got.km[st.size], into = drawnBy('compare-in');
    if (k && !k.map_at) return;
    if (!k || !seen.has('gaps')) { if (!into.innerHTML) into.innerHTML = WAIT; return; }   /* while another size is on its way, what is there stays */
    drawnBy('satellite-sum').textContent = k.satellite_at && k.whole.mapped_of_hundred != null ? `Of every hundred buildings the satellite counts, ${num(k.whole.mapped_of_hundred)} are on the map too.` : NO_SAT;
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
    if (k && !k.map_at) return;
    if (!k) { if (!into.innerHTML) into.innerHTML = WAIT; return; }
    const groups = k.names.filter(g => g.n).sort((a, b) => b.n - a.n), by = new Map();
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
      <ul class="nx-pl-groups">${groups.map(g => `<li>${comb(g.n, 20, 'nx-pl-ink')}<b>${num(g.n)}</b><span>${esc(say(g.word))}</span></li>`).join('')}</ul>
      ${groups.length ? '' : '<p class="nx-lead">The map names no place here yet.</p>'}
      ${none.length ? `<p>The map names no ${esc(list)} here yet.</p>` : ''}
      <p class="nx-small">A hexagon is one place within the kilometre. In the drawing a lit cell holds places the map names, one bead each, as the map of ${NX.day(k.map_at)} has them.</p>
      ${groups.map(g => `<details><summary>${esc(say(g.word))}</summary><ul>${g.places.map(p => `<li><span>${esc(p.name)}</span> <button type="button" class="nx-tool nx-pl-go" data-n="${p.cell}">cell ${num(p.cell)}</button></li>`).join('')}</ul></details>`).join('')}
      </div><div class="nx-screen nx-pl-where"><svg class="nx-pl-mini" viewBox="${-half} ${-half} ${2 * half} ${2 * half}" role="img" aria-label="Where the named places are, cell by cell">${mini}</svg></div></div>`;
  }

  /* ---- the page ---- */
  /* The parts an address can name, and the module each one is. */
  const PART = { reading: 'reading', years: 'years', map: 'cells', satellite: 'satellite', gaps: 'gaps', names: 'names' };
  /* On a narrow screen the parts a reader did not come for start folded, each under one line of its own. The wide page shows them all. */
  const mod = (id, title, inner, sum) => `<section class="nx-mod" id="nx-place-${id}" aria-labelledby="nx-place-${id}-h"><h2 class="nx-mh"><span id="nx-place-${id}-h">${title}</span> <span class="nx-ix" id="nx-place-${id}-ix" aria-hidden="true"></span>${sum ? `<button type="button" class="nx-tool nx-pl-fold" id="nx-place-${id}-fold" data-fold="${id}" aria-expanded="false" aria-describedby="nx-place-${id}-sum">Open</button>` : ''}</h2>${sum ? `<p class="nx-small nx-pl-sum" id="nx-place-${id}-sum">${sum}</p>` : ''}<div class="nx-in">${inner}</div></section>`;
  function fold(id, open) {
    const key = drawnBy(`${id}-fold`);
    if (!key) return;
    drawnBy(id).classList.toggle('nx-pl-shut', !open);
    key.setAttribute('aria-expanded', String(open));
    key.textContent = open ? 'Shut' : 'Open';
  }
  function skeleton() {
    const root = $('nx-place-in');
    root.innerHTML = `<div class="nx-pl-top"><div><h2 class="nx-pl-title" id="nx-place-title"></h2><p class="nx-pl-find" id="nx-place-find" hidden></p><p class="nx-pl-meta" id="nx-place-meta"></p></div><a class="nx-go nx-pl-report" id="nx-place-report" href="?layout=report#place"><b>Write a report</b><small>the place on paper, to print or keep</small></a></div>
      <nav class="nx-pl-nav" id="nx-place-nav" aria-label="Parts of this page"></nav>
      <p class="nx-note" id="nx-place-late" hidden></p>
      <div class="nx-pl-mods" id="nx-place-mods">
      ${mod('reading', 'THE READING OF THIS PLACE', '<div id="nx-place-reading-in"></div>', 'What the node reads in this place, from its own figures.')}
      ${mod('years', 'WHAT CHANGED, YEAR ON YEAR', '<div id="nx-place-years-in"></div>', 'The satellite years, and the ground that changed.')}
      ${mod('cells', 'THE KILOMETRE, CELL BY CELL', `<p class="nx-lead" id="nx-place-none" hidden></p><div class="nx-pl-grid" id="nx-place-grid" hidden><aside class="nx-pl-lays" id="nx-place-lays" aria-label="The layers of the ground"></aside>
        <div class="nx-pl-mid"><div class="nx-pl-prompt"><svg class="nx-pl-cursor" viewBox="0 0 28 32" aria-hidden="true"><path class="nx-pl-curhex" d="M14 2L26 9V23L14 30L2 23V9Z"/><path class="nx-pl-curptr" d="M10 9L20 18L15 18.5L17.5 24L14.5 25L12 19.5L10 22Z"/></svg><p><b id="nx-place-how"></b> <span id="nx-place-how2"></span></p></div>
        <div class="nx-pl-plan nx-screen" id="nx-place-plan"><canvas id="nx-place-cv" aria-hidden="true"></canvas><svg id="nx-place-over" role="group" aria-label="The kilometre, cell by cell"></svg><span class="nx-pl-mine" id="nx-place-mine" hidden></span><span class="nx-pl-scale" id="nx-place-scale" hidden></span><span class="nx-pl-north" id="nx-place-north" hidden><svg viewBox="0 0 12 16" aria-hidden="true"><path d="M6 1L11 15L6 11L1 15Z"/></svg>north</span></div>
        <div class="nx-pl-keys nx-pl-views"><button type="button" class="nx-tool" id="nx-place-view-plan" data-lay="plan" aria-pressed="true">plan</button><button type="button" class="nx-tool" id="nx-place-view-cells" data-lay="cells" aria-pressed="false">cells</button></div>
        <div class="nx-pl-keys"><button type="button" class="nx-tool" id="nx-place-small" data-size="small" aria-pressed="true">Block cells</button><button type="button" class="nx-tool" id="nx-place-street" data-size="street" aria-pressed="false">Street cells</button><button type="button" class="nx-tool" id="nx-place-whole" data-do="whole" hidden>The whole kilometre</button></div>
        <div class="nx-screen nx-pl-key" id="nx-place-legend"></div><p class="nx-pl-inview" id="nx-place-inview"></p><div class="nx-pl-kinds" id="nx-place-tally"></div></div>
        <aside class="nx-pl-hand" id="nx-place-hand" aria-live="polite"></aside></div>`)}
      ${mod('satellite', 'THE MAP AGAINST THE SATELLITE', '<div class="nx-pl-stack" id="nx-place-compare-in"></div>', 'The buildings on the map, and the ones only the satellite counts.')}
      ${mod('gaps', 'WHAT THE NODE DOES NOT KNOW YET', '<div id="nx-place-gaps-in"></div>', 'What is missing here.')}
      ${mod('names', 'WHAT THE MAP NAMES', '<div id="nx-place-names-in"></div>', 'The places the map names within the kilometre.')}
      <div class="nx-pl-end" id="nx-place-end"><p class="nx-small" id="nx-place-key" hidden></p><a class="nx-go nx-pl-report" id="nx-place-foot" href="#data"></a></div>
      </div><dialog class="nx-panel nx-pl-box" id="nx-place-use" aria-label="Use this cell"></dialog>`;
    for (const n of ['wheel', 'touchstart', 'keydown', 'pointerdown']) addEventListener(n, () => { stirred = true; }, { passive: true });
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
    arrange();
    if (who === 'visitor') return;
    const k = got.km[st.size], none = drawnBy('none'), no = got.no[st.size] || { status: 0 };
    const why = waits.has(st.size) && !k ? WORKING : no.status === 404 ? esc(no.why)
      : no.status ? 'The node did not answer for the kilometre. This page asks again in a few minutes.' : k && !k.map_at ? NO_MAP : '';
    const other = st.size === 'small' ? 'street' : 'small';   /* the size keys go with the drawing: the one already held keeps a way back */
    const way = why && got.km[other] ? ` <button type="button" class="nx-tool" data-size="${other}">${drawnBy(other).textContent}</button>` : '';
    none.innerHTML = why ? why + way + (why === WORKING ? '<nx-pile data-v="box"></nx-pile>' : '') : got.moved ? RENUMBERED : ''; none.hidden = !none.innerHTML;
    const shut = !!why || !k, own = (got.plan || {}).cell;
    drawnBy('grid').hidden = shut;
    lineUp();
    if (shut) { empty(); return; }
    drawnBy('meta').textContent = `${own ? `the node's own cell, ${num(own.edge_m)} m a side · ` : ''}map of ${NX.day(k.map_at)}`;
    drawnBy('small').setAttribute('aria-pressed', String(st.size === 'small'));
    drawnBy('street').setAttribute('aria-pressed', String(st.size === 'street'));
    if (k.sides) { drawnBy('small').textContent = `${num(k.sides.small)} m block`; drawnBy('street').textContent = `${num(k.sides.street)} m street`; }
    drawnBy('lays').innerHTML = column(); drawnBy('tally').innerHTML = tally();
    plan(); inHand(); compare(); named();
  }
  function click(e) {
    const moved = drag && drag.moved;
    drag = null;
    if (moved) return;
    const at = s => e.target.closest(s);
    const n = at('[data-n]'), l = at('[data-lay]'), s = at('[data-size]'), y = at('[data-year]'), d = at('[data-do]'), sv = at('[data-save]'), f = at('[data-fold]');
    const does = { use, copy, play, whole: () => { st.view = null; plan(); }, back: () => { stop(); onward(-1); }, on: () => { stop(); onward(1); }, map: () => drawnBy('use').close() };
    if (got.moved && (n || s)) { got.moved = false; fill(); }   /* read, and pressed on */
    if (f) fold(f.dataset.fold, drawnBy(f.dataset.fold).classList.contains('nx-pl-shut'));
    else if (sv) save(sv.dataset.save);
    else if (d) does[d.dataset.do]();
    else if (l) lay(l.dataset.lay);
    else if (s) { turn++; resize(s.dataset.size); }   /* the reader's own press: a cell still waited for is dropped */
    else if (y) { stop(); showYear(Number(y.dataset.year)); }
    else if (n && cell(Number(n.dataset.n))) {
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
  let turn = 0;   /* a newer address, or leaving the tab, calls off the one still waiting for the node */
  let stirred = false;   /* the reader has moved the page since, so it is not moved for them */
  async function goTo(rest) {
    const [what, n] = rest, mine = ++turn, id = PART[what];
    const show = () => { if (id && !stirred && ORDER[who].includes(id) && !drawnBy(id).hidden) { if (id !== 'cells') fold(id, true); drawnBy(id).scrollIntoView(); } };
    stirred = false;
    const sent = ask();
    show();                                                         /* at once, and again when what lies above it has filled */
    await sent;
    if (mine !== turn) return;
    if (what === 'cell' || what === 'street') {
      await resize(what === 'cell' ? 'small' : 'street');
      if (mine === turn && cell(Number(n))) take(Number(n));
    } else show();
  }
  NX.door('place', {
    title: 'place',
    open(section, rest) { if (!built) { skeleton(); built = true; } wanted = rest || []; if (st.asked) goTo(wanted); },
    draw() {
      const at = (NX.data.layers || {}).as_of, before = who;
      drawnBy('kick').textContent = NX.caps(['Place', (NX.data.health || {}).city, at ? `${NX.day(at)}, ${NX.time(at)}` : ''].filter(Boolean).join(' · '));
      arrange();
      if (!st.asked || (before === 'visitor' && who !== before)) goTo(wanted); else ask();   /* a key typed on the way opens the address that was asked for */
    },
    close() { turn++; stop(); empty(); },
  });
})();
