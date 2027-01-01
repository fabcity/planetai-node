/* The foot of Now: the next three days by the hour, and what the readings say together.
   The node works out every figure, every line and every sentence here. This file only draws them. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id), { esc, num, say } = NX;
  /* The parts of the days ahead that this file draws itself, so the markup does not have them. */
  const drawnBy = name => $(`nx-ahead-${name}`);
  const HOUR = 36e5, FRESH = 10 * 60e3, PHONE = '(max-width: 720px)', NARROW = '(max-width: 1180px)';
  const COUNT = ['', 'one', 'two', 'three', 'four'], FROM = ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west'];
  const phone = () => matchMedia(PHONE).matches;
  const p1 = v => v.toFixed(1);
  const turn = (cx, cy, r, deg) => { const a = deg * Math.PI / 180; return `${p1(cx + r * Math.sin(a))} ${p1(cy - r * Math.cos(a))}`; };
  const hexa = (x, y, r) => 'M' + [0, 1, 2, 3, 4, 5].map(i => turn(x, y, r, i * 60)).join('L') + 'Z';
  const stamp = how => `<span class="nx-stamp" data-p="${how}">${NXStack.badge(how)} ${esc(NX.caps(how))}</span>`;
  const list = words => (words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}`);
  const real = v => typeof v === 'number' && isFinite(v);

  let got = {}, drawn = '', asked = 0, readAt = '', held = '', asking = false;       /* what the node answered, and what is on the page */
  let view = null, at = 0, picked = null, shown = 0, card = 0;          /* the hours drawn, the one being read, the instant somebody chose, the day and the card on a phone */

  /* ---- the node's own clock ---- */
  const zone = () => ((NX.data || {}).health || {}).tz || 'UTC';
  const dated = t => new Intl.DateTimeFormat('en-CA', { timeZone: zone(), year: 'numeric', month: '2-digit', day: '2-digit' }).format(t);
  const clock = t => new Intl.DateTimeFormat('en-GB', { timeZone: zone(), hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(t);
  const iso = t => new Date(t).toISOString();
  const now = () => Date.parse((((NX.data || {}).layers) || {}).as_of) || Date.now();
  /* the instant the clock there says h:00 on that date, also on the day the clocks change */
  function clockAt(date, h) {
    const want = Date.parse(date + 'T00:00:00Z') + h * HOUR;
    let t = want;
    for (let i = 0; i < 2; i++) t += want - Date.parse(`${dated(t)}T${clock(t)}:00Z`);
    return t;
  }
  const midnight = date => clockAt(date, 0);
  const after = date => iso(Date.parse(date + 'T12:00:00Z') + 24 * HOUR).slice(0, 10);
  const named = date => (date === dated(now()) ? 'today' : date === after(dated(now())) ? 'tomorrow' : NX.day(iso(midnight(date) + 12 * HOUR)));
  /* a warning's day can begin at 06:00, so before that hour the one still running carries yesterday's date */
  const coming = w => w.crosses.filter(d => d >= dated(now()));
  const until = w => (w.crosses.some(d => after(d) === dated(now())) && now() < clockAt(dated(now()), w.day_starts || 0) ? `the day that ends at ${String(w.day_starts).padStart(2, '0')}:00` : '');
  const cap = s => s.charAt(0).toUpperCase() + s.slice(1);

  /* ---- the hours of the days the node named, measured where it was measured ---- */
  function lay(f) {
    const dates = f.days.map(d => d.date).sort();
    const starts = dates.map(midnight), end = midnight(after(dates[dates.length - 1])), first = starts[0];
    const count = Math.round((end - first) / HOUR), slot = t => Math.floor((Date.parse(t) - first) / HOUR);
    const rows = f.figures.map(fig => {
      const cells = Array(count).fill(null), put = (h, heard) => { const i = slot(h.at); if (i >= 0 && i < count && real(h.value)) cells[i] = { ...h, heard }; };
      fig.hours.forEach(h => put(h, false));
      const past = got.past[fig.key];
      if (past && !past.model) past.hours.forEach(h => put(h, true));
      const last = cells.reduce((a, c, i) => (c && c.heard ? i : a), -1);
      return { ...fig, last, cells: cells.map((c, i) => (c && !c.heard && i <= last ? null : c)) };
    });
    return { rows, count, first, dates, days: starts.map((s, i) => ({ date: dates[i], from: Math.round((s - first) / HOUR), to: Math.round(((starts[i + 1] || end) - first) / HOUR) })) };
  }
  const instant = i => view.first + i * HOUR;
  /* the hours that follow one another. A forecast written every `step` hours is not broken by the hours between; what was measured is */
  const runs = (cells, from, to, pick, step = 1) => {
    const all = []; let run = null, was = 0;
    for (let i = from; i < to; i++) {
      if (cells[i] == null) continue;
      if (!pick(cells[i])) { run = null; continue; }
      if (!run || i - was > (cells[i].heard ? 1 : step)) all.push(run = []);
      run.push(i); was = i;
    }
    return all;
  };
  const filled = i => view.rows.some(r => r.cells[i]);
  const onward = (i, end) => { for (let k = i; k < end; k++) if (filled(k)) return k; return Math.max(0, Math.min(i, end - 1)); };

  /* ---- one hour, in words ---- */
  const source = id => got.forecast.sources.find(s => s.sensor_id === id);
  function told(row, c) {
    const v = `${say(row.label)} ${num(c.value, row.dp)} ${row.unit}`;
    return real(c.from) ? `${v} from the ${FROM[Math.round(c.from / 45) % 8]}` : v;
  }
  function between(i) {
    const k = onward(i, view.count), row = view.rows.find(r => r.cells[k] && !r.cells[k].heard && r.step > 1 && k - i < r.step);
    return row ? `Expected every ${row.step} hours here, the next at ${clock(instant(k))}.` : 'Nothing was read for this hour.';
  }
  function words(i) {
    const t = iso(instant(i)), head = `${NX.day(t)}, ${clock(instant(i))}`, by = new Map();
    view.rows.forEach(row => { const c = row.cells[i]; if (c) { const k = c.heard ? '' : row.source; by.set(k, [...(by.get(k) || []), told(row, c)]); } });
    const rest = [...by].map(([k, said]) => {
      if (!k) return `${list(said)}. Measured here.`;
      const s = source(k), when = s && (s.issued ? `, issued ${NX.when(s.issued)}` : s.fetched ? `, read ${NX.when(s.fetched)}` : '');
      return `${list(said)}. Expected by the ${s ? s['name'] : k}${when || ''}.`;
    });
    return { head, rest: rest.join(' ') || between(i) };
  }

  /* ---- the picture ---- */
  const LAYER = { rain: 'water', wind: 'sky', sea: 'sea' };
  /* a handful of round values, whatever the size of the range */
  function steps(low, high) {
    const least = Math.max(1, (high - low) / 5), ten = 10 ** Math.floor(Math.log10(least)), step = [1, 2, 5, 10].map(n => n * ten).find(n => n >= least), all = [];
    for (let v = Math.ceil(low / step) * step; v <= high && all.length < 7 && v !== all[all.length - 1]; v += step) all.push(v);
    return all;
  }
  function curve(row, G, top, floor, big) {
    const v = row.cells.slice(G.from, G.to).filter(Boolean).map(c => c.value);
    if (!v.length) return '';
    const all = real(row.line) && big ? [...v, row.line] : v, lo = Math.min(...all), hi = Math.max(...all), pad = (hi - lo || 1) * .12;
    const y = n => floor - (n - lo + pad) / (hi - lo + 2 * pad) * (floor - top), limit = real(row.line) && big ? y(row.line) : null;
    const point = i => `${p1(G.mid(i))} ${p1(y(row.cells[i].value))}`;
    const line = (pick, cls) => runs(row.cells, G.from, G.to, pick, row.step).map(r => (r.length > 1 ? `<path class="${cls}" d="M${r.map(point).join('L')}"/>` : `<circle class="nx-ah-dot" cx="${p1(G.mid(r[0]))}" cy="${p1(y(row.cells[r[0]].value))}" r="2"/>`)).join('');
    let under = '', ticks;
    if (big) {
      ticks = steps(lo - pad, hi + pad).filter(t => limit === null || Math.abs(y(t) - limit) > 13);
      under = ticks.map(t => `<path class="nx-grid" d="M${G.X0} ${p1(y(t))}H${G.X1}"/><text class="nx-ay" x="${G.X0 - 7}" y="${p1(y(t) + 4)}">${num(t, 0)}</text>`).join('');
      if (limit !== null) {
        under += runs(row.cells, G.from, G.to, () => true, row.step).map(r => over(r, i => [G.mid(i), y(row.cells[i].value)], limit)).join('');
        under += `<path class="nx-limit" d="M${G.X0} ${p1(limit)}H${G.X1}"/><text class="nx-at nx-ay" x="${G.X0 - 7}" y="${p1(limit + 4)}">${num(row.line)}</text>`;
      }
    } else {
      under = `<text class="nx-ay" x="${G.X0 - 7}" y="${p1(y(hi) + 4)}">${num(hi, row.dp)}</text>` + (y(lo) - y(hi) > 13 ? `<text class="nx-ay" x="${G.X0 - 7}" y="${p1(y(lo) + 4)}">${num(lo, row.dp)}</text>` : '');
    }
    const last = big && row.last >= G.from && row.last < G.to ? `<path class="nx-ah-last" d="${hexa(G.mid(row.last), y(row.cells[row.last].value), 5)}"/>` : '';
    return under + line(c => c.heard, 'nx-ah-line') + line(c => !c.heard, 'nx-ah-next') + last;
  }
  /* the part of a line past its limit, closed along the limit */
  function over(run, xy, limit) {
    const parts = []; let part = null, was = null;
    run.map(xy).forEach(p => {
      const up = p[1] < limit, wasUp = was && was[1] < limit;
      if (was && up !== wasUp) {
        const x = was[0] + (p[0] - was[0]) * (limit - was[1]) / (p[1] - was[1]);
        if (up) parts.push(part = [[x, limit]]); else if (part) { part.push([x, limit]); part = null; }
      } else if (up && !part) parts.push(part = [[p[0], limit]]);
      if (up) part.push(p);
      was = p;
    });
    if (part) part.push([part[part.length - 1][0], limit]);
    return parts.map(a => `<path class="nx-ah-over" d="M${a.map(q => q.map(p1).join(' ')).join('L')}Z"/>`).join('');
  }
  const each = (row, G, fn) => row.cells.slice(G.from, G.to).map((c, n) => (c ? fn(c, G.mid(G.from + n), G.from + n) : '')).join('');
  const drop = (x, y, full) => `<path class="${full ? 'nx-ah-full' : 'nx-ah-open'}" d="M${p1(x)} ${y}C${p1(x + 1.4)} ${y + 4} ${p1(x + 3.4)} ${y + 6} ${p1(x + 3.4)} ${y + 8.6}a3.4 3.4 0 0 1-6.8 0C${p1(x - 3.4)} ${y + 6} ${p1(x - 1.4)} ${y + 4} ${p1(x)} ${y}Z"/>`;
  const arrow = (x, y, from) => `<path class="nx-ah-arrow" transform="rotate(${Math.round(from + 180) % 360} ${p1(x)} ${y})" d="M${p1(x)} ${y + 7}V${y - 7}M${p1(x - 4)} ${y - 2}L${p1(x)} ${y - 7}L${p1(x + 4)} ${y - 2}"/>`;
  const DRAW = {
    dots: (row, G, y) => each(row, G, (c, x) => (c.over ? `<path class="${c.heard ? 'nx-ah-full' : 'nx-ah-soon'}" d="${hexa(x, y + 32, G.r)}"/>` : `<circle class="nx-ah-dot" cx="${p1(x)}" cy="${y + 32}" r="1.4"/>`)),
    drops: (row, G, y) => each(row, G, (c, x) => (c.value > 0 ? drop(x, y + 25, c.value >= 1) : '')),
    arrows: (row, G, y) => each(row, G, (c, x, i) => (row.step >= 3 || (i - G.from) % 3 === 1 ? (real(c.from) ? arrow(x, y + 31, c.from) : '') + `<text text-anchor="middle" x="${p1(x)}" y="${y + 54}">${num(c.value, 0)}</text>` : '')),
    line: (row, G, y) => curve(row, G, y + 26, y + 50, false),
  };
  const kind = row => (row.draw === 'line' && real(row.line) ? 'dots' : row.draw);
  const about = row => ({
    dots: `${say(row.label)}, filled in the hours past ${num(row.line)} ${row.unit}`, drops: `${say(row.label)}, a full drop is 1 ${row.unit} or more`,
    arrows: `${say(row.label)}, ${row.unit}, arrows point where it goes`, line: `${say(row.label)}, ${row.unit}`,
  })[kind(row)];

  function picture() {
    const small = phone(), W = small ? 340 : matchMedia(NARROW).matches ? 860 : 1160, day = view.days[shown] || view.days[0];
    const main = view.rows.find(r => r.draw === 'line') || null;
    const LEFT = 40, G = { from: small ? day.from : 0, to: small ? day.to : view.count, X0: Math.max(LEFT, 9 + (main && real(main.line) ? num(main.line).length * 7.3 : 0)), X1: W - 8 };   /* room for the line's own figure, 7.2 a letter */
    G.step = (G.X1 - G.X0) / (G.to - G.from); G.mid = i => G.X0 + (i - G.from + .5) * G.step; G.r = Math.min(5.5, G.step * .46);
    const others = view.rows.filter(r => r !== main);
    const TOP = 34, FLOOR = main ? (small ? 204 : 234) : TOP, edge = i => G.X0 + (i - G.from) * G.step, today = dated(now());
    let y = FLOOR + 10, names = '';
    const low = others.map(row => {
      const top = y; names += `<text x="${LEFT}" y="${top + 15}">${esc(about(row))}</text>`; y += kind(row) === 'arrows' ? 66 : kind(row) === 'line' ? 60 : 48;
      return `<g data-colour="${LAYER[row.key] || row.key}"><path class="nx-ah-rule" d="M${G.X0} ${top}H${G.X1}"/>${DRAW[kind(row)] ? DRAW[kind(row)](row, G, top) : ''}</g>`;
    }).join('');
    const foot = y + 4, H = foot + 22;
    view.foot = foot; view.G = G;
    const days = view.days.filter(d => d.to > G.from && d.from < G.to).map(d => `${d.from > G.from ? `<path class="nx-ah-rule" d="M${p1(edge(d.from))} 6V${foot}"/>` : ''}
      <text class="${d.date === today ? 'nx-ax nx-ah-today' : 'nx-ax'}" x="${p1(edge(d.from) + (d.from > G.from ? 8 : 0))}" y="16">${esc(NX.day(iso(instant(d.from) + 12 * HOUR)))}${['today', 'tomorrow'].includes(named(d.date)) ? ', ' + named(d.date) : ''}</text>
      ${[6, 12, 18].map(h => `<text class="nx-ax" text-anchor="middle" x="${p1(edge((clockAt(d.date, h) - view.first) / HOUR))}" y="${foot + 16}">${String(h).padStart(2, '0')}</text>`).join('')}`).join('');
    const mark = nowMark();
    const said = main && main.last >= 0 ? ` data-heard="${main.cells.findIndex(c => c && c.heard)}-${main.last}"` : '';
    const soon = main ? main.cells.findIndex(c => c && !c.heard) : -1;
    return `<svg class="nx-chart" id="nx-ahead-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="The next days by the hour. The slider under it reads each hour."${said}${soon >= 0 ? ` data-ahead-from="${soon}"` : ''}>
      ${days}${main ? `<g data-colour="${LAYER[main.key] || main.key}">${curve(main, G, TOP, FLOOR, true)}</g>` : ''}${low}
      ${mark ? `<path class="nx-ah-now" id="nx-ahead-now" d="${mark.d}"/><text class="nx-now-t" id="nx-ahead-nowt" text-anchor="${mark.anchor}" x="${mark.x}" y="32">${mark.text}</text>` : ''}
      <path class="nx-hand" id="nx-ahead-hand" d="${hand(at)}"/>
      ${names}
      ${Array.from({ length: G.to - G.from }, (_, k) => `<rect class="nx-cellhour" data-ahead="${G.from + k}" x="${p1(edge(G.from + k))}" y="20" width="${p1(G.step)}" height="${foot - 20}"/>`).join('')}
    </svg>`;
  }
  function nowMark() {
    const { G, foot } = view, n = (now() - view.first) / HOUR, x = G.X0 + (n - G.from) * G.step, left = x > G.X0 + 72;
    return n >= G.from && n < G.to ? { d: `M${p1(x)} 24V${foot}`, x: p1(x + (left ? -5 : 5)), anchor: left ? 'end' : 'start', text: `now ${clock(now())}` } : null;
  }
  /* between two hours only the mark moves, so nothing is taken from under a hand */
  function moveNow() {
    const mark = view && view.G && got.forecast && got.forecast.days ? nowMark() : null, line = mark && drawnBy('now'), text = mark && drawnBy('nowt');
    if (!line || !text) return;
    line.setAttribute('d', mark.d); text.setAttribute('x', mark.x); text.setAttribute('text-anchor', mark.anchor); text.textContent = mark.text;
  }
  const hand = i => { const { G } = view, x = G.X0 + (i - G.from) * G.step; return `M${p1(x)} 22V${view.foot}H${p1(x + G.step)}V22Z`; };

  function screen() {
    const main = view.rows.find(r => r.draw === 'line'), day = view.days[shown] || view.days[0], small = phone();
    const from = small ? day.from : 0, to = (small ? day.to : view.count) - 1, w = words(at), heard = view.rows.some(r => r.last >= 0);
    const keys = small ? `<div class="nx-ah-days">${view.days.map((d, i) => `<button type="button" class="nx-tool" data-day="${i}" aria-pressed="${i === shown}">${esc(cap(named(d.date)))}</button>`).join('')}</div>` : '';
    return `${keys}<div class="nx-screen nx-ah-screen">
      <p class="nx-cap">${main ? `<b>${esc(say(main.label))}, ${esc(main.unit)}</b>${real(main.line) ? ` Red is past the line at ${num(main.line)} ${esc(main.unit)}.` : ''}` : '<b>Hour by hour</b>'}</p>
      <ul class="nx-legend">${heard ? '<li><svg viewBox="0 0 22 12" aria-hidden="true"><path class="nx-ah-line" d="M0 6H22"/></svg> measured here</li>' : ''}<li><svg viewBox="0 0 22 12" aria-hidden="true"><path class="nx-ah-next" d="M0 6H22"/></svg> expected</li><li class="nx-ah-hint">press an hour to read it</li></ul>
      <p class="nx-ah-read" id="nx-ahead-read" aria-live="polite">${read(w)}</p>
      ${picture()}
      <input type="range" id="nx-ahead-hour" min="${from}" max="${to}" step="1" value="${at}" aria-label="Hour to read" aria-valuetext="${esc(`${w.head} ${w.rest}`)}">
    </div>`;
  }
  const read = w => `<b>${esc(w.head)}</b> ${esc(w.rest)}`;
  function turnTo(i) {
    at = i; picked = instant(i);
    const w = words(i), slider = drawnBy('hour');
    drawnBy('read').innerHTML = read(w);
    drawnBy('hand').setAttribute('d', hand(i));
    slider.value = String(i); slider.setAttribute('aria-valuetext', `${w.head} ${w.rest}`);
  }

  /* ---- the days, as the node summed them ---- */
  const figure = key => got.forecast.figures.find(f => f.key === key) || {};
  const HOW = { max: 'at most', min: 'at least', mean: 'on average' };
  function facts(d) {
    const all = [];
    for (const [key, r] of Object.entries(d.rows)) {
      const f = figure(key), label = f.label ? say(f.label) : cap(key.replace(/_/g, ' '));
      // the node judges the whole figure and this one is rounded, so one a hair over the line must not read as the line
      const over = r.state === 'over', shown = num(r.value, f.dp ?? 1), hair = over && real(r.line) && shown === num(r.line, f.dp ?? 1);
      if (real(r.value)) all.push({ label, over, hours: r.hours_over, line: r.line, unit: r.unit, value: hair ? `just over ${num(r.line)}` : shown, how: HOW[r.of] || '', peak: real(r.peak) ? `, ${num(r.peak, f.dp ?? 0)} at ${r.peak_at}` : '' });
      if (real(r.gust)) all.push({ label: 'Gusts', value: num(r.gust, 0), unit: figure('wind').unit || 'km/h', how: 'at most', peak: '' });
      if (real(r.rain_mm)) all.push(r.rain_mm > 0 ? { label: 'Rain', value: num(r.rain_mm, 0), unit: 'mm', how: 'in all', peak: r.rain_hours ? `, ${r.rain_hours}` : '' } : { label: 'Rain', none: true });
    }
    return all;
  }
  const warning = w => `<p class="nx-ah-warn">${esc((say(w.texts || {}) || w.state || '').split('\n')[0])} <span>${w.sent ? 'sent' : 'not sent'}</span></p>`;
  function column(d, i) {
    const all = facts(d), lead = all.find(x => x.over && x.hours) || all.find(x => x.value), name = named(d.date), full = NX.day(iso(midnight(d.date) + 12 * HOUR));
    const warned = got.forecast.watches.filter(w => w.crosses.includes(d.date)), more = (got.forecast.lines || []).filter(l => l.days[d.date]),
      own = expects().filter(x => x.days[d.date] && !written(x, d.date, more.map(l => say(l.days[d.date]))));
    const big = !lead ? '' : lead.over && lead.hours ? `<p class="nx-ah-big"><b>${lead.hours}</b> <span>${lead.hours === 1 ? 'hour' : 'hours'} past ${num(lead.line)} ${esc(lead.unit)}</span></p>` : `<p class="nx-ah-big"><b>${lead.value}</b> <span>${esc(lead.unit)} ${esc(lead.how)}</span></p>`;
    return `<section class="nx-ah-day${name === 'tomorrow' ? ' lead' : ''}" data-date="${d.date}" aria-label="${esc(full)}">
      <h3 class="nx-ah-name">${esc(cap(name))} ${name === full ? '' : `<span>${esc(full)}</span>`}</h3>${big}
      ${warned.map(w => `<p class="nx-ah-warn">${esc(say(w.label))} passes ${num(w.line)} ${esc(w.unit)}</p>`).join('')}${(d.warnings || []).map(warning).join('')}
      <ul class="nx-ah-facts">${all.map(x => `<li>${esc(x.none ? 'No rain expected' : `${x.label} ${x.value} ${x.unit} ${x.how}${x.peak}`)}</li>`).join('')}${more.map(l => `<li>${l.title ? `<b>${esc(say(l.title))}</b> ` : ''}${esc(say(l.days[d.date]))}</li>`).join('')}${own.map(x => expected(x, d.date, '')).join('')}</ul>
      ${stamp('model')}</section>`;
  }
  function headline(f) {
    const past = [];
    f.days.forEach(d => facts(d).forEach(x => { if (x.over && x.hours) { const p = past.find(q => q.label === x.label); if (p) p.when.push([x.hours, d.date]); else past.push({ ...x, when: [[x.hours, d.date]] }); } }));
    const on = date => (['today', 'tomorrow'].includes(named(date)) ? named(date) : `on ${named(date)}`);
    if (past.length) { const p = past[0]; return `${p.label} should pass ${num(p.line)} ${p.unit} for ${list(p.when.map(([h, d], i) => `${h}${i ? '' : h === 1 ? ' hour' : ' hours'} ${on(d)}`))}, by the forecast.`; }
    const w = f.watches.find(x => coming(x).length), still = f.watches.find(until), line = x => `${num(x.line)} ${x.unit}`;
    if (w) return `${say(w.label)} should pass ${line(w)} ${list(coming(w).map(on))}.`;
    if (still) return `${say(still.label)} passes ${line(still)} in ${until(still)}.`;
    return f.watches.length ? `Nothing it watches for is expected in these ${COUNT[f.days.length] || ''} days.`.replace('  ', ' ') : 'The next days, hour by hour.';
  }
  function watching(f) {
    if (!f.watches.length) return '';
    return `<h3 class="nx-ah-h">What the node watches for</h3><div class="nx-ah-watches">${f.watches.map(w => {
      const ahead = coming(w), when = [until(w), ...ahead.map(named)].filter(Boolean), hit = when.length > 0, row = view.rows.find(r => r.key === w.key), hour = ahead.length && row && row.cells.some(c => c && c.over && !c.heard), inner = `<svg viewBox="0 0 24 24" aria-hidden="true"><path class="${hit ? 'nx-ah-full' : 'nx-ah-rest'}" d="${hexa(12, 12, 10)}"/></svg><span><b>${esc(say(w.label))}</b> past ${num(w.line)} ${esc(w.unit)}</span><span class="nx-ah-state">${hit ? esc(list(when)) : 'not expected'}</span>`;
      return hour ? `<button type="button" class="nx-ah-watch on" data-cross="${esc(w.key)}" data-colour="${esc(w.key)}">${inner}</button>` : `<div class="nx-ah-watch${hit ? ' on' : ''}" data-colour="${esc(w.key)}">${inner}</div>`;
    }).join('')}</div>`;
  }
  const sources = f => `<details class="nx-how"><summary>Where this comes from</summary>${f.sources.map(s => s.absent ? `<p><b>${esc(s['name'] || s.sensor_id)}</b>: nothing has arrived from it yet.</p>` : `<p><b>${esc(s['name'])}</b> ${[s.issued && `issued ${NX.when(s.issued)}`, s.fetched && `read ${NX.when(s.fetched)}`, real(s.km_from_node) && s.km_from_node >= .1 && `for a point ${num(s.km_from_node, 1)} km from here`].filter(Boolean).map(esc).join(', ')}</p>`).join('')}${f.far_from_node ? '<p>The nearest point it is made for is far from here, so read it as the region.</p>' : ''}${f.attribution.map(a => `<p>${esc(a)}</p>`).join('')}</details>`;

  /* What the node's own model expects, one line a subject, on the days the model stands behind. It speaks of outside when it
     has a sensor there, and of inside when it has not. A community node speaks of outside only. Each sensor by itself is in Data. */
  function expects() {
    const m = got.predict, about = NX.data.issues || {}, all = [], today = dated(now());
    if (!m || m.state !== 'ok') return all;
    const run = m.origin || today, kin = (NX.data.layers || {}).kind === 'community';             // its "today" is the day it was run for
    for (const [key, issue] of Object.entries(about.issues || {})) {
      const own = m.rows.filter(r => r.metric === issue.metric), near = own.length ? own : m.rows.filter(r => ((about.metrics || {})[r.metric] || {}).issue === key && r.unit === issue.unit);
      const out = near.filter(r => !r.indoor), rows = out.length ? out : kin ? [] : near, days = {};
      for (const [d, k] of [[run, 'today'], [after(run), 'tomorrow']]) {
        const said = rows.map(r => r[k]).filter(x => x && x.shown);
        if (said.length && d >= today) days[d] = [Math.min(...said.map(x => x.low)), Math.max(...said.map(x => x.high))].map(v => num(v, 0));
      }
      if (Object.keys(days).length) all.push({ name: say(issue.name || issue.title), unit: issue.unit || '', where: out.length ? 'outside' : 'inside', days });
    }
    return all;
  }
  const expected = (x, d, when) => `<li><b>${esc(x.name)}</b> ${x.where}${when}, by this node's own model: ${esc(x.days[d].join(' to '))} ${esc(x.unit)}</li>`;
  /* a pack may have written the same figure into the day already, and then it is not said twice */
  const written = (x, d, texts) => texts.some(t => { const i = t.indexOf(`${x.days[d][1]} ${x.unit}`); return i >= 0 && !/[\d.,]/.test(t[i - 1] || '') && !/[\p{L}\d]/u.test(t[i + x.days[d][1].length + 1 + x.unit.length] || ''); });
  function alone() {
    const all = expects().flatMap(x => Object.keys(x.days).map(d => expected(x, d, ` ${named(d)}`)));
    return all.length ? `<ul class="nx-ah-facts">${all.join('')}</ul>${stamp('model')}` : '';
  }

  const why = text => `<p class="nx-ah-none">${esc(text)}</p>`;
  function ahead() {
    const f = got.forecast;
    if (typeof f === 'string') return why(f) + alone();
    if (!f.days.length || !f.figures.length) return why('The forecast has not arrived yet.') + alone() + sources(f);
    view = lay(f);
    const n = Math.floor((now() - view.first) / HOUR);
    const kept = picked === null ? -1 : Math.floor((picked - view.first) / HOUR);
    if (kept < 0 || kept >= view.count) picked = null;
    at = picked === null ? onward(Math.max(0, n + 1), view.count) : kept;
    shown = Math.max(0, view.days.findIndex(d => at >= d.from && at < d.to));
    const cols = f.days.map(column);
    return `${got.late ? why(got.late) : ''}<p class="nx-ah-answer">${esc(headline(f))}</p>${screen()}<div class="nx-ah-cols">${phone() ? cols[shown] || '' : cols.join('')}</div>${watching(f)}${sources(f)}`;
  }

  /* ---- read together ---- */
  const LAST = a => a[a.length - 1];
  const hourOf = start => (start ? +start.slice(11, 13) : 0);
  function tally(total, done, W, H, noun, cls) {
    const each = Math.max(1, Math.ceil(total / 120)), n = Math.ceil(total / each), full = Math.round(done / each);
    const cols = Math.max(1, Math.ceil(Math.sqrt(n * W / (H - 40) * 1.1))), rows = Math.ceil(n / cols), r = Math.min(26, (W - 12) / (cols + .5) / 1.78, (H - 44) / (rows * 1.5 + .5));
    return Array.from({ length: n }, (_, i) => { const c = i % cols, q = Math.floor(i / cols); return `<path class="${i < full ? 'nx-ah-full' : cls}" d="${hexa(8 + r + (c + (q % 2) / 2) * r * 1.78, 6 + r + q * r * 1.5, r * .9)}"/>`; }).join('')
      + (each > 1 ? `<text x="8" y="${H - 23}">each mark is ${each} ${esc(noun[0])}</text>` : '') + `<text x="8" y="${H - 7}">${esc(noun[1])}</text>`;
  }
  const only = series => Object.values(series)[0];
  const pair = (series, fn) => { const [a, b] = Object.values(series), [na, nb] = Object.keys(series); return fn(a, b, na, nb); };
  const bounds = (...all) => { const v = all.flat().filter(real); return [Math.min(...v), Math.max(...v)]; };
  const PICTURE = {
    over: d => {
      const v = only(d.series), h0 = hourOf(d.start), [, hi] = bounds(v, [d.line || 0]), W = phone() ? 340 : 640, X = 36, sx = (W - X - 8) / 24, rows = Math.ceil((v.length + h0) / 24), sy = Math.min(30, (phone() ? 176 : 250) / rows), t0 = Date.parse(d.start);
      return [W, Math.round(rows * sy + 34), v.map((x, i) => {
        if (!real(x)) return '';
        const k = i + h0, cx = X + (k % 24 + .5) * sx, cy = 8 + (Math.floor(k / 24) + .5) * sy;
        return x > d.line ? `<path class="nx-ah-full" d="${hexa(cx, cy, Math.min(sx, sy) * (.32 + (x - d.line) / (hi - d.line || 1) * .22))}"/>` : `<circle class="nx-ah-dot" cx="${p1(cx)}" cy="${p1(cy)}" r="1.6"/>`;
      }).join('') + Array.from({ length: rows }, (_, r) => `<text x="0" y="${p1(8 + (r + .5) * sy + 4)}">${esc(NX.day(iso(t0 + r * 24 * HOUR)).slice(0, 3))}</text>`).join('')
        + [0, 6, 12, 18].map(h => `<text x="${p1(X + h * sx)}" y="${Math.round(rows * sy + 26)}">${String(h).padStart(2, '0')}</text>`).join('')];
    },
    lag: d => pair(d.series, (a, b, na, nb) => {
      const W = 236, C = 118, h0 = hourOf(d.start), [lo, hi] = bounds(a, b), R = v => 30 + (v - lo) / (hi - lo || 1) * 66;
      const loop = (s, cls) => runs(s, 0, s.length, () => true).concat().map(r => (r.length > 1 ? `<path class="${cls}" d="M${r.map(i => turn(C, C, R(s[i]), (i + h0) % 24 * 15)).join('L')}"/>` : '')).join('');
      return [W, 274, `<circle class="nx-ah-ring" cx="${C}" cy="${C}" r="96"/><circle class="nx-ah-ring" cx="${C}" cy="${C}" r="30"/>${loop(b, 'nx-ah-other')}${loop(a, 'nx-ah-line')}
        ${[0, 6, 12, 18].map(h => { const [x, y] = turn(C, C, 107, h * 15).split(' '); return `<text text-anchor="middle" x="${x}" y="${+y + 4}">${String(h).padStart(2, '0')}</text>`; }).join('')}
        <path class="nx-ah-line" d="M8 246H26"/><text x="34" y="250">${esc(na)}</text><path class="nx-ah-other" d="M8 263H26"/><text x="34" y="267">${esc(nb)}</text>`];
    }),
    cool: d => pair(d.series, (a, b, na, nb) => {
      const both = a.map((v, i) => [v, b[i]]).filter(([x, y]) => real(x) && real(y)), W = 236, [lo, hi] = bounds(both.flat()), y = v => 150 - (v - lo) / (hi - lo || 1) * 126, sx = 200 / (both.length || 1);
      return [W, 206, both.map(([p, q], i) => { const x = 34 + (i + .5) * sx; return `<path class="nx-ah-rule" d="M${p1(x)} ${p1(y(p))}V${p1(y(q))}"/><path class="nx-ah-full" d="${hexa(x, y(p), Math.min(3.4, sx * .55))}"/><path class="nx-ah-open" d="${hexa(x, y(q), Math.min(3.4, sx * .55))}"/>`; }).join('')
        + (both.length ? `<text x="0" y="28">${num(hi, 0)}°</text><text x="0" y="154">${num(lo, 0)}°</text>` : '') + `<path class="nx-ah-full" d="${hexa(12, 178, 4)}"/><text x="24" y="182">${esc(na)}</text><path class="nx-ah-open" d="${hexa(12, 195, 4)}"/><text x="24" y="199">${esc(nb)}, by afternoon hour</text>`];
    }),
    acts: d => pair(d.series, (a, b) => [236, 180, tally(LAST(a), LAST(b), 236, 180, ['asks', 'filled when answered'], 'nx-ah-open')]),
    air: d => pair(d.series, (a, b) => [236, 180, tally(LAST(a), LAST(b), 236, 180, ['times', 'filled when it stayed quiet'], 'nx-ah-open')]),
    roofs: d => pair(d.series, (a, b) => [236, 200, tally(LAST(a), LAST(b), 236, 200, ['roofs', 'dashed is not on the map'], 'nx-ah-rest')]),
    /* the hours of a day side by side, on the hour axis of the week above it */
    dust: d => {
      const v = only(d.series), [, hi] = bounds(v, [d.line || 0]), worst = Math.max(...v.filter(real)), W = phone() ? 340 : 640, X = 36, sx = (W - X - 8) / 24, H = 132, y = x => H - x / (hi || 1) * 112;
      return [W, H + 26, v.map((x, h) => (real(x) ? `<path class="nx-ah-bar${x === worst ? ' nx-ah-worst' : ''}" d="M${p1(X + (h + .5) * sx)} ${H}V${p1(y(x))}"/>` : '')).join('')
        + `<path class="nx-ah-rule" d="M${X} ${H}H${W - 8}"/>` + (real(d.line) ? `<path class="nx-limit" d="M${X} ${p1(y(d.line))}H${W - 8}"/><text class="nx-at" text-anchor="end" x="${W - 8}" y="${p1(y(d.line) - 5)}">line ${num(d.line)}</text>` : '')
        + [0, 6, 12, 18].map(h => `<text x="${p1(X + h * sx)}" y="${H + 18}">${String(h).padStart(2, '0')}</text>`).join('')];
    },
  };
  const CARD = { over: 'the line', lag: 'the delay', cool: 'indoors', acts: 'asks', air: 'windows', roofs: 'roofs', dust: 'the hour' };
  const UNDER = { over: 1, dust: 2 };
  function saying(x, i) {
    const d = x.draw, make = d && PICTURE[d.shape], art = make && make(d), f = x.figure, from = x.from || {}, unit = f.unit === ':00' ? '' : f.unit;
    const shownFigure = f.unit === ':00' ? `${String(f.value).padStart(2, '0')}:00` : num(f.value, f.dp);
    return `<article class="nx-say${i ? '' : ' lead'}"${d ? ` data-draw="${esc(d.shape)}"` : ''}>
      <div class="nx-say-t"><p class="nx-say-n"><b>${esc(shownFigure)}</b>${unit ? ` <span>${esc(unit)}</span>` : ''}${real(f.of) ? ` <span>of ${num(f.of, 0)}</span>` : ''}</p><h3 class="nx-say-h">${esc(say(x.says))}</h3></div>
      ${art ? `<div class="nx-screen nx-say-art"><svg class="nx-chart" viewBox="0 0 ${art[0]} ${art[1]}" role="img" aria-label="${esc(say(x.says))}">${art[2]}</svg></div>` : ''}
      <p class="nx-say-f"><span>${esc(say(from.word) || '')}${x.pack ? ` · ${esc(x.pack)}` : ''}</span> ${f.model ? stamp('model') : ''}</p>
      ${x.opens ? `<a class="nx-say-go" href="#${esc(x.opens.door)}/${esc(x.opens.at)}">See it on ${esc(cap(x.opens.door))} <span aria-hidden="true">→</span></a>` : ''}
    </article>`;
  }
  function together() {
    const sent = (got.insights && got.insights.insights) || [], none = !sent.length, stands = x => (x.draw && UNDER[x.draw.shape]) || 0;
    /* the hours of a day stand right under the week they come from, on the same hours */
    const hours = !none && stands(sent[0]) === 1 && sent.find(x => stands(x) === 2), all = hours ? [sent[0], hours, ...sent.filter(x => x !== sent[0] && x !== hours)] : sent;
    $('nx-numbers').hidden = none; $('nx-numbers-tab').hidden = none;
    if (none) return '';
    if (card >= all.length) card = 0;
    const top = hours ? 4 : 3, rest = all.length - top;
    if (!phone()) return `<div class="nx-says"${hours ? ' data-hours' : ''} data-n="${Math.min(all.length, top)}" data-rest="${rest > 3 ? rest % 4 || 4 : Math.max(0, rest)}">${all.map(saying).join('')}</div>`;
    return `<div class="nx-say-keys">${all.map((x, i) => `<button type="button" class="nx-tool" data-say="${i}" aria-pressed="${i === card}">${esc((x.draw && CARD[x.draw.shape]) || x.pack || String(i + 1))}</button>`).join('')}</div><div class="nx-says">${saying(all[card], 0)}</div>`;
  }

  /* ---- on the page ---- */
  const KEPT = ['ahead', 'day', 'cross', 'say'];
  function put(id, html) {
    const box = $(id), on = document.activeElement, mine = on && box.contains(on), key = mine && KEPT.find(k => on.dataset && k in on.dataset), value = key && on.dataset[key], slider = mine && on.id === 'nx-ahead-hour';
    box.innerHTML = html;
    const back = slider ? drawnBy('hour') : key && box.querySelector(`[data-${key}="${value}"]`);
    if (back) back.focus({ preventScroll: true });
  }
  const draw = () => { if (held) { put('nx-next-in', ahead()); put('nx-numbers-in', together()); } };

  /* drawn again when an answer or the hour changed */
  function show() {
    const as = `${dated(now())} ${clock(now()).slice(0, 2)} ${JSON.stringify(got)}`;
    if (as !== drawn) { drawn = as; draw(); } else moveNow();
  }

  async function ask() {
    if (!NX.data) return;
    const reader = () => (NX.recording() ? 'recording' : String(!!NX.state.viewOnly)), who = reader();
    if (who === 'recording') { got = { forecast: 'A recording holds no forecast.', insights: null, predict: null, past: {} }; held = 'recording'; if (drawn !== held) { drawn = held; draw(); } return; }
    /* a screen that lost its token drops what the token read at once, before any new answer */
    if (held === 'false' && who === 'true') { got = { forecast: 'The forecast is being read again.', insights: null, predict: null, past: {} }; held = who; asked = 0; drawn = ''; draw(); }
    if (asking) return;
    if (held === who && Date.now() - asked < FRESH) return show();
    asking = true;
    const gone = () => reader() !== who;                                  // these answers were for another reader
    try {
      const optional = path => NX.get(path).catch(e => (e.status && e.status < 500 ? null : undefined));
      const ROUTES = 'insights predict';                       // two of the node's own routes, each may be missing
      const [forecast, insights, predict] = await Promise.all([
        NX.get('forecast?hours=72').catch(e => (e.status === 404 ? 'No forecast is read here.' : undefined)), ...ROUTES.split(' ').map(optional)]);
      if (gone()) return;
      const layers = ((NX.data.layers || {}).layers || []).map(l => l.key), past = {}, old = held === who ? got : {};          // what a trusted reader saw does not stay for the next one
      let lost = forecast === undefined || insights === undefined;
      if (forecast && forecast.figures) await Promise.all(forecast.figures.filter(f => layers.includes(f.key)).map(async f => { const h = await optional(`layers/${f.key}/hours`), had = h === undefined ? (old.past || {})[f.key] : h; if (h === undefined) lost = true; if (had) past[f.key] = had; }));
      if (gone()) return;
      const keep = !forecast && old.forecast && typeof old.forecast !== 'string', when = forecast ? iso(now()) : readAt;
      got = { forecast: forecast || (keep ? old.forecast : 'The forecast could not be read just now.'), late: keep ? `The forecast could not be read just now. This one was read ${NX.when(when)}.` : null, insights: insights === undefined ? old.insights : insights, predict: predict === undefined ? old.predict : predict, past: keep ? old.past : past };
      readAt = when;
      asked = lost ? 0 : Date.now(); held = who;
      show();
    } finally { asking = false; if (gone()) ask(); }
  }

  function press(ev) {
    const hit = ev.target.closest('[data-ahead],[data-day],[data-cross],[data-say]');
    if (!hit) return;
    const d = hit.dataset;
    if (d.ahead !== undefined) return turnTo(+d.ahead);
    if (d.say !== undefined) { card = +d.say; return put('nx-numbers-in', together()); }
    if (d.day !== undefined) { const day = view.days[+d.day], n = Math.floor((now() - view.first) / HOUR) + 1, own = i => i >= day.from && i < day.to; picked = own(onward(n, view.count)) ? null : instant(onward(own(n) ? n : day.from + 12, day.to)); return put('nx-next-in', ahead()); }
    const row = view.rows.find(r => r.key === d.cross), first = row ? row.cells.findIndex(c => c && c.over && !c.heard) : -1;
    if (first < 0) return;
    if (phone()) { picked = instant(first); put('nx-next-in', ahead()); } else turnTo(first);
    drawnBy('hour').focus();
  }
  $('nx-next').addEventListener('click', press);
  $('nx-next').addEventListener('input', ev => { if (ev.target.id === 'nx-ahead-hour') turnTo(+ev.target.value); });
  $('nx-numbers').addEventListener('click', press);
  for (const query of [NARROW, PHONE]) { const width = matchMedia(query); if (width.addEventListener) width.addEventListener('change', draw); }
  NX.on('data', ask);
})();
