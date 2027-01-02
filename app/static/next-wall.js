/* The Wall: a screen that stays on. The sheets of the place land one after another, then the scenes the node put
   together follow, one at a time. /wall says what each scene shows. This file places it, keeps time and answers the
   keys, and works out no figure. A scene it has no drawing of its own for gets the general one. */
const NXWall = (() => {
  const { esc, say, num } = NX;
  const $ = s => document.querySelector(s);
  const TICK = 250, LAND = NXPile.BEAT / 2, HOLD = 6 * LAND, SCENE = 14000, IDLE = 3000, LOST = 36e5;
  const SWAP = NXPile.BEAT / 6, OVER = NXPile.BEAT / 3 + 250;   /* the tiles cover the screen, and the last of them has gone */
  const WORDS = { live: 'live', partial: 'partial', model: 'model', cached: 'cached', example: 'made-up example', absent: 'not read' };
  const HOME = { room: 'house', yard: 'street', ring: 'around it', region: 'region' };
  const SHARED = { room: 'indoors', yard: 'outdoors', ring: 'around it', region: 'region' };

  let on = false, scenes = [], at = 0, elapsed = 0, paused = false, idle = 0, beat = 0, seen = '', version = 0;
  let good = 0, failed = false, asking = null, asked = 0, faces = new Map(), covering = [], plan = null, planning = null;
  let reader = null;            /* the token the scenes were read with */

  /* one still picture, changed by key: for a screen that asks for less motion, and for one too old to move well */
  const old = () => !(window.CSS && CSS.supports && CSS.supports('clip-path', 'inset(50%)') && window.Path2D);
  const still = () => old() || NXPile.still();
  const tall = () => innerHeight > innerWidth * 1.05;
  const layers = () => ((NX.data.layers || {}).layers) || [];
  const layerOf = key => layers().find(l => l.key === key);
  let told = null;     /* the token the node's figures were read with: they are nobody else's */
  const issueOf = l => (l && told === bearer() && (((NX.data.issues || {}).issues) || {})[l.issue]) || null;
  const community = () => (NX.data.layers || {}).kind === 'community';
  const colourOf = hue => String(hue || '').replace('--d-', '');     // the node's hue; the sheet of styles gives it a colour

  /* Before the node has sent the scenes there is still the place: its sheets. */
  const list = () => (scenes.length ? scenes : layers().length
    ? [{ k: 'sheets', hue: '--d-ground', title: { en: 'The sheets' }, figure: { value: layers().length, unit: '' }, says: { en: 'The layers of this place.' }, word: '', src: {}, layers: layers().map(l => ({ key: l.key, figure: l.figure, state: l.state, at: (l.time || {}).at, when: (l.time || {}).word })) }]
    : []);
  const now = () => list()[at] || list()[0];
  const sheetCount = s => (s.layers || []).length;
  const length = s => (s.k === 'sheets' ? sheetCount(s) * LAND + HOLD : SCENE);
  const landed = s => (still() ? sheetCount(s) : Math.min(sheetCount(s), 1 + Math.floor(elapsed / LAND)));

  /* ---- drawing ---- */
  const hex = (x, y, r, cls, extra = '') => `<path class="${cls}"${extra} d="M${[0, 1, 2, 3, 4, 5].map(i => `${(x + r * Math.sin(i * Math.PI / 3)).toFixed(1)} ${(y - r * Math.cos(i * Math.PI / 3)).toFixed(1)}`).join('L')}Z"/>`;
  const svg = (box, inside, label, where = 'xMidYMid') => `<svg class="nx-wsvg" viewBox="${box}" preserveAspectRatio="${where} meet" role="img" aria-label="${esc(label)}">${inside}</svg>`;
  const words = (x, y, cls, text) => `<text class="${cls}" x="${x}" y="${y}">${esc(text)}</text>`;

  /* n places in a honeycomb, the nearest to the middle first */
  function comb(n) {
    let rings = 0;
    while (1 + 3 * rings * (rings + 1) < n) rings++;
    const all = [];
    for (let q = -rings; q <= rings; q++) for (let r = -rings; r <= rings; r++) if (Math.abs(q + r) <= rings) all.push([Math.sqrt(3) * (q + r / 2), 1.5 * r]);
    const far = p => p[0] * p[0] + p[1] * p[1];
    return all.sort((a, b) => far(a) - far(b) || Math.atan2(a[1], a[0]) - Math.atan2(b[1], b[0])).slice(0, n);
  }
  /* so many of them filled, and the rest empty up to `slots` */
  function cluster(filled, slots, cls, label) {
    const places = comb(Math.max(slots, 1)), r = 10;
    const inside = places.map(([x, y], i) => (i < filled
      ? hex(x * r, y * r, r * .9, cls) + (places.length <= 40 ? [.72, .54, .36].map(d => hex(x * r, y * r, r * d, 'nx-wfine')).join('') + hex(x * r, y * r, r * .14, 'nx-wplain')
        : places.length < 100 ? hex(x * r, y * r, r * .55, 'nx-wfine') : '')
      : hex(x * r, y * r, r * .82, 'nx-wslot'))).join('');
    const wide = Math.max(...places.map(p => Math.abs(p[0]))) * r + r, high = Math.max(...places.map(p => Math.abs(p[1]))) * r + r;
    return svg(`${-wide - 4} ${-high - 4} ${2 * wide + 8} ${2 * high + 8}`, inside, label);
  }

  /* the scene and the reading come in two answers: they go together when the scene's figure is one of the reading's, rounded as the node rounds it */
  const holds = (issue, value) => typeof value === 'number' && Object.values(issue.stack || {})
    .some(d => d && d.value != null && Math.abs(d.value - value) <= .5 / 10 ** (issue.dp ?? 1) + 1e-9);

  /* one inside the other, a hexagon for each distance the node has a figure for */
  function nested(issue, label) {
    const stack = issue.stack || {}, got = ['region', 'ring', 'yard', 'room'].filter(d => (stack[d] || {}).value != null), words_ = community() ? SHARED : HOME;
    if (!got.length) return '';
    let inside = '';
    got.forEach((d, i) => {
      const r = 250 - i * (190 / Math.max(got.length - 1, 1));
      for (let j = 0; j < 4; j++) inside += hex(0, 0, r - j * 9, j ? 'nx-wfine' : 'nx-wfill');
      inside += words(0, i === got.length - 1 ? 8 : -r + 46, 'nx-wlabel', `${words_[d]} ${num(stack[d].value, issue.dp)}${issue.unit || ''}`);
    });
    return svg('-260 -270 520 540', inside, label);
  }

  /* ---- the drawings made from a scene's own figures: every one is the node's figures, placed and nothing more ---- */
  const unitOf = d => (d.unit === '°C' || d.unit === '°' ? '°' : d.unit || '');
  const under = (x, y, cls, text, extra = '') => `<text class="${cls}" x="${x.toFixed(0)}" y="${y.toFixed(0)}"${extra}>${esc(text)}</text>`;
  const where = p => say(p.label).replace(/^the /i, '');

  /* a curve through the hours, level at each of them, broken where an hour was not read */
  function runs(values, x, y) {
    const out = [[]];
    values.forEach((v, i) => { if (v == null) out.push([]); else out[out.length - 1].push([x(i), y(v)]); });
    return out.filter(run => run.length > 1);
  }
  const curve = run => run.map(([x, y], i) => {
    if (!i) return `M${x.toFixed(1)} ${y.toFixed(1)}`;
    const [px, py] = run[i - 1], mid = ((px + x) / 2).toFixed(1);
    return `C${mid} ${py.toFixed(1)} ${mid} ${y.toFixed(1)} ${x.toFixed(1)} ${y.toFixed(1)}`;
  }).join('');
  const window_ = (x, y, w, h, inside) => (w > 0 && h > 0 ? `<svg x="${x}" y="${y.toFixed(1)}" width="${w}" height="${h.toFixed(1)}" viewBox="${x} ${y.toFixed(1)} ${w} ${h.toFixed(1)}">${inside}</svg>` : '');

  /* the words of the line, where the fewest hours go over it, and in two short lines on an upright screen */
  function own(x0, x1, x, over, n, line) {
    const words = tall() ? ['this place\u2019s', 'own line'] : ['this place\u2019s own line'], wide = tall() ? 135 : 250;
    let best = x0 + 8, least = Infinity;
    for (let at_ = x0 + 8; at_ + wide <= x1; at_ += 10) {
      let hit = 0;
      for (let i = 0; i < n; i++) if (over(i) && x(i) > at_ - 20 && x(i) < at_ + wide + 20) hit++;
      if (hit < least) { least = hit; best = at_; }
    }
    return words.map((w, i) => under(best, line - 12 - 24 * (words.length - 1 - i), 'nx-wovert', w)).join('');
  }

  /* the last day: the first place as hills with a line for each degree, the other as one line, this place's line across */
  function hills(d, label) {
    const all = d.places.flatMap(p => p.values).filter(v => v != null).concat(d.line == null ? [] : [d.line]);
    if (!all.length) return '';
    const lo = Math.floor(Math.min(...all)) - 3, hi = Math.max(...all) + 1.1, x0 = 70, x1 = tall() ? 440 : 740, y0 = tall() ? 500 : 440, y1 = 24,   // a narrower box on an upright screen, so its words stay readable
       n = d.hours.length, u = unitOf(d);
    const each = (y0 - y1) / (hi - lo), x = i => x0 + (x1 - x0) * i / Math.max(n - 1, 1), y = v => y0 - (v - lo) * each;
    const line = d.line == null ? y1 : y(d.line), parts = Math.max(1, Math.min(4, Math.round(each / 9)));
    let inside = '';
    for (let v = Math.ceil(lo / 2) * 2; v <= hi; v += 2) if (d.line == null || Math.abs(v - d.line) * each > 30) inside += under(x0 - 12, y(v) + 9, 'nx-waxis', `${v}${u}`);
    d.places.forEach((p, k) => {
      const set = runs(p.values, x, y);
      set.forEach(run => {
        const top = curve(run), area = `${top}L${run[run.length - 1][0].toFixed(1)} ${y0}L${run[0][0].toFixed(1)} ${y0}Z`;
        if (!k) {
          let bands = `<path class="nx-warea" d="${area}"/>`;
          for (let j = 1; j <= (hi - lo) * parts; j++) bands += `<path class="nx-wrow${j % parts ? ' thin' : ''}" d="${top}" transform="translate(0 ${(j * each / parts).toFixed(1)})"/>`;
          const low = `${bands}<path class="nx-wtopline" d="${top}"/>`;
          inside += window_(x0, line, x1 - x0, y0 - line, low)
            + window_(x0, y1 - 20, x1 - x0, line - y1 + 20, `<g class="past">${low}</g>`);
        } else inside += `<path class="nx-wstreet" d="${top}"/>` + window_(x0, y1 - 20, x1 - x0, line - y1 + 20, `<path class="nx-warea past" d="${area}"/><path class="nx-wstreet past" d="${top}"/>`);
      });
    });
    if (d.line != null) inside += `<path class="nx-wown" d="M${x0 - 6} ${line.toFixed(1)}H${x1}"/>` + under(x0 - 12, line + 9, 'nx-waxis over', `${num(d.line)}${u}`)  + own(x0, x1, x, i => d.places.some(p => p.values[i] > d.line), n, line);
    d.hours.forEach((h, i) => { if (i % 6 === 0 && x1 - x(i) > 100) inside += under(x(i), y0 + 38, 'nx-waxis mid', `${String(h).padStart(2, '0')}:00`); });
    inside += under(x1, y0 + 38, 'nx-waxis now', 'now');
    const newest = p => p.values.filter(v => v != null).slice(-1)[0];
    const ends = d.places.map((p, k) => ({ p, k, v: newest(p) })).filter(e => e.v != null);
    ends.sort((a, b) => b.v - a.v);   // the higher label is placed first, so the two never overlap
    let last = -100;
    ends.forEach(e => {
      const at_ = Math.max(y(e.v), last + 34);
      last = at_;
      inside += hex(x1 + 18, at_, 10, e.k ? 'nx-wring' : 'nx-wfill') + `<text class="nx-wend" x="${x1 + 36}" y="${(at_ + 8).toFixed(0)}">${esc(`${num(e.v, 0)}${u}`)} <tspan>${esc(where(e.p))}</tspan></text>`;
    });
    return svg(`0 0 ${x1 + 250} ${y0 + 50}`, inside, label);
  }

  /* tomorrow: a hexagon for each hour round a ring, the street outside and the house inside */
  function rings(d, label) {
    const out = d.places.slice().reverse(), size = [[282, 35, 'nx-wnum'], [202, 27, 'nx-wnum small']];
    let inside = '';
    out.forEach((p, k) => {
      const [far, r, cls] = size[k] || size[1];
      p.values.forEach((v, h) => {
        const a = h * Math.PI / 12, x = far * Math.sin(a), y = -far * Math.cos(a);
        if (v == null) { inside += hex(x, y, r, 'nx-wslot'); return; }
        inside += hex(x, y, r, d.line != null && v > d.line ? 'nx-wred' : 'nx-wfill') + under(x, y + (k ? 6 : 8), cls, num(v, 0));
      });
    });
    const mid = out.length > 1 ? 130 : 228;
    [[0, -mid, '00:00'], [mid, 0, '06:00'], [0, mid, '12:00'], [-mid, 0, '18:00']].forEach(([x, y, text]) => { inside += under(x, y + 7, 'nx-waxis mid', text); });
    inside += under(0, -4, 'nx-wlabel', 'tomorrow') + under(0, 26, 'nx-wsmall', NX.day(d.date));
    return svg('-322 -322 644 644', inside, label);
  }

  /* the hours past the line: a cluster for each place, a hexagon for each hour, the ones past it lit */
  function week(d, label) {
    const most = Math.max(...d.places.map(p => p.over.length)), at_ = comb(most), r = 10, u = unitOf(d);
    const wide = Math.max(...at_.map(p => Math.abs(p[0]))) * r + r, high = Math.max(...at_.map(p => Math.abs(p[1]))) * r + r, step = 2 * wide + 16;
    let inside = '';
    d.places.forEach((p, k) => {
      const cx = k * step;
      at_.slice(0, p.over.length).forEach(([x, y], i) => {
        const cls = i < p.n ? 'nx-wred' : i < p.of ? 'nx-wempty' : 'nx-wslot';
        inside += hex(cx + x * r, y * r, r * .86, cls) + (i < p.n ? hex(cx + x * r, y * r, r * .5, 'nx-wfine red') : '');
      });
      inside += under(cx, high + 74, 'nx-wcount', num(p.n)) + under(cx, high + 104, 'nx-wsmall big', `${p.n === 1 ? 'hour' : 'hours'} past ${num(d.line)}${u}, ${say(p.label)}`);
    });
    const mid = (d.places.length - 1) * step / 2;
    inside += under(mid, high + 138, 'nx-wsmall', `a hexagon is one of the last ${most} hours`);
    const half = Math.max(mid + wide, 190);
    return svg(`${(mid - half - 8).toFixed(0)} ${(-high - 8).toFixed(0)} ${(2 * half + 16).toFixed(0)} ${(2 * high + 160).toFixed(0)}`, inside, label);
  }

  /* fine dust: a cluster for each distance, full at the line */
  function dust(d, label) {
    const hexes = p => Math.round(p.value);   // one hexagon to a unit
    const one = (p, cx, cy, r) => {
      const v = hexes(p), line = d.line == null ? v : Math.round(d.line), at_ = comb(Math.max(v, line, 1));
      const high = Math.max(...at_.map(c => Math.abs(c[1]))) * r + r;
      return at_.map(([x, y], i) => {
        const px = cx + x * r, py = cy + y * r;
        if (i >= v) return hex(px, py, r * .84, 'nx-wslot');
        return hex(px, py, r * .9, i < line ? 'nx-wfill' : 'nx-wred') + [.66, .42].map(q => hex(px, py, r * q, 'nx-wfine')).join('') + hex(px, py, r * .13, 'nx-wplain');
      }).join('') + under(cx, cy + high + 34, 'nx-wlabel', `${where(p)} ${num(v)}`) + (p.word ? under(cx, cy + high + 60, 'nx-wsmall', WORDS[p.word] || p.word) : '');
    };
    const [first, ...rest] = d.places, fit = (p, room) => {
      const v = hexes(p), at_ = comb(Math.max(v, Math.round(d.line || 0), 1));
      return room / (Math.max(...at_.map(c => Math.max(Math.abs(c[0]), Math.abs(c[1])))) * 2 + 2);
    };
    let inside = one(first, rest.length ? 200 : 330, 200, fit(first, 320));
    rest.forEach((p, i) => { inside += one(p, 545, rest.length === 1 ? 200 : 100 + i * 245, fit(p, rest.length === 1 ? 230 : 130)); });
    if (d.line != null) inside += under(330, 500, 'nx-wsmall', `a cluster is full at ${num(d.line)}, the line for this air`);
    return svg('0 -10 660 525', inside, label);
  }

  /* a few further figures, each in its own hexagon with what it is under it */
  function lines(text, most) {
    const out = [''];
    String(text).split(' ').forEach(w => {
      const next = out[out.length - 1] ? `${out[out.length - 1]} ${w}` : w;
      if (next.length > most && out[out.length - 1]) out.push(w); else out[out.length - 1] = next;
    });
    return out.length > 3 ? [out[0], out[1], `${out[2]} \u2026`] : out;
  }
  function figureIn(part, x, y, r) {
    const f = part.figure, v = typeof f.value === 'number' ? num(f.value, null) : f.value, u = f.unit;
    const size = Math.min(r * .62, r * 2.5 / Math.max(String(v).length, 1));
    return [0, 9, 18].map((in_, j) => hex(x, y, r - in_, j ? 'nx-wfine' : 'nx-wfill')).join('')
      + under(x, y - r * .06, 'nx-wbig', v, ` font-size="${size.toFixed(0)}"`) + (u ? under(x, y + r * .2, 'nx-wsmall big', u) : '')
      + lines(say(part.label), 18).map((t, i) => under(x, y + r * .42 + i * 19, 'nx-wsmall', t)).join('');
  }
  const SPOTS = { 1: [[0, 0]], 2: [[-150, -60], [150, 60]], 3: [[-168, -100], [168, -100], [0, 172]], 4: [[-155, -175], [155, -145], [-155, 165], [155, 195]] };
  function parts(d, label) {
    const got = d.parts.slice(0, 4), r = got.length === 1 ? 250 : 165;
    const inside = got.map((p, i) => { const [x, y] = SPOTS[got.length][i]; return figureIn(p, x, y, r); }).join('');
    return svg('-362 -368 724 736', inside, label);
  }

  /* the side something comes from: eight ways round, that one filled */
  const WAYS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  function rose(d, label) {
    let inside = hex(0, 0, 44, 'nx-wplain');
    WAYS.forEach((way, i) => {
      const a = i * Math.PI / 4, x = 150 * Math.sin(a), y = -150 * Math.cos(a), here = i === d.sector;
      inside += hex(x, y, 46, here ? 'nx-wfill' : 'nx-wslot') + (here ? hex(x, y, 34, 'nx-wfine') + hex(x, y, 22, 'nx-wfine') : '') + under(x, y + 7, here ? 'nx-wlabel' : 'nx-waxis mid', way);
    });
    d.parts.slice(0, 3).forEach((p, i) => {
      const f = p.figure;
      inside += under(330, -110 + i * 120, 'nx-wcount plain', `${typeof f.value === 'number' ? num(f.value, null) : f.value} ${f.unit === '\u00b0C' ? '\u00b0' : f.unit}`)
        + lines(say(p.label), 24).map((t, j) => under(330, -76 + i * 120 + j * 22, 'nx-wsmall', t)).join('');
    });
    return svg('-205 -215 830 430', inside, label);
  }

  /* one hexagon a station, red over the line, the official one ringed */
  function dots(d, label) {
    const at_ = comb(d.dots.length), r = d.dots.length > 36 ? 34 : 52;
    const wide = Math.max(...at_.map(p => Math.abs(p[0]))) * r + r, high = Math.max(...at_.map(p => Math.abs(p[1]))) * r + r;
    let inside = at_.map(([x, y], i) => {
      const s = d.dots[i], px = x * r, py = y * r;
      return hex(px, py, r * .9, s.over ? 'nx-wred' : 'nx-wfill') + hex(px, py, r * .68, 'nx-wfine') + (s.ringed ? hex(px, py, r * 1.02, 'nx-wmine') : '') + under(px, py + 9, 'nx-wnum', num(s.value, 0));
    }).join('');
    inside += under(0, high + 34, 'nx-wsmall', `a hexagon is a station${d.line == null ? '' : `, red is over ${num(d.line)}`}`);
    const half = Math.max(wide, 200);
    return svg(`${-half - 8} ${-high - 8} ${2 * half + 16} ${2 * high + 56}`, inside, label);
  }

  const SHAPES = new Map(Object.entries({ hours: hills, rings, week, fill: dust, parts, rose, dots }));

  /* ---- the kilometre, cell by cell, as /place/kilometre holds it ---- */
  const cellsOf = () => (!NX.state.viewOnly && (plan || {}).list) || [];
  function around_(label) {
    const all = cellsOf().flatMap(row => row.outline);
    const far = Math.max(...all.map(p => Math.max(Math.abs(p[0]), Math.abs(p[1])))) + 20, mine = far / 13;
    const inside = cellsOf().map(row => `<path class="nx-wcell" data-kind="${esc(row.kind.key)}" d="M${row.outline.map(p => `${Math.round(p[0])} ${Math.round(-p[1])}`).join('L')}Z"/>`).join('')
      + hex(0, 0, mine, 'nx-whouse') + under(0, mine * .2, 'nx-whome', community() ? 'here' : 'house', ` font-size="${(mine * .58).toFixed(0)}"`);
    return svg(`${-far} ${-far} ${2 * far} ${2 * far}`, inside, label);
  }
  function fetchPlan() {
    if (NX.state.viewOnly || planning) return;
    const by = bearer();
    planning = NX.get('place/kilometre').then(got => { if (by === bearer()) { plan = got; version++; render(); } }, () => { if (by === bearer()) plan = null; });
  }

  /* what stands beside the sentence in place of a figure */
  function keys(scene) {
    const d = scene.data || {}, row = (cls, text, extra = '') => `<li><svg class="nx-wswatch" viewBox="-10 -11 20 22" aria-hidden="true">${hex(0, 0, 9, cls, extra)}</svg>${text}</li>`;
    if (scene.k === 'kilometre' && cellsOf().length) {
      return (plan.kinds || []).map(k => row('nx-wcell', `<b>${esc(num(k.n))}</b> ${esc(say(k))}`, ` data-kind="${esc(k.key)}"`)).join('');
    }
    if (d.shape === 'rings') {
      const out = d.places.slice().reverse();
      return out.map((p, i) => row('nx-wfill', esc(out.length > 1 ? `${i ? 'inner' : 'outer'} ring, ${say(p.label)}` : say(p.label)))).join('')
        + (d.line == null ? '' : row('nx-wred', esc(`red is past ${num(d.line)}${unitOf(d)}`)));
    }
    if (d.shape === 'hours') return d.places.map((p, i) => row(i ? 'nx-wring' : 'nx-wfill', esc(say(p.label)))).join('');
    return '';
  }

  /* one sheet, from the node's own shapes. A screen with no token has a plain hexagon instead, and the wind, which says
     nothing of where the node is. */
  const LAID = 'matrix(.7071 .2687 -.7071 .2687 0 0)';
  function face(l) {
    if (!l) return '';
    if (NX.state.viewOnly) return (l.figure && NXStack.wind(l)) || `<g transform="${LAID}">${hex(0, 0, 62, 'nx-wplain')}</g>`;
    if (!faces.has(l.key)) faces.set(l.key, NXStack.face(l).replace(/nx-own/g, 'nx-wown'));
    return faces.get(l.key);
  }
  /* as thick as a card: the side to the left takes more light than the one to the right. A wide screen looks from higher up. */
  const SHEET = 'M0 -66.5L175 0L0 66.5L-175 0Z', UP = 1.37, THICK = 8;
  const plate = (l, cls, up = 1, is = '') => `<g class="nx-wsheet${cls}" data-colour="${esc((l || {}).colour || 'ground')}"${is ? ` data-is="${is}"` : ''}><g${up === 1 ? '' : ` transform="scale(1 ${up})"`}>`
    + `<path class="nx-wside" d="M-175 0L0 66.5V${66.5 + THICK}L-175 ${THICK}Z"/><path class="nx-wside far" d="M0 66.5L175 0V${THICK}L0 ${66.5 + THICK}Z"/>`
    + `<path class="nx-plate" d="${SHEET}"/>${face(l)}<path class="nx-edge" d="${SHEET}"/><g transform="${LAID}">${hex(0, 0, 11, 'nx-wmark')}</g></g></g>`;
  const figureOf = f => (f && f.value != null ? `${num(f.value, f.dp)}${f.unit ? ` ${f.unit}` : ''}` : '');

  /* how a sheet was read. A figure that a model gave says so, as its key does on Now */
  const readAs = s => (s.figure && s.figure.model ? 'model' : s.state);

  /* the sheets land from the ground up, each with its name and figure beside it; the last to land is the one in hand */
  const inHand = scene => (scene.layers || [])[sheetCount(scene) - landed(scene)];
  const saidOf = s => { const is = readAs(s), f = figureOf(s.figure); return { figure: f, label: f ? say(s.figure.label) : '', state: WORDS[is] || is || '', when: f ? say(s.when) : '' }; };
  /* upright, the one in hand also says what its figure is and its day, and its name stands a line higher for it */
  function upright(name, { figure, label, state, when }, top) {
    const line = (y, t, k) => `<tspan x="188" y="${y}"${k ? ` class="${k}"` : ''}>${esc(t)}</tspan>`, of = top ? label : '', word = [state, top ? when : ''].filter(Boolean).join(', ');
    return `<path class="nx-wlead" d="M175 0L184 0"/><text class="nx-wname${top ? ' top' : ''}">${line(of ? -28 : -2, name, 'nx-wn')}${of ? line(-2, of, 'nx-wst') : ''}`
      + (figure ? `${line(24, figure)}<tspan class="nx-wst" dx="9">${esc(word)}</tspan>` : line(24, word, 'nx-wst')) + '</text>';
  }
  function pile(scene) {
    const all = scene.layers || [], n = all.length, high = tall(), k = landed(scene), step = 66;
    const dx = Math.min(90, 480 / Math.max(1, n - 1)), W = 965, H = 410, low = H - 66.5 * UP - THICK * UP - 26, dy = Math.min(dx * .42, (low - 66.5 * UP - 3) / Math.max(1, n - 1));
    const spot = i => (high ? [0, i * step] : [177 + (n - 1 - i) * dx, low - (n - 1 - i) * dy]);
    /* room for the longest line any of them will say, so the drawing keeps its size as they land */
    const wide = high ? Math.max(300, ...all.map(saidOf).map(t => Math.ceil(Math.max(t.label.length * 10, t.figure.length * 13.3 + (t.state.length + t.when.length) * 10 + 30)))) : 0;
    let sheets = '', names = '';
    for (let i = n - 1; i >= n - k; i--) {
      const s = all[i], l = layerOf(s.key) || { key: s.key, name: s.key }, [x, y] = spot(i), top = i === n - k;
      const name = say(l.name), figure = figureOf(s.figure), is = readAs(s), state = WORDS[is] || is || '', at_ = `transform="translate(${x.toFixed(1)} ${y.toFixed(1)})" data-colour="${esc(l.colour || 'ground')}"`;
      const by = 66.5 * UP + THICK * UP + 11;
      sheets += `<g ${at_}>${plate(l, top ? ` top${k < n ? ' landing' : ''}` : '', high ? 1 : UP, NXStack.read(is))}</g>`;
      names += `<g ${at_}>` + (high
        ? upright(name, saidOf(s), top)
        : `${hex(12, by, 4.4, 'nx-wdot')}<text class="nx-wname${top ? ' top' : ''}" x="22" y="${(by + 5).toFixed(1)}"><tspan class="nx-wn">${esc(name)}</tspan> <tspan dx="4">${esc(figure)}</tspan> <tspan class="nx-wst" dx="4">${esc(state)}</tspan></text>`) + '</g>';
    }
    const box = high ? `-185 -80 ${185 + 188 + wide} ${(n - 1) * step + 170}` : `0 0 ${W} ${H}`;
    return svg(box, sheets + names, say(scene.says), high ? 'xMidYMid' : 'xMaxYMax');
  }
  /* its figure, large enough to read from across the room */
  function hand(scene) {
    const s = inHand(scene);
    if (!s || tall()) return '';
    const l = layerOf(s.key) || { name: s.key }, f = s.figure || {}, is = readAs(s), has = f.value != null, text = has ? num(f.value, f.dp) : '';
    const label = has ? [f.unit, say(f.label)].filter(Boolean).join(' ') : '', state = WORDS[is] || is || '', when = say(s.when);
    return `<div class="nx-whand" data-colour="${esc(l.colour || 'ground')}"><p class="nx-whname">${esc(say(l.name))}</p>`
      + (has ? `<p class="nx-whfig"${text.length > 3 ? ' data-long="1"' : ''}>${esc(text)}</p><p class="nx-whunit">${esc(label)}</p>` : '')
      + `<p class="nx-whword">${esc([state, has ? when : ''].filter(Boolean).join(', '))}</p></div>`;
  }

  /* for a scene with nothing more exact: the figures of its layers, or a quiet ground of hexagons */
  function general(scene) {
    const got = (scene.layers || []).filter(s => figureOf(s.figure)).slice(0, 7);
    const rings = (x, y, r) => [0, 9, 18, 27].map((d, j) => hex(x, y, r * .93 - d, j ? 'nx-wfine' : 'nx-wfill')).join('');
    const places = comb(Math.max(got.length, 7)), r = 100;
    const inside = places.map(([x, y], i) => {
      const s = got[i];
      if (!s) return !i && !got.length ? rings(0, 0, r) : hex(x * r, y * r, r * .93, 'nx-wslot');
      const l = layerOf(s.key);
      return `<g data-colour="${esc((l || {}).colour || 'ground')}">${rings(x * r, y * r, r)}`
        + words((x * r).toFixed(0), (y * r - 4).toFixed(0), 'nx-wlabel', figureOf(s.figure)) + words((x * r).toFixed(0), (y * r + 24).toFixed(0), 'nx-wsmall', say((l || {}).name)) + '</g>';
    }).join('');
    return svg('-280 -270 560 540', inside, say(scene.says));
  }

  /* the drawing a scene's own figures make, or the one of the kilometre; else the older ways, else the general one */
  const made = scene => (scene.k === 'kilometre' && cellsOf().length ? around_ : SHAPES.has((scene.data || {}).shape) ? l => SHAPES.get(scene.data.shape)(scene.data, l) : null);
  function drawing(scene) {
    if (scene.k === 'sheets') return pile(scene);
    const first = (scene.layers || []).map(s => layerOf(s.key)).find(Boolean), issue = scene.stood || issueOf(first), f = scene.figure || {}, label = say(scene.says);
    const count = typeof f.value === 'number' ? Math.round(f.value) : null;
    let art = made(scene) ? made(scene)(label) : '';
    if (!art && issue && scene.k === 'feels' && holds(issue, f.value)) art = nested(issue, label);
    if (!art && count !== null && count >= 0) {
      if (f.unit === 'h' && count <= 400) art = cluster(count, count, scene.k === 'day' ? 'nx-wfill' : 'nx-wred', label);
      else if (f.unit === '%' && count <= 100) art = cluster(count, 100, 'nx-wfill', label);
    }
    if (!art && first && (first.drawing || {}).href && !NX.state.viewOnly && face(first)) art = svg('-185 -76 370 152', plate(first, ''), label);
    return art || general(scene);
  }

  /* what the node is asking now, if it is asking */
  function ask() {
    const events = (NX.data.issues || {}).events || {}, e = (events.open || [])[0];
    if (!e || !e.action) return '';
    return `<div class="nx-wask"><svg class="nx-wbeat" viewBox="-10 -12 20 24" aria-hidden="true">${hex(0, 0, 10, '')}</svg><div><p>${esc(say(e.action.text))}</p>`
      + `<p class="nx-wsince">The node is asking this now, since ${esc(NX.when(e.opened_at))}${e.answer ? '. It has an answer' : ''}</p></div></div>`;
  }

  const lost = () => failed && good && Date.now() - good >= LOST;
  function head() {
    const h = NX.data.health || {}, as_of = (NX.data.layers || {}).as_of;
    return `<header class="nx-wtop"><p><strong>${esc(h.node)}</strong> <span>${esc(h.city)}</span></p>`
      + (as_of ? `<p class="nx-wread">read at <b>${esc(NX.time(as_of))}</b> on <b>${esc(NX.day(as_of))}</b></p>` : '') + '</header>'
      + (lost() ? `<p class="nx-wlost">The node has not answered since ${esc(NX.time(new Date(good).toISOString()))}. These are its figures from then.</p>` : '');
  }

  function body(scene, list_) {
    const f = scene.figure || {}, sheets = scene.k === 'sheets', textual = typeof f.value === 'string';
    const figure = sheets ? `${num(f.value)} sheets` : num(f.value, null);
    const long = !textual && figure.length > 3 ? ' data-long="1"' : '';
    /* a drawing that already carries every figure of its scene takes the place of the big one */
    const told = ['hours', 'rings', 'week'].includes((scene.data || {}).shape) || (scene.k === 'kilometre' && cellsOf().length > 0);
    const big = sheets || told ? '' : `<p class="nx-wfig${textual ? ' text' : ''}"${long}>${esc(textual ? f.value : figure)}${f.unit === '°' || f.unit === '%' ? `<span>${esc(f.unit)}</span>` : ''}</p>`
      + `<p class="nx-wunit">${esc([f.unit === '°' || f.unit === '%' ? '' : f.unit === 'h' ? 'hours' : f.unit, say(scene.title)].filter(Boolean).join(' \u00b7 '))}</p>`;
    const dated = scene.at ? NX.day(scene.at) : '';
    const word = WORDS[scene.word] || scene.word, keyed = keys(scene);
    const text = `<div class="nx-wwords">${big}<p class="nx-wsay${say(scene.says).length > 80 ? ' much' : ''}">${esc(say(scene.says))}</p>`
      + (sheets ? `<p class="nx-wunit">${esc(figure)}, each with its own day</p>` : '')
      + (keyed ? `<ul class="nx-wkeys">${keyed}</ul>` : '')
      + `<p class="nx-wwhen">${dated ? `<b>${esc(dated)}</b>` : ''}${word ? `<span data-word="${esc(scene.word)}">${esc(word)}</span>` : ''}</p>`
      + (say(scene.src) ? `<p class="nx-wsrc">${esc(say(scene.src))}</p>` : '') + '</div>';
    const marks = list_.map((s, i) => `<span class="${i < at ? 'done' : i === at ? 'here' : 'next'}"><svg viewBox="-10 -11 20 22" aria-hidden="true">${hex(0, 0, 9, '')}</svg></span>`).join('');
    return `<article class="nx-wscene${sheets ? ' sheets' : ''}${told ? ' told' : ''}${at % 2 ? ' flip' : ''}" data-k="${esc(scene.k)}" data-colour="${esc(colourOf(scene.hue))}">${text}<div class="nx-wart">${drawing(scene)}</div>${sheets ? hand(scene) : ''}</article>`
      + ask() + `<p class="nx-wprog"><span class="nx-wtitle">${esc(say(scene.title))}</span> ${marks}</p>`;
  }

  const bearer = () => NX.auth().authorization || null;
  /* what one token read is not kept for a screen that lost it */
  function putAway() {
    if (!reader || reader === bearer()) return;
    reader = null; scenes = []; plan = planning = null; good = 0; version++;
    fetchWall();
  }
  /* a scene that stays while the node is not answering stays with the figures it came with */
  function stand() {
    const by = bearer();
    for (const s of scenes) {
      if (s.stood && s.by !== by) { s.stood = null; faces = new Map(); version++; }          /* and only for the token that read them */
      if (!s.stood) { s.stood = issueOf((s.layers || []).map(l => layerOf(l.key)).find(Boolean)); s.by = by; }
    }
  }
  function render() {
    putAway(); stand();
    if (on && scenes.some(s => s.k === 'kilometre')) fetchPlan();          /* once after each answer, and only with a token */
    if (!on) return;
    const all = list(), scene = now();
    const key = scene ? [version, at, scene.k, scene.k === 'sheets' ? landed(scene) : 0, tall(), lost(), NX.state.viewOnly, cellsOf().length].join() : `none${version}`;
    if (key === seen) return;
    seen = key;
    $('#nx-wstage').innerHTML = scene ? head() + body(scene, all) : `${head()}<p class="nx-wsay">${esc(NX.sentence())}</p>`;
  }

  /* ---- the scenes ---- */
  function took(got) {
    const k = (now() || {}).k, next = got.scenes || [], same = next.findIndex(s => s.k === k);
    scenes = next.map(s => ({ ...s }));
    if (same >= 0) at = same; else { at = Math.min(at, Math.max(list().length - 1, 0)); elapsed = 0; }
  }
  function fetchWall() {
    if (!on || asking || NX.recording()) return asking;
    asked = Date.now();
    planning = null;
    const by = bearer();
    let late = false;
    asking = NX.get('wall').then(got => {
      if (by !== bearer()) { late = true; return; }          /* the token went on the way: ask again as who is left */
      good = Date.now(); failed = false; reader = by; took(got);
    }, e => {
      failed = true;
      if (e.status === 401 || e.status === 403) { scenes = []; plan = null; }
    }).finally(() => { asking = null; version++; if (late) fetchWall(); render(); });
    return asking;
  }

  /* ---- moving on ---- */
  const hold = () => { for (const t of covering) clearTimeout(t); covering = []; $('#nx-wcover').classList.remove('on'); };
  function show(to, quiet) {
    const all = list();
    if (!all.length) return;
    at = (to + all.length) % all.length;
    elapsed = paused || still() ? length(now()) - HOLD : 0;
    if (quiet) seen = '';
    render();
  }
  function move(to, byClock) {
    hold();
    if (!byClock || still()) return show(to);
    $('#nx-wcover').classList.add('on');
    covering = [setTimeout(() => show(to), SWAP), setTimeout(hold, OVER)];
    return null;
  }
  function tick() {
    idle += TICK;
    const bar = $('.nx-wbar');
    if (idle >= IDLE && !(bar && bar.matches && bar.matches(':hover'))) $('#nx-wview').dataset.bar = '0';
    const scene = now();
    if (scene && !paused && !still()) {
      elapsed += TICK;
      if (elapsed >= length(scene)) {
        if (list().length > 1) { elapsed = 0; move(at + 1, true); return; }
        elapsed = length(scene);
      }
    }
    render();
  }
  function beating() { clearInterval(beat); beat = 0; if (on && !document.hidden) beat = setInterval(tick, TICK); }
  const wakeBar = () => { if (!on) return; idle = 0; $('#nx-wview').dataset.bar = '1'; };
  function pause() { paused = !paused; $('#nx-wpause').setAttribute('aria-pressed', paused); $('#nx-wpause').textContent = paused ? 'Play' : 'Pause'; hold(); wakeBar(); }
  const back = () => { move(at - 1); wakeBar(); };
  const on_ = () => { move(at + 1); wakeBar(); };
  const paper = () => { const two = $('#nx-wpaper').dataset; NX.theme(document.documentElement.dataset.theme === two.a ? two.b : two.a); wakeBar(); };
  function press(ev) {
    if (!on) return;
    wakeBar();
    if (ev.altKey || ev.ctrlKey || ev.metaKey) return;
    const control = ev.target && ev.target.closest && ev.target.closest('button, a, input, textarea, dialog');
    if (ev.key === 'ArrowRight') { ev.preventDefault(); on_(); }
    else if (ev.key === 'ArrowLeft') { ev.preventDefault(); back(); }
    else if (ev.key === ' ' && !control) { ev.preventDefault(); pause(); }
    else if (ev.key === 'Escape' && !control) location.hash = '#now';
  }

  /* ---- the door ---- */
  const AROUND = ['.nx-bar', '#nx-state', '.nx-note', '#nx-back'];
  const around = hide => { for (const s of AROUND) { const el = $(s); if (el) { if (hide) el.setAttribute('inert', ''); else el.removeAttribute('inert'); } } };
  function open() {
    on = true; seen = ''; at = 0; elapsed = 0; paused = false; idle = IDLE;
    $('#nx-wpause').textContent = 'Pause'; $('#nx-wpause').setAttribute('aria-pressed', 'false');
    $('#nx-wview').dataset.bar = '0';
    around(true); beating(); render(); fetchWall();
  }
  function close() { on = false; hold(); beating(); around(false); $('#nx-wstage').innerHTML = ''; faces = new Map(); seen = ''; }

  document.addEventListener('keydown', press);
  document.addEventListener('pointermove', wakeBar);
  document.addEventListener('pointerdown', wakeBar);
  document.addEventListener('visibilitychange', beating);
  addEventListener('resize', render);
  $('#nx-wpause').addEventListener('click', pause);
  $('#nx-wprev').addEventListener('click', back);
  $('#nx-wnext').addEventListener('click', on_);
  $('#nx-wpaper').addEventListener('click', paper);
  $('#nx-wcover').innerHTML = (() => {
    const inside = comb(91).map(([x, y]) => hex(x * 100, y * 100, 101, 'nx-wtile', ` data-ring="${Math.max(Math.abs(x / 1.732 - y / 3), Math.abs(y / 1.5), Math.abs(x / 1.732 + y / 3)).toFixed(0)}"`)).join('');
    return `<svg viewBox="-640 -640 1280 1280" preserveAspectRatio="xMidYMid slice">${inside}</svg>`;
  })();

  /* Every round of the node is a round of the Wall: the same five minutes, and none while the screen is hidden. */
  NX.on('data', () => {
    faces = new Map(); version++; told = bearer();
    if (NX.state.phase === 'refused') { scenes = []; plan = null; }
    if (!on) return;
    if (!asking && (!good || Date.now() - asked >= 60000)) fetchWall();
    render();
  });
  NX.on('frame', () => { faces = new Map(); version++; render(); });
  NX.door('wall', { title: 'wall', open, close, draw: render });
  return { render };
})();
