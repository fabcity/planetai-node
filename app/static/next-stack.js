/* The layers on Now, one lying over the other: a sheet for each layer the node holds and, beside it, the key that
   says what it reads. Both open the layer. Everything written here comes from /layers and /issues; the script
   places it and works nothing out. A sheet with a figure carries the node's own shapes
   where the node serves them, cut to the sheet's edges, or else its own cell. A sheet without a figure is dashed and
   marks no cell. A layer of hexagons has an even grid under either, or the cells themselves on a node that holds several,
   so that every sheet shows the same ground at the same size. */
const NXStack = (() => {
  const { esc, say, num, caps } = NX;
  const KINDS = ['streams', 'hexagons', 'outlines', 'contours', 'picture', 'rings'];
  const DISTANCES = ['room', 'yard', 'ring', 'region'];
  const WORDS = { live: 'live', partial: 'partial', absent: 'not read' };
  let open = false, last = null, drawn = null, wired = null;
  let frames = new Map(), may = 0;
  const pending = new Map(), lost = new Map();   /* the drawings on their way, and those that did not come in this round */

  /* ---- the sheet's plane, seen from a corner: metres from the middle of the node's own cell, x east and y south ---- */
  const HALF = 1180, A = 175, B = 66.5, C = A / (2 * HALF), S = C * B / A;
  const FLAT = `matrix(${C.toFixed(5)} ${S.toFixed(5)} ${(-C).toFixed(5)} ${S.toFixed(5)} 0 0)`;
  const line = points => 'M' + points.map(([x, y]) => `${x.toFixed(0)} ${y.toFixed(0)}`).join('L');
  const mark = r => 'M' + [0, 1, 2, 3, 4, 5].map(i => `${(r * Math.sin(i * Math.PI / 3)).toFixed(1)} ${(-r * Math.cos(i * Math.PI / 3)).toFixed(1)}`).join('L') + 'Z';
  const lay = inside => `<g transform="${FLAT}">${inside}</g>`;
  const SHEET = `M0 ${-B}L${A} 0L0 ${B}L${-A} 0Z`;
  const hexagon = (r, x = 0, y = 0, turn = 0) => line([0, 1, 2, 3, 4, 5].map(i => i * Math.PI / 3 + turn).map(a => [x + r * Math.sin(a), y - r * Math.cos(a)])) + 'Z';
  /* The grid a sheet of hexagons carries: whole ones only, seven of them to the ground of the node's own cell. */
  const SMALL = 189, WIDE = SMALL * Math.sqrt(3), STEPS = [-4, -3, -2, -1, 0, 1, 2, 3, 4];
  const GRID = STEPS.flatMap(j => STEPS.map(i => [(i + (j % 2 ? .5 : 0)) * WIDE, j * SMALL * 1.5]))
    .filter(([x, y]) => Math.abs(x) + WIDE / 2 < HALF && Math.abs(y) + SMALL < HALF).map(([x, y]) => hexagon(SMALL, x, y)).join('');
  const OWN = hexagon(SMALL * Math.sqrt(7), 0, 0, Math.atan(Math.sqrt(3) / 5));

  const issueOf = l => ((((NX.data.issues || {}).issues || {})[l.issue]) || null);
  /* The ground every sheet shares on a node that holds several cells: their edges, from the first drawing cut to them. */
  const several = () => ([...frames.values()].find(f => f && !(f.half > 0) && list(f.outline).length > 1 && reach(f.outline)) || {}).outline;
  /* The cells come in no order, and the node's own is the one round the middle. */
  const off = ring => Math.hypot(...[0, 1].map(i => south(ring).reduce((sum, p) => sum + p[i], 0)));
  const middle = cells => cells.reduce((a, b) => (off(b) < off(a) ? b : a));
  /* The sheet before the node has sent a drawing of it: an even grid where the layer is one of hexagons, or the cells
     themselves on a node that holds several, and the node's own cell in the middle once there is a figure. The cell lights
     when the distance held up in the opened layer is one this layer has a figure for. */
  const plain = (l, lit) => {
    const cells = several(), k = cells && HALF / reach(cells), tiled = ['hexagons', 'rings'].includes(kind(l));
    const grid = !tiled ? '' : cells ? paths('nx-tiles', cells, 'Z', k) : `<path class="nx-tiles" d="${GRID}"/>`;
    if (!l.figure) return grid && lay(grid);
    const on = DISTANCES.includes(lit) && ((issueOf(l) || {}).stack || {})[lit];
    const own = cells ? line(south(middle(cells)).map(p => p.map(v => v * k))) + 'Z' : OWN;
    return lay(grid + `<path class="nx-hex${on ? ' lit' : ''}"${on ? ` data-distance="${lit}"` : ''} d="${own}"/>`);
  };

  /* ---- the node's own shapes. A frame holds metres from the middle of the node's own cell, east then north: the cells'
     `outline`, the `polygons` and `lines`, and `half`, how far the square of ground it was cut to runs from that middle.
     One function for what each kind of sheet shows. ---- */
  const list = v => (Array.isArray(v) ? v : []);
  const south = points => list(points).map(p => [Number(p[0]), -Number(p[1])]).filter(p => p.every(Number.isFinite));
  const paths = (cls, lines, end, k) => `<path class="${cls}" d="${list(lines).map(points => {
    const at = south(points).map(([x, y]) => [x * k, y * k]);
    return at.length > 1 ? line(at) + end : '';
  }).join('')}"/>`;
  const SHAPES = {
    streams: (f, k) => paths('nx-lines', f.lines, '', k),
    hexagons: (f, k) => paths('nx-areas', f.polygons, 'Z', k),
    outlines: (f, k) => paths('nx-areas', f.polygons, 'Z', k) + paths('nx-lines', f.lines, '', k),     /* roads are lines */
    contours: (f, k) => paths('nx-lines', f.lines, '', k),
    rings: (f, k) => paths('nx-lines', f.lines, '', k),
  };
  /* The square's edges are the sheet's. A frame with no square holds the cells alone, drawn as large as the sheet takes. */
  const reach = outline => list(outline).flatMap(south).flat().reduce((m, v) => Math.max(m, Math.abs(v)), 0);
  const scaleOf = f => HALF / (f.half > 0 ? f.half : reach(f.outline));
  const BOX = `x="${-HALF}" y="${-HALF}" width="${2 * HALF}" height="${2 * HALF}"`;
  const trimmed = (inside, shape = '', many = false) => `<svg class="nx-window" ${BOX} viewBox="${-HALF} ${-HALF} ${2 * HALF} ${2 * HALF}"${shape ? ` data-shape="${esc(shape)}"` : ''}${many ? ' data-many' : ''}>${inside}</svg>`;
  const shapes = (frame, k) => {
    if (!reach(frame.outline)) return '';
    const scale = scaleOf(frame), inside = SHAPES[k](frame, scale);
    return inside && lay(trimmed(inside + paths('nx-cells', frame.outline, 'Z', scale), frame.shape, list(frame.outline).length > 1));
  };
  /* The satellite comes as pixels, and with them the reach of the square. The square's fill the sheet, with the cells'
     outline over them once another shape has brought it. The cells' own pixels have the box round that outline for edges,
     so they wait for it and are cut to it. */
  const pictured = ({ src, half }, own = '') => {     /* `own` sets one stack's cut apart from another's */
    const found = [...frames.values()].find(f => f && reach(f.outline));
    const image = (box, cut = '') => `<image href="${esc(src)}" ${box} preserveAspectRatio="none"${cut}/>`;
    if (half > 0) return lay(trimmed(image(BOX) + (found ? paths('nx-cells', found.outline, 'Z', HALF / half) : '')));
    if (!found) return '';
    const { outline } = found, scale = HALF / reach(outline), at = outline.flatMap(south).map(p => p.map(v => v * scale));
    const [x, y] = [0, 1].map(i => at.reduce(([a, b], p) => [Math.min(a, p[i]), Math.max(b, p[i])], [Infinity, -Infinity]));
    return lay(`<clipPath id="nx-own${own}">${paths('', outline, 'Z', scale)}</clipPath>`
      + image(`x="${x[0].toFixed(0)}" y="${y[0].toFixed(0)}" width="${(x[1] - x[0]).toFixed(0)}" height="${(y[1] - y[0]).toFixed(0)}"`, ` clip-path="url(#nx-own${own})"`)
      + paths('nx-cells', outline, 'Z', scale));
  };
  /* Asked once, from the node only: the square of ground the sheet covers. The node answers with the cells alone, and no
     `half`, where what it keeps does not reach that far; each shape says so for itself. An answer that does not come
     leaves the sheet plain, and a shape the node says it does not have is not asked for again. */
  function framed(href, pixels) {
    if (NX.recording() || !/^\/(?!\/)/.test(href)) return null;
    if (!frames.has(href) && lost.get(href) !== NX.data.layers) {
      const kept = frames, round = NX.data.layers;
      const show = () => {
        if (drawn) draw(drawn.el, drawn.layers, drawn.chosen, drawn.lit);
        NX.emit('sheets');     /* for a stack that is not Now's */
        NX.emit('frame');                                /* the Wall draws the same sheets */
      };
      let late = false;                                    /* it failed after a newer round had begun: that round asks for itself */
      kept.set(href, null);
      pending.set(href, kept);
      NX.get(href.slice(1) + '?sheet=1', pixels ? { as: 'picture' } : {})
        .then(got => {
          if (kept !== frames) return;                     /* the screen was locked while this was on its way */
          kept.set(href, pixels ? { src: URL.createObjectURL(got.pixels), half: got.half } : got);
          show();
        })
        .catch(e => { if (e.status !== 404) { kept.delete(href); if (kept === frames) { lost.set(href, round); late = round !== NX.data.layers; } } })
        .finally(() => { if (pending.get(href) === kept) pending.delete(href); if (late) show(); });   /* an older asking says nothing about the newer */
    }
    return frames.get(href);
  }

  const kind = l => { const k = (l.drawing || {}).kind; return KINDS.includes(k) ? k : 'hexagons'; };
  const onSheet = (l, lit, at) => {
    const href = l.figure && (l.drawing || {}).href, k = kind(l), frame = href && framed(href, k === 'picture');
    return (frame && (k === 'picture' ? pictured(frame, at) : shapes(frame, k))) || plain(l, lit);
  };
  const sheet = (attr, inside, k = '') => `<svg class="nx-sheet" viewBox="${-A} ${-B} ${2 * A} ${2 * B}" aria-hidden="true" focusable="false"${k ? ` data-kind="${k}"` : ''}>`
    + `<path class="nx-plate" ${attr} d="${SHEET}"/>${inside}<path class="nx-edge" d="${SHEET}"/></svg>`;
  /* The upright lines between a sheet and the one under it: the node's own place, and the two side corners. */
  const RISE = '<svg class="nx-rise" aria-hidden="true" focusable="false"><line class="nx-side" x1="0" y1="0" x2="0" y2="100%"/>'
    + '<line class="nx-plumb" x1="50%" y1="0" x2="50%" y2="100%"/><line class="nx-side" x1="100%" y1="0" x2="100%" y2="100%"/></svg>';
  const ARROW = '<svg class="nx-arrow" viewBox="-6 -6 12 12" aria-hidden="true" focusable="false"><path d="M-4 0H4M1 -3.5L4.5 0L1 3.5"/></svg>';
  const badge = m => `<svg class="nx-mk" data-m="${m}" viewBox="-5 -5 10 10" aria-hidden="true" focusable="false"><path d="${mark(4.2)}"/>`
    + (m === 'partial' ? '<path class="nx-half" d="M0 -4.2L-3.6 -2.1V2.1L0 4.2Z"/>' : '') + '</svg>';

  /* An ask waits, or somebody answered it: said on the key, answered in the opened layer. */
  const asking = l => {
    const issue = issueOf(l), events = (((NX.data.issues || {}).events || {}).open) || [];
    const said = (state, wide, narrow) => `<span class="nx-kask" data-ask="${state}">${badge(state)}<span class="nx-wide">${wide}</span><span class="nx-narrow">${narrow}</span></span>`;
    if (((issue || {}).asking || []).length || NX.asks(l.pack).some(a => a.rows.length)) return said('open', 'an ask is open', 'an ask');
    return issue && events.some(e => e.issue === l.issue && e.answer) ? said('answered', 'an ask, answered', 'answered') : '';
  };
  const word = l => (l.figure && l.figure.model ? 'model' : NX.silent() && l.state === 'live' ? 'last read' : WORDS[l.state] || l.state);
  const badged = w => (['live', 'model', 'partial'].includes(w) ? w : 'held');
  /* What the node says when its drawing has shapes for some of its cells only: the others are blank on the sheet. */
  const partly = l => {
    const said = say((frames.get((l.drawing || {}).href) || {}).partly);
    return said ? ` <span class="nx-kl nx-part">${esc(said)}</span>` : '';
  };
  /* The other distances of the layer's issue, by the names and at the decimals the node gives. */
  const others = l => {
    const issue = issueOf(l), body = NX.data.issues || {};
    if (!issue) return '';
    const name = d => say(Object.fromEntries(Object.entries(body.labels || {}).map(([tongue, words]) => [tongue, words[d]]))) || d;
    const said = DISTANCES.filter(d => d !== issue.headline && ((issue.stack || {})[d] || {}).value != null)
      .map(d => `${name(d)} ${num(issue.stack[d].value, issue.dp)}`);
    return said.length ? `<span class="nx-kd">${esc(said.join(' \u00b7 '))}</span> ` : '';
  };
  /* a very long figure is written smaller, so it stays on one line */
  const figure = f => { const n = num(f.value, f.dp); return `<span class="nx-kf"><b${String(n).length > 10 ? ' class="long"' : ''}>${esc(n)}</b> ${esc(f.unit)}</span>`; };
  function key(l, on) {
    const when = NX.readAt(l), w = word(l);
    return `<button type="button" class="nx-key" data-layer="${esc(l.key)}" aria-pressed="${on}">`
      + `<span class="nx-krow"><span class="nx-kn">${esc(caps(say(l.name)))}</span> <span class="nx-ks" data-state="${esc(l.state)}">${badge(badged(w))}${esc(caps(w))}</span></span> `
      + (l.figure ? `<span class="nx-krow"><span class="nx-kv">${figure(l.figure)} <span class="nx-kl">${esc(NX.labelOf(l))}</span></span> <span class="nx-kt"${NX.recent(l) ? ' data-now' : ''}>${esc(when)}</span></span> ${others(l)}${partly(l)}`
        : `<span class="nx-kl"><span class="nx-long">${esc(say(l.reason))}</span><span class="nx-short">no figures yet</span></span> `)
      + asking(l) + ARROW + '</button>';
  }
  const layer = (l, lit, chosen, at) => ({
    colour: l.colour, on: l.key === chosen, gone: !l.figure,
    inside: sheet(`data-layer="${esc(l.key)}"`, onSheet(l, l.key === chosen && lit, at) + (l.figure ? `<path class="nx-mid" d="${mark(3)}"/>` : ''), kind(l)) + key(l, l.key === chosen),
  });
  const rest = hidden => ({
    colour: '', on: false, gone: true,
    inside: sheet('data-more', '') + `<button type="button" class="nx-key" data-more aria-expanded="${open}"><span class="nx-kn">MORE</span> `
      + `<span class="nx-kl">${hidden.map(l => esc(say(l.name))).join(', ')}</span>${ARROW}</button>`,
  });

  /* Each lies over the ones below it, and the one above the open sheet leaves it room to lie whole. */
  const stacked = all => `<ol class="nx-lays">${all.map((r, i) => `<li class="nx-lay${r.on ? ' on' : ''}${r.gone ? ' gone' : ''}${(all[i + 1] || {}).on ? ' before' : ''}" `
    + `data-colour="${esc(r.colour)}" style="z-index:${all.length - i}">${r.inside}${i < all.length - 1 ? RISE : ''}</li>`).join('')}</ol>`;
  /* The same sheets for another page: the layers it names, none of them open. */
  const sheets = (layers, at) => stacked(layers.map(l => layer(l, null, null, at)));
  function draw(el, layers, chosen, lit) {
    const hidden = layers.filter(l => l.more), first = layers.filter(l => !l.more);
    if (chosen !== last && hidden.some(l => l.key === chosen)) open = true;
    last = chosen; drawn = { el, layers, chosen, lit };
    const all = first.map(l => layer(l, lit, chosen));
    if (hidden.length) all.push(rest(hidden));
    if (open) all.push(...hidden.map(l => layer(l, lit, chosen)));
    const held = el.contains(document.activeElement) ? document.activeElement.dataset : null;
    el.innerHTML = `${stacked(all)}<p class="nx-foot"><span>ONE GROUND, A SHEET FOR EACH READING</span> <span>PRESS A SHEET, OR ITS KEY, TO OPEN IT</span></p>`;
    if (held) {
      const again = [...el.querySelectorAll('button')].find(b => b.dataset.layer === held.layer && b.dataset.more === held.more);
      if (again) again.focus({ preventScroll: true });
    }
    if (wired !== el) { wired = el; el.addEventListener('click', press); }
  }
  function press(ev) {
    const hit = ev.target.closest('[data-layer], [data-more]');
    if (!hit) return;
    if ('more' in hit.dataset) { open = !open; draw(drawn.el, drawn.layers, drawn.chosen, drawn.lit); } else NX.emit('layer', hit.dataset.layer);
  }
  /* A screen that may see less than it did gives back the drawings it was sent. What is still open to it is asked again. */
  NX.on('data', () => {
    const now = NX.state.phase === 'refused' ? 0 : NX.state.viewOnly ? 1 : 2;
    if (now < may) { for (const f of frames.values()) if (f && f.src) URL.revokeObjectURL(f.src); frames = new Map(); }
    may = now;
  });

  /* One sheet's drawing from shapes already in hand, for a page that was sent them with its figures. Nothing is asked. */
  const cut = (l, cuts) => {
    frames = new Map(Object.entries(cuts || {}));
    const k = kind(l), f = l.figure && k !== 'picture' && frames.get((l.drawing || {}).shape);
    return sheet('', ((f && shapes(f, k)) || plain(l, '')) + (l.figure ? `<path class="nx-mid" d="${mark(3)}"/>` : ''), k);
  };
  /* whether a sheet's drawing is still on its way */
  const waits = l => !!l.figure && pending.has((l.drawing || {}).href);
  /* `face` is one sheet's drawing alone, for a screen that lays the sheets out its own way */
  return { draw, sheets, badge: w => badge(badged(w)), face: l => onSheet(l, ''), waits, cut };
})();
