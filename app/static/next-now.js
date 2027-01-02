/* Now: the sentence on top with the one thing to do, inside beside outside, the layer that stands open with its dials and
   its day, and one line for each pack. A community node says who should take care, and what needs care to who looks after it. */
const NXNow = (() => {
  const $ = id => document.getElementById(id), { esc, say, num, when, time } = NX, { turn, hexa, stamp, day, called } = NXPacks;
  const STATE = { act: 'act now', notable: 'worth a look', quiet: 'no alert', context: 'for context', none: 'not read' };
  const KIND = { spike: 'a sudden rise', unusual: 'higher than usual for this hour', sustained: 'high for an hour', danger: 'dangerous' };
  const STAGE = { done: 'acted', not_now: 'acknowledged', doesnt_fit: 'dismissed' };
  const LOCKED = 'This screen cannot answer yet. Ask whoever set up the node to unlock it, or answer on Telegram.';
  const SILENT = 'The node did not answer. Check that this screen is on the same network, then try again.';
  const NARROW = '(max-width: 1180px)', PHONE = '(max-width: 560px)', NAME = 'planetai_actor';

  let chosen = null, lit = null, hour = null;               /* the layer that stands open, the distance pressed, the hour read */
  let sending = false, fault = null, asked = null, noting = null, typed = '';   /* an answer on its way, and the words being typed */
  let howOpen = false;                                      /* "How to read this" stays as the reader left it */
  const taken = {}, mine = new Set();                       /* answers the node took from this page */
  const stood = id => { const e = ((body().events || {}).open || []).find(x => x.id === Number(id)); return e && e.answer ? e.answer.ts : null; };   /* the hour of the answer an event has */

  /* ---- what the node says ---- */
  const body = () => NX.data.issues || {};
  /* A community node leaves its own rooms out of Now, for whoever looks after it as for a visitor: a layer read only
     there has no figure here. */
  const inside = issue => community() && !!issue && issue.headline === 'room';
  const layers = () => ((NX.data.layers || {}).layers || []).map(l => { const issue = issueOf(l); return inside(issue) ? { ...l, figure: null, lines: [], state: 'absent', reason: issue.sentence } : l; });
  const layer = () => layers().find(l => l.key === chosen);
  const community = () => (NX.data.layers || {}).kind === 'community';
  const issueOf = l => (l && l.issue && (body().issues || {})[l.issue]) || null;
  const lead = () => { const key = (body().lead || {}).issue || body().headline; return { key, issue: (body().issues || {})[key] || null }; };
  const label = d => say(Object.fromEntries(Object.entries(body().labels || {}).map(([tongue, words]) => [tongue, words[d]]))) || d;
  const some = list => Array.isArray(list) && list.some(v => v != null);
  const distances = issue => (body().distances || []).filter(d => d !== 'room' || !community());
  const read = issue => distances(issue).some(d => (issue.stack || {})[d] || some((issue.series || {})[d]));

  function first() {
    const key = lead().key, all = layers();
    return (all.find(l => key && l.issue === key) || all.find(l => l.figure) || all[0] || {}).key || null;
  }

  /* ---- one scale for the dials and the day: wide enough for every figure the node serves for them, and for the limit.
     An hour far above the rest is left out of it, or the rest would lie flat: the day cuts it at the top and writes its figure. ---- */
  function scale(issue) {
    const now = [], hours = [], up = (a, b) => a - b;
    const take = (to, v) => { if (v != null && Number.isFinite(Number(v))) to.push(Number(v)); };
    for (const d of distances(issue)) { take(now, ((issue.stack || {})[d] || {}).value); ((issue.series || {})[d] || []).forEach(v => take(hours, v)); }
    take(now, (issue.line || {}).value);
    hours.sort(up);
    const all = [...now, ...hours].sort(up), low = all[0], usual = [...now, ...hours.slice(0, Math.ceil(hours.length * .95))].sort(up).pop();
    const near = all.filter(v => v <= low + 3 * (usual - low)).pop(), high = near > low ? near : all[all.length - 1];
    return { low, high, flat: !(high > low), at: v => (high > low ? Math.min(1, (v - low) / (high - low)) : .5) };
  }
  const arc = (from, to) => `M${turn(36, 36, 30, from)}A30 30 0 ${to - from > 180 ? 1 : 0} 1 ${turn(36, 36, 30, to)}`;
  const spot = (cls, at, r, more = '') => { const [x, y] = at.split(' '); return `<circle class="${cls}"${more} cx="${x}" cy="${y}" r="${r}"/>`; };

  /* ---- marks ---- */
  const caps = NX.caps;
  const from = f => (f.provenance === 'model' ? 'a model' : f.source || ((f.sensors || []).length ? `${f.sensors.length} sensor${f.sensors.length === 1 ? '' : 's'}` : ''));
  const amount = (issue, v) => `${num(v, issue.dp)} ${issue.unit || ''}`.trim();

  /* ---- the dials ---- */
  /* what a dial measures: the drawing next.html holds for it, or the node's own sign */
  const sign = id => ($('nx-signs').innerHTML.includes(`id="nx-in-${id}"`) ? `#nx-in-${id}` : `static/signs.svg#sign-${id}`);
  function dial(issue, d, s, l) {
    const f = (issue.stack || {})[d], line = issue.line, degrees = v => -135 + 270 * s.at(v), has = !!f && f.value != null;
    const mark = (cls, x, v, anchor) => `<text class="${cls}" data-mark x="${x}" y="71.5" text-anchor="${anchor}">${esc(num(v, issue.dp))}</text>`;
    const on = has && !s.flat ? degrees(f.value) : 0, band = `M${turn(36, 36, 30, -135)}A30 30 0 ${on > 45 ? 1 : 0} 1 ${turn(36, 36, 30, on)}L${turn(36, 36, 23, on)}A23 23 0 ${on > 45 ? 1 : 0} 0 ${turn(36, 36, 23, -135)}Z`;
    const drawn = !has || s.flat ? '' : `<path class="nx-band" d="${band}"/><path class="nx-arc" d="${arc(-135, degrees(f.value))}"/>`
      + (line ? `<path class="nx-tick" d="M${turn(36, 36, 23, degrees(line.value))}L${turn(36, 36, 36, degrees(line.value))}"/>` : '')
      + `<path class="nx-knob" d="${hexa(...turn(36, 36, 30, degrees(f.value)).split(' ').map(Number), 5.2)}"/>`
      + (line && line.value === s.low ? '' : mark('nx-end', 1, s.low, 'start')) + (line ? mark('nx-at', 36, line.value, 'middle') : '')
      + (line && line.value === s.high ? '' : mark('nx-end', 71, s.high, 'end'));
    const face = `<span class="nx-dface"><svg viewBox="0 0 72 76" aria-hidden="true" focusable="false"><path class="nx-track" d="${arc(-135, 135)}"/>`
      + `<use class="nx-in-sign" href="${esc(sign(l.issue))}" x="24" y="23" width="24" height="24"/>${drawn}</svg></span>`;
    if (!has) return `<div class="nx-dial none"><span class="nx-dname">${esc(caps(label(d)))}</span> ${face} <span class="nx-dsub">${some((issue.series || {})[d]) ? 'silent now' : 'no reading here'}</span></div>`;
    return `<button type="button" class="nx-dial" data-dial="${esc(d)}" aria-pressed="${lit === d}" data-key="dial-${esc(d)}"><span class="nx-dname">${esc(caps(label(d)))}</span> ${face} `
      + `<span class="nx-fig"><b>${esc(num(f.value, issue.dp))}</b> <span>${esc(issue.unit)}</span></span> <span class="nx-dsub">${esc(from(f))}</span> ${stamp(f.provenance)}</button>`;
  }

  /* ---- the day: the hours the node served, one line for each distance, each hour placed by its own time. An hour nobody
     read is a gap. Where the hours reach back past a day, `oldest` is the first one still inside it. ---- */
  const X0 = 40, TOP = 20, FLOOR = 262, SPAN = 23 * 36e5;
  let X1 = 463;                                             /* a phone has a narrower plot, so its words keep their size */
  const oldest = issue => { const b = issue.buckets || [], end = Date.parse(b[b.length - 1]); return Math.max(0, b.findIndex(x => end - Date.parse(x) < 864e5)); };
  const days = issue => distances(issue).filter(d => some(((issue.series || {})[d] || []).slice(oldest(issue))));
  const index = issue => { const i = (issue.buckets || []).indexOf(hour); return i < oldest(issue) ? (issue.buckets || []).length - 1 : i; };
  const across = issue => { const b = issue.buckets, end = Date.parse(b[b.length - 1]); return t => X0 + (X1 - X0) * (Date.parse(t) - end + SPAN) / SPAN; };
  /* round figures under and over everything served, for the lines across the plot */
  function axis(s) {
    /* figures a rounding error apart are one figure: a step that small would not move the scale */
    const span = s.high - s.low, range = span > 1e-9 * Math.max(Math.abs(s.high), Math.abs(s.low)) ? span : Math.abs(s.high) || 1, ten = 10 ** Math.floor(Math.log10(range / 3)), step = ten * [1, 2, 5, 10].find(k => ten * k >= range / 3);
    const low = Math.floor(s.low / step) * step, high = Math.ceil(s.high / step) * step, top = high > low ? high : low + step, places = step < 1 ? Math.ceil(-Math.log10(step)) : 0;
    /* the lines are counted before they are drawn: a range has five at most, and one past what a number can hold has none */
    const steps = Math.round((top - low) / step), ticks = steps < 12 ? Array.from({ length: steps + 1 }, (_, i) => low + i * step) : [];
    return { y: v => FLOOR - (FLOOR - TOP) * Math.min(1, (v - low) / (top - low)), top, ticks, places };
  }
  const shown = (issue, all) => (all.includes(lit) ? lit : all[0]);
  function runs(issue, d, x, y) {
    const b = issue.buckets, out = [];
    let run = null;
    (issue.series[d] || []).forEach((v, i) => {
      if (i < oldest(issue) || v == null) { run = null; return; }
      if (!run || Date.parse(b[i]) - Date.parse(b[i - 1]) !== 36e5) out.push(run = []);
      run.push([x(b[i]).toFixed(1), y(v).toFixed(1), i]);
    });
    return out;
  }
  function track(issue, d, x, y, filled) {
    const on = lit === d ? ' lit' : '', all = runs(issue, d, x, y), lines = all.filter(r => r.length > 1);
    const area = d === filled ? lines.map(r => `<path class="nx-area" d="M${r[0][0]} ${FLOOR}L${r.map(p => p[0] + ' ' + p[1]).join('L')}L${r[r.length - 1][0]} ${FLOOR}Z"/>`).join('') : '';
    return area + (lines.length ? `<path class="nx-day${on}" data-distance="${esc(d)}" d="${lines.map(r => 'M' + r.map(p => p[0] + ' ' + p[1]).join('L')).join('')}"/>` : '')
      + all.filter(r => r.length === 1).map(r => `<circle class="nx-lone${on}" data-distance="${esc(d)}" cx="${r[0][0]}" cy="${r[0][1]}" r="3"/>`).join('');
  }
  /* the name of each line at its end, moved apart where two would lie on each other */
  function ends(issue, all, x, y) {
    const items = all.map(d => { const v = issue.series[d]; let i = v.length - 1; while (v[i] == null) i--; return { d, x: x(issue.buckets[i]), y: y(v[i]), words: label(d) }; });
    if (issue.line) items.push({ d: 'line', x: X1, y: y(issue.line.value), words: 'the line' });
    items.sort((a, b) => a.y - b.y);
    let last = TOP - 18;
    items.forEach(it => { it.at = Math.max(it.y, last + 17); last = it.at; });
    let low = FLOOR;
    for (let i = items.length - 1; i >= 0; i--) { items[i].at = Math.min(items[i].at, low); low = items[i].at - 17; }
    return items.map(it => `<g class="nx-endl" data-end="${esc(it.d)}"><path d="M${it.x.toFixed(1)} ${it.y.toFixed(1)}L${X1 + 10} ${it.at.toFixed(1)}"/><path class="nx-pt" d="${hexa(it.x, it.y, 3.5)}"/>`
      + `<text x="${X1 + 14}" y="${it.at.toFixed(1)}" dy=".35em">${esc(it.words)}</text></g>`).join('');
  }
  /* the times the node asked about this, under the hours */
  function asksOf(issue, key) {
    const events = body().events || {}, x = across(issue), start = Date.parse(issue.buckets[issue.buckets.length - 1]) - SPAN;
    return [...(events.open || []), ...(events.recent || [])].filter(e => e.issue === key && Date.parse(e.opened_at) >= start)
      .map(e => ({ x: Math.min(X1, x(e.opened_at)), act: e.level === 'act' }));
  }
  function asksRow(found) {
    if (!found.length) return '';
    const seen = {};
    return `<text class="nx-ax" x="${X0 - 8}" y="${FLOOR + 40}" text-anchor="end">asks</text>` + found.map(a => {
      const k = Math.round(a.x / 12), n = seen[k] = (seen[k] || 0) + 1;
      return `<path class="nx-askmark${a.act ? ' act' : ''}" d="${hexa(a.x, FLOOR + 24 + 13 * n, 5.5)}"/>`;
    }).join('');
  }
  /* the hours cut at the top: one figure, the highest, for those that stand close together */
  function overs(issue, all, x, top) {
    const found = [];
    issue.buckets.forEach((t, i) => all.forEach(d => {
      const v = issue.series[d][i], last = found[found.length - 1], at = x(t);
      if (v == null || i < oldest(issue) || !(v > top)) return;
      if (!last || at - last.to > 44) found.push({ to: at, x: at, v }); else { last.to = at; if (v > last.v) { last.v = v; last.x = at; } }
    }));
    return found;
  }
  const cutAt = (x, y) => `<path class="nx-cut" d="M${(x - 5).toFixed(1)} ${y + 5}l10 -5m-10 10l10 -5"/>`;
  const handAt = issue => { const x = across(issue)(issue.buckets[index(issue)]).toFixed(1); return `<path class="nx-hand" d="M${x} ${TOP}L${x} ${FLOOR}"/>`; };
  const hours = (issue, i) => days(issue).map(d => { const v = issue.series[d][i]; return [d, label(d), v == null ? 'no reading' : num(v, issue.dp)]; });
  const spoken = issue => { const i = index(issue); return [when(issue.buckets[i]), ...hours(issue, i).map(h => `${h[1]} ${h[2]}`)].join(', '); };
  const swatch = d => `<svg class="nx-sw" data-distance="${esc(d)}" viewBox="0 0 10 12" aria-hidden="true" focusable="false"><path d="M5 .8L9.3 3.3V8.7L5 11.2L.7 8.7V3.3Z"/></svg>`;
  const readout = issue => { const i = index(issue); return `<b class="nx-rh">${esc(when(issue.buckets[i]))}</b> ` + hours(issue, i).map(h => `<span class="nx-r" data-distance="${esc(h[0])}">${swatch(h[0])} ${esc(h[1])} <b>${esc(h[2])}</b></span> `).join('') + esc(issue.unit); };
  function chart(issue, s, key) {
    const all = days(issue), b = issue.buckets || [];
    if (!all.length || !b.length) return '';
    const phone = matchMedia(PHONE).matches, every = phone ? 6 : 3;
    X1 = phone ? 262 : 463;
    const x = across(issue), a = axis(s), y = a.y, over = overs(issue, all, x, a.top), filled = shown(issue, all), line = issue.line, asks = asksOf(issue, key);
    const end = b.length - 1, start = Date.parse(b[end]) - SPAN, half = (X1 - X0) / 46;
    const grid = a.ticks.map(v => `<path class="nx-grid" d="M${X0} ${y(v).toFixed(1)}L${X1} ${y(v).toFixed(1)}"/>`
      + (line && Math.abs(y(v) - y(line.value)) < 14 ? '' : `<text class="nx-ax nx-ay" data-mark x="${X0 - 8}" y="${y(v).toFixed(1)}" dy=".35em">${esc(num(v, a.places))}</text>`)).join('');
    let foot = '';
    for (let h = 0; h < 24; h++) {
      const at = X0 + (X1 - X0) * h / 23, iso = new Date(start + h * 36e5).toISOString(), named = h % every === 0 && h < 22;
      foot += `<path class="nx-xt" d="M${at.toFixed(1)} ${FLOOR}v${named ? 6 : 3}"/>` + (named ? `<text class="nx-ax" data-mark x="${at.toFixed(1)}" y="${FLOOR + 20}" text-anchor="middle">${esc(time(iso).slice(0, 2))}</text>` : '');
    }
    foot += `<text class="nx-ax nx-now-t" data-mark x="${X1}" y="${FLOOR + 20}" text-anchor="middle">${esc(time(b[end]))}</text>`;
    const red = line ? `<path class="nx-limit" d="M${X0 - 4} ${y(line.value).toFixed(1)}L${X1} ${y(line.value).toFixed(1)}"/><text class="nx-at" data-mark x="${X0 - 8}" y="${y(line.value).toFixed(1)}" dy=".35em" text-anchor="end">${esc(num(line.value, issue.dp))}</text>` : '';
    return `<div class="nx-hours"><svg class="nx-chart" viewBox="0 0 ${X1 + 114} ${asks.length ? 326 : 290}" role="img" aria-label="The last day, one line for each distance. The hour slider below reads it.">`
      + grid + `<path class="nx-base" d="M${X0} ${FLOOR}L${X1} ${FLOOR}"/>` + track(issue, filled, x, y, filled) + all.filter(d => d !== filled).map(d => track(issue, d, x, y)).join('')
      + over.map(o => cutAt(o.x, TOP + 6) + `<text class="nx-over" x="${o.x.toFixed(1)}" y="${TOP - 6}" text-anchor="${o.x > X1 - 24 ? 'end' : 'middle'}">${esc(num(o.v, issue.dp))}</text>`).join('')
      + red + ends(issue, all, x, y) + foot + asksRow(asks) + handAt(issue)
      + b.map((t, i) => (i < oldest(issue) ? '' : `<rect class="nx-cellhour" data-hour="${i}" x="${(x(t) - half).toFixed(1)}" y="${TOP}" width="${(2 * half).toFixed(1)}" height="${FLOOR - TOP + 24}"/>`)).join('')
      + `</svg><p class="nx-read">${readout(issue)}</p>`
      + `<input type="range" id="nx-hour" data-key="hour" min="${oldest(issue)}" max="${end}" step="1" value="${index(issue)}" aria-label="Hour" aria-valuetext="${esc(spoken(issue))}"></div>`
      + '<ul class="nx-legend">' + (line ? `<li><svg viewBox="0 0 22 12" aria-hidden="true" focusable="false"><path class="nx-limit" d="M0 6H22"/></svg> the line, ${esc(amount(issue, line.value))}</li>` : '')
      + (over.length ? `<li><svg viewBox="0 0 12 12" aria-hidden="true" focusable="false">${cutAt(6, 1)}</svg> far above the rest, cut here with the figure it reached</li>` : '')
      + (asks.length ? `<li><svg viewBox="0 0 12 12" aria-hidden="true" focusable="false"><path class="nx-askmark act" d="${hexa(6, 6, 5)}"/></svg> the node asked for something to be done</li>`
        + `<li><svg viewBox="0 0 12 12" aria-hidden="true" focusable="false"><path class="nx-askmark" d="${hexa(6, 6, 5)}"/></svg> the node said something, nothing to do</li>` : '') + '</ul>';
  }
  /* The hand moves without drawing the slider again, or it would leave the finger that holds it. */
  function readHour(i) {
    const issue = issueOf(layer()), box = $('nx-open').querySelector('.nx-hours');
    hour = ((issue || {}).buckets || [])[i] || null;
    if (!box || !issue) return draw();
    box.querySelector('.nx-hand').outerHTML = handAt(issue);
    box.querySelector('.nx-read').innerHTML = readout(issue);
    const slide = box.querySelector('input');
    slide.value = index(issue); slide.setAttribute('aria-valuetext', spoken(issue));
  }

  /* ---- the distances as cells one inside another: how far each figure reaches ---- */
  const REACH = { room: .225, yard: .485, ring: .74, region: 1 };
  function nest(issue) {
    const all = distances(issue), R = 118, C = 124, of = d => (issue.stack || {})[d], how = d => (of(d) && of(d).value != null ? of(d).provenance : 'none');
    const cells = [...all].reverse().map(d => `<path class="nx-cell${lit === d ? ' lit' : ''}" data-p="${esc(how(d))}" d="${hexa(C, C, R * REACH[d])}"/>`).join('');
    const names = all.map(d => `<text class="nx-cname" x="${C}" y="${d === 'room' ? C : (C - R * REACH[d] + 16).toFixed(1)}" dy=".35em" text-anchor="middle">${esc(label(d))}</text>`).join('');
    const icon = p => `<svg class="nx-icon" data-p="${esc(p)}" viewBox="0 0 20 20" aria-hidden="true" focusable="false"><path d="${hexa(10, 10, 9)}"/>${p === 'partial' ? '<path class="nx-hatch" d="M3 12L12 3M5 15L15 5M8 17L17 8"/>' : ''}</svg>`;
    const rows = all.map(d => {
      const f = of(d), has = how(d) !== 'none';
      return `<li>${icon(how(d))} <b>${esc(label(d))}</b> <span class="nx-cfig">${has ? esc(amount(issue, f.value)) : 'no reading'}</span>`
        + (has ? ` <small>${esc([...new Set([from(f), f.provenance === 'model' ? 'a model' : NX.silent() && f.provenance === 'live' ? 'last read' : f.provenance])].filter(Boolean).join(', '))}</small>` : '') + '</li>';
    }).join('');
    return `<div class="nx-nest"><svg class="nx-rings" viewBox="0 0 248 248" aria-hidden="true" focusable="false">${cells}${names}</svg><ul class="nx-cells">${rows}</ul></div>`
      + '<p class="nx-inout">It reads from the inside out. Filled is measured here, hatched is measured by part of the stations, and a thin outline is a model that nobody measures.</p>';
  }

  /* ---- the ask: a person answers it ---- */
  const actor = () => { try { return localStorage.getItem(NAME) || ''; } catch (e) { return ''; } };
  const button = (words, data, key) => `<button type="button" class="nx-tool" ${data} data-key="${esc(key)}"${sending ? ' disabled' : ''}>${esc(words)}</button>`;
  const form = (kind, words, send) => `<form class="nx-words" data-form="${kind}"><label for="nx-words1">${esc(words)}</label><input id="nx-words1" name="words" data-key="words" value="${esc(typed)}" required`
    + `${kind === 'name' ? ' maxlength="80" autocomplete="name"' : ' maxlength="500" autocomplete="off"'}><button class="nx-tool" data-key="send"${sending ? ' disabled' : ''}>${send}</button></form>`;
  const said = key => (fault && fault.key === key ? `<p class="nx-fault" role="alert" tabindex="-1" data-key="fault-${esc(key)}">${esc(fault.words)}</p>` : '');
  const took = (key, words) => (words ? `<p class="nx-took" role="status" tabindex="-1" data-key="took-${esc(key)}">${esc(words)}</p>` : '');
  /* One ask as a card: a line in capitals, the sentence, the small print, then what was done or the keys. */
  const card = ({ subject, kind, since, state, mark, q, small, after = '', date, how }) => `<section class="nx-ask"><p class="nx-et"><span class="nx-subj">${esc(caps(subject))}</span> `
    + (kind ? `<span>${esc(caps(kind))}</span> ` : '') + `<span>${esc(caps(since))}</span> <span class="nx-an" data-an="${mark}">${esc(caps(state))}</span></p>`
    + `<p class="nx-q">${esc(q)}</p>` + (small ? `<p class="nx-small">${esc(small)}</p>` : '')
    + (date ? `<p class="nx-ef"><span>${esc(caps(date))}</span> ${stamp(how)}</p>` : '') + after + '</section>';
  /* another ask of the same subject, said by the node, with the way it wants to be answered */
  const plain = (ask, subject) => (ask ? card({ subject, since: `asked at ${when(ask.since)}`, state: 'open', mark: 'open', q: say(ask.says), small: say(ask.how), date: NX.day(ask.since) }) : '');
  const keys = (key, buttons) => (NX.state.viewOnly ? '<p class="nx-small">This screen can read the node and cannot answer it.</p>'
    : asked && asked.key === key ? form('name', 'Your name, so the others know who answered', 'Send the answer') : `<p class="nx-answers">${buttons}</p>`) + said(key);
  function eventAsk(issue, key, name) {
    const events = body().events || {}, open = events.open || [], asking = issue.asking || [], ask = asking.find(x => x.event_id != null);
    const e = open.find(x => (ask ? x.id === ask.event_id : x.issue === key));
    if (!e) return plain(asking[0], name);
    const word = stage => say((events.buttons || {})[Object.keys(STAGE).find(k => STAGE[k] === stage)]) || stage, a = e.answer, asks = !!ask && !e.cleared_at;
    const sent = taken[e.id], t = sent && sent.after === stood(e.id) ? sent : null;   /* what this page sent, until a load brings it back */
    const done = !!(t || a && !asks), state = done ? 'answered' : e.cleared_at ? `cleared ${when(e.cleared_at)}` : 'still open';
    const answer = t ? `${word(t.stage)}, by ${t.actor}. ${t.stage === 'acknowledged' ? 'The node holds this for three hours, unless it reaches danger.' : 'The node has it.'}`
      : a ? `${word(a.stage)}, by ${a.actor || 'somebody'} at ${when(a.ts)}${a.held_until ? `, held until ${when(a.held_until)}` : ''}.` : '';
    const buttons = Object.keys(STAGE).filter(k => (events.buttons || {})[k]).map(k => button(say(events.buttons[k]), `data-answer="${k}" data-event="${esc(e.id)}"`, 'answer-' + k)).join('');
    const small = [done ? 'Watching until it clears.' : '', e.peak == null || read(issue) || inside(issue) ? '' : `Peak ${amount(issue, e.peak)}.`].filter(Boolean).join(' ');
    const cleared = events.cleared_today == null ? '' : `<p class="nx-after">${esc(events.cleared_today)} cleared today. How often an ask is answered is on <a href="/#data">Data</a>.</p>`;
    return card({ subject: name, kind: KIND[e.kind] || e.kind, since: `since ${when(e.opened_at)}`, state, mark: done ? 'answered' : e.cleared_at ? 'cleared' : 'open',
      q: e.action ? say(e.action.text) : 'The node asked for nothing specific.', small, date: NX.day(e.opened_at), how: distances(issue).map(d => (issue.stack || {})[d]).filter(f => f && f.value != null).map(f => f.provenance)[0],
      after: took('event-' + e.id, answer) + (asks && !t ? keys('event-' + e.id, buttons) : '') }) + cleared + (ask ? '' : plain(asking[0], name));
  }
  function packAsks(pack, subject) {
    return NX.asks(pack).filter(x => x.rows.length || mine.has(x.alert.id)).map(({ alert: a, rows, answers }) => {
      const words = answers.map(x => `${x.button ? say(x.button.text) : x.stage}, by ${x.actor || 'somebody'}.`).join(' '), key = 'alert-' + a.id;
      const buttons = rows.flat().map(b => button(say(b.text), `data-choice="${esc(b.value)}" data-alert="${esc(a.id)}"`, `choice-${a.id}-${b.value}`)).join('');
      return card({ subject, since: `asked at ${when(a.ts)}`, state: rows.length ? 'open' : 'answered', mark: rows.length ? 'open' : 'answered', q: say(a.text), date: NX.day(a.ts),
        after: took(key, words) + (noting && noting.alert_id === a.id ? form('note', say(noting.ask), 'Send') + said(key) : rows.length ? keys(key, buttons) : said(key)) });
    }).join('');
  }
  /* One answer: { key, body, done }. `done` is told who answered and the hour of the answer the event had until then. It waits for a name the first time somebody answers on this browser. */
  async function answer(it) {
    if (sending || NX.state.viewOnly) return;
    fault = null;
    if (!actor()) { asked = it; typed = ''; draw(); focus('words'); return; }
    sending = true; draw();
    const who = actor(), was = stood(it.body.event_id);
    try {
      await NX.get('actions', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ ...it.body, actor: who }) });
      it.done(who, was); NX.load();
    } catch (e) {
      fault = { key: it.key, words: e.status === 401 || e.status === 403 ? LOCKED : !e.status ? SILENT : e.message || `The node refused it (${e.status}).` };
    }
    sending = false; draw();
    focus(fault ? 'fault-' + it.key : noting ? 'words' : 'took-' + it.key);
  }
  function choose(alert_id, choice, note) {
    const hit = NX.asks().map(x => x.alert).find(a => a.id === alert_id), b = ((hit || {}).buttons || []).flat().find(x => x.value === choice) || {};
    return answer({ key: 'alert-' + alert_id, body: { alert_id, choice, note }, done: who => {
      mine.add(alert_id); typed = '';
      if (!note) NX.answers.push({ alert_id, choice, stage: b.stage, actor: who });
      noting = b.ask && !note ? { alert_id, choice, ask: b.ask } : null;
    } });
  }

  /* ---- the opened layer ---- */
  const outs = list => (list && list.length ? `<dl class="nx-outs">${list.map(r => `<div><dt>${esc(say(r.label))}</dt> <dd>${r.value == null ? 'no reading' : `<b>${esc(num(r.value, r.dp))}</b> ${esc(r.unit)}`}${r.provenance === 'model' ? ' <small>a model</small>' : ''}</dd></div> `).join('')}</dl>` : '');
  const COUNT = ['', 'one', 'two', 'three', 'four'];
  function face(l, issue, peak) {
    const s = scale(issue), line = issue.line, all = distances(issue), day = chart(issue, s, l.issue);
    const cap = line ? (s.flat ? `The line is ${amount(issue, line.value)}.` : `On each dial the knob is the figure now and the red tick is the line, ${amount(issue, line.value)}.`)
      : (s.flat ? '' : 'On each dial the knob is the figure now. ') + 'There is no limit for this, so the node reports it and never asks you to act.';
    const cells = `the ${COUNT[all.length] || ''} cells of the grid${all.includes('room') ? ' with the house in the middle' : ''}`;
    const how = [s.flat ? '' : 'The lit arc and the cell at its end say the figure on a ring whose two ends are numbered.', !s.flat && line ? 'Where a reading has a line, its number stands between them in red and the red notch is where it sits on the ring.' : '',
      day ? 'Over the day each distance is one line, and a gap is an hour without a reading.' : '', 'In the cells a full outline is measured here, a broken one by part of its stations, a dotted one is a model.',
      line && line.source ? `The line: ${say(line.source)}.` : ''].filter(Boolean).join(' ');
    return `<div class="nx-face nx-screen" data-colour="${esc(l.colour)}"><p class="nx-cap">${esc(cap)}</p><div class="nx-four">${all.map(d => dial(issue, d, s, l)).join('')}</div>${day}`
      + (peak ? `<p class="nx-say2">${esc(peak)}</p>` : '') + nest(issue) + `<p class="nx-sfoot">${day ? `${esc(caps('the last'))} <span data-mark>24</span> ${esc(caps('hours, then ' + cells))}` : esc(caps(cells))}</p></div>`
      + `<details class="nx-how"${howOpen ? ' open' : ''}><summary data-how data-key="how">How to read this</summary><p>${esc(how)}</p></details>`;
  }
  /* the last day of a layer a model works out, asked for once while the page stands at one time */
  const pasts = {};
  function lastDay(l) {
    if (!l.figure || !l.figure.model || NX.recording()) return '';
    const as_of = NX.data.layers.as_of, had = pasts[l.key];
    if (!had || had.as_of !== as_of) {
      const asked = pasts[l.key] = { as_of, day: had && had.day };
      NX.get(`layers/${l.key}/hours`).then(a => {
        if (pasts[l.key] !== asked) return;                                 // a newer hour has been asked for since
        asked.day = a && a.hours && a.hours.length ? { ...a, hours: slots(a, as_of) } : null;
        if (chosen === l.key) draw();
      }).catch(() => {});
    }
    const past = pasts[l.key].day;
    return past ? `<div class="nx-past">${day(past, say(l.name), true)}</div>` : '';
  }
  /* one place for every hour of the day, and nothing in the place of an hour that is not in the answer */
  function slots(a, as_of) {
    const hour = t => Math.floor(Date.parse(t) / 36e5), end = Math.max(hour(as_of), ...a.hours.map(h => hour(h.at))), list = Array(a.of).fill(null);
    a.hours.forEach(h => { const i = a.of - 1 - end + hour(h.at); if (i in list) list[i] = h.value; });
    return list;
  }
  /* what a layer asks of a person: its open event, and what its pack asks */
  const askOf = l => { const issue = issueOf(l), event = issue ? eventAsk(issue, l.issue, say(l.name)) : ''; return { event, ask: event + packAsks(l.pack, say(l.name)) }; };
  /* what stands in the module. `above` is true when its ask already stands under the sentence. */
  function opened(l, above) {
    const issue = issueOf(l), top = lead().issue === issue && issue ? [issue.title, issue.tagline || issue.sentence].map(say) : [];
    const { event, ask } = above ? { event: '', ask: '' } : askOf(l), at = NX.readAt(l), credit = l.licence || {};
    const lines = (l.lines || []).map(say).filter(x => x && !top.includes(x)), has = !!issue && read(issue);
    const open = issue && (((body().events || {}).open) || []).find(e => e.issue === l.issue);
    const why = issue && l.state !== 'absent' && issue.reason_text ? say(issue.reason_text) : '';
    const peak = open && open.peak != null ? `The peak behind this ask, since ${when(open.opened_at)}, is ${amount(issue, open.peak)}.` : why;
    const rest = '<p class="nx-back"><button type="button" class="nx-tool" data-back data-key="back">← the layers</button></p>'
      + (event ? '' : `<p class="nx-ohead">${issue && l.state !== 'absent' ? `<span class="nx-ostate" data-state="${esc(issue.state)}">${esc(STATE[issue.state] || issue.state)}</span> ` : ''}${at ? `<span class="nx-otime"${NX.recent(l) ? ' data-now' : ''}>${esc(at)}</span>` : ''}</p>`)
      + (l.state === 'absent' ? `<p>${esc(say(l.reason))}</p>` : '') + (!event && !has && why ? `<p class="nx-small">${esc(why)}</p>` : '')
      + lines.map(x => `<p>${esc(x)}</p>`).join('') + (has ? face(l, issue, peak) : '') + (issue ? outs(issue.readouts) : '')
      + (!issue && l.figure ? outs([{ ...l.figure, label: NX.labelOf(l) || l.name, provenance: l.figure.model ? 'model' : 'live' }]) : '')
      + (!issue ? lastDay(l) : '')
      + (credit.credit || credit.name ? `<p class="nx-small">${esc([credit.credit, credit.name].filter(Boolean).join(', '))}</p>` : '');
    return { ask, rest };
  }

  /* ---- the parts around the layers ---- */
  const real = v => v != null && Number.isFinite(Number(v));
  /* a link to another part of the page keeps the rest of the address, and the key a screen was opened with */
  const way = (to, words, cls) => `<a class="${cls}" href="?layout=next#${esc(to)}" data-to="${esc(to)}">${words}</a>`;
  const go = ev => { const a = ev.target.closest('[data-to]'); if (!a || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return; ev.preventDefault(); location.hash = a.dataset.to; };
  const part = (id, html) => { const el = $(id), back = keep(el); el.hidden = !html; el.innerHTML = html; back(); };
  /* A community node says what comes next before its layers. The parts move in the page itself, so the order is the same read aloud. */
  let moved = false;
  function order() {
    if (moved || !community()) return;
    moved = true;
    $('nx-two').before($('nx-who'), $('nx-next')); $('nx-place-tab').before($('nx-next-tab'));
  }
  /* the figure a community node speaks with: the distance the node chose, and never a room */
  function outside(issue) {
    const held = d => d !== 'room' && real(((issue.stack || {})[d] || {}).value), d = held(issue.headline) ? issue.headline : (body().distances || []).find(held);
    return d ? issue.stack[d] : null;
  }
  function by() {
    const issue = lead().issue, f = community() && issue ? outside(issue) : null, who = f ? from(f) : '';
    part('nx-by', who ? `This comes from ${esc(who)}. ${stamp(f.provenance)}` : '');
  }

  /* ---- inside and outside on one line, where the limit is a tick across it ---- */
  function beside() {
    const pair = issue => issue && ['room', 'yard'].map(d => (issue.stack || {})[d]), both = issue => !!issue && pair(issue).every(f => f && real(f.value));
    const issue = community() ? null : [lead().issue, ...layers().map(issueOf)].find(both), s = issue && scale(issue);
    if (!issue) return part('nx-beside', '');
    const at = v => (s.at(v) * 100).toFixed(1), put = v => `style="left:${at(v)}%;transform:translateX(-${at(v)}%)"`, [room, yard] = pair(issue), line = issue.line && real(issue.line.value) ? issue.line : null;
    const said = (word, f, name) => `<p class="nx-bs-say" ${put(f.value)} data-side="${word}"><span class="nx-bs-w">${esc(name)}</span> <b>${esc(num(f.value, issue.dp))}</b> ${esc(issue.unit || '')} <span class="nx-bs-by">${esc([word, from(f)].filter(Boolean).join(', '))}</span> ${stamp(f.provenance)}</p>`;
    const mark = (word, f) => `<svg class="nx-bs-at" data-side="${word}" style="left:${at(f.value)}%" viewBox="-12 -12 24 24" aria-hidden="true"><path d="${hexa(0, 0, 10)}"/></svg>`;
    part('nx-beside', `<h2 class="nx-mh"><span>${esc(caps(`${say(issue.name || issue.title)}, inside and outside on one scale`))}</span></h2><div class="nx-in"><div class="nx-bs"${line ? ' data-line' : ''}>${said('inside', room, label('room'))}`
      + `<div class="nx-bs-track">${mark('outside', yard)}${mark('inside', room)}${line ? `<i class="nx-bs-line" style="left:${at(line.value)}%"></i>` : ''}</div>${said('outside', yard, label('yard'))}`
      + (line ? `<p class="nx-bs-lim" ${put(line.value)}>line at ${esc(num(line.value, issue.dp))}</p>` : '') + '</div></div>');
  }

  /* ---- a community node: who feels it first, in the words of the pack that reads it ---- */
  function who() {
    const seen = new Set(), rows = (community() ? layers() : []).filter(l => l.issue && !seen.has(l.issue) && seen.add(l.issue)).map(l => [l, issueOf(l)]).filter(([, i]) => i && say(i.care) && outside(i));
    part('nx-who', rows.length ? `<h2 class="nx-mh" id="nx-who-h"><span>WHO SHOULD TAKE CARE</span></h2><div class="nx-in">${rows.map(([l, i]) => { const f = outside(i); return `<div class="nx-who-l" data-colour="${esc(l.colour)}">`
      + `<p class="nx-who-f"><span>${esc(say(i.name || l.name))}</span> <b>${esc(num(f.value, i.dp))}</b> ${esc(i.unit || '')}${i.line && real(i.line.value) ? ` <span>line at ${esc(num(i.line.value, i.dp))}</span>` : ''} <span class="nx-ostate" data-state="${esc(i.state)}">${esc(STATE[i.state] || i.state)}</span></p>`
      + `<p>${esc(say(i.care))}</p></div>`; }).join('')}</div>` : '');
  }

  /* ---- a community node, for who looks after it: what is silent, what failed and what was said and not acted on ---- */
  const MANY = 4;
  // An alert is written for a message, in several lines with signs and links. Here it is its first sentence, cut at a word
  // when that is long, and the ledger has the rest.
  const LONG = 110;
  function brief(words) {
    const line = String(words).replace(/(?:https?:\/\/|www\.)\S+/g, ' ').replace(/[\p{Extended_Pictographic}\p{Regional_Indicator}\u200d\ufe0f\u20e3]/gu, ' ').split(/\n+/).map(x => x.replace(/\s+/g, ' ').trim()).find(x => /[\p{L}\p{N}]/u.test(x)) || '';
    const first = (line.match(/^.*?[.!?\u3002](?=\s|$)/) || [line])[0];
    return first.length > LONG ? `${first.slice(0, LONG).replace(/\s+\S*$/, '')}\u2026` : first;
  }
  function needs() {
    const silent = body().stations_silent || {}, health = NX.data.health, alerts = NX.data.alerts, of = (list, to, more) => [...list.slice(0, MANY), ...(list.length > MANY ? [{ what: `${list.length - MANY} more ${more}`, why: '', to }] : [])];
    const unread = [silent.read === true ? '' : 'its sensors', health ? '' : 'its packs', Array.isArray(alerts) ? '' : 'its alerts'].filter(Boolean);
    return { unread, items: [
      ...of((silent.stations || []).map(x => ({ what: x.name || x.sensor_id, why: x.last_heard ? `silent since ${when(x.last_heard)}` : 'never heard', to: `data/${x.sensor_id}` })), 'data', 'silent'),
      ...of(Object.entries((health || {}).errors || {}).map(([id, words]) => ({ what: called(id), why: `did not read: ${words}`, to: 'node' })), 'node', 'did not read'),
      ...of((alerts || []).filter(a => ['warn', 'act'].includes(a.level) && !a.acted_at && !a.forecast && Date.now() - Date.parse(a.ts) < 864e5).map(a => ({ what: brief(say(a.text)) || called(String(a.rule_id).split('/')[0]), why: `said ${when(a.ts)}`, to: 'data/ledger' })), 'data/ledger', 'to pass on')] };
  }
  const tends = () => community() && !NX.state.viewOnly;
  function care({ items, unread }) {
    const missing = unread.length ? `<p class="nx-small">The page could not read ${esc(unread.join(' and '))}, so something may be missing here.</p>` : '';
    part('nx-care', tends() ? `<h2 class="nx-mh"><span>WHAT NEEDS CARE</span></h2><div class="nx-in">${items.length ? `<ul class="nx-cr">${items.map((x, i) => `<li><a href="?layout=next#${esc(x.to)}" data-to="${esc(x.to)}" data-key="care-${i}"><b>${esc(x.what)}</b>${x.why ? ` <span>${esc(x.why)}</span>` : ''}</a></li>`).join('')}</ul>`
      : unread.length ? '' : '<p>Nothing needs care right now. Every sensor has been heard, every pack has read and no alert is waiting.</p>'}${missing}</div>` : '');
  }

  /* ---- one closed line for each pack that reads something; its readings are in Data ---- */
  function packs() {
    const held = new Set(layers().map(l => l.pack)), loose = [...new Set(NX.asks().map(x => String(x.alert.rule_id).split('/')[0]))].filter(p => !held.has(p));
    const asks = loose.map(p => packAsks(p, called(p))).join(''), rows = NXPacks.groups().filter(g => g.read > 0);
    if (rows.length || loose.length) NXPacks.learn();
    const comb = '<svg viewBox="0 0 10 12" aria-hidden="true"><path d="M5 .8L9.3 3.3V8.7L5 11.2L.7 8.7V3.3Z"/></svg>';
    const lines = rows.length ? `<h2 class="nx-mh"><span>WHAT EACH PACK READS</span></h2><ul class="nx-pls">${rows.map(g => `<li>${way('data/packs', `${comb} <b>${esc(called(g.id))}</b> <span>${esc(num(g.read, 0))} reading${g.read === 1 ? '' : 's'}</span> <i aria-hidden="true">→</i>`, 'nx-pl')}</li>`).join('')}</ul>` : '';
    const back = keep($('nx-packs'));
    $('nx-packs').innerHTML = asks + (lines ? `<div class="nx-mod nx-packs-l">${lines}</div>` : ''); back();
  }

  /* ---- the next step, one at the foot ---- */
  function foot(items) {
    const first = tends() && items[0], arrow = ' <span aria-hidden="true">→</span>';
    part('nx-foot', (community() ? '<p><a class="nx-go" data-week href="?layout=report#week">The weekly report</a></p>' : '')
      + `<p>${first ? way(first.to, 'Open the first one' + arrow, 'nx-go') : way('map', (community() ? 'Where is it?' : 'See where it comes from') + arrow, 'nx-go')}</p>`);
  }

  /* ---- drawing: the reader keeps the key they are on, and the place in the words they are typing ---- */
  function keep(el) {
    const a = el.contains(document.activeElement) ? document.activeElement : null, key = a && a.dataset.key, place = a && a.name === 'words' ? a.selectionStart : null;
    return () => {
      const again = key && [...el.querySelectorAll('[data-key]')].find(x => x.dataset.key === key);
      if (!again) return;
      again.focus({ preventScroll: true });
      if (place != null) again.setSelectionRange(place, place);
    };
  }
  const focus = key => { for (const id of ['nx-first', 'nx-open', 'nx-packs']) { const el = [...$(id).querySelectorAll('[data-key]')].find(x => x.dataset.key === key); if (el) return el.focus(); } };
  function draw() {
    if (!NX.data.layers) return;
    if (!layer()) { chosen = first(); lit = hour = null; }
    const top = lead().issue, l = layer(), health = NX.data.health || {}, as_of = NX.data.layers.as_of, line = top ? say(top.tagline || top.sentence) : '';
    $('nx-kick').textContent = NX.caps(['Now', health.city, `${NX.day(as_of)}, ${time(as_of)}`].filter(Boolean).join(' · '));
    $('nx-head').textContent = (top && say(top.title || top.name)) || 'Now';
    $('nx-lead').textContent = line; $('nx-lead').hidden = !line;
    NXStack.draw($('nx-stack'), layers(), chosen, lit, community());
    order(); by(); beside(); who();
    /* The one thing to do stands under the sentence, whichever layer is open. A community node has nobody to ask it of there. */
    const back = keep($('nx-open')), above = keep($('nx-first')), head = community() ? null : layers().find(x => x.issue && x.issue === lead().key), { ask } = head ? askOf(head) : { ask: '' };
    $('nx-first').innerHTML = ask; $('nx-first').dataset.colour = (head || l || {}).colour || '';
    $('nx-open').hidden = !l;
    if (l) {
      const it = opened(l, l === head);
      $('nx-open').dataset.colour = l.colour;
      $('nx-open').innerHTML = `<h2 class="nx-mh"><span>${esc(caps(say(l.name)))}</span> <span class="nx-ix" aria-hidden="true">// MOD-02</span></h2><div class="nx-in">${it.ask}${it.rest}</div>`;
    }
    const need = needs();
    back(); above(); care(need); packs(); foot(need.items);
    if (next) { next = false; requestAnimationFrame(() => $('nx-next').scrollIntoView()); }
  }
  let next = false;             /* the address asked for what comes next */

  /* ---- the tab of the part being read: the first at the top of the page, the last at its end, and between them the
     last part whose top has passed under the tabs. A pressed tab keeps its light where the press took the page. ---- */
  function tabs() {
    const nav = $('nx-tabs'), links = () => [...nav.querySelectorAll('a')], parts = ['nx-now', 'nx-layers', 'nx-next', 'nx-numbers'];
    const mark = id => links().forEach(x => (x.getAttribute('href') === '#' + id ? x.setAttribute('aria-current', 'true') : x.removeAttribute('aria-current')));
    let held = null;
    const end = () => document.documentElement.scrollHeight - innerHeight;
    function read() {
      if ($('nx-now').hidden) return;
      if (held && $(held.id).hidden) held = null;
      if (held) {
        const to = Math.max(0, Math.min(end(), held.top)), there = Math.abs(scrollY - to) < 24;
        if (there) held.there = true;
        if (there || (!held.there && Date.now() - held.at < 1200)) return mark(held.id);
        held = null;
      }
      const top = id => $(id).getBoundingClientRect().top, shown = parts.filter(id => !$(id).hidden).sort((a, b) => (a === parts[0] ? -1 : b === parts[0] ? 1 : top(a) - top(b)));
      if (scrollY < 4) return mark(shown[0]);
      if (scrollY > end() - 4) return mark(shown[shown.length - 1]);
      mark(shown.filter(id => top(id) <= 90).pop() || parts[0]);
    }
    nav.addEventListener('click', ev => {
      const a = ev.target.closest('a'); if (!a) return;
      const id = a.getAttribute('href').slice(1), el = $(id), gap = parseFloat(getComputedStyle(el).scrollMarginTop) || 0;
      held = { id, at: Date.now(), there: false, top: el.getBoundingClientRect().top + scrollY - gap };
      mark(id);
    });
    addEventListener('scroll', read, { passive: true });
    addEventListener('resize', read);
  }

  /* ---- presses ---- */
  function press(ev) {
    const hit = ev.target.closest('[data-dial], [data-hour], [data-answer], [data-choice], [data-back], [data-how]'), d = hit && hit.dataset;
    if (!d) return;
    if ('how' in d) howOpen = !howOpen;
    else if ('dial' in d) { lit = lit === d.dial ? null : d.dial; draw(); }
    else if ('hour' in d) readHour(Number(d.hour));
    else if ('answer' in d) answer({ key: 'event-' + d.event, body: { event_id: Number(d.event), stage: STAGE[d.answer], note: '' }, done: (who, was) => { taken[d.event] = { stage: STAGE[d.answer], actor: who, after: was }; } });
    else if ('choice' in d) choose(Number(d.alert), d.choice, '');
    else {
      $('nx-stack').scrollIntoView();
      const key = $('nx-stack').querySelector('[aria-pressed="true"]');
      if (key) key.focus({ preventScroll: true });
    }
  }
  function submit(ev) {
    ev.preventDefault();
    const words = ev.target.elements.words.value.trim(), kind = ev.target.dataset.form;
    if (!words) return;
    if (kind === 'note' && noting) return choose(noting.alert_id, noting.choice, words);
    if (!asked) return;
    try { localStorage.setItem(NAME, words); } catch (e) { fault = { key: asked.key, words: 'This browser keeps no name, so it cannot answer.' }; asked = null; return draw(); }
    const it = asked; asked = null; typed = ''; answer(it);
  }
  function input(ev) {
    if (ev.target.name === 'words') typed = ev.target.value;
    else if (ev.target.id === 'nx-hour') readHour(Number(ev.target.value));
  }
  for (const id of ['nx-first', 'nx-open', 'nx-packs']) {
    $(id).addEventListener('click', press); $(id).addEventListener('submit', submit); $(id).addEventListener('input', input);
  }
  for (const id of ['nx-care', 'nx-packs', 'nx-foot']) $(id).addEventListener('click', go);
  tabs();
  for (const query of [NARROW, PHONE]) { const width = matchMedia(query); if (width.addEventListener) width.addEventListener('change', draw); }
  NX.door('now', { title: 'now', draw, open: (section, rest) => { next = (rest || [])[0] === 'next'; } });
  NX.on('names', () => { if (NX.data.layers) { packs(); if (tends()) care(needs()); } });
  NX.on('layer', key => {
    if (key !== chosen) { chosen = key; lit = null; asked = null; fault = null; }
    draw();
    if (matchMedia(NARROW).matches) { $('nx-open').scrollIntoView(); $('nx-open').focus({ preventScroll: true }); }
  });
  return { draw };
})();
