/* The Cells part of the Node tab: the area the node covers, and changing it. The node says which cells there are, which
   maps are here, which may go and why not. This file draws them and sends the change. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id), { esc, num } = NX;
  const root = () => $('nx-node-cells');
  const token = () => !!NX.auth().authorization;
  const plural = (n, one, many) => `${num(n, 0)} ${n === 1 ? one : many}`;
  const SIZE = 1000, HIGH = 780, PAD = 24, STEP = 40;    /* the drawing's own units */

  let body = null, turn = 0, mode = null, zoom = 1, view = null, base = null, asked = false;
  let chosen = new Set(), pts = [], closed = false, rule = 'middle', cross = null, looked = {}, review = null;
  let taking = null, seen = '', undo = null, visit = 0, note = '', changed = false, busy = false, rows = [];

  /* ---- what the node sent ---- */
  const covered = () => body.cells.filter(c => c.state !== 'open');
  const community = () => !!body.beside;
  const coming = () => covered().filter(c => c.map === 'coming').length;
  const rings = () => {
    const out = new Map();
    for (const r of [...(body.beside || []), ...(body.grown || []).flatMap(s => s.removed_rows || []), ...rows, ...body.cells]) out.set(r.cell, r.ring);
    return out;
  };
  const corners = ring => { const out = []; for (let i = 1; i < ring.length; i += 2) out.push([ring[i], ring[i + 1]]); return out; };   /* [lat, lng] */

  /* ---- degrees to the drawing and back ---- */
  function fit() {
    const every = [...body.cells, ...(body.beside || []), ...rows].flatMap(r => corners(r.ring)).concat(pts);
    const lats = every.map(p => p[0]), lngs = every.map(p => p[1]);
    const lat = (Math.min(...lats) + Math.max(...lats)) / 2, lng = (Math.min(...lngs) + Math.max(...lngs)) / 2, k = Math.cos(lat * Math.PI / 180);
    const wide = (Math.max(...lngs) - Math.min(...lngs)) * k || 1e-3, tall = Math.max(...lats) - Math.min(...lats) || 1e-3;
    return { lat, lng, k, s: Math.min((SIZE - 2 * PAD) / wide, (HIGH - 2 * PAD) / tall) * zoom };
  }
  const xy = ([la, ln]) => [SIZE / 2 + (ln - view.lng) * view.k * view.s, HIGH / 2 - (la - view.lat) * view.s];
  const ll = (x, y) => [view.lat - (y - HIGH / 2) / view.s, view.lng + (x - SIZE / 2) / view.s / view.k];
  const path = (points, shut = true) => points.map((p, i) => `${i ? 'L' : 'M'}${xy(p)[0].toFixed(1)} ${xy(p)[1].toFixed(1)}`).join('') + (shut ? 'Z' : '');
  const middle = ring => { const c = corners(ring); return c.reduce((a, p) => [a[0] + p[0] / c.length, a[1] + p[1] / c.length], [0, 0]); };
  const start = () => ll(SIZE / 2, HIGH / 2);

  /* ---- roads and water under the cells, where the node holds them ---- */
  async function ground() {
    if (asked) return;
    asked = true;
    const held = covered().flatMap(c => corners(c.ring));     /* the frame is cut for the cells of now, so it keeps their place */
    const got = await Promise.all(['roads', 'water'].map(n => NX.get('frame/' + n).then(v => v, () => null)));
    base = got.map((f, i) => ({ f, held, cls: i ? 'nx-c-water' : 'nx-c-road' })).filter(b => b.f && b.f.outline && b.f.lines);
    draw();
  }
  function under() {
    if (!base || !base.length) return '';
    const held = base[0].held, out = base[0].f.outline.flat();
    if (!held.length || !out.length) return '';
    const span = a => [Math.min(...a), Math.max(...a)];
    const [la0, la1] = span(held.map(p => p[0])), [ln0, ln1] = span(held.map(p => p[1]));
    const [x0, x1] = span(out.map(p => p[0])), [y0, y1] = span(out.map(p => p[1]));
    const back = ([x, y]) => [la0 + (y - y0) / (y1 - y0 || 1) * (la1 - la0), ln0 + (x - x0) / (x1 - x0 || 1) * (ln1 - ln0)];
    return base.map(b => `<path class="${b.cls}" d="${b.f.lines.map(l => path(l.map(back), false)).join('')}"/>`).join('');
  }

  /* ---- the drawing ---- */
  const press = (act, id, cls, ring, name, pressed) =>
    `<path class="${cls}" d="${path(corners(ring))}" role="button" tabindex="0" data-cells-do="${act}" data-cell="${esc(id)}" aria-label="${esc(name)}"${pressed === undefined ? '' : ` aria-pressed="${pressed}"`}/>`;
  function map() {
    view = fit();
    const known = rings(), mine = new Set(covered().map(c => c.cell)), edit = token(), out = [under()], label = [];
    if (community() && mode !== 'one') for (const r of body.beside) if (!mine.has(r.cell)) out.push(`<path class="nx-c-cell nx-c-open" d="${path(corners(r.ring))}"/>`);
    body.cells.forEach((c, i) => {
      const cls = ['nx-c-cell', c.state === 'open' ? 'nx-c-open' : 'nx-c-mine', c.map === 'coming' ? 'nx-c-coming' : '', c.state === 'home' ? 'nx-c-home' : '',
        taking === c.cell ? 'nx-c-pick' : ''].filter(Boolean).join(' ');
      if (edit && mode === 'take' && c.state !== 'home' && !c.stays) out.push(press('take', c.cell, cls + ' nx-c-may', c.ring, 'A cell that can be taken away', taking === c.cell));
      else out.push(`<path class="${cls}" d="${path(corners(c.ring))}"/>`);
      if (!community() && c.state !== 'home') label.push([c.ring, i]);
    });
    if (review) review.add.forEach((id, i) => {
      const ring = known.get(id);
      if (ring) { out.push(`<path class="nx-c-cell ${review.ticked.has(id) ? 'nx-c-pick' : 'nx-c-may'}" d="${path(corners(ring))}"/>`); label.push([ring, i + 1]); }
    });
    else if (mode === 'one') {
      for (const r of body.beside) {
        const on = chosen.has(r.cell);
        if (edit && !mine.has(r.cell)) out.push(press('pick', r.cell, 'nx-c-cell nx-c-may' + (on ? ' nx-c-pick' : ''), r.ring, 'A cell that touches the area', on));
      }
      [...chosen].forEach((id, i) => { const ring = known.get(id); if (ring) label.push([ring, i + 1]); });
    } else if (mode === 'draw') {
      if (pts.length) out.push(`<path class="nx-c-limit" d="${path(pts, closed)}"/>`);
      pts.forEach((p, i) => { const [x, y] = xy(p); out.push(`<circle class="nx-c-corner${i ? '' : ' nx-c-first'}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${i ? 8 : 16}"/>`); });
      if (cross && !closed) { const [x, y] = xy(cross); out.push(`<path class="nx-c-cross" d="M${x - 18} ${y}H${x + 18}M${x} ${y - 18}V${y + 18}"/>`); }
    }
    for (const [ring, n] of label) { const [x, y] = xy(middle(ring)); out.push(`<text class="nx-c-num" x="${x.toFixed(1)}" y="${(y + 9).toFixed(1)}">${n}</text>`); }
    const drawable = edit && mode === 'draw' && !review;
    const say = drawable ? 'Draw the limit. The arrows move the cross, Enter puts a corner, Backspace takes the last one back, C closes the limit.'
      : `${plural(mine.size, 'cell', 'cells')} of the node's area.`;
    return `<div class="nx-c-frame${drawable ? ' nx-c-drawing' : ''}"${drawable ? ' data-cells-do="surface" tabindex="0"' : ''} role="${drawable ? 'application' : 'group'}" aria-label="${say}">
      <svg class="nx-c-svg" viewBox="0 0 ${SIZE} ${HIGH}" focusable="false">${out.join('')}</svg></div>`;
  }

  const legend = () => `<ul class="nx-c-legend"><li class="nx-c-k-mine">${community() ? 'The node' : 'Yours'}</li><li class="nx-c-k-home">Its own cell</li>${
    coming() ? '<li class="nx-c-k-coming">Being fetched</li>' : ''}${mode || review ? '<li class="nx-c-k-may">Can be pressed</li><li class="nx-c-k-pick">Chosen</li>' : ''}</ul>`;

  /* ---- the figures ---- */
  function head() {
    const n = covered().length, late = coming(), failed = covered().filter(c => c.map === 'failed').length;
    const unit = community() ? (n === 1 ? 'cell' : 'cells') : 'of seven';
    return `<p class="nx-c-count"><b class="nx-c-n">${num(n, 0)}</b> <span class="nx-c-unit">${unit}</span> <span class="nx-c-km">${num(body.km2, 1)} km²</span></p>`
      + (late ? `<p class="nx-c-late">${plural(late, 'cell is', 'cells are')} still being fetched.</p>` : '')
      + (failed ? `<p class="nx-c-late">${plural(failed, 'cell', 'cells')} could not be fetched. The node tries again within the hour.</p>` : '');
  }
  function growth() {
    const steps = body.grown || [];
    if (steps.length < 2) return '';
    const known = rings(), have = new Set();
    const drawn = steps.map((s, i) => {
      const before = new Set(have);
      for (const id of s.added) have.add(id);
      for (const id of s.removed) have.delete(id);
      return { s, i, now: new Set(have), before };
    });
    const shown = drawn.length > 4 ? [drawn[0], ...drawn.slice(-3)] : drawn;
    const all = [...new Set(steps.flatMap(s => s.added.concat(s.removed)))].map(id => known.get(id)).filter(Boolean).flatMap(corners);
    const lats = all.map(p => p[0]), lngs = all.map(p => p[1]), x0 = Math.min(...lngs), y0 = Math.min(...lats), y1 = Math.max(...lats), k = Math.cos(y1 * Math.PI / 180);
    const s = 100 / Math.max((Math.max(...lngs) - x0) * k, y1 - y0, 1e-6);
    const at = p => `${((p[1] - x0) * k * s).toFixed(1)} ${((y1 - p[0]) * s).toFixed(1)}`;
    const box = `-2 -2 ${((Math.max(...lngs) - x0) * k * s + 4).toFixed(1)} ${((y1 - y0) * s + 4).toFixed(1)}`;
    const cluster = ({ now, before }) => `<svg viewBox="${box}" aria-hidden="true" focusable="false">${
      [...now].map(id => (known.has(id) ? `<path class="${before.size && !before.has(id) ? 'nx-c-new' : 'nx-c-old'}" d="M${corners(known.get(id)).map(at).join('L')}Z"/>` : '')).join('')}</svg>`;
    return `<ol class="nx-c-grown">${shown.map(d => {
      const by = d.s.added.length - d.s.removed.length;
      const figure = d.i ? `${by > 0 ? '+' : by < 0 ? '−' : ''}${num(Math.abs(by), 0)}` : num(d.now.size, 0);
      return `<li>${cluster(d)}<b>${figure}</b><span>${d.i ? esc(d.s.at ? NX.day(d.s.at) : '') : 'to start'}</span></li>`;
    }).join('')}</ol>`;
  }

  /* ---- the keys and what they open ---- */
  const key = (act, word, more = '') => `<button type="button" class="nx-c-b" data-cells-do="${act}"${more}>${word}</button>`;
  const PRIMARY = ' data-pri="1"';
  /* Who outside the node is told about a new cell. `body.outside` is what this node has set up. */
  const WHO = o => `the OpenStreetMap server this node asks${o.satellite ? ' and ' + (o.to || '') + 'Google Earth Engine' : ''}`;
  function addsSix() {
    const o = body.outside;
    if (!o) return '';
    return `<p>${o.map ? `Adding a cell sends its outline to ${WHO({...o, to: 'to '})}, then again every ${num(o.days, 0)} days. Give it back stops that. What was sent cannot be called back, and a cell being fetched at that moment may still be sent.`
      : 'Adding a cell sends nothing outside while the place pack is off on this node.'}</p>`;
  }
  /* `alone` is the first sentence without what Undo does: an Undo has none of its own. */
  function addsMany(alone) {
    const o = body.outside;
    if (!o) return '';
    const who = WHO(o), undone = 'Undo puts this back until your next change or until you leave this tab. Take one away works after that.';
    if (!o.map) return `<p>Nothing is fetched for new cells, because the place pack is off on this node. If it is turned on later, their outlines are sent then.</p>${alone ? '' : `<p>${undone}</p>`}`;
    return `<p>${who[0].toUpperCase() + who.slice(1)} ${o.satellite ? 'get' : 'gets'} the outline of each new cell, one cell every ${num(Math.max(1, Math.round(o.seconds / 60)), 0)} minutes, and again every ${num(o.days, 0)} days.${
      mode === 'draw' ? ' The line you drew stays on the node.' : ''} Adding cells changes nothing about what the forecast asks.</p>${alone ? '' : `<p>${undone} Neither can call back what has already been sent, and a cell being fetched at that moment may still be sent.</p>`}`;
  }
  function dock() {
    if (!token()) return '';
    const out = [];
    if (community()) {
      out.push('<h3 class="nx-c-h">Grow it</h3><div class="nx-c-seg">' + [['draw', 'Draw the limit'], ['one', 'Add cells one by one'], ['take', 'Take one away']]
        .map(([m, word]) => key('mode-' + m, word, ` aria-pressed="${mode === m}"`)).join('') + '</div>');
    } else {
      out.push('<ul class="nx-c-six">' + body.cells.map((c, i) => (c.state === 'home' ? '' : `<li><span>Cell ${i}</span>${
        c.state === 'open' ? key('claim', 'Add this cell', ` data-cell="${esc(c.cell)}" aria-label="Add cell ${i}"`)
          : key('release', 'Give it back', ` data-cell="${esc(c.cell)}" aria-label="Give back cell ${i}"`)}</li>`)).join('') + '</ul>' + addsSix());
    }
    if (mode === 'draw' && !review) {
      const said = closed ? 'The limit is closed.' : pts.length ? plural(pts.length, 'corner', 'corners') + (pts.length < 3 ? '. Put at least three.' : '. Press the first one again to close it.')
        : 'No corners yet. Put at least three.';
      out.push('<p>For a village or a district with a clear edge. Trace it on the map, or press corner by corner.</p>');
      out.push(`<p class="nx-c-say" aria-live="polite">${said}</p>`);
      if (closed) {
        const more = r => (looked[r] ? `<span>${plural(looked[r].add.length, 'cell', 'cells')} more</span>` : '');
        out.push('<p>A cell counts when</p><div class="nx-c-seg nx-c-rules">' + [['middle', 'its middle is inside'], ['touch', 'any part is inside']]
          .map(([r, word]) => key('rule-' + r, word + more(r), ` aria-pressed="${rule === r}"`)).join('') + '</div>');
      }
      const next = closed ? key('review', 'Review the new cells', PRIMARY) : pts.length >= 3 ? key('close', 'Close the limit', PRIMARY) : '';
      if (pts.length) out.push(`<div class="nx-c-row">${next}${key('back-corner', 'Take back the last corner')}${key('start-again', 'Start again')}</div>`);
    }
    if (mode === 'one' && !review) {
      out.push('<p>Press a dashed cell on the map. It has to touch one the node already has.</p>');
      out.push(`<p class="nx-c-say" aria-live="polite">${plural(chosen.size, 'cell', 'cells')} chosen. Press one again to leave it out.</p>`);
      if (chosen.size) out.push(key('review', `Review ${plural(chosen.size, 'new cell', 'new cells')}`, PRIMARY));
    }
    if (mode === 'take') {
      const why = new Map();
      for (const c of covered()) if (c.stays) why.set(c.stays, (why.get(c.stays) || 0) + 1);
      out.push('<p>Press an outlined cell to take it away.</p>');
      out.push('<ul class="nx-c-why">' + [...why].map(([w, n]) => `<li><b>${plural(n, 'cell', 'cells')}</b> ${esc(w)}</li>`).join('') + '</ul>');
      if (taking) out.push('<p class="nx-c-say" aria-live="polite">One cell chosen.</p>' + key('remove', 'Take this cell away', PRIMARY));
    }
    if (note) out.push(`<p class="nx-c-note" role="status">${esc(note)}</p>`);
    if (undo && community() && undo.add.length) out.push(addsMany(true));   /* this Undo adds cells: who is told stands beside it */
    if (undo) out.push(key('undo', 'Undo'));
    if (changed && !coming()) out.push(key('redraw', 'Redraw the node'));
    return out.join('');
  }
  function list() {
    if (!review) return '';
    const left = new Map();
    for (const r of review.refused) left.set(r.why, (left.get(r.why) || 0) + 1);
    const n = review.ticked.size;
    const lost = review.add.flatMap((id, i) => (review.before.includes(id) && !review.ticked.has(id) ? [i + 1] : []));
    return `<div class="nx-c-list"><h3 class="nx-c-h">Before you add ${review.add.length === 1 ? 'this cell' : 'these'}</h3>${
      review.add.length ? `<ul>${review.add.map((id, i) => `<li><button type="button" class="nx-c-tick" role="checkbox" aria-checked="${review.ticked.has(id)}" data-cells-do="tick" data-cell="${esc(id)}">Cell ${i + 1}</button></li>`).join('')}</ul>`
        : '<p>No new cells are inside.</p>'}${
      review.already ? `<p>${plural(review.already, 'cell is', 'cells are')} already the node's.</p>` : ''}${
      [...left].map(([why, count]) => `<p>${plural(count, 'cell was', 'cells were')} left out. ${esc(why)}</p>`).join('')}
      ${n ? lost.map(i => `<p>Cell ${i} was the node's before. Left out, the node forgets it, and Undo does not bring it back.</p>`).join('') + addsMany() : ''}
      <div class="nx-c-row">${n ? key('add', `Add ${n === 1 ? 'this cell' : 'these ' + num(n, 0) + ' cells'}`, PRIMARY) : ''}${key('cancel', 'Not now')}</div></div>`;
  }

  /* The node's cells, small, drawn in one of four ways. */
  function sign(way) {
    const all = covered().flatMap(c => corners(c.ring)), lats = all.map(p => p[0]), lngs = all.map(p => p[1]);
    const x0 = Math.min(...lngs), y1 = Math.max(...lats), k = Math.cos(y1 * Math.PI / 180), wide = (Math.max(...lngs) - x0) * k, tall = y1 - Math.min(...lats);
    const s = 100 / Math.max(wide, tall, 1e-6), at = p => `${((p[1] - x0) * k * s).toFixed(1)} ${((y1 - p[0]) * s).toFixed(1)}`;
    return `<svg class="nx-c-sign ${way}" viewBox="-2 -2 ${(wide * s + 4).toFixed(1)} ${(tall * s + 4).toFixed(1)}" aria-hidden="true" focusable="false">${
      covered().map(c => `<path d="M${corners(c.ring).map(at).join('L')}Z"/>`).join('')}</svg>`;
  }
  const ANSWERED = [
    ['nx-c-cut', 'Cut from what the node already holds', 'Surface heat, land change, terrain and rivers are read for the new cells from data it has. Where it has none, the cell says not here yet.'],
    ['nx-c-fetched', 'Fetched for the new cells', 'Buildings, roads and green from the map, and building outlines from satellite where that is set up.'],
    ['nx-c-one', 'One value for all of them', 'Weather, dust, air and sea are read at the node and stand for every cell.'],
    ['nx-c-waits', 'Waiting for a sensor', 'Heat, noise and dust measured on the ground appear once a sensor stands in the cell.']];

  function draw() {
    if (!body) return;
    const at = document.activeElement && document.activeElement.dataset;
    const was = at && at.cellsDo ? { act: at.cellsDo, cell: at.cell } : null;
    const more = root().querySelector && root().querySelector('.nx-c-more');
    const open = more ? more.open : window.innerWidth > 900;          /* open where there is room, then as it was left */
    root().innerHTML = `<section class="nx-nd-card" aria-labelledby="nx-c-title"><h2 id="nx-c-title"><span>Cells</span></h2>
      <div class="nx-c-body"><div class="nx-c-map nx-screen">${map()}${legend()}${token() ? `<div class="nx-c-zoom">${key('closer', 'Closer')}${key('further', 'Further')}</div>` : ''}</div>
      <div class="nx-c-panel">${head()}${growth()}<div class="nx-c-dock">${dock()}</div>${list()}
      <details class="nx-c-more"${open ? ' open' : ''}><summary>What added cells would answer</summary><ul>${ANSWERED.map(([w, h, p]) => `<li>${sign(w)}<div><h3>${h}</h3><p>${p}</p></div></li>`).join('')}</ul></details></div></div></section>`;
    if (was) {
      const again = root().querySelector(`[data-cells-do="${was.act}"]${was.cell ? `[data-cell="${was.cell}"]` : ''}`);
      if (again) again.focus();
    }
  }

  /* ---- asking and sending ---- */
  async function load() {
    const t = ++turn;
    const got = await NX.get('place/cells').then(v => v, () => null);
    if (t !== turn) return false;     /* a later one is on its way */
    if (got && got.cells) body = got;
    if (!body) return true;
    draw();
    ground();
    return true;
  }
  async function send(url, method, sent) {
    const r = await fetch(url, { method, headers: { ...NX.auth(), ...(sent ? { 'content-type': 'application/json' } : {}) }, ...(sent ? { body: JSON.stringify(sent) } : {}) });
    const got = await r.json().catch(() => null);
    if (!r.ok) throw Object.assign(new Error((got && got.detail) || 'The node did not answer.'), { status: r.status, got });
    return got;
  }
  const clear = () => { chosen = new Set(); pts = []; closed = false; review = null; looked = {}; taking = null; rows = []; };
  async function refused(e) {
    const g = e.got;
    if (e.status === 409 && g && g.added) {
      note = `${e.message} ${plural(g.added.length, 'cell was', 'cells were')} added and ${num(g.removed.length, 0)} taken away since you looked. Review again.`;
      review = null; looked = {};
      await load();
      if (mode === 'take') seen = g.seen;
    } else note = e.message;
    draw();
  }
  /* What the page says about who is told has to be true at the press. When it changed since, the new sentence is drawn
     and nothing is sent until the person presses again. */
  async function told() {
    const was = JSON.stringify(body.outside), now = await NX.get('place/cells').then(v => v, () => null);     /* a reading that lands meanwhile changes `body` */
    if (!now || !now.cells) throw new Error('The node did not answer, so nothing was sent.');
    turn++; body = now;
    if (JSON.stringify(now.outside) !== was) throw new Error('Who is told about a new cell has changed since you read it. Read it again, then press once more.');
  }
  /* Undo belongs to the visit it was made in: a person who has left the tab meanwhile gets none. */
  const keep = (u, on) => { undo = on === visit ? u : null; };
  async function change(sent, reverse) {
    const on = visit;
    if (sent.add.length) await told();
    const got = await send('/place/cells', 'POST', sent);     /* what moved and the new `seen`; the cells are asked again */
    turn++; changed = true; note = '';
    keep(reverse(got), on);
    clear(); mode = null;
    try { body = await NX.get('place/cells'); }
    catch (e) { note = 'The change is made. The node did not send the cells again, so this drawing is the one from before.'; }
  }
  async function claim(id, give) {
    const on = visit;
    if (!give) await told();
    body = await send(`/place/cells/${encodeURIComponent(id)}/claim`, give ? 'DELETE' : 'POST');
    turn++; changed = true; note = ''; keep({ claim: id, give: !give }, on);
  }
  const limit = () => ({ type: 'Polygon', coordinates: [[...pts, pts[0]].map(([la, ln]) => [ln, la])] });
  async function look(r) {
    looked[r] = looked[r] || await send('/place/cells/look', 'POST', { polygon: limit(), rule: r });
    return looked[r];
  }
  async function shut() {
    closed = true; cross = null;
    draw();
    await look('middle'); await look('touch');
    draw();
  }
  /* A corner where `p` is; true when it landed on the first one, which closes the limit. */
  function corner(p) {
    if (closed) return false;
    if (pts.length >= 3) { const [x0, y0] = xy(pts[0]), [x, y] = xy(p); if (Math.hypot(x - x0, y - y0) < 22) return true; }
    pts.push(p); looked = {};
    return false;
  }
  const back = () => { pts.pop(); closed = false; looked = {}; cross = cross || start(); };

  const DO = {
    'mode-draw': () => { const was = mode === 'draw'; clear(); mode = was ? null : 'draw'; cross = start(); note = ''; },
    'mode-one': () => { const was = mode === 'one'; clear(); mode = was ? null : 'one'; note = ''; },
    'mode-take': async () => {
      const was = mode === 'take';
      clear(); mode = was ? null : 'take'; note = '';
      if (mode) seen = (await send('/place/cells/look', 'POST', { cells: [body.home] })).seen;
    },
    pick: id => { if (!chosen.delete(id)) chosen.add(id); },
    take: id => { taking = taking === id ? null : id; },
    'back-corner': back,
    'start-again': () => { pts = []; closed = false; looked = {}; cross = start(); },
    close: shut,
    'rule-middle': () => { rule = 'middle'; }, 'rule-touch': () => { rule = 'touch'; },
    review: async () => {
      const got = mode === 'draw' ? await look(rule) : await send('/place/cells/look', 'POST', { cells: [...chosen] });
      rows = got.rows || [];
      note = '';
      review = { add: got.add, ticked: new Set(got.add), refused: got.refused || [], already: got.already, before: got.before || [], seen: got.seen };
    },
    tick: id => { if (!review.ticked.delete(id)) review.ticked.add(id); },
    cancel: () => { review = null; },
    /* An unticked cell may be one the node held before, which would come back beside its new neighbour: it goes by name. */
    add: () => change({ add: review.add.filter(c => review.ticked.has(c)), remove: review.add.filter(c => !review.ticked.has(c)), seen: review.seen }, got => {
      const before = got.rejoined || [];
      return { add: [], remove: got.added.filter(c => !before.includes(c)), aside: before, seen: got.seen };
    }),
    remove: () => change({ add: [], remove: [taking], seen }, got => ({ add: got.removed, remove: [], aside: [], seen: got.seen })),
    claim: id => claim(id, false), release: id => claim(id, true),
    undo: async () => {
      const u = undo;
      if (u.claim) await claim(u.claim, u.give); else await change({ add: u.add, remove: u.remove, aside: u.aside, seen: u.seen }, () => null);
      undo = null;
    },
    closer: () => { zoom = Math.min(zoom * 1.4, 4); }, further: () => { zoom = Math.max(zoom / 1.4, 0.5); },
    redraw: () => { changed = false; NX.load(); },
  };
  async function act(name, id) {
    if (busy || !body || !DO[name]) return;
    busy = true;
    try { await DO[name](id); draw(); } catch (e) { await refused(e); }
    busy = false;
  }

  const hit = ev => (ev.target && ev.target.closest ? ev.target.closest('[data-cells-do]') : null);
  root().addEventListener('click', ev => { const t = hit(ev); return t ? act(t.dataset.cellsDo, t.dataset.cell) : undefined; });
  root().addEventListener('keydown', ev => {
    const t = hit(ev);
    if (!t) return undefined;
    const name = t.dataset.cellsDo;
    if ((name === 'pick' || name === 'take') && (ev.key === 'Enter' || ev.key === ' ')) { ev.preventDefault(); return act(name, t.dataset.cell); }
    if (name !== 'surface') return undefined;
    const step = (ev.shiftKey ? 4 : 1) * STEP, arrow = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[ev.key];
    let close = false;
    if (arrow && !closed) { const [x, y] = xy(cross || start()); cross = ll(x + arrow[0], y + arrow[1]); }
    else if (ev.key === 'Enter' || ev.key === ' ') close = corner(cross || start());
    else if (ev.key === 'Backspace') back();
    else if ((ev.key === 'c' || ev.key === 'C') && pts.length >= 3) close = !closed;
    else return undefined;
    ev.preventDefault();
    if (close) return shut().catch(refused);
    draw();
    return undefined;
  });

  /* A press on the map puts a corner; a drag traces the whole limit in one stroke. */
  let stroke = null;
  const spot = ev => {
    const svg = ev.target && ev.target.closest && ev.target.closest('svg');
    return svg ? new DOMPoint(ev.clientX, ev.clientY).matrixTransform(svg.getScreenCTM().inverse()) : null;
  };
  root().addEventListener('pointerdown', ev => {
    const at = mode === 'draw' && !closed && !review && token() ? spot(ev) : null;
    if (at) stroke = { way: [ll(at.x, at.y)], moved: false, last: at };
  });
  root().addEventListener('pointermove', ev => {
    const at = stroke && spot(ev);
    if (!at || Math.hypot(at.x - stroke.last.x, at.y - stroke.last.y) < (stroke.moved ? 12 : 18)) return;
    stroke.moved = true; stroke.last = at; stroke.way.push(ll(at.x, at.y));
  });
  root().addEventListener('pointerup', () => {
    const s = stroke;
    stroke = null;
    if (!s) return undefined;
    if (!s.moved) { if (corner(s.way[0])) return shut().catch(refused); }
    else if (s.way.length < 4) note = 'Too short to be a limit.';
    else { pts = s.way; return shut().catch(refused); }
    draw();
    return undefined;
  });

  setInterval(() => { if (body && !busy && !document.hidden && !$('nx-node').hidden && coming()) load(); }, 30000);

  window.NXCells = { draw: load, leave: () => { visit++; if (undo) { undo = null; draw(); } } };
})();
