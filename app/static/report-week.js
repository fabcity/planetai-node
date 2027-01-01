/* The weekly report, at /?layout=report#week. The reader picks sensors, a week and the two lines; the node counts
   (GET /weekly) and this draws what it counted. The address holds every choice, so a week can be sent to someone.
   Rooms are in it only for the household, on its own screen: printing asks the node again with no key. */
(() => {
  const { $, list, at, esc, num, ask, read, status, sheet, zone, foot, pages, token } = NXReport;
  const KEYS = ['m', 's', 'bad', 'high', 'w', 'wk', 'lang'];
  const SHORT = { day: 'numeric', month: 'short' }, DOW = { weekday: 'short' };
  let pick = {}, W = null, smoke = null, h = {}, rooms = false, turn = 0;
  const L = () => W.words || {};
  const day = (d, asked = SHORT) => at(String(d).slice(0, 10), asked);
  const bold = t => esc(t).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
  const rows = name => { const p = (W.parts || {})[name] || {}; return list(p.rows).map(r => Object.fromEntries(list(p.cols).map((c, i) => [c, r[i]]))); };
  const cap = t => String(t).charAt(0).toUpperCase() + String(t).slice(1);
  const spell = m => String(m || '').replace(/_/g, ' ');

  /* ---- what can be picked ---- */
  function controls() {
    const l = L(), latest = list(W.week_starts).slice().reverse(), full = W.picked.length >= W.max_sensors;
    const option = (v, text, on) => `<option value="${esc(v)}"${on ? ' selected' : ''}>${esc(text)}</option>`;
    const groups = new Map();
    for (const s of list(W.sensors)) groups.set(s.source || l.other, [...(groups.get(s.source || l.other) || []), s]);
    return `<form class="rp-pick" id="rp-pick"><div class="rp-set">
<label>${esc(l.v_metric || 'Metric')}<select name="m">${list(W.metrics).map(m => option(m, spell(m), m === W.metric)).join('')}</select></label>
<label>${esc(l.week_pick || 'Week')}<select name="wk">${latest.map((w, i) => option(w, `${day(w)}${i ? '' : ` · ${l.so_far || 'so far'}`}`, w === W.wk)).join('')}</select></label>
<label>${esc(cap(l.weeks_n || 'weeks'))}<select name="w">${[4, 8, 12].map(n => option(n, n, n === W.weeks)).join('')}</select></label>
<label>${esc(l.v_bad || 'Bad-day line')}<input name="bad" type="number" min="0" step="any" value="${esc(W.bad)}"></label>
<label>${esc(l.v_high || 'High line')}<input name="high" type="number" min="0" step="any" value="${esc(W.high)}"></label>
<label>Language<select name="lang">${option('en', 'English', W.lang !== 'id')}${option('id', 'Indonesia', W.lang === 'id')}</select></label></div>
<details class="rp-who"${W.picked.length ? '' : ' open'}><summary>${esc((l.picked_n || '{n} places picked').replace('{n}', W.picked.length).replace('{node}', W.node || ''))}</summary>
<label class="rp-find">${esc(l.find || 'Find')}<input type="search" id="rp-find" autocomplete="off"></label>
${[...groups].map(([name, all]) => `<fieldset><legend>${esc(name)}</legend>${all.map(s => { const on = W.picked.includes(s.id); return `<label data-find="${esc(String(s.label).toLowerCase())}"><input type="checkbox" name="s" value="${esc(s.id)}"${on ? ' checked' : full ? ' disabled' : ''}> ${esc(s.label)}</label>`; }).join('')}</fieldset>`).join('')}
</details></form>`;
  }

  /* ---- the week ---- */
  const tile = (v, said) => `<div><b>${esc(v)}</b><span>${esc(said)}</span></div>`;
  function tiles() {
    const l = L(), S = W.summary || {}, all = list(S.sensors), o = S.overall || {}, u = W.unit || '';
    const top = (v, place, d, hour) => tile(v == null ? '\u2013' : num(v) + u, [l.highest_hour, place, d ? day(d, { weekday: 'short', day: 'numeric', month: 'short' }) : '', hour].filter(Boolean).join(' · '));
    if (all.length === 1) {
      const s = all[0];
      return tile(s.counted ? s.bad : '\u2013', String((s.counted === 7 ? l.bad_of : l.of_counted) || '').replace('{n}', s.counted)) + tile(s.verdict || '\u2013', l.verdict) + top(s.peak, '', s.peak_day, s.peak_at);
    }
    return tile(o.avg_bad == null ? '\u2013' : num(o.avg_bad), l.avg_bad) + tile(o.worst || '\u2013', l.worst_place) + top(o.peak, o.peak_place, o.peak_day, o.peak_at);
  }
  function grid() {
    const l = L(), all = list((W.summary || {}).sensors).slice().sort((a, b) => b.bad - a.bad || (b.worst_mean || 0) - (a.worst_mean || 0));
    const heads = list((all[0] || {}).days).map(d => `<th scope="col">${esc(day(d.day, DOW))}<br>${esc(day(d.day, { day: 'numeric' }))}</th>`).join('');
    const block = d => {
      if (!d.counted) return `<td class="rp-blk none"><span title="${esc(l.not_counted)}">\u2013<i class="rp-off">${esc(l.not_counted)}</i></span></td>`;
      const cls = d.band == null ? (d.bad ? 'plain bad' : 'plain') : `aqi-${Number(d.band)}${d.edge ? ' edge' : ''}`;
      const said = d.band == null ? '' : l['band_' + d.band] || '';
      return `<td class="rp-blk ${cls}"><span title="${esc([said, d.bad ? l.over_line : ''].filter(Boolean).join(' · '))}">${esc(num(Math.round(d.mean)))}</span></td>`;
    };
    const key = list(W.index).length ? `<p class="rp-key">${[0, 1, 2, 3, 4].map(i => `<span><i class="rp-dot aqi-${i}"></i>${esc(l['band_' + i] || '')}</span>`).join('')}</p><p class="rp-small">${esc(l.colours_from)}${
      all.some(s => s.days.some(d => d.edge)) ? ` ${esc(`\u25aa ${l.edge_note}`)}.` : ''}</p>` : '';
    return `<div class="rp-wide" tabindex="0" role="region" aria-label="${esc(l.the_week)}"><table class="rp-table rp-week"><thead><tr><th scope="col">${esc(l.sensor)}</th>${heads}<th scope="col">${esc(l.bad_days)}</th></tr></thead><tbody>${
      all.map(s => `<tr><th scope="row">${esc(s.label)}</th>${list(s.days).map(block).join('')}<td><b>${esc(s.counted ? s.bad : '\u2013')}</b>/${esc(s.counted)}</td></tr>`).join('')}</tbody></table></div>${key}`;
  }

  /* ---- one small drawing for each sensor, all on one scale ---- */
  const BOX = { w: 480, h: 120, l: 34, b: 18, t: 8 };
  const frame = (title, top, line, inside, ends) => {
    const y = v => BOX.t + (BOX.h - BOX.t - BOX.b) * (1 - Math.min(v, top) / top);
    return `<figure class="rp-small-one"><figcaption>${esc(title)}</figcaption><svg viewBox="0 0 ${BOX.w} ${BOX.h}" role="img" aria-label="${esc(title)}">`
      + `<text x="${BOX.l - 5}" y="${y(top) + 8}" text-anchor="end">${esc(num(Math.round(top)))}</text><text x="${BOX.l - 5}" y="${y(0)}" text-anchor="end">0</text>`
      + inside(y) + (line <= top ? `<line class="ln" x1="${BOX.l}" x2="${BOX.w}" y1="${y(line)}" y2="${y(line)}"/>` : '') + `<line class="ax" x1="${BOX.l}" x2="${BOX.w}" y1="${y(0)}" y2="${y(0)}"/>`
      + `<text x="${BOX.l}" y="${BOX.h - 4}">${esc(ends[0])}</text><text x="${BOX.w}" y="${BOX.h - 4}" text-anchor="end">${esc(ends[1])}</text></svg></figure>`;
  };
  const DAY_MS = 864e5, first = iso => Date.parse(String(iso).slice(0, 10));
  function daily() {
    const all = rows('days').filter(r => r.mean != null), from = first(W.t0), n = Math.max(1, Math.round((first(W.t1) - from) / DAY_MS) + 1);
    if (!all.length) return '';
    const top = Math.max(W.bad * 1.25, ...all.map(r => r.mean)), step = (BOX.w - BOX.l) / n;
    return `<div class="rp-smalls">${[...new Set(all.map(r => r.label))].map(name => frame(name, top, W.bad, y => all.filter(r => r.label === name).map(r => {
      const x = BOX.l + step * Math.round((first(r.day) - from) / DAY_MS), heard = r.hours >= W.full_day;
      return `<rect class="${heard ? (r.mean > W.bad ? 'over' : 'under') : 'thin'}" x="${(x + step * .12).toFixed(1)}" width="${(step * .76).toFixed(1)}" y="${y(r.mean).toFixed(1)}" height="${(y(0) - y(r.mean)).toFixed(1)}"><title>${esc(`${day(r.day)}: ${num(r.mean)}${W.unit || ''}`)}</title></rect>`;
    }).join(''), [day(W.t0), day(W.t1)])).join('')}</div>`;
  }
  function hourly() {
    const start = first(W.wk), end = start + 7 * DAY_MS, names = new Set(list((W.summary || {}).sensors).map(s => s.label));
    /* the node sends its own clock time, so the hour is read off the text and no zone is applied */
    const clock = t => first(t) + 36e5 * Number(String(t).slice(11, 13) || 0);
    const all = rows('hours').map(r => { const [t, name, v] = Object.values(r); return { t: clock(t), name, v }; }).filter(r => names.has(r.name) && r.v != null && r.t >= start && r.t < end);
    if (!all.length) return '';
    const top = Math.max(W.high * 1.25, ...all.map(r => r.v)), x = t => BOX.l + (BOX.w - BOX.l) * (t - start) / (end - start);
    return `<div class="rp-smalls">${[...new Set(all.map(r => r.name))].map(name => frame(name, top, W.high, y => {
      let last = 0;
      const d = all.filter(r => r.name === name).sort((a, b) => a.t - b.t).map(r => { const go = last && r.t - last <= 3 * 36e5 ? 'L' : 'M'; last = r.t; return `${go}${x(r.t).toFixed(1)} ${y(r.v).toFixed(1)}`; }).join('');
      return `<path class="hr" d="${d}"/>`;
    }, [day(W.wk), day(new Date(end - 1).toISOString())])).join('')}</div>`;
  }

  const table = (name, drop = []) => {
    const all = rows(name);
    if (!all.length) return '';
    const cols = Object.keys(all[0]).filter(c => !drop.includes(c));
    const cell = v => (typeof v === 'number' ? num(v) : /^\d{4}-\d{2}-\d{2}/.test(v) ? day(v) : v ?? '\u2013');
    return `<div class="rp-wide" tabindex="0" role="region" aria-label="${esc(name === 'weeks' ? L().p_weeks : L().p_baddays)}"><table class="rp-table rp-many"><thead><tr>${cols.map(c => `<th scope="col">${esc(c)}</th>`).join('')}</tr></thead><tbody>${
      all.map(r => `<tr>${cols.map(c => `<td${typeof r[c] === 'number' ? ' class="n"' : r[c] === L().worse ? ' class="worse"' : ''}>${esc(cell(r[c]))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  };
  const sec = (title, inside, cls) => (inside ? NXReport.part(title, inside, cls) : '');

  /* ---- the smoke days, on a community node: a row for each month and a square for each day ---- */
  function smoky() {
    if (!smoke || !list(smoke.days).length) return '';
    const days = list(smoke.days), by = new Map(days.map(d => [d.day, d])), n = days.filter(d => d.state === 'smoke').length, deaf = days.filter(d => d.state === 'unheard').length;
    const SAID = { smoke: 'a smoke day', clear: 'clear', unheard: 'not heard well enough' }, rule = smoke.rule || {}, coming_ = smoke.arriving;
    const months = list(smoke.months).map(m => `<tr><th scope="row">${esc(at(m.month + '-01', { month: 'short', year: 'numeric' }))}</th><td><span class="rp-days" aria-hidden="true">${
      Array.from({ length: 31 }, (_, i) => { const d = by.get(`${m.month}-${String(i + 1).padStart(2, '0')}`); return `<i class="${d ? esc(d.state) : 'no'}"${d ? ` title="${esc(`${day(d.day)}: ${SAID[d.state] || ''}`)}"` : ''}></i>`; }).join('')}</span></td><td class="n"><b>${esc(m.smoke)}</b></td></tr>`).join('');
    return sec('Smoke days', `<p class="rp-p">${esc(`${n === 1 ? 'One smoke day' : `${num(n)} smoke days`} since ${day(smoke.from, { day: 'numeric', month: 'long', year: 'numeric' })}.`)}${deaf ? ` ${esc(num(deaf))} days were not heard well enough to say.` : ''}${
      coming_ ? ` Smoke is arriving now from the ${esc(coming_.sector)}, ${esc(num(coming_.from))} to ${esc(num(coming_.to))} km away.` : ''}</p>`
      + `<div class="rp-wide"><table class="rp-table rp-smoke"><thead><tr><th scope="col">Month</th><th scope="col">Day 1 to 31</th><th scope="col">Smoke days</th></tr></thead><tbody>${months}</tbody></table></div>`
      + '<p class="rp-key"><span><i class="rp-dot smoke"></i>a smoke day</span><span><i class="rp-dot clear"></i>clear</span><span><i class="rp-dot unheard"></i>not heard well enough</span></p>'
      + `<p class="rp-small">${esc(`A smoke hour is an hour when PM2.5 is at least ${num(rule.line)} \u00b5g/m\u00b3 and at least ${num(rule.ratio)} times what it usually reads at that hour, with at least ${num(rule.stations)} outdoor sensors reporting. A smoke day has ${num(rule.hours)} smoke hours or more.`)}</p>`);
  }

  function draw() {
    const l = L(), air = list(W.index).length, title = air && W.area ? String(l.around || l.title).replace('{area}', W.area) : l.title;
    const end = at(new Date(first(W.wk) + 6 * DAY_MS).toISOString().slice(0, 10), { day: 'numeric', month: 'long', year: 'numeric' });
    const span = `${day(W.wk, { day: 'numeric', month: 'long' })} to ${end}${W.wk_complete ? '' : ` · ${l.so_far}`}`;
    const lines = [String((W.bad_source === 'who' ? l.who_line : l.set_by_reader) || '').replace('{v}', num(W.bad)).replace('{unit}', W.unit || ''), `${l.high_line} ${num(W.high)}${W.unit || ''}`].join(' · ');
    const body = !W.metric || !list(W.sensors).length ? `<p class="rp-p">${esc(l.none)}</p>` : !W.picked.length ? `<p class="rp-p">${esc(l.pick)}</p>`
      : `<div class="rp-tiles">${tiles()}</div>${sec(l.the_week, grid())}${sec(l.p_daily, daily())}${sec(l.p_hours, hourly())}${sec(l.p_weeks, table('weeks'))}${
        rows('baddays').length ? sec(l.p_baddays, `<details class="rp-all"><summary>${esc(num(rows('baddays').length))} ${esc(l.days)}</summary>${table('baddays')}</details>`, 'rp-screen') : ''}`;
    const at_ = document.activeElement && document.activeElement.closest('#rp-pick') ? document.activeElement : null, name = at_ && (at_.name || at_.id), value = at_ && at_.value, open = ($('rp-pick') || { querySelector: () => null }).querySelector('details[open]');
    sheet(`<div lang="${esc(W.lang || 'en')}"><header class="rp-title"><p class="rp-mono">${esc(span)}</p><h1>${esc(title)}</h1><p class="rp-mono">${esc([W.node, lines].filter(Boolean).join(' · '))}</p></header>`
      + controls() + body + smoky() + (W.picked.length ? sec(l.p_how, String(l.how || '').split('\n\n').map(p => `<p class="rp-small">${bold(p)}</p>`).join('')) : '') + '</div>');
    if (open) $('rp-pick').querySelector('details').open = true;
    if (name) { const back = [...$('rp-pick').querySelectorAll('input, select')].find(x => (x.name || x.id) === name && (x.type !== 'checkbox' || x.value === value)); if (back) back.focus(); }
    document.body.toggleAttribute('data-rooms', rooms);
    foot(`${title}, ${span}`);
    $('rp-print').hidden = !W.picked.length;
    $('rp-rooms').hidden = !(h.kind !== 'community' && token());
    $('rp-rooms').textContent = rooms ? 'Without the rooms' : 'With the rooms';
  }

  async function load() {
    const mine = ++turn, body = new URLSearchParams({ metric: pick.m || '', sensors: pick.s || '', bad: pick.bad || '', high: pick.high || '', weeks: pick.w || '8', wk: pick.wk || '', lang: pick.lang || 'en' });
    const answer = await ask('weekly?' + body, { open: !rooms }).catch(() => null);
    if (mine !== turn) return false;
    if (answer && (answer.status === 401 || answer.status === 403)) { NXReport.locked(); return false; }
    const said = answer && await answer.json().catch(() => null);
    if (mine !== turn) return false;
    if (!answer || !answer.ok || !said) {
      status((said && typeof said.detail === 'string' && said.detail) || 'The node did not answer. Try again in a moment.');
      return false;
    }
    /* nobody has picked yet: the first ones the node offers, so the page opens on a week and not on a list */
    if (pick.s === undefined && list(said.sensors).length) { pick.s = said.sensors.slice(0, said.max_sensors).map(s => s.id).join(','); return load(); }
    W = { ...said, picked: list(said.picked) };
    pick.wk = W.wk || '';
    const kept = new URLSearchParams(KEYS.filter(k => pick[k] !== undefined && pick[k] !== '' || k === 's').map(k => [k, pick[k] || '']));
    history.replaceState(null, '', location.pathname + location.search + '#week?' + kept);
    status('');
    draw();
    return true;
  }

  function changed(ev) {
    const form = $('rp-pick'), name = ev.target.name;
    if (!name) return;
    if (name === 's') pick.s = [...form.querySelectorAll('[name=s]:checked')].map(x => x.value).join(',');
    else pick[name] = ev.target.value;
    if (name === 'm') { delete pick.s; pick.bad = pick.high = ''; }
    load();
  }

  pages.week = async rest => {
    const asked = new URLSearchParams(rest);
    for (const k of KEYS) if (asked.has(k)) pick[k] = asked.get(k);
    status('The node is counting the week.');
    h = await read('health') || {};
    zone(h.tz, h.kind);
    rooms = h.kind !== 'community' && !!token();
    smoke = h.kind === 'community' ? await read('smoke') : null;
    const page = $('rp-sheet');
    page.addEventListener('change', changed);
    page.addEventListener('submit', ev => ev.preventDefault());
    page.addEventListener('input', ev => {
      if (ev.target.id !== 'rp-find') return;
      const typed = ev.target.value.trim().toLowerCase();
      for (const x of page.querySelectorAll('[data-find]')) x.hidden = !x.dataset.find.includes(typed);
    });
    $('rp-rooms').addEventListener('click', () => { rooms = !rooms; if (!rooms) drop(); load(); });
    $('rp-print').addEventListener('click', async () => {
      if (rooms) { rooms = false; drop(); if (!await load()) return; }
      print();
    });
    await load();
  };
  /* a room picked while the rooms were shown is not offered without them, so the node is asked for the ones it offers */
  function drop() { pick.s = undefined; }
})();
