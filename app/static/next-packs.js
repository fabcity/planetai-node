/* What the packs read, each under the name it gives itself: a full tile a reading. Data shows them all. Now only says how
   many there are, and borrows the last day, drawn small. */
const NXPacks = (() => {
  const { esc, say, num, when, caps } = NX;
  let names = null, naming = false;                         /* what the packs call themselves */
  const called = id => ((names || []).find(p => p.id === id) || {}).name || id;
  function learn() {
    if (names || naming || NX.recording()) return;
    naming = true;
    NX.get('packs').then(list => { names = Array.isArray(list) ? list : []; NX.emit('names'); }).catch(() => {}).finally(() => { naming = false; });
  }
  const turn = (cx, cy, r, deg) => { const a = deg * Math.PI / 180; return `${(cx + r * Math.sin(a)).toFixed(1)} ${(cy - r * Math.cos(a)).toFixed(1)}`; };
  const hexa = (x, y, r) => 'M' + [0, 1, 2, 3, 4, 5].map(i => turn(x, y, r, i * 60)).join('L') + 'Z';
  const stamp = how => (how ? `<span class="nx-stamp" data-p="${esc(how)}">${NXStack.badge(how)} ${esc(caps(NX.silent() && how === 'live' ? 'last read' : how))}</span>` : '');
  /* ---- a pack's reading, drawn: signs on the scale the node sent, a bearing, its own last day, or signs counted out ---- */
  const R = 8.5, finite = v => typeof v === 'number' && Number.isFinite(v);
  const svg = (cls, w, h, inner, said) => `<svg class="${cls}" viewBox="0 0 ${w} ${h}" ${said ? `role="img" aria-label="${esc(said)}"` : 'aria-hidden="true"'} focusable="false">${inner}</svg>`;
  /* the left part of a hexagon, for a sign that is only partly full */
  function part(cx, cy, f) {
    if (f >= 1) return hexa(cx, cy, R);
    const edge = cx + R * Math.sqrt(3) * (f - .5), pts = [0, 1, 2, 3, 4, 5].map(i => turn(cx, cy, R, i * 60).split(' ').map(Number)), out = [];
    pts.forEach((a, i) => {
      const b = pts[(i + 1) % 6];
      if (a[0] <= edge) out.push(a);
      if (a[0] <= edge !== b[0] <= edge) out.push([edge, a[1] + (b[1] - a[1]) * (edge - a[0]) / (b[0] - a[0])]);
    });
    return 'M' + out.map(q => `${q[0].toFixed(1)} ${q[1].toFixed(1)}`).join('L') + 'Z';
  }
  /* ten signs to a row. `n` signs' worth are filled, at least `slots` are drawn, and `at` is where the line falls */
  function signs(n, slots, at, hollow) {
    const size = Math.abs(n), total = Math.max(Math.ceil(size - 1e-9), slots, at == null ? 0 : Math.ceil(at), 1), rows = Math.ceil(total / 10);
    let inner = '';
    for (let i = 0; i < total; i++) {
      const x = 9 + (i % 10) * 17, y = 12 + Math.floor(i / 10) * 21, full = Math.max(0, Math.min(1, size - i));
      inner += `<path class="nx-slot${hollow === 'missing' ? ' none' : ''}" d="${hexa(x, y, R)}"/>`;
      if (!hollow && full > .02) inner += `<path class="nx-full" d="${part(x, y, full)}"/>`;
    }
    if (at != null && at >= 0) {
      const row = Math.max(0, Math.ceil(at / 10) - 1), in_row = at - row * 10, i = Math.min(9, Math.floor(in_row));
      const x = 9 - R * Math.sqrt(3) / 2 + i * 17 + (in_row - i) * R * Math.sqrt(3);
      inner += `<path class="nx-limit" d="M${x.toFixed(1)} ${row * 21 + 1}v22"/>`;
    }
    return svg('nx-signrow', 171, rows * 21 + 3, inner);
  }
  const compass = v => svg('nx-compass', 76, 82, `<path class="nx-track" d="${hexa(38, 48, 31)}"/><text x="38" y="11" text-anchor="middle">N</text>`
    + `<path class="nx-needle" d="M38 48L${turn(38, 48, 22, v)}"/><path class="nx-full" d="${hexa(...turn(38, 48, 22, v).split(' ').map(Number), 5.5)}"/><circle cx="38" cy="48" r="2.5"/>`);
  /* a number as it was declared, with its own decimals */
  const asSaid = x => {
    const [m, e] = String(x).split('e'), dp = (m.split('.')[1] || '').length - (+e || 0);
    return dp > 20 ? String(x) : num(x, Math.max(0, dp));     // past 20 decimals it stays as 1e-21
  };
  /* the reading's own last day: the line breaks where an hour is missing, and nothing is drawn across the gap */
  function day(r, name, tall) {
    /* the frame holds the day and the line */
    const lo = r.line == null ? r.low : Math.min(r.low, r.line), hi = r.line == null ? r.high : Math.max(r.high, r.line);
    const W = 168, H = tall ? 56 : 30, x = i => 4 + i * (W - 8) / Math.max(1, r.hours.length - 1), y = v => (hi > lo ? H - 5 - (v - lo) / (hi - lo) * (H - 10) : H / 2);
    let path = '', pen = false, end = 0;
    r.hours.forEach((v, i) => {
      if (v == null) { pen = false; return; }
      path += `${pen ? 'L' : 'M'}${x(i).toFixed(1)} ${y(v).toFixed(1)}${pen ? '' : 'h0'}`; pen = true; end = i;
    });
    const from = num(r.low, r.dp), to = num(r.high, r.dp), words = `last day: ${from === to ? `${from} throughout` : `${from} to ${to}`}`;
    return svg('nx-daystrip', W, H + 5, `<path class="nx-ticks" d="${r.hours.map((_, i) => `M${x(i).toFixed(1)} ${H + 1}v3`).join('')}"/>`
      + (r.line == null ? '' : `<path class="nx-limit" d="M2 ${y(r.line).toFixed(1)}H${W - 2}"/>`)
      + `<path class="nx-trace" d="${path}"/><path class="nx-full" d="${hexa(+x(end).toFixed(1), +y(r.hours[end]).toFixed(1), 3.6)}"/>`, `${name}, ${words}`)
      + small(esc(words + (tall && r.line != null ? `, line at ${asSaid(r.line)}` : '')));
  }
  const small = words => `<p class="nx-cap2">${words}</p>`;
  function drawn(r, name) {
    const v = r.value, line = finite(r.line) ? r.line : null, at = line == null ? '' : `, line at ${asSaid(line)}`;
    if (r.bearing) return compass(v);
    if (r.range) {
      const [lo, hi] = r.range, on = x => (x - lo) / (hi - lo) * 10;
      return signs(Math.max(0, Math.min(10, on(v))), 10, line == null || line < lo || line > hi ? null : on(line))
        + small(esc(`scale ${asSaid(lo)} to ${asSaid(hi)}${v > hi ? ', above it' : v < lo ? ', below it' : ''}${at}`))
        + (r.hours ? day(r, name, false) : '');
    }
    if (r.hours) return day(r, name, true);
    /* the node says what one sign stands for */
    const one = r.sign;
    if (!one) return '';
    const said = [v < 0 ? 'below zero' : '', one === 1 ? '' : `each sign is ${asSaid(one)}`, at.slice(2)].filter(Boolean).join(', ');
    return signs(v / one, 0, line == null ? null : line / one, v < 0) + (said ? small(esc(said)) : '');
  }
  const blank = m => `<article class="nx-pk none"><h4>${esc(say(m.label))}</h4>${signs(0, 0, null, 'missing')}<p class="nx-pkfoot">no reading yet</p></article>`;
  const figure = (text, unit) => `<p class="nx-pkfig"><b${text.length > 8 ? ' class="long"' : ''}>${esc(text)}</b>${unit ? ` <span>${esc(unit)}</span>` : ''}</p>`;
  function tile(r) {
    const name = say(r.label), old = r.status === 'history', words = !finite(r.value) && r.value != null && r.value !== '';
    if (!finite(r.value) && !words) return blank(r);
    /* a reading that is on time needs no date of its own: any other says when it was read */
    const read = r.at && r.status !== 'on_time' ? `${old ? 'last read' : 'read'} ${when(r.at)}` : '';
    const foot = esc(read) + (r.provenance === 'model' ? ` ${stamp('model')}` : '');
    const text = words ? String(say(r.value)) : num(r.value, r.dp);
    /* a figure or a unit too long for half a phone takes the whole row */
    const wide = `${text} ${r.unit || ''}`.split(' ').some(w => w.length > 12);
    return `<article class="nx-pk${old ? ' old' : ''}${wide ? ' wide' : ''}"><h4>${esc(name)}</h4>`
      + (words ? figure(text) : drawn(r, name) + figure(text, r.unit))
      + (foot ? `<p class="nx-pkfoot">${foot}</p>` : '') + '</article>';
  }
  const many = s => Math.max(1, (s.readouts || []).length + (s.missing || []).length);
  function feed(s) {
    const rows = s.readouts || [], missing = s.missing || [], total = s.expected || rows.length + missing.length;
    const tiles = rows.map(tile);
    for (const m of missing) tiles.splice(m.place ?? tiles.length, 0, blank(m));     // in the order the pack declares them
    return `<article class="nx-mod nx-feed" style="--n:${Math.min(many(s), 4)}"><h3 class="nx-mh"><span>${esc(say(s.title))}</span>`
      + (total > rows.length ? `<span class="nx-of">${rows.length} of ${total} readings</span>` : '') + '</h3>'
      + (rows.length || missing.length ? `<div class="nx-pks">${tiles.join('')}</div>` : '<p class="nx-none">No reading yet.</p>')
      + (s.note ? `<p class="nx-small">${esc(say(s.note))}</p>` : '') + '</article>';
  }
  /* what the packs watch, one group a pack, in the order the node serves them */
  function groups() {
    const out = new Map();
    for (const s of ((NX.data.issues || {}).sections || []).filter(x => x.stage === 'observe')) out.set(s.pack, [...(out.get(s.pack) || []), s]);
    return [...out].map(([id, feeds]) => ({ id, feeds, read: feeds.reduce((n, s) => n + (s.readouts || []).length, 0) }));
  }
  const tiles = () => groups().map(({ id, feeds }) => `<section class="nx-pack" style="--n:${Math.min(4, feeds.reduce((n, s) => n + many(s), 0))}">`
    + `<h3 class="nx-pack-h">${esc(called(id))}</h3><div class="nx-feeds">${feeds.map(feed).join('')}</div></section>`).join('');

  return { turn, hexa, stamp, day, called, learn, groups, tiles };
})();
