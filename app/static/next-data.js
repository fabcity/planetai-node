/* Data: everything this node reads, as it reads it. The node computes; this draws. */
const NXData = (() => {
  const $ = id => document.getElementById(id), { esc, say, num, when, time, day } = NX;
  const drawnBy = name => $(`nx-data-${name}`);
  const PARTS = [['read', 'What this node reads', 'what it reads'], ['week', 'Its week', 'the week'], ['who', 'Who reads what', 'who reads'],
    ['age', 'Models and pictures', 'models'], ['ledger', 'The ledger', 'ledger'], ['use', 'What can be used', 'what can be used'], ['now', 'What counts as now', 'what counts as now'],
    ['packs', 'What each pack reads', 'what each pack reads']];
  const DIST = ['ring', 'yard', 'room'];
  const BEAT = { PT1H: 'every hour', PT3H: 'every 3 hours', PT6H: 'every 6 hours', PT12H: 'twice a day', P1D: 'every day', P7D: 'every week', P1W: 'every week', P30D: 'every month', P1M: 'every month', P90D: 'every three months', P1Y: 'every year', P365D: 'every year' };
  const COVER = { PT1H: 'the last hour', PT3H: 'three hours', P1D: 'a day', P7D: 'a week', P30D: '30 days', P1M: 'a month', P1Y: 'a year', P365D: 'a year' };
  const QUIET = [['', 'now'], ['PT90M', '90 minutes'], ['PT5H', '5 hours'], ['P1D', '1 day'], ['P30D', '30 days'], ['P365D', '1 year']];
  const SOURCE_HUES = ['sky', 'satellite', 'plants', 'sea', 'land', 'built', 'water', 'soil', 'ground'];
  const PETALS = [['dated', 'it has a date', 'not dated'], ['on_time', 'it is on time', 'not on time'], ['whole', 'it has no gaps', 'has gaps'], ['agrees', 'a second source agrees', 'no second source agrees'], ['free', 'you are free to use it', 'not free']];
  const GROUPS = [['usable', 'Usable as they are'], ['with_care', 'Use with care'], ['not_yet', 'Not yet']];
  const PREDICT = {
    off: 'No forecasting model is set for this node’s own readings.', 'no-answer': 'The forecasting model did not answer.',
    'no-model': 'No forecasting model is loaded on this node.', young: 'This node has too few readings of its own for a forecast yet.',
  };

  let extra = null, asked = null, stampAt = null;       /* what this tab asks for itself, and the answer it was for */
  let lit = null, more = {}, openAlert = null, quiet = '', quietSeq = 0, quietBody = null, quietFail = false, hourAt = {}, geo = {};
  let drawn = {};
  let reader = null;            /* the token this screen had when it last drew */
  let want = null;              /* a part named in the address, until it is drawn and in view */
  let named = null, gone = null;                  /* a sensor named in the address: looked for once, and said if it is not there */

  const health = () => NX.data.health || {};
  const issues = () => NX.data.issues || {};
  const layers = () => (NX.data.layers || {}).layers || [];
  const metrics = () => issues().metrics || {};
  const zone = () => health().tz || (NX.data.layers || {}).tz || 'UTC';
  const { colourOf, kindName, hueOf } = NXStack;
  const issueName = key => say(((issues().issues || {})[key] || {}).name) || key;
  const distName = d => say(Object.fromEntries(Object.entries(issues().labels || {}).map(([t, words]) => [t, words[d]]))) || d;
  const stamp = (how, words) => `<span class="nx-stamp" data-p="${esc(how)}">${NXStack.badge(how)} ${esc(words || NX.caps(how))}</span>`;
  const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
  const value = (v, dp) => (dp != null ? num(v, dp) : num(v, Math.abs(v) >= 100 || Number.isInteger(Number(v)) ? 0 : Math.abs(v) >= 1 ? 1 : 3));
  const grouped = v => (/^-?\d+(\.\d+)?$/.test(String(v)) ? num(v, (String(v).split('.')[1] || '').length) : v);   /* a figure already rounded keeps its decimals, and takes its commas */
  const fixed = v => v.toFixed(1);

  /* ---- hexagons ---- */
  const hex = (x, y, r, flat) => 'M' + [0, 1, 2, 3, 4, 5].map(i => {
    const a = (i * 60 + (flat ? 90 : 0)) * Math.PI / 180;
    return `${fixed(x + r * Math.sin(a))} ${fixed(y - r * Math.cos(a))}`;
  }).join('L') + 'Z';
  /* places for n hexagons packed round a centre, ring by ring */
  function spiral(n, r) {
    const w = r * Math.sqrt(3), out = [], step = [[1, 0], [0, 1], [-1, 1], [-1, 0], [0, -1], [1, -1]];
    const at = (q, s) => [w * (q + s / 2), r * 1.5 * s];
    if (n) out.push(at(0, 0));
    for (let k = 1; out.length < n; k++) {
      let q = 0, s = -k;
      for (let side = 0; side < 6 && out.length < n; side++) {
        for (let i = 0; i < k && out.length < n; i++) { out.push(at(q, s)); q += step[side][0]; s += step[side][1]; }
      }
    }
    return out;
  }
  const cluster = (kinds, r, box) => {
    const at = spiral(kinds.length, r), half = box / 2;
    return `<svg class="nx-d-cluster" viewBox="0 0 ${box} ${box}" aria-hidden="true" focusable="false">${kinds.map((k, i) => `<path class="nx-d-h" data-k="${k}" d="${hex(half + at[i][0], half + at[i][1], r - .6)}"/>`).join('')}</svg>`;
  };

  /* ---- what this node reads ---- */
  const heard = () => [...(issues().stations || []), ...((issues().stations_silent || {}).stations || [])];
  const sends = (s, m) => !!(s.read || {})[m];
  /* the newest hourly mean the node holds for a kind, and whose it is */
  function latest(m) {
    const s = (extra && extra.series[m]) || {}, at = s.buckets || [];
    for (let i = at.length - 1; i >= 0; i--) {
      for (const [name, words] of [['outdoor', 'outside'], ['indoor', 'in the house'], ['model', 'from a model']]) {
        const v = (s[name] || [])[i];
        if (v != null) return { v, words, at: at[i], model: name === 'model' };
      }
    }
    return null;
  }
  function kinds() {
    const all = heard();
    return Object.keys(metrics()).filter(m => all.some(s => sends(s, m)) || latest(m));
  }
  function drawRead() {
    const list = kinds(), all = issues().stations || [], quietOnes = (issues().stations_silent || {}).stations || [];
    const lost = gone === null ? '' : `<p class="nx-d-say">No source called ${esc(gone)} is listed on this node now.</p>`;
    if (!list.length) return `${lost}<p class="nx-d-say">${esc(NX.need(['sensor']) || 'This node has read nothing yet.')}</p>`;
    const local = all.filter(s => s.local).length, sources = all.length;
    const cell = m => {
      const about = metrics()[m], here = all.filter(s => s.local && sends(s, m)), round = all.filter(s => !s.local && sends(s, m)), gone = quietOnes.filter(s => sends(s, m));
      const last = latest(m), marks = [...here.map(() => 'here'), ...round.map(() => 'round'), ...gone.map(() => 'quiet')];
      const n = here.length + round.length;
      const short = about.short || kindName(m), words = about.words || kindName(m);
      return `<li data-colour="${esc(hueOf(m))}"><button type="button" class="nx-d-kind" data-kind="${esc(m)}" aria-pressed="${lit === m}">${cluster(marks, marks.length > 19 ? 5 : 6.4, 72)}`
        + `<span class="nx-d-kline"><span class="nx-d-kshort">${esc(short)}</span> <span class="nx-d-kfig"><b>${last ? esc(value(last.v, about.dp)) : extra ? 'no reading' : '…'}</b> <span>${esc(last ? about.unit : '')}</span></span></span>`
        + `${words === short ? '' : `<span class="nx-d-kname">${esc(words)}</span>`}<span class="nx-d-ksub">${n ? `${esc(plural(n, 'source'))}, ${here.length} here` : 'no station'}</span>`
        + `${last ? stamp(last.model ? 'model' : NX.silent() ? 'held' : 'live', last.model ? 'MODEL' : when(last.at)) : stamp('held', extra ? 'NOT THIS DAY' : 'LOADING')}</button></li>`;
    };
    const family = (key, rows) => `<section class="nx-d-family" data-colour="${esc(colourOf(key))}"><h3>${esc(NX.caps(key ? issueName(key) : 'other'))} <span>${esc(plural(rows.length, 'kind'))}</span></h3><ul class="nx-d-kinds">${rows.map(cell).join('')}</ul></section>`;
    const by = new Map();
    for (const m of list) { const k = metrics()[m].issue || ''; by.set(k, [...(by.get(k) || []), m]); }
    const main = [...by].filter(([k]) => k), rest = by.get('') || [];
    return `${lost}<p class="nx-d-say">${esc(plural(list.length, 'kind'))} of reading, from ${esc(plural(sources, 'source'))}, ${local} of them here. Press a kind to see who sends it.</p>`
      + (extra ? '' : '<p class="nx-d-say"><nx-pile data-v="key"></nx-pile>Asking the node for its latest readings.</p>')
      + main.map(([k, rows]) => family(k, rows)).join('')
      + (rest.length ? family('', rest) : '')
      + `<p class="nx-d-key">${cluster(['here'], 9, 22)} heard here ${cluster(['round'], 9, 22)} heard around ${cluster(['quiet'], 9, 22)} not heard now</p>`;
  }

  /* ---- its week ---- */
  const weekIssues = () => Object.entries((extra && extra.days && extra.days.issues) || {}).filter(([, v]) => DIST.some(d => (v.series[d] || []).some(x => x != null)));
  function readout(key, i) {
    const w = extra.days, v = w.issues[key], about = (issues().issues || {})[key] || {};
    const said = DIST.slice().reverse().filter(d => v.series[d]).map(d => `${distName(d)} ${v.series[d][i] == null ? 'no reading' : `${num(v.series[d][i], about.dp)} ${about.unit || ''}`.trim()}`);
    return `${day(w.buckets[i])} ${time(w.buckets[i])}: ${said.join(', ')}`;
  }
  function cursor(key, i) {
    const g = geo[key], x = g.x(i);
    return `<line class="nx-d-cursor" x1="${fixed(x)}" y1="8" x2="${fixed(x)}" y2="${g.bottom}"/>`
      + g.hills.map(h => (h.values[i] == null ? '' : `<path class="nx-d-spot" d="${hex(x, h.y(h.values[i], h.base), 4)}"/>`)).join('');
  }
  const pastWords = sum => `${sum.past} h past`;
  const highWords = (sum, dp, unit) => `highest ${value(sum.high, dp)} ${unit || ''}`.trim();
  const atWords = sum => `${day(sum.at).split(' ').slice(1).join(' ')} at ${time(sum.at)}`;
  function hills(key, v) {
    const w = extra.days, n = w.buckets.length, wide = !matchMedia('(max-width: 720px)').matches, about = (issues().issues || {})[key] || {};
    const list = DIST.filter(d => (v.series[d] || []).some(x => x != null));
    const limit = v.line && v.line.value != null ? Number(v.line.value) : null;
    const W = wide ? 1130 : 340, H = 62, gap = wide ? 82 : 92, x0 = wide ? 236 : 4, x1 = W - (wide ? 30 : 22);
    const sums = v.window || {}, dp = about.dp;
    const x = i => x0 + (x1 - x0) * (n > 1 ? i / (n - 1) : 0);
    /* each distance has its own height, so a quiet ring is still seen beside a loud house */
    const scale = values => {
      const got = values.filter(v_ => v_ != null).concat(limit == null ? [] : [limit]), top = Math.max(...got), least = Math.min(...got);
      const floor = least > .6 * top ? Math.floor(least) : Math.min(0, least);
      return (value_, base) => base - H * (value_ - floor) / (top - floor || 1);
    };
    const rows = list.map((d, i) => ({ d, base: (wide ? 14 : 34) + H + i * gap, values: v.series[d], y: scale(v.series[d]), how: (v.provenance || {})[d] }));
    const bottom = rows[rows.length - 1].base;
    geo[key] = { x, hills: rows, bottom, W, x0, x1, n };
    const draw1 = h => {
      const parts = [];
      let run = [];
      h.values.forEach((val, i) => { if (val != null) run.push(i); else { if (run.length) parts.push(run); run = []; } });
      if (run.length) parts.push(run);
      const path = r => r.map((i, j) => `${j ? 'L' : 'M'}${fixed(x(i))} ${fixed(h.y(h.values[i], h.base))}`).join('');
      const area = r => `M${fixed(x(r[0]))} ${h.base}${r.map(i => `L${fixed(x(i))} ${fixed(h.y(h.values[i], h.base))}`).join('')}L${fixed(x(r[r.length - 1]))} ${h.base}Z`;
      const clip = `nx-d-clip-${key}-${h.d}`;
      const gaps = h.values.map((val, i) => (val == null ? `<circle class="nx-d-gap" cx="${fixed(x(i))}" cy="${h.base}" r="1.3"/>` : '')).join('');
      const sum = sums[h.d], how = h.how ? ` <tspan class="nx-d-how">${esc(NX.caps(h.how))}</tspan>` : '';
      const name = wide
        ? `<text class="nx-d-dist" x="0" y="${h.base - 40}">${esc(NX.caps(distName(h.d)))}${sum && sum.past != null ? ` <tspan class="nx-d-hpast">${esc(pastWords(sum))}</tspan>` : ''}${how}</text>`
          + (sum ? `<text x="0" y="${h.base - 22}">${esc(highWords(sum, dp, about.unit))}</text><text x="0" y="${h.base - 6}">${esc(atWords(sum))}</text>` : '')
        : `<text class="nx-d-dist" x="${x0}" y="${h.base - H - 8}">${esc(NX.caps(distName(h.d)))}</text>`;
      const at = sum ? w.buckets.findIndex(b => Date.parse(b) === Date.parse(sum.at)) : -1;
      const peak = at < 0 ? '' : `<g class="nx-d-peak"><path d="${hex(x(at), h.y(sum.high, h.base), 6)}"/><circle cx="${fixed(x(at))}" cy="${fixed(h.y(sum.high, h.base))}" r="2"/></g>`;
      return (limit == null ? '' : `<clipPath id="${esc(clip)}"><rect x="0" y="0" width="${W}" height="${fixed(Math.max(0, h.y(limit, h.base)))}"/></clipPath>`)
        + parts.map(r => `<path class="nx-d-area" d="${area(r)}"/>${limit == null ? '' : `<path class="nx-d-over" clip-path="url(#${esc(clip)})" d="${area(r)}"/>`}<path class="nx-d-ridge" d="${path(r)}"/>`).join('')
        + `<line class="nx-d-base" x1="${x0}" y1="${h.base}" x2="${x1}" y2="${h.base}"/>${gaps}`
        + (limit == null ? '' : `<line class="nx-d-limit" x1="${x0}" y1="${fixed(h.y(limit, h.base))}" x2="${x1}" y2="${fixed(h.y(limit, h.base))}"/>`)
        + (limit == null || !wide ? '' : `<text x="${W}" y="${fixed(h.y(limit, h.base) + 4)}" text-anchor="end">${esc(num(limit, limit % 1 ? 1 : 0))}</text>`)
        + peak + name;
    };
    const days = w.buckets.map((b, i) => (i && day(b) === day(w.buckets[i - 1]) ? null : i)).filter(i => i != null);
    let labelled = -Infinity;
    const marks = days.map(i => {
      const fits = x(i) - labelled > (wide ? 70 : 52) && x(i) < x1 - 30;
      if (fits) labelled = x(i);
      return `<line class="nx-d-day" x1="${fixed(x(i))}" y1="8" x2="${fixed(x(i))}" y2="${bottom + 4}"/>${fits ? `<text x="${fixed(x(i) + 3)}" y="${bottom + 16}">${esc(day(w.buckets[i]).split(' ').slice(1).join(' '))}</text>` : ''}`;
    }).join('');
    /* the newest hour somebody read, so the drawing does not open on an hour still being heard */
    let newest_ = n - 1;
    while (newest_ > 0 && rows.every(h => h.values[newest_] == null)) newest_--;
    const i = hourAt[key] == null ? newest_ : Math.min(hourAt[key], n - 1);
    return `<svg class="nx-d-week nx-chart" data-plot="${esc(key)}" viewBox="0 0 ${W} ${bottom + 22}" role="img" aria-label="${esc(issueName(key))}, the last seven days">`
      + `${marks}${rows.map(draw1).join('')}<g id="nx-data-cur-${esc(key)}">${cursor(key, i)}</g></svg>`
      + `<input class="nx-d-range" id="nx-data-range-${esc(key)}" type="range" data-week="${esc(key)}" min="0" max="${n - 1}" value="${i}" aria-label="Hour of the week, ${esc(issueName(key))}" aria-valuetext="${esc(readout(key, i))}">`
      + `<output class="nx-d-out" id="nx-data-out-${esc(key)}">${esc(readout(key, i))}</output>`
      + (wide ? '' : `<ul class="nx-d-past">${list.slice().reverse().filter(d => sums[d]).map(d => `<li><span>${esc(distName(d))}</span><b>${sums[d].past != null ? esc(pastWords(sums[d])) : ''}</b>${(v.provenance || {})[d] ? stamp(v.provenance[d]) : ''}<span class="nx-d-ksub">${esc(highWords(sums[d], dp, about.unit))}, ${esc(atWords(sums[d]))}</span></li>`).join('')}</ul>`);
  }
  function drawWeek() {
    if (!extra) return '<p class="nx-d-say"><nx-pile data-v="key"></nx-pile>Asking the node for its week.</p>';
    const list = weekIssues();
    if (!list.length) return `<p class="nx-d-say">${esc(NX.need(['sensor']) || (extra.days ? 'This node has no hourly reading in the last seven days.' : 'The node did not send its week.'))}</p>`;
    return '<p class="nx-d-say">Seven days, hour by hour. Press or drag on a drawing, or use the arrow keys, to read an hour.</p>'
      + list.map(([k, v]) => `<div class="nx-screen nx-d-screen" data-colour="${esc(colourOf(k))}"><h3>${esc(NX.caps(issueName(k)))}${v.line && v.line.value != null ? ` <span>the line is ${esc(num(v.line.value, v.line.value % 1 ? 1 : 0))} ${esc(((issues().issues || {})[k] || {}).unit || '')}</span>` : ''}</h3>${hills(k, v)}</div>`).join('')
      + '<p class="nx-d-key"><svg class="nx-d-mini" viewBox="0 0 34 16" aria-hidden="true" focusable="false"><path class="nx-d-area" d="M1 15L9 6L17 10L25 3L33 15Z"/><line class="nx-d-limit" x1="1" y1="8" x2="33" y2="8"/></svg> above the line in colour, below it pale <svg class="nx-d-mini" viewBox="0 0 34 16" aria-hidden="true" focusable="false"><circle class="nx-d-gap" cx="8" cy="12" r="1.6"/><circle class="nx-d-gap" cx="17" cy="12" r="1.6"/><circle class="nx-d-gap" cx="26" cy="12" r="1.6"/></svg> no reading that hour</p>' + howTo('week');
  }

  /* ---- who reads what ---- */
  const code = s => {
    const paren = (String(s.name).match(/\(([^)]+)\)/) || [])[1], word = paren || String(s.name);
    const big = word.replace(/[^A-Z]/g, '');
    return (big.length > 1 ? big : word.replace(/[^\p{L}\p{N}]/gu, '')).slice(0, 2).toUpperCase();
  };
  /* one source as an open ring of its kinds: a hexagon for each it sends, a dot where it does not, its initials inside */
  const RR = 24;
  function ring(cx, cy, kindsList, has) {
    const r = Math.min(8, Math.PI * RR / Math.max(kindsList.length, 1) * .9);
    return kindsList.map((m, i) => {
      const a = 2 * Math.PI * i / kindsList.length, x = cx + RR * Math.sin(a), y = cy - RR * Math.cos(a);
      return has(m) ? `<path class="nx-d-petal" data-colour="${esc(hueOf(m))}" data-k="here"${lit === m ? ' data-lit' : ''} d="${hex(x, y, r - .5)}"/>` : `<circle class="nx-d-nil" cx="${fixed(x)}" cy="${fixed(y)}" r="1.4"/>`;
    }).join('');
  }
  const source = (cx, cy, kindsList, has, initials) => `${ring(cx, cy, kindsList, has)}<text class="nx-d-init" x="${fixed(cx)}" y="${fixed(cy + 4)}" text-anchor="middle">${esc(initials)}</text>`;
  /* places along the axis, on as few tiers as hold them, each at least a ring's width from its neighbour */
  function tiers(list, x, x0, x1, box) {
    const last = Array(Math.max(2, Math.ceil(list.length * box / (x1 - x0)))).fill(-Infinity);
    const placed = list.map(s => {
      const want = Math.max(x0 + box / 2, x(s.km || 0));
      let lane = last.findIndex(l => want - l >= box);
      if (lane < 0) lane = last.indexOf(Math.min(...last));
      return { s, lane, at: last[lane] = Math.max(want, last[lane] + box) };
    });
    last.forEach((_, lane) => {
      let cap = x1 - RR;
      for (const p of placed.filter(p_ => p_.lane === lane).reverse()) { p.at = Math.min(p.at, cap); cap = p.at - box; }
    });
    return { placed, n: placed.length ? Math.max(...placed.map(p => p.lane)) + 1 : 1 };
  }
  function drawWho() {
    const all = issues().stations || [], gone = (issues().stations_silent || {}).stations || [], list = kinds().filter(m => heard().some(s => sends(s, m)));
    if (!all.length && !gone.length) return `<p class="nx-d-say">${esc(NX.need(['sensor']) || 'No station sends this node a reading.')}</p>`;
    const wide = !matchMedia('(max-width: 720px)').matches, W = wide ? 1130 : 340;
    const home = all.filter(s => s.local && Object.keys(s.read || {}).length), far = all.filter(s => !s.local && Object.keys(s.read || {}).length).sort((a, b) => a.km - b.km);
    /* one far beyond the rest would press all the others into one point of the line, so from there on they stand apart */
    const kms = [...far, ...all.filter(s => !Object.keys(s.read || {}).length), ...gone].map(s => s.km).filter(k => k != null).sort((a, b) => a - b);
    const edge = kms.find((k, i) => i && k > 5 * Math.max(kms[i - 1], 20)) ?? Infinity;
    const known = far.filter(s => s.km != null && s.km < edge), beyond = far.filter(s => s.km >= edge), lost = far.filter(s => s.km == null);   /* a source with no distance is never set at 0 km */
    const mute = [...all.filter(s => !Object.keys(s.read || {}).length), ...gone];
    const has = m => home.some(s => sends(s, m));
    let svg = '', height;
    if (wide) {
      const x0 = 380, x1 = W - 10, km = s => s.km || 0, reach = Math.max(5, ...known.map(km), ...mute.map(km).filter(k => k < edge));
      const step = [5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000].find(k => reach / k <= 12), most = Math.ceil(reach / step) * step, x = k => x0 + (x1 - x0 - RR) * k / most;
      const { placed, n } = tiers(known, x, x0, x1, 68), tier = 2 * RR + 36, axis = Math.max(200, 56 + n * tier);
      svg += `<line class="nx-d-base" x1="${x0}" y1="${axis}" x2="${x1}" y2="${axis}"/>`
        + Array.from({ length: most / step + 1 }, (_, i) => `<text x="${fixed(x(i * step))}" y="${axis + 56}" text-anchor="middle">${i * step}</text>`).join('') + `<text class="nx-d-dist" x="${x0 - 90}" y="${axis + 56}">KM AWAY</text>`;
      svg += placed.map(({ s, at, lane }) => {
        const cy = axis - 34 - RR - lane * tier, true_ = x(km(s));
        return `<path class="nx-d-lead" d="M${fixed(at)} ${fixed(cy + RR + 8)}C${fixed(at)} ${axis - 8} ${fixed(true_)} ${axis - 24} ${fixed(true_)} ${axis}"/>`
          + `<g class="nx-d-src"><title>${esc(s.name)}, ${esc(num(s.km, 1))} km</title><text class="nx-d-km" x="${fixed(at)}" y="${fixed(cy - RR - 12)}" text-anchor="middle">${esc(num(s.km, 1))} km</text>${source(at, cy, list, m => sends(s, m), code(s))}</g>`;
      }).join('');
      let taken = -Infinity;
      svg += mute.filter(s => s.km != null && s.km < edge).sort((a, b) => a.km - b.km).map(s => {
        const at = taken = Math.max(x(s.km), taken + 22);
        return `<g><title>${esc(s.name)}, ${esc(num(s.km, 1))} km, sending nothing</title><path class="nx-d-mute" d="${hex(at, axis + 16, 6)}"/><text x="${fixed(at)}" y="${axis + 37}" text-anchor="middle">${esc(code(s))}</text></g>`;
      }).join('');
      if (home.length) {
        /* the kinds stand in a ring round the node, each with its name outside */
        const cy = axis - 90, turn = i => -Math.PI / 2 + 2 * Math.PI * i / Math.max(list.length, 1), round = 56;
        svg += list.map((m, i) => { const c = Math.cos(turn(i)), n_ = Math.sin(turn(i)); return `<path class="nx-d-petal" data-colour="${esc(hueOf(m))}" data-k="${has(m) ? 'here' : 'none'}"${lit === m ? ' data-lit' : ''} d="${hex(190 + round * c, cy + round * n_, 14)}"/><text x="${fixed(190 + (round + 20) * c)}" y="${fixed(cy + (round + 20) * n_ + 4)}" text-anchor="${c > .2 ? 'start' : c < -.2 ? 'end' : 'middle'}">${esc(kindName(m))}</text>`; }).join('')
          + `<text class="nx-d-dist" x="190" y="${cy}" text-anchor="middle">HERE</text><text x="190" y="${cy + 16}" text-anchor="middle">${home.length}</text>`;
      }
      height = axis + 62;
      const shelf = (title, live, quiet, away) => {
        const row = [...live, ...quiet], box = 68, across = Math.floor((x1 - x0) / box), top = height + 26, tall = 2 * RR + (away ? 32 : 16);
        if (!row.length) return;
        svg += `<text class="nx-d-dist" x="${x0}" y="${top}">${title}</text>` + row.map((s, i) => {
          const cx = x0 + box / 2 + (i % across) * box, cy = top + 20 + RR + Math.floor(i / across) * tall, dead = i >= live.length, k = away && away(s);
          return `<g class="nx-d-src"><title>${esc(s.name)}, ${esc(k || 'distance unknown')}${dead ? ', sending nothing' : ''}</title>${dead ? `<path class="nx-d-mute" d="${hex(cx, cy, 6)}"/><text x="${cx}" y="${cy + 21}" text-anchor="middle">${esc(code(s))}</text>` : source(cx, cy, list, m => sends(s, m), code(s))}`
            + (k ? `<text class="nx-d-km" x="${cx}" y="${cy + RR + 18}" text-anchor="middle">${esc(k)}</text>` : '') + '</g>';
        }).join('');
        height = top + 20 + Math.ceil(row.length / across) * tall;
      };
      shelf('FARTHER AWAY', beyond, mute.filter(s => s.km >= edge), s => `${num(s.km, s.km < 100 ? 1 : 0)} km`);
      shelf('DISTANCE UNKNOWN', lost, mute.filter(s => s.km == null));
    } else {
      const cells = [...(home.length ? [{ has, initials: String(home.length), label: 'here' }] : []), ...[...known, ...beyond, ...lost].map(s => ({ has: m => sends(s, m), initials: code(s), label: s.km == null ? 'km unknown' : `${num(s.km, 1)} km` }))];
      const step = 92;
      svg += cells.map((c, i) => { const cx = 57 + (i % 3) * 113, cy = 34 + Math.floor(i / 3) * step; return `<g class="nx-d-src">${source(cx, cy, list, c.has, c.initials)}<text class="nx-d-km" x="${cx}" y="${cy + 48}" text-anchor="middle">${esc(c.label)}</text></g>`; }).join('');
      height = Math.ceil(cells.length / 3) * step;
      if (mute.length) {
        svg += `<text class="nx-d-dist" x="0" y="${height + 12}">SENDING NOTHING</text>` + mute.slice(0, 18).map((s, i) => { const cx = 18 + (i % 9) * 38, cy = height + 30 + Math.floor(i / 9) * 42; return `<path class="nx-d-mute" d="${hex(cx, cy, 7)}"/><text x="${cx}" y="${cy + 22}" text-anchor="middle">${esc(code(s))}</text>`; }).join('');
        height += 20 + Math.ceil(Math.min(18, mute.length) / 9) * 42;
      }
    }
    const who = lit ? heard().filter(s => sends(s, lit)) : [];
    const told = lit ? `${kindName(lit)} comes from ${plural(who.length, 'source')}: ${who.map(s => s.name).join(', ')}.` : 'Press a kind of reading to see who sends it.';
    const codes = [...new Map([...far, ...mute].map(s => [code(s), (String(s.name).match(/\(([^)]+)\)/) || [])[1] || s.attribution || s.name]))];
    const credits = [...new Set(all.map(s => s.attribution).filter(Boolean))];
    const near = all.filter(s => Object.keys(s.read || {}).length);
    return `<p class="nx-d-say">${near.length} of ${plural(all.length + gone.length, 'station')} were heard, ${home.length} of them here.</p><div class="nx-screen nx-d-screen"><div class="nx-d-chips">${list.map(m => `<button type="button" class="nx-chip" data-kind="${esc(m)}" aria-pressed="${lit === m}" data-colour="${esc(hueOf(m))}"><svg class="nx-d-one" viewBox="0 0 14 16" aria-hidden="true" focusable="false"><path class="nx-d-h" d="${hex(7, 8, 6.5)}"/></svg>${esc(kindName(m))}</button>`).join('')}</div>`
      + `<p class="nx-d-ksub" id="nx-data-told">${esc(told)}</p><svg class="nx-d-who nx-chart" viewBox="0 0 ${W} ${height}" role="img" aria-label="Which sources send which readings, by distance">${svg}</svg></div>`
      + (codes.length ? `<p class="nx-d-key">${codes.map(([c, n]) => `<span><b>${esc(c)}</b> ${esc(n)}</span>`).join(' ')}${mute.length ? ' <span>A dashed hexagon sends nothing.</span>' : ''}</p>` : '')
      + (credits.length ? `<p class="nx-d-note">Readings from ${esc(credits.join('; '))}.</p>` : '');
  }

  /* ---- models and pictures, by age ---- */
  const sources = () => {
    const by = new Map();
    for (const r of (extra && extra.obs) || []) {
      const s = by.get(r.sensor_id) || { id: r.sensor_id, name: r.name || r.sensor_id, kind: r.kind, cadence: r.cadence, ts: r.ts, rows: [], credit: (r.meta || {}).attribution };
      s.rows.push(r); if (Date.parse(r.ts) > Date.parse(s.ts)) s.ts = r.ts;
      by.set(r.sensor_id, s);
    }
    return Array.from(by, ([, one]) => one).sort((a, b) => Date.parse(b.ts) - Date.parse(a.ts));
  };
  const dated = iso => { const p = new Intl.DateTimeFormat('en-GB', { timeZone: zone(), day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(iso)); return p; };
  function forecast() {
    const p = extra && extra.predict;
    if (p === undefined) return extra ? '<p class="nx-d-say">The node did not send its forecast.</p>' : '';
    if (!p) return '<p class="nx-d-say">This node runs no forecast of its own readings.</p>';
    if (p.state !== 'ok') return `<p class="nx-d-say">${esc(PREDICT[p.state] || 'The node sent no forecast.')}</p>`;
    /* the two days count from the day it was made, which is yesterday's when the page kept it */
    const ahead = (i, d = Date.parse(p.origin) + i * 864e5, now = Date.parse(local(NX.data.layers.as_of))) => (Number.isNaN(d) || d - now === i * 864e5 ? ['today', 'tomorrow'][i]
      : d === now ? 'today' : new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', day: 'numeric', month: 'short' }).format(d));
    const rows = (p.rows || []).map(r => {
      const days = [[ahead(0), r.today], [ahead(1), r.tomorrow]], said = days.filter(([, d]) => d && d.shown && d.low != null).map(([w, d]) => `${w} ${num(d.low, 0)} to ${num(d.high, 0)}`);
      const unit = r.unit ? ` ${r.unit}` : '', off = days.filter(([, d]) => d && d.shown && d.low != null && d.days && d.model != null)
        .map(([w, d]) => `${w[0].toUpperCase() + w.slice(1)}: off by ${num(d.model, 1)}${unit} on average, scored on ${plural(d.days, 'day')}.${d.naive == null ? '' : ` Repeating the day before: off by ${num(d.naive, 1)}${unit}.`}`);
      return said.length ? `<li>${esc(kindName(r.metric))} ${esc(r.indoor ? 'in the house' : 'outside')}: ${esc(said.join(', ') + unit)}${off.map(t => `<span class="nx-d-ksub">${esc(t)}</span>`).join('')}</li>` : '';
    }).join('');
    return `<p class="nx-d-say">${esc((p.model || {}).name || 'A model')} forecasts this node’s own readings.</p>${rows ? `<ul class="nx-d-fore">${rows}</ul>` : ''}`;
  }
  function drawAge() {
    if (!extra) return '<p class="nx-d-say"><nx-pile data-v="key"></nx-pile>Asking the node for its models.</p>';
    if (!extra.obs) return '<p class="nx-d-say">The node did not send its model, map and satellite figures.</p>' + forecast();
    const list = sources(), now = local((NX.data.layers || {}).as_of);
    if (!list.length) return `<p class="nx-d-say">${esc(NX.need(['model']) || 'This node holds no model, map or satellite figure yet.')}</p>` + forecast();
    const hue = new Map(list.map((s, i) => [s.id, SOURCE_HUES[i % SOURCE_HUES.length]]));
    const groups = [];
    for (const s of list) {
      const t = Date.parse(s.ts), g = groups[groups.length - 1];
      if (g && g.t - t <= 2 * 864e5) g.items.push(s); else groups.push({ t, items: [s] });
    }
    const wide = !matchMedia('(max-width: 720px)').matches, per = wide ? 6 : 3, W = wide ? 1130 : 340, cw = W / per, ch = 196;
    const clip = (t, n) => (t.length > n ? t.slice(0, n) + '…' : t);
    const chart = groups.map((g, i) => {
      const cx = (i % per) * cw + cw / 2, cy = Math.floor(i / per) * ch + 66;
      const dots = g.items.flatMap(s => s.rows.map(() => s));
      const at = spiral(Math.min(dots.length, 61), 6);
      const fresh = local(new Date(g.t).toISOString()) === now;
      return (i % per ? `<line class="nx-d-base" x1="${fixed(cx - cw + 34)}" y1="${cy}" x2="${fixed(cx - 34)}" y2="${cy}"/>` : '')
        + at.map((p, j) => `<path class="nx-d-h" data-colour="${esc(hue.get(dots[j].id))}" data-k="${dots[j].kind === 'map' ? 'quiet' : 'here'}" d="${hex(cx + p[0], cy + p[1], 5.4)}"/>`).join('')
        + `<text class="nx-d-dist" x="${fixed(cx)}" y="${cy + 70}" text-anchor="middle">${esc(fresh ? 'today, ' + dated(g.t).split(' ').slice(0, 2).join(' ') : dated(g.t))}</text>`
        + `<text x="${fixed(cx)}" y="${cy + 86}" text-anchor="middle">${esc(plural(dots.length, 'value'))}</text>`
        + g.items.slice(0, 2).map((s, j) => `<text x="${fixed(cx)}" y="${cy + 101 + j * 14}" text-anchor="middle">${esc(clip(String(s.name).split(/[ (]/)[0], wide ? 20 : 11))}, ${s.rows.length}</text>`).join('');
    }).join('');
    const card = s => {
      const open = !!more['src-' + s.id], shown = open ? s.rows : s.rows.slice(0, 2);
      return `<li class="nx-d-card" data-colour="${esc(hue.get(s.id))}"><div class="nx-d-ch"><h3><svg class="nx-d-mini" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path class="nx-d-h" data-k="${s.kind === 'map' ? 'quiet' : 'here'}" d="${hex(8, 8, 7)}"/></svg> ${esc(s.name)}</h3>`
        + `<p class="nx-d-ksub nx-d-beat">${esc(BEAT[s.cadence] ? 'read ' + BEAT[s.cadence] : 'read now and then')}</p></div><p class="nx-d-ksub">${esc(dated(s.ts))} ${stamp(s.kind === 'model' ? 'model' : 'held', s.kind === 'map' ? 'CACHED' : NX.caps(s.kind || 'held'))}</p>`
        + `<dl class="nx-outs">${shown.map(r => `<div><dt>${esc(r.label || kindName(r.metric))}</dt><dd><b>${esc(r.shown != null ? grouped(r.shown) : value(r.value))}</b> ${esc(r.unit || (metrics()[r.metric] || {}).unit || '')}</dd></div>`).join('')}</dl>`
        + (s.rows.length > 2 ? `<button type="button" class="nx-chip" data-more="src-${esc(s.id)}" aria-expanded="${open}">${open ? 'Show fewer' : `Show ${s.rows.length - 2} more`}</button>` : '') + '</li>';
    };
    const credits = [...new Set(list.map(s => s.credit).filter(Boolean))];
    return `<p class="nx-d-say">What a model, a map or a satellite says about this place, newest first.</p><div class="nx-screen nx-d-screen"><svg class="nx-d-ages nx-chart" viewBox="0 0 ${W} ${Math.ceil(groups.length / per) * ch - 8}" role="img" aria-label="How old each value is">${chart}</svg></div>`
      + '<p class="nx-d-note">How old each value is, one hexagon a value. Dashed is a map.</p>'
      + `<ul class="nx-d-cards">${list.map(card).join('')}</ul>${forecast()}`
      + (credits.length ? `<p class="nx-d-note">${esc(credits.join('; '))}</p>` : '');
  }

  /* ---- the ledger ---- */
  const local = iso => new Intl.DateTimeFormat('en-CA', { timeZone: zone(), year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(iso));
  const did = a => a.stage === 'acted' || a.stage === 'done';
  const ruleName = id => String(id).split('/').pop().replace(/_/g, ' ');
  function calendar(alerts) {
    const actions = NX.data.actions || [], byDay = new Map();
    for (const a of alerts) { const k = local(a.ts); const d = byDay.get(k) || { n: 0, done: 0, said: 0 }; d.n++; byDay.set(k, d); }
    for (const a of actions) { const k = local(a.ts), d = byDay.get(k) || { n: 0, done: 0, said: 0 }; d[did(a) ? 'done' : 'said']++; byDay.set(k, d); }
    const end = local((NX.data.layers || {}).as_of);
    const utc = s => Date.parse(s + 'T00:00:00Z');
    let from = utc(end) - 29 * 864e5; from -= ((new Date(from).getUTCDay() + 6) % 7) * 864e5;   /* thirty days, from a Monday */
    const total = { done: 0, said: 0 };
    const r = 17, w = 38, row = 33, cells = [];
    let top = 34, month = '';
    for (let t = from, i = 0; t <= utc(end); t += 864e5, i++) {
      const iso = new Date(t).toISOString().slice(0, 10), col = i % 7, line = Math.floor(i / 7);
      const cx = 28 + col * w + (line % 2 ? w / 2 : 0), cy = top + line * row;
      const d = byDay.get(iso) || { n: 0, done: 0, said: 0 };
      total.done += d.done; total.said += d.said;
      const m = new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', month: 'short' }).format(t);
      if (col === 0 && m !== month) { month = m; cells.push(`<text class="nx-d-dist" x="330" y="${cy + 4}" text-anchor="end">${esc(m)}</text>`); }
      const acts = [...Array(d.done).fill('nx-d-done'), ...Array(d.said).fill('nx-d-said')].slice(0, 7), spots = spiral(acts.length, 2.9);
      cells.push(`<g class="nx-d-cal" data-n="${d.n}"><title>${esc(iso)}: ${esc(plural(d.n, 'alert'))}, ${d.done} acted on, ${d.said} answered otherwise</title><path d="${hex(cx, cy, r)}"/><text x="${fixed(cx)}" y="${cy + (acts.length ? -3 : 4)}" text-anchor="middle">${Number(iso.slice(8))}</text>`
        + acts.map((k, j) => `<circle class="${k}" cx="${fixed(cx + spots[j][0])}" cy="${fixed(cy + 7 + spots[j][1])}" r="2.2"/>`).join('') + '</g>');
    }
    const height = top + Math.ceil((utc(end) - from) / 864e5 / 7 + .2) * row;
    // the node sends the newest of each list, so where a list came full its first day may have had more
    const first = [[alerts, 500], [actions, 2000]].filter(([l, most]) => l.length >= most).map(([l]) => local(l.reduce((a, b) => (Date.parse(b.ts) < Date.parse(a.ts) ? b : a)).ts)).sort().pop();
    const cut = first && utc(first) >= from ? new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric' }).format(utc(first)) : '';
    const svg = `<svg class="nx-d-month nx-chart" viewBox="0 0 340 ${height}" role="img" aria-label="Alerts by day">${'MTWTFSS'.split('').map((c, i) => `<text x="${28 + i * w}" y="12" text-anchor="middle">${c}</text>`).join('')}${cells.join('')}</svg>`;
    return { ...total, cut, svg };
  }
  function drawLedger() {
    if (NX.state.viewOnly) return `<p class="nx-d-say">${esc(NX.need(['token']) || 'This screen cannot read the alerts.')}</p>`;
    const held = NX.data.alerts, alerts = (held || []).slice(0, 200), actions = NX.data.actions || [], month = calendar(held || []), community = (NX.data.layers || {}).kind === 'community';
    const rho = extra && extra.rho, effect = ((extra && extra.effect) || {}).rules || [];
    // a count can hold the member nodes' alerts, and the list under it is always this node's own
    const members = rho && rho.counts ? rho.counts.includes('members') : community;
    const lead = rho && rho.alerts_act != null ? `Of ${plural(rho.alerts_act, 'alert')} that asked for something ${!members ? '' : (rho.counts || []).includes('own') ? 'here and on the member nodes ' : 'on the member nodes '}in the last ${rho.window_days} days, ${rho.acted} were acted on.` : '';
    const groups = new Map();
    for (const a of alerts) {
      const g = groups.get(a.rule_id) || { id: a.rule_id, list: [], k: [] };
      g.list.push(a); g.k.push(a.acted_at ? 'answered' : (a.buttons || []).length ? 'asked' : a.level === 'warn' || a.level === 'act' ? 'warn' : 'info');
      groups.set(a.rule_id, g);
    }
    const sorted = Array.from(groups, ([, one]) => one).sort((a, b) => b.list.length - a.list.length);
    const shown = more.rules ? sorted : sorted.slice(0, matchMedia('(max-width: 900px)').matches ? 9 : 12);
    const open = sorted.find(g => g.id === openAlert);
    const words = open ? `<ul class="nx-d-words">${open.list.slice(0, 6).map(a => {
      const notes = actions.filter(x => x.alert_id === a.id && x.note).map(x => `<p class="nx-d-ksub">${esc(x.note)}</p>`).join('');
      return `<li><span class="nx-d-ksub">${esc(day(a.ts))}, ${esc(time(a.ts))}</span><p>${esc(a.text)}</p>${notes}</li>`;
    }).join('')}</ul>` : '';
    // a rule's hue is its pack's layer, and white where the node shows no layer for that pack
    const about = id => { const mine = layers().filter(l => l.pack && l.pack === String(id).split('/')[0]); return (mine.find(l => l.issue) || mine[0] || {}).colour || 'none'; };
    const names = new Map([...alerts, ...effect].filter(x => x.name).map(x => [x.rule_id, x.name]));
    const called = id => names.get(id) || ruleName(id);
    const clusters = shown.map(g => `<li data-colour="${esc(about(g.id))}"><button type="button" class="nx-d-rule" data-rule="${esc(g.id)}" aria-expanded="${openAlert === g.id}">${cluster(g.k.slice(0, 37), g.k.length > 19 ? 5 : 6.4, 72)}<b>${g.list.length}</b> <span>${esc(called(g.id))}</span></button></li>`).join('');
    const worked = effect.filter(e => e.acted).map(e => `<li data-colour="${esc(about(e.rule_id))}">${cluster(Array.from({ length: Math.min(e.acted, 37) }, (_, i) => (i < e.cleared ? 'answered' : 'quiet')), e.acted > 19 ? 5 : 6.4, 72)}<b>${e.cleared}/${e.acted}</b> <span>${esc(called(e.rule_id))}</span>${e.already ? `<span class="nx-d-ksub">${esc(plural(e.already, 'time'))} it had already come back on its own</span>` : ''}</li>`).join('');
    return (lead ? `<p class="nx-d-say">${esc(lead)}</p>` : '')
      + (members && alerts.length ? '<p class="nx-d-say">The alerts listed below are this node’s own.</p>' : '')
      + (!held ? '<p class="nx-d-say">The node did not send its alerts just now.</p>' : !alerts.length ? `<p class="nx-d-say">${members ? 'This node has no alert of its own in its ledger.' : community ? 'This node has no alert in its ledger.' : 'This node has raised no alert yet.'}</p>` : '')
      + (held && !NX.data.actions ? '<p class="nx-d-say">The node did not send what was answered just now.</p>' : '')
      + (!held || (members && !alerts.length) ? '' : `<div class="nx-d-two nx-d-led"><div class="nx-screen nx-d-screen"><h3>The ledger, day by day</h3>${month.svg}<p class="nx-d-note">${month.done} acted on (filled dot), ${month.said} answered otherwise (outlined dot). A day with alerts is tinted.${month.cut ? ` The node sends only its newest alerts and answers here, so ${esc(month.cut)} and the days before it may have had more.` : ''}</p></div>`
      + (alerts.length ? `<div><h3>The last ${alerts.length} alerts, since ${esc(dated(alerts[alerts.length - 1].ts))}</h3><ul class="nx-d-rules">${clusters}</ul>`
        + (sorted.length > shown.length || more.rules ? `<button type="button" class="nx-chip" data-more="rules" aria-expanded="${!!more.rules}">${more.rules ? 'Show fewer kinds' : `Show ${plural(sorted.length - shown.length, 'more kind')}`}</button>` : '')
        + `<p class="nx-d-key">${cluster(['answered'], 9, 22)} answered ${cluster(['asked'], 9, 22)} asked ${cluster(['warn'], 9, 22)} warning ${cluster(['info'], 9, 22)} for information. Press one to read what it said.</p>${words}</div>` : '') + '</div>')
      + (worked ? `<section class="nx-d-worked"><div><h3>What worked, ${esc(String(extra.effect.days))} days</h3><p class="nx-d-note">Filled if it stayed away for ${esc(String(extra.effect.window_hours))} hours.</p></div><ul class="nx-d-rules">${worked}</ul></section>` : '');
  }

  /* ---- what can be used: five petals a layer ---- */
  const PETAL = { full: [[9, 0], [18, -10], [31, -10], [40, 0], [31, 10], [18, 10]] };
  const petal = (i, s) => {
    const a = (i * 72 - 90) * Math.PI / 180, c = Math.cos(a), n = Math.sin(a);
    return 'M' + PETAL.full.map(([x, y]) => `${fixed(50 + s * (x * c - y * n))} ${fixed(50 + s * (x * n + y * c))}`).join('L') + 'Z';
  };
  const answer = v => (v === true ? 'yes' : v === false ? 'no' : 'unsaid');
  const bloom = (u, s = 1) => `<svg class="nx-d-bloom" viewBox="0 0 100 100" aria-hidden="true" focusable="false">${PETALS.map(([k], i) => `<path class="nx-d-leaf" data-q="${k}" data-v="${answer(u[k])}" d="${petal(i, s)}"/>`).join('')}<path class="nx-d-core" d="${hex(50, 50, 4.4)}"/></svg>`;
  function drawUse() {
    const list = layers().filter(l => l.usable);
    if (!list.length) return '<p class="nx-d-say">This node has no layer to judge yet.</p>';
    const of = w => list.filter(l => l.usable.word === w);
    const card = l => {
      const u = l.usable, short = PETALS.filter(([k]) => u[k] !== true).map(([k, , not]) => (k === 'whole' && u[k] == null ? 'gaps not known' : k === 'agrees' && u[k] == null ? 'no second source' : not));
      const lines = PETALS.map(([k, yes]) => `<li data-v="${answer(u[k])}">${esc(yes)}: ${esc(u[k] === true ? 'yes' : u[k] === false ? 'no' : 'the source does not say')}</li>`).join('');
      const licence = l.licence && l.licence.name ? `<li>Terms: ${esc(l.licence.name)}${l.licence.credit ? `, ${esc(say(l.licence.credit))}` : ''}</li>` : '';
      const under = say((l.figure || {}).label) || (l.time && say(l.time.word));
      const verdict = l.state === 'absent' || (!under && !u.dated) && !short.length ? 'nothing to judge yet' : short.length ? short.join(', ') : 'All five hold';
      return `<li data-layer="${esc(l.key)}"><details class="nx-d-use"${more['use-' + l.key] ? ' open' : ''}><summary data-use="${esc(l.key)}">${bloom(u)}<b>${esc(say(l.name))}</b>${under ? `<span class="nx-d-ksub">${esc(under)}</span>` : ''}<span class="nx-d-ksub">${esc(verdict)}</span></summary><ul class="nx-d-terms">${lines}${licence}</ul></details></li>`;
    };
    const [a, b, c] = GROUPS.map(([w]) => of(w).length);
    const [first, ...others] = GROUPS.filter(([w]) => of(w).length).map(([w, title]) => `<section class="nx-d-group" data-word="${w}"><h3>${title} <span>${of(w).length}</span></h3><ul class="nx-d-uses">${of(w).map(card).join('')}</ul></section>`);
    return `<p class="nx-d-say">${a} of ${list.length} can be used as they are, ${b} with care, and ${c} not yet. Each flower has five petals, one for each question. Press a name to see more.</p>`
      + `<div class="nx-d-usetop"><div class="nx-d-flower"><svg class="nx-d-keyflower nx-chart" viewBox="-165 -14 400 132" role="img" aria-label="The five questions">${PETALS.map((p, i) => `<path class="nx-d-leaf" data-v="unsaid" d="${petal(i, 1)}"/>`).join('')}<path class="nx-d-core" d="${hex(50, 50, 4.4)}"/><text x="50" y="0" text-anchor="middle">it has a date</text><text x="96" y="40">it is on time</text><text x="80" y="106">it has no gaps</text><text x="22" y="106" text-anchor="end">a second source agrees</text><text x="4" y="40" text-anchor="end">you may use it</text></svg>`
      + `<p class="nx-d-key">${[['yes', 'yes'], ['no', 'no'], ['unsaid', 'the source does not say']].map(([v, word]) => `<span><svg class="nx-d-one" viewBox="0 0 14 16" aria-hidden="true"><path class="nx-d-leaf" data-v="${v}" d="${hex(7, 8, 6.5)}"/></svg> ${word}</span>`).join('')}</p></div>${first || ''}</div>` + others.join('') + howTo('use');
  }

  /* ---- what counts as now ---- */
  const nowBody = () => (quiet && quietBody) || NX.data.layers || {};
  const stateOf = l => {
    const t = l.time || {};
    if (!t.at) return { word: 'no reading', k: 'none' };
    if (t.status === 'once') return { word: 'once', k: 'held' };
    if (t.status === 'due' || t.status === 'history') return { word: 'due again', k: 'due' };
    return t.this_hour ? { word: 'this hour', k: 'hour' } : { word: 'on time', k: 'on' };
  };
  /* The dial. Now is in the middle and age goes outwards, a ring for each of an hour, a day, a month, a year and older.
     The top slot is left empty for the ring words. */
  const EDGES = [0, 36e5, 864e5, 31 * 864e5, 367 * 864e5, 1500 * 864e5], BANDS = ['1 h', 'today', 'month', 'year', 'older'];
  const C = 180, R0 = 30, BAND = 28;
  function reach(ms) {
    const k = EDGES.findIndex(e => ms <= e);
    if (ms <= 0) return R0;
    return R0 + BAND * (k < 0 ? BANDS.length : k - 1 + (ms - EDGES[k - 1]) / (EDGES[k] - EDGES[k - 1]));
  }
  function dialOf(all, states, as_of) {
    const slots = Math.max(8, all.length + 1), widest = Math.tan(Math.PI / slots) * .85;
    const top = Math.max(2 * Math.PI / slots, Math.PI / 5), step = (2 * Math.PI - 2 * top) / Math.max(slots - 2, 1);
    const spokes = all.map((l, i) => {
      const a = all.length > 1 ? top + i * step : Math.PI, sin = Math.sin(a), cos = -Math.cos(a);
      const at = (along, side = 0) => `${fixed(C + along * sin - side * cos)} ${fixed(C + along * cos + side * sin)}`;
      const age = Math.max(0, as_of - Date.parse(l.time.at)), due = Date.parse(l.time.due) - Date.parse(l.time.at);
      const tip = Math.max(reach(due || 0), R0 + 9), read = Math.max(R0 + 6, reach(age)), len = tip - R0, w = Math.min((R0 + .7 * len) * widest, 30);
      const petal_ = `M${at(R0)}L${at(R0 + .2 * len, -.6 * w)}L${at(R0 + .7 * len, -w)}L${at(tip)}L${at(R0 + .7 * len, w)}L${at(R0 + .2 * len, .6 * w)}Z`;
      const r = Math.max(3.5, Math.min(6.5, R0 * widest * 1.2));
      const [x, y] = at(read).split(' ').map(Number), [nx, ny] = at(R0 + BAND * BANDS.length + 14).split(' ').map(Number);
      return `<path class="nx-d-wedge" data-state="${states[i].k}" d="${petal_}"/>`
        + (read > tip + 2 ? `<path class="nx-d-spoke" data-state="${states[i].k}" d="M${at(tip)}L${at(read)}"/>` : '')
        + `<path class="nx-d-end" data-state="${states[i].k}" d="${hex(x, y, r)}"/><text x="${fixed(nx)}" y="${fixed(ny + 4)}" text-anchor="middle">${i + 1}</text>`;
    }).join('');
    const rings = BANDS.map((name, i) => `<circle class="nx-d-ring" cx="${C}" cy="${C}" r="${R0 + (i + 1) * BAND}"/><text class="nx-d-ringname" x="${C}" y="${fixed(C - R0 - (i + .5) * BAND + 3.5)}" text-anchor="middle">${name}</text>`).join('');
    return `<svg class="nx-d-radial nx-chart" viewBox="-12 -12 384 384" role="img" aria-label="How long ago each was read">${rings}`
      + `<path class="nx-d-mid" data-at="${C} ${C} ${R0}" d="${hex(C, C, R0 - 7)}"/><text class="nx-d-ringname" x="${C}" y="${C + 3.5}" text-anchor="middle">now</text>${spokes}</svg>`;
  }
  const HOW = {
    week: 'Each distance has its own height, so a quiet one is still seen beside a loud one. A dot is an hour with no reading. A ringed hexagon, where there is one, marks the top hour of the week.',
    use: 'A layer is usable when it has a date, is on time, you are free to use it, and it either has no gaps or a second source agrees with it. With no date it is not yet. Any other one is to be used with care.',
    now: 'Now is in the middle and time goes outwards. A petal runs to the moment a new reading is due. The hexagon is the last reading, and one past the tip of its petal is due again. A source read once has no such moment.',
  };
  const howTo = key => `<details class="nx-d-read-this"${more['how-' + key] ? ' open' : ''}><summary data-how="${key}">how to read this</summary><p>${HOW[key]}</p></details>`;

  function drawNow() {
    const body = nowBody(), all = (body.layers || []).filter(l => l.time && l.time.at), as_of = Date.parse(body.as_of);
    if (!all.length) return '<p class="nx-d-say">This node has nothing dated yet.</p>';
    const states = all.map(stateOf), count = k => states.filter(s => s.k === k).length, hour = count('hour'), on = count('on'), due = count('due');
    const dial = dialOf(all, states, as_of);
    const rows = all.map((l, i) => `<li><span class="nx-d-num">${i + 1}</span><span class="nx-d-rname">${esc(say(l.name))}<span class="nx-d-ksub">${esc(COVER[l.time.beat] ? `covers ${COVER[l.time.beat]}` : say(l.time.word))}</span></span><span class="nx-d-state" data-state="${states[i].k}"><i class="nx-d-sw" data-state="${states[i].k}"></i> ${states[i].word}</span><span class="nx-d-ksub nx-d-last">last read ${esc(when(l.time.at))}</span></li>`).join('');
    return `<p class="nx-d-say">Right now ${hour} are from the last hour, ${on} are inside their own time and ${due} ${due === 1 ? 'is' : 'are'} due again.</p>`
      + '<p class="nx-d-note">On Now, fresh is the last hour. Everything else keeps the time its source sets, and says which.</p>'
      + `<fieldset class="nx-d-quiet"><legend>If they all went quiet for</legend>${QUIET.map(([q, name]) => `<button type="button" class="nx-chip" data-quiet="${q}" aria-pressed="${quiet === q}">${name}</button>`).join('')}</fieldset>`
      + (quietFail ? '<p class="nx-d-say">The node did not answer that question.</p>' : '')
      + `<div class="nx-d-two"><div>${dial}</div><ol class="nx-d-rows">${rows}</ol></div>`
      + `<p class="nx-d-note">${stamp(NX.silent() ? 'held' : 'live', NX.caps('as of ' + when(body.as_of)))} </p>${howTo('now')}`;
  }

  /* what each pack shows, in full: Now has only a line for each and leads here */
  function drawPacks() {
    NXPacks.learn();
    const all = NXPacks.groups();
    if (!all.length) return '<p class="nx-d-say">No pack on this node has a reading to show here.</p>';
    return `<p class="nx-d-say">${all.length === 1 ? 'One pack shows its own readings.' : `${num(all.length, 0)} packs show their own readings.`}</p><div class="nx-d-packs">${NXPacks.tiles()}</div>`;
  }

  /* ---- the page ---- */
  const DRAWS = { read: drawRead, week: drawWeek, who: drawWho, age: drawAge, ledger: drawLedger, use: drawUse, now: drawNow, packs: drawPacks };
  const FOLD = ['who', 'age', 'ledger', 'use', 'now', 'packs'];
  function shell() {
    const kind = (NX.data.layers || {}).kind;
    const yesterday = local(new Date(Date.parse((NX.data.layers || {}).as_of) - 864e5).toISOString());
    return `<header class="nx-d-head"><p class="nx-kick">DATA · EVERYTHING THIS NODE HOLDS, AS IT READS IT</p><h1 id="nx-data-h" tabindex="-1">Every reading, drawn.</h1>`
      + `<p class="nx-small">One day of it is an open file: <a href="/export?day=${yesterday}">GET /export?day=${yesterday}</a></p><p class="nx-small" id="nx-data-late" role="status" hidden></p></header>`
      + `<nav class="nx-tabs nx-d-jump" aria-label="Parts of Data">${PARTS.map(([k, , short]) => `<a class="nx-tab" data-open="${k}" href="#nx-data-${k}">${short}</a>`).join('')}</nav>`
      + PARTS.map(([k, title], i) => `<section class="nx-mod nx-d-mod" id="nx-data-${k}"><h2 class="nx-mh"><span>${NX.caps(title)}</span><span class="nx-ix">// MOD-0${i + 1}</span>${FOLD.includes(k) ? `<button type="button" class="nx-chip nx-d-open" id="nx-data-open-${k}" data-open="${k}" aria-expanded="false" aria-label="Open ${title}" hidden>Open</button>` : ''}</h2><div class="nx-in" id="nx-data-in-${k}"></div></section>`).join('')
      + `<ul class="nx-d-more"><li><a href="?layout=report#week">The weekly report</a></li>${kind === 'community' ? '<li><a href="/workbench">The Workbench</a></li>' : ''}</ul>`;
  }
  function part(k) {
    let html = DRAWS[k]();
    const el = drawnBy('in-' + k), lede = html.match(/<p class="nx-d-say"[\s\S]*?<\/p>/);
    /* on a phone the longer parts stay shut under their first sentence until somebody asks */
    const shut = FOLD.includes(k) && !more['open-' + k] && matchMedia('(max-width: 720px)').matches && !!lede && html.length > lede[0].length;
    if (FOLD.includes(k)) drawnBy('open-' + k).hidden = !shut;
    if (shut) html = lede[0];
    if (drawn[k] === html) return;
    const at = document.activeElement, key = at && at.dataset && el.contains && el.contains(at) ? ['kind', 'more', 'rule', 'quiet', 'week', 'use', 'how'].map(n => (at.dataset[n] != null ? `[data-${n}="${CSS.escape(at.dataset[n])}"]` : '')).join('') : '';
    el.innerHTML = drawn[k] = html;
    if (key) { const back = el.querySelector(key); if (back) back.focus({ preventScroll: true }); }
  }
  /* A sensor's name opens at what it sends: among the models if it is one, and if it is no longer listed, saying so.
     A model, a map or a satellite may be named only among the last readings, so nothing is called gone before they are in. */
  function seek() {
    if (named === null || !Array.isArray(issues().stations)) return;
    /* a link can name an issue, a layer or a pack's own part here: that is not a sensor, and opens Data as it is */
    const known = [...Object.keys(issues().issues || {}), ...layers().map(l => l.key), ...Object.keys(metrics()), ...(issues().sections || []).map(x => x.id)];
    if (known.includes(named)) { named = null; return; }
    const s = heard().find(x => String(x.sensor_id) === named);
    if (!s && !extra) return;
    const row = s ? null : (extra.obs || []).find(r => String(r.sensor_id) === named);
    want = row || (s && ['model', 'map'].includes(s.kind)) ? 'age' : 'read';
    if (s) lit = Object.keys(s.read || {})[0] || lit; else if (extra.obs && !row) gone = named;
    more['open-' + want] = true;
    named = null;
    requestAnimationFrame(arrive);
  }
  function draw() {
    if (!NX.data.layers) return;
    const by = NX.auth().authorization;
    if (reader && reader !== by) { extra = asked = null; if (quiet) wait(quiet); }     /* what one token read is not kept for a screen that lost it */
    reader = by;
    seek();
    const kind = NX.data.layers.kind;
    if (stampAt !== kind) { $('nx-data').innerHTML = shell(); stampAt = kind; drawn = {}; }
    if (asked !== `${NX.data.layers.as_of} ${by}`) load(); else late();
    for (const k of Object.keys(DRAWS)) part(k);
  }
  let missedOwn = false;
  function late() {
    const { alerts, actions } = NX.state.missed, line = drawnBy('late');
    line.hidden = !(missedOwn || alerts || actions);
    line.textContent = line.hidden ? '' : NX.LATE;
  }
  let loads = 0;
  async function load() {
    const key = NX.auth().authorization, mine = ++loads;
    asked = `${NX.data.layers.as_of} ${key}`;
    const names = Object.keys(metrics());
    const was = extra || { series: {} }, reads = 'days obs rho effect predict'.split(' '), at = { days: 'issues/days?days=7', obs: 'observations' };
    const [own, series] = await Promise.all([Promise.all(reads.map(k => NX.kept(at[k] || k, was[k]))),
      Promise.all(names.map(m => NX.kept(`series?metric=${encodeURIComponent(m)}&hours=24`, was.series[m])))]);
    if (mine !== loads) return;
    if (NX.auth().authorization !== key) return draw();   /* the node refused the token on the way: what it read goes now, and the page asks again as who is left */
    extra = { ...Object.fromEntries(reads.map((k, i) => [k, own[i][0]])), series: Object.fromEntries(names.map((m, i) => [m, series[i][0]])) };
    missedOwn = own.concat(series).some(([, missed]) => missed);
    late();
    seek();
    for (const k of Object.keys(DRAWS)) part(k);
    arrive();
  }
  /* what stands above a part changes its height as the answers come, so the page goes there after they have */
  function arrive() {
    if (!want || !extra) return;
    drawnBy(want).scrollIntoView();
    want = null;
  }

  /* ---- what a person presses ---- */
  function hour(key, i) {
    const g = geo[key];
    hourAt[key] = i = Math.max(0, Math.min(g.n - 1, i));
    const range = drawnBy('range-' + key), text = readout(key, i);
    range.value = i; range.setAttribute('aria-valuetext', text);
    drawnBy('out-' + key).textContent = text; drawnBy('cur-' + key).innerHTML = cursor(key, i);
  }
  async function wait(q) {
    const mine = ++quietSeq;                               /* a late answer to an earlier press is not this one's */
    quiet = q; quietFail = false; quietBody = null;
    part('now');
    if (!q) return;
    try { const body = await NX.get('layers?quiet=' + q); if (mine === quietSeq) quietBody = body; } catch (e) { if (mine === quietSeq) quietFail = true; }
    if (mine === quietSeq) part('now');
  }
  function click(e) {
    const on = e.target.closest('[data-open], [data-kind], [data-more], [data-rule], [data-quiet], [data-use], [data-how], [data-plot]');
    if (!on) return;
    const d = on.dataset;
    if (d.plot != null) return point(e);
    if (d.open != null) { more['open-' + d.open] = true; if (DRAWS[d.open]) part(d.open); return; }
    if (d.kind != null) { lit = lit === d.kind ? null : d.kind; if (lit) more['open-who'] = true; part('read'); part('who'); if (on.className === 'nx-d-kind' && lit) drawnBy('who').scrollIntoView(); }
    else if (d.more != null) { more[d.more] = !more[d.more]; for (const k of ['read', 'age', 'ledger']) part(k); }
    else if (d.rule != null) { openAlert = openAlert === d.rule ? null : d.rule; part('ledger'); }
    else if (d.quiet != null) wait(d.quiet);
    else if (d.use != null) more['use-' + d.use] = !more['use-' + d.use];          /* the card opens itself; this remembers it */
    else if (d.how != null) more['how-' + d.how] = !more['how-' + d.how];
  }
  function point(e) {
    const on = e.target.closest('[data-plot]');
    if (!on) return;
    const key = on.dataset.plot, g = geo[key], box = on.getBoundingClientRect();
    if (!g || !box.width) return;
    const at = (e.clientX - box.left) / box.width * g.W;
    hour(key, Math.round((at - g.x0) / (g.x1 - g.x0) * (g.n - 1)));
  }
  let wired = false;
  function open(section, rest) {
    if (!wired) {
      wired = true;
      section.addEventListener('click', click);
      section.addEventListener('input', e => { const on = e.target.closest('[data-week]'); if (on) hour(on.dataset.week, Number(on.value)); });
      section.addEventListener('pointermove', point);
      matchMedia('(max-width: 720px)').addEventListener('change', () => draw());
    }
    const to = rest && rest[0] && PARTS.some(([k]) => k === rest[0]) ? rest[0] : null;
    if (to) { want = to; more['open-' + to] = true; requestAnimationFrame(arrive); }          /* a shut part opens */
    const sensor = !to && rest && rest.length === 1 && rest[0];
    named = gone = null;
    if (sensor) { try { named = decodeURIComponent(sensor); } catch (e) { named = sensor; } }
  }
  NX.on('names', () => { if (drawn.packs) part('packs'); });
  NX.door('data', { title: 'data', open, draw, close() {} });
  return { draw };
})();
