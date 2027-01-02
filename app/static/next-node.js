/* The Node tab: what the node says about itself. What comes in and goes out, its sensors, its packs, the Index, how far
   back it reaches, the nodes around it, what can be taken and how it is doing. A home opens on its two choices, whoever
   keeps a community node on the nodes that send to it, and somebody passing by on how to take part. Every figure and
   sentence about a reading is the node's; this file lays them out. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id), { esc, num, say } = NX;
  const NARROW = '(max-width: 720px)';
  const narrow = () => matchMedia(NARROW).matches;
  const p1 = v => v.toFixed(1);
  const hex = (x, y, r, turn = 0) => 'M' + [0, 1, 2, 3, 4, 5].map(i => {
    const a = (i * 60 + turn) * Math.PI / 180; return `${p1(x + r * Math.sin(a))} ${p1(y - r * Math.cos(a))}`; }).join('L') + 'Z';
  const mark = how => NXStack.badge(how);
  const stamp = (how, word) => `<span class="nx-nd-stamp" data-p="${how}">${mark(how)}${esc(word.toUpperCase())}</span>`;
  const plural = (n, one, many) => `${num(n, 0)} ${n === 1 ? one : many}`;
  const when = iso => (iso ? NX.when(iso) : '');
  const monthly = iso => new Intl.DateTimeFormat('en-GB', { month: 'short', year: 'numeric', timeZone: ((NX.data || {}).health || {}).tz || 'UTC' }).format(new Date(iso));

  let got = {}, drawing = 0, picked = null, everyPack = false, chosen = null, moving = true, copied = null, told = '';
  let asks = 0;                                          /* times a press here has read the switches back */
  const paused = new Set();                              /* switches turned off from this screen, so it can turn them back */

  const health = () => (NX.data || {}).health || got.health || {};
  /* The bar's own round may still be out when the tab opens, and then the tab asks for the health itself. */
  const known = () => Object.keys(health()).length > 0;
  const home = () => (health().kind || 'home') === 'home';
  const holder = () => (home() ? 'household' : 'node');
  const mine = () => !!(NX.auth().authorization);

  /* ---- asking. What a reader without a key may not have is not asked for. ---- */
  const soft = path => NX.get(path).then(v => v, () => null);
  const LATER = '<p class="nx-nd-quiet">The node did not send this just now.</p>';
  let late = false;                    /* something asked this round did not answer, and the lead says so */

  /* ---- who reads. Each reader comes with one question, so each has an order, and nobody meets a part that holds nothing for them. ---- */
  const reader = () => (home() ? 'home' : NX.state.viewOnly || !Object.keys(NX.auth()).length ? 'visitor' : 'admin');
  const ORDER = {
    home: ['choices', 'flow', 'sensors', 'packs', 'take', 'run', 'home', 'index', 'cells', 'reach', 'around', 'limits'],
    admin: ['feeders', 'run', 'flow', 'packs', 'take', 'sensors', 'index', 'cells', 'reach', 'around', 'home', 'limits'],
    visitor: ['what', 'join', 'sensors', 'packs', 'index', 'reach', 'around', 'take', 'limits'],
  };
  const OPEN = { home: ['choices', 'flow', 'packs'], admin: ['feeders', 'run', 'flow', 'packs'], visitor: ['what', 'join', 'limits'] };       /* on a phone; the rest is one press away */
  const SPAN = { home: { take: 3, run: 3, reach: 4, around: 2 }, admin: { feeders: 3, run: 3, reach: 4, around: 2, home: 3, limits: 3 }, visitor: { reach: 4, around: 2, take: 3, limits: 3 } };
  const NAME = { choices: 'Two choices', feeders: 'Who sends', what: 'What it is', join: 'Take part', flow: 'In and out', sensors: 'Sensors', packs: 'Packs', index: 'Index', reach: 'History',
    around: 'Around', home: 'Kept here', take: 'Take', run: 'Running', limits: 'Limits' };
  const PARTS = [...Object.keys(NAME), 'cells'];
  /* what each part reads, so that it is drawn as soon as that is in */
  const NEEDS = { choices: ['/settings'], feeders: ['/children'], what: ['/sensors', '/stats', '/packs/all'], join: [], flow: ['/health/sources', '/settings'], sensors: ['/sensors', '/trust', '/stats'], packs: ['/packs/all'],
    index: ['/index/place'], reach: ['/reach', '/earth'], around: ['/presence', '/nodes'], home: ['/things', '/household', '/children'], take: ['/exports'], run: [], limits: ['/settings'], cells: [] };
  const needs = p => (p === 'home' && !home() ? ['/things'] : NEEDS[p]).map(at => at.slice(1));
  const KEYED = ['household', 'things', 'children'];
  const DRAW = { choices, feeders, what, join, flow: () => { flow(); reading(); }, sensors, packs, index, reach, around, home: kept, take, run: running, limits };
  const WAIT = '<p class="nx-nd-quiet nx-nd-wait"><nx-pile data-v="key"></nx-pile>Asking the node.</p>';
  const boxOf = p => $(p === 'cells' ? 'nx-node-cells' : `nx-node-${p}-card`);

  let who = '', key, held = null, going = false, asked = [];
  const came = new Set(), drawn = new Set();
  const listed = () => (ORDER[who] || []).filter(p => p !== 'cells');
  const ready = p => needs(p).every(n => !asked.includes(n) || came.has(n));
  const show = p => { drawn.add(p); DRAW[p](); };

  const BESIDE = { flow: 'nx-node-read', packs: 'nx-node-pack' };     /* what a press says is kept beside its part */
  function arrange() {
    if (reader() === who) return false;
    who = reader();
    const list = ORDER[who];
    for (const p of PARTS) {
      const here = list.includes(p), card = boxOf(p);
      card.hidden = !here;
      card.dataset.span = (SPAN[who] || {})[p] || 6;
      if (here) { if (p !== 'cells') fold(p, OPEN[who].includes(p)); continue; }
      drawn.delete(p);
      if (BESIDE[p]) $(BESIDE[p]).innerHTML = '';
      $(`nx-node-${p}`).innerHTML = '';                 /* what was read with a key does not stay after it is gone */
    }
    $('nx-node-end').before(...list.map(boxOf));
    $('nx-node-nav').innerHTML = listed().map(p => `<a href="#nx-node-${p}-card" data-node-to="${p}">${NAME[p]}</a>`).join('');
    const passing = who === 'visitor';
    $('nx-node-limits-w').textContent = passing ? 'WHAT ALWAYS STAYS PRIVATE' : 'WHAT THIS NODE WILL NOT DO';
    $('nx-node-limits-sum').textContent = passing ? 'What it keeps to itself, and what it will not do.' : 'Five things it refuses, with the reason.';
  }

  /* Every part is drawn when its own answers are in, so a slow one holds up nobody else. */
  async function load() {
    const turn = ++drawing, before = asks;
    let missed = false;
    going = true;
    key = NX.auth().authorization;
    if (!known()) {
      head();
      const [h] = await NX.kept('health', got.health);
      if (turn !== drawing) return;
      if (h) got.health = h;
      if (!known()) { going = false; late = true; head(); return; }
    }
    const same = arrange() === false && key === held;
    held = key;
    asked = [...new Set(ORDER[who].flatMap(needs))].filter(n => !KEYED.includes(n) || mine());
    got = Object.fromEntries([...asked, 'health'].map(n => [n, got[n]]));
    came.clear();
    if (same) { head(); for (const p of listed()) if (!needs(p).length) show(p); } else draw();
    await Promise.all(asked.map(async n => {
      const [value, lost] = await NX.kept(n, got[n], KEYED.includes(n) ? { mayRefuse: true } : undefined);
      if (turn !== drawing) return;
      if (n !== 'settings' || asks === before) got[n] = value;             /* a press read them after this round asked */
      if (n === 'settings') for (const g of gates()) if (g.open) paused.delete(g.key);
      missed = missed || lost;
      came.add(n);
      if ($('nx-node').hidden) return;
      if (n === 'health/sources') head();
      for (const p of listed()) if (needs(p).includes(n) && ready(p)) show(p);
      arrive();
    }));
    if (turn !== drawing) return;
    going = false;
    late = missed;
    if ($('nx-node').hidden) return;
    head();
    arrive();
    if (who !== 'visitor' && window.NXCells) NXCells.draw().then(last => { if (last) { cells = true; arrive(); } });
  }
  /* News while the same reader's round is still out does not send a slow node every question again. */
  function news() {
    if ($('nx-node').hidden) return;
    if (going && who && reader() === who && key === NX.auth().authorization) { draw(); arrive(); } else load();
  }

  let want = null;                                     /* a part named in the address, until the node has answered and it is in view */
  let cells = false;                                   /* their first answer is in, whatever it was */
  function arrive() {
    if (!want || $('nx-node').hidden) return;
    const list = ORDER[who] || [], at = list.indexOf(want);
    if (at < 0) { if (who && !going) want = null; return; }
    if (going && list.slice(0, at + 1).some(p => p !== 'cells' && !drawn.has(p))) return;     /* a part above it would still push it down */
    if (want === 'cells' && window.NXCells && !cells) return;     /* the cells are asked for on their own */
    const part = boxOf(want);
    fold(want, true);
    want = null;
    if (part) requestAnimationFrame(() => part.scrollIntoView());
  }

  /* ---- the head ---- */
  function head() {
    const h = health(), at = ((NX.data || {}).layers || {}).as_of;
    if (!known()) {
      $('nx-node-h').textContent = going ? 'Asking the node.' : 'No answer yet.';
      $('nx-node-lead').textContent = going ? '' : NX.LATE;
      return;
    }
    const passing = reader() === 'visitor';
    $('nx-node-kick').textContent = [passing ? 'JOIN' : 'NODE', h.city, at ? `${NX.day(at)}, ${NX.time(at)}` : ''].filter(Boolean).join(' · ');
    const well = h.ok !== false && !h.stale;
    $('nx-node-h').textContent = passing ? 'Take part.' : well ? 'Working.' : 'It needs a look.';
    const sources = ((got['health/sources'] || {}).sources || []).filter(s => s.state === 'quiet');
    $('nx-node-lead').textContent = [!passing ? '' : well ? 'The node is working.' : 'The node needs a look.', h.stale ? 'Its readings are old.' : '', h.last_poll ? `It last heard its sensors at ${when(h.last_poll)}.` : '',
      ...sources.map(s => `${s.name}: ${s.detail || 'quiet'}.`), late ? NX.LATE : ''].filter(Boolean).join(' ').replace(/\.\./g, '.');
    $('nx-node-meta').textContent = [h.version ? `planetai-node ${h.version}` : '', h.tz].filter(Boolean).join(' · ');
  }

  /* ---- what comes in, what goes out, what stays ---- */
  const SOURCE = { ok: ['live', 'Live'], quiet: ['partial', 'Quiet'], waiting: ['held', 'Waiting'], missing: ['held', 'Not set up'], na: ['held', 'Not here'], elsewhere: ['held', 'Elsewhere'] };
  const rows = () => (got.settings ? (got.settings.runtime || []).concat(got.settings.bootstrap || []) : []);
  const setting = key => rows().find(r => r.key === key);
  const unlocked = () => !!(got.settings || {}).unlocked;
  /* A switch nobody has set stands at off, the node's own default. */
  const share = () => { const r = setting('SHARE_LEVEL'); return r && r.value === '' && !r.set ? 'off' : (r || {}).value; };
  const shareKnown = () => ['off', 'open'].includes(share());
  const on = r => !!r && !['', '0', 'off'].includes(String(r.value).trim().toLowerCase());

  /* The node sends on "1" alone. A value it hides from this screen ("•••• set") says nothing about the switch. */
  const sends = r => (!r || String(r.value).startsWith('••••') ? null : String(r.value) === '1');

  function gates() {
    const known = shareKnown(), h = health(), all = [];
    const gate = (id, name, key, open, shutWord, says, pausable) => all.push({ id, name, key, open, says, pausable,
      state: !known || open === null ? 'unknown' : open ? 'open' : shutWord });
    const radio = setting('RETICULUM_PRESENCE'), ha = setting('HA_DISCOVERY'), mesh = setting('MESH_ALERTS'),
      chat = setting('TELEGRAM_CHAT_IDS'), daily = setting('EXPORT_ENABLED');
    gate('page', 'This page on your network', 'SHARE_LEVEL', share() === 'open', 'shut',
      'Open: anyone on the same network reads this page without a key. Shut: only this machine and a holder of the key.', true);
    if (radio) gate('radio', 'Its cell, by radio', 'RETICULUM_PRESENCE', sends(radio), 'shut',
      'Open: the node says by radio which cell it speaks for, never where it stands.', true);
    if (ha) gate('ha', 'Home Assistant', 'HA_DISCOVERY', sends(ha), 'unset',
      'Open: the latest value of each of its own sensors and the latest alert go to Home Assistant, through your MQTT broker. Pause stops new ones, and the broker keeps the last it was given.', true);
    if (mesh) gate('mesh', 'Alerts over the mesh', 'MESH_ALERTS', sends(mesh), 'unset', 'Open: alerts are sent to the radios of the mesh.', true);
    if (chat) gate('phone', 'Alerts to a phone', null, !!chat.set, 'unset', 'Open: alerts are sent to the chats this node was given.', false);
    if (daily && daily.value !== '') gate('file', 'The open daily file', null, on(daily), 'shut',
      'Each day the node writes hourly averages, the alerts and its Index figures to a file, under CC BY 4.0.', false);
    gate('parent', 'Hourly means to a community node', null, !!h.parent, 'unset', 'Open: hourly averages are sent to the community node this one belongs to.', false);
    return all;
  }
  /* What Home Assistant gets is a reading as it was measured, so while it is on, or not known, the page says so. */
  const toHome = () => ['open', 'unknown'].includes((gates().find(g => g.id === 'ha') || {}).state);
  const WORD = { open: 'Open', shut: 'Shut', unset: 'Not set up', unknown: 'Not known' };

  /* A line that brings nothing now is broken, and one that is shut or was never set up is cut as well. */
  const CUT = ['shut', 'missing', 'na'], RUNS = ['ok', 'open'];
  const CELLS = [[0, 0]];
  for (const ring of [1, 2]) { let q = -ring, s = ring; for (const [a, b] of [[1, 0], [1, -1], [0, -1], [-1, 0], [-1, 1], [0, 1]]) for (let i = 0; i < ring; i++) { CELLS.push([q, s]); q += a; s += b; } }

  function wire(side, i, state, name) {
    const runs = moving && !NXPile.still() && RUNS.includes(state);
    return `<g class="nx-nd-wire" data-side="${side}" data-i="${i}" data-state="${esc(state)}" data-name="${esc(name)}"${picked === name ? ' data-on="1"' : ''}><path class="nx-nd-run"/>`
      + (CUT.includes(state) ? '<path class="nx-nd-cut" d="M-5 -6l4 12M1 -6l4 12"/>' : '')
      + (runs ? `<path class="nx-nd-sent" d="${hex(0, 0, 5.5)}" style="animation-delay:calc(var(--nx-beat) * ${p1(-(i * .7) % 2)})"/>` : '') + '</g>';
  }

  /* The lines are laid on what is on the page: each from the middle of its row to a point of its own on the node's side.
     On a narrow page they run down the left edge, in and out by the side of the node that faces it. */
  let watch = null;
  function lay() {
    const box = $('nx-node-flow'), field = box.querySelector('.nx-nd-flow'), big = box.querySelector('.nx-nd-big'), svg = box.querySelector('.nx-nd-wires');
    if (!field || !big || !svg) return;
    const f = field.getBoundingClientRect(), b = big.getBoundingClientRect();
    if (!f.width || !b.width) return;
    const x0 = b.left - f.left, x1 = b.right - f.left, cy = b.top - f.top + b.height / 2, R = b.height / 2, wide = !matchMedia('(max-width: 900px)').matches;
    const rows = { in: [...box.querySelectorAll('.nx-nd-in')], out: [...box.querySelectorAll('.nx-nd-gate[data-wired]')] }, wall = box.querySelector('.nx-nd-wall');
    svg.setAttribute('viewBox', `0 0 ${Math.round(f.width)} ${Math.round(f.height)}`);
    const spot = (k, n) => cy + (k - (n - 1) / 2) * Math.min(13, R / Math.max(1, n - 1)), outs = rows.out.length + (wall ? 1 : 0);
    for (const w of box.querySelectorAll('.nx-nd-wire')) {
      const { side } = w.dataset, k = +w.dataset.i, into = side === 'in', row = rows[side][k];
      if (!row) continue;
      const e = row.getBoundingClientRect(), y = e.top - f.top + e.height / 2, n = into ? rows.in.length : outs;
      let d, at;
      if (wide) {
        const from = into ? e.right - f.left : x1, to = into ? x0 : e.left - f.left, y0 = into ? y : spot(k, n), y1 = into ? spot(k, n) : y, m = (from + to) / 2, a = Math.min(18, Math.abs(to - from) * .12);
        d = `M${p1(from)} ${p1(y0)}C${p1(m + a)} ${p1(y0)} ${p1(m - a)} ${p1(y1)} ${p1(to)} ${p1(y1)}`; at = [m, (y0 + y1) / 2];
      } else {
        const last = rows[side].length - 1, deep = into ? k : last - k, lane = 6 + deep * 36 / Math.max(6, last), left = e.left - f.left;
        /* in by the upper half of the hexagon's side, out by the lower half, the outermost lane nearest the middle */
        const step = Math.min(8, (R / 2 - 8) / Math.max(1, last)), edge = into ? cy - 6 - deep * step : cy + 6 + deep * step;
        d = into ? `M${p1(left)} ${p1(y)}H${p1(lane)}V${p1(edge)}H${p1(x0)}` : `M${p1(x0)} ${p1(edge)}H${p1(lane)}V${p1(y)}H${p1(left)}`; at = [(lane + left) / 2, y];
      }
      const [line, next] = w.querySelectorAll('path');
      line.setAttribute('d', d);
      if (next && RUNS.includes(w.dataset.state)) next.style.offsetPath = `path("${d}")`;
      if (next && CUT.includes(w.dataset.state)) next.setAttribute('transform', `translate(${p1(at[0])} ${p1(at[1])})`);
    }
    if (wall) wall.setAttribute('transform', wide ? `translate(${p1(x1)} ${p1(spot(outs - 1, outs))})` : `translate(${p1(x1)} ${p1(cy + R * .3)})`);
  }

  function flow() {
    const box = $('nx-node-flow'), src = got['health/sources'], list = (src || {}).sources || [];
    const inRows = list.map((s, i) => {
      const [how, word] = SOURCE[s.state] || ['held', s.state];
      return `<button type="button" class="nx-nd-in" data-node-source="${i}" data-state="${esc(s.state)}" aria-pressed="${picked === `source${i}`}">`
        + `<span class="nx-nd-line"><b>${esc(s.name)}</b>${stamp(how, word)}</span><span class="nx-nd-sub">${esc(s.state === 'ok' && s.age ? `Heard ${s.age}` : s.detail || '')}</span></button>`;
    }).join('') || (src === undefined ? LATER : '<p class="nx-nd-quiet">The key of this node shows what comes in.</p>');
    const all = gates(), sends = all.filter(g => g.state !== 'unset'), unset = all.filter(g => g.state === 'unset');
    const gate = g => {
      const can = g.pausable && unlocked() && g.state !== 'unknown' && (g.open || paused.has(g.key));
      return `<div class="nx-nd-gate" data-gate="${g.id}" data-state="${g.state}"${g.state === 'unset' ? '' : ' data-wired="1"'}>`
        + `<button type="button" class="nx-nd-what" data-node-gate="${g.id}" aria-pressed="${picked === g.id}"><b>${esc(g.name)}</b><span class="nx-nd-sub">${WORD[g.state]}</span></button>`
        + (can ? `<button type="button" class="nx-nd-key" data-node-pause="${g.key}">${g.open ? 'Pause' : 'Resume'}</button>` : '')
        + '</div>';
    };
    const group = (word, list_) => (list_.length ? `<h3>${word}</h3>${list_.map(gate).join('')}` : '');
    const kept = (src || {}).kept, h = health();
    const cell = h.cell && h.cell.edge_m != null ? ` <span>resolution ${num(h.cell.res, 0)}, ${num(h.cell.edge_m, 0)} m a side</span>` : '';
    const name = `<p class="nx-nd-name">${esc(h.node || 'This node')}${cell}</p>`, stay = !toHome(), u = 21.3;
    const cells = CELLS.map(([q, r], i) => `<path class="nx-nd-cell"${moving && !NXPile.still() ? ` data-lit="1" style="animation-delay:calc(var(--nx-beat) * ${p1(-((i * 7) % 19) / 6.5)})"` : ''} d="${hex(140 + u * 1.732 * (q + r / 2), 150 + u * 1.5 * r, u * .93)}"/>`).join('');
    const figure = kept ? `<p class="nx-nd-kept"><b>${num(kept.readings, 0)}</b><span>readings in ${num(kept.hours, 0)} h, kept here</span></p>` : '';
    box.innerHTML = `<div class="nx-screen nx-nd-screen${moving ? '' : ' nx-nd-still'}">`
      + `<div class="nx-nd-top"><p>What the node takes in, what it sends on, and what it keeps.</p>`
      /* With less motion asked for the drawing is still already: no key says it moves, and none would make it. */
      + (NXPile.still() ? '' : `<button type="button" class="nx-nd-key" data-node-motion="1" aria-pressed="${!moving}">${moving ? 'Moving · Stop' : 'Still · Move'}</button>`) + '</div>'
      + `<div class="nx-nd-flow"><div class="nx-nd-col"><h3>COMES IN</h3>${inRows}</div>`
      + `<div class="nx-nd-middle">${name}<svg class="nx-nd-hex" viewBox="16 8 248 284" aria-hidden="true" focusable="false"><path class="nx-nd-big" d="${hex(140, 150, 140)}"/>${cells}</svg>${figure}</div>`
      + `<div class="nx-nd-col">${group('GOES OUT', sends)}${group('NOT SET UP', unset)}<h3>${!stay ? 'THE READINGS THEMSELVES' : home() ? 'STAYS IN THE HOUSE' : 'STAYS ON THE NODE'}</h3>`
      + `<button type="button" class="nx-nd-stays" data-node-stays="1" aria-pressed="${picked === 'stays'}"><b>Raw readings</b><span class="nx-nd-sub">${stay ? 'never leave' : 'leave only for Home Assistant, when it is on'}</span></button></div>`
      + `<svg class="nx-nd-wires"${picked ? ' data-picked="1"' : ''} aria-hidden="true" focusable="false">${list.map((x, i) => wire('in', i, x.state, `source${i}`)).join('')}${sends.map((g, i) => wire('out', i, g.state, g.id)).join('')}`
      + (stay ? `<g class="nx-nd-wall"${picked === 'stays' ? ' data-on="1"' : ''}><path d="M-26 0H-5"/><path class="nx-nd-bar" d="M0 -8V8"/></g>` : '') + '</svg></div></div>';
    lay();
    if (!watch && window.ResizeObserver) { watch = new ResizeObserver(lay); watch.observe(box); }
  }

  function reading() {
    let words = '';
    const src = ((got['health/sources'] || {}).sources || [])[picked && picked.startsWith('source') ? +picked.slice(6) : -1];
    const gate = gates().find(g => g.id === picked);
    if (src) words = [`${src.name}.`, src.why, src.detail].filter(Boolean).join(' ');
    else if (gate) words = `${gate.name}: ${WORD[gate.state].toLowerCase()}. ${gate.says}`;
    else if (picked === 'stays') words = toHome() ? 'With Home Assistant on, the latest value of each of its own sensors goes to your MQTT broker. The rest stay on this machine.'
      : 'Raw readings stay on this machine. What leaves is what the gates above say.';
    else words = 'Press a source, or a way out, to read here what it brings.';
    $('nx-node-read').innerHTML = `${told ? `<strong>${esc(told)}</strong> ` : ''}${esc(words)}`;
  }

  /* What is shown after a press is what the node answers when it is asked again. */
  async function pause(key) {
    const stop = !paused.has(key) || !!(gates().find(g => g.key === key) || {}).open, name = (gates().find(g => g.key === key) || {}).name || key;
    const off = key === 'SHARE_LEVEL' ? 'off' : '0', back = key === 'SHARE_LEVEL' ? 'open' : '1';
    let no = '';                                         /* what a refusal says. An answer lost on the way is none: the switch is read back. */
    try {
      await NX.get('settings', { method: 'PUT', headers: { 'content-type': 'application/json', 'X-Agent': 'doors' }, body: JSON.stringify({ [key]: stop ? off : back }) });
    } catch (e) { if (e.status && e.status < 500) no = e.message || 'The node did not take it.'; }
    asks++;
    const read = await soft('settings');
    asks++; got.settings = read;
    const now = gates().find(g => g.key === key);
    if (stop && !no) paused.add(key);
    if (now && now.open) paused.delete(key);
    told = no ? `The node refused: ${no}.` : !now || now.state === 'unknown' ? 'The node did not say how it stands.'
      : `${name} is ${now.open ? 'still open' : WORD[now.state].toLowerCase()}, as the node answers.`;
    if (!stop && now && now.open) told = `${name} is open again, as the node answers.`;
    picked = null; draw();
  }

  /* ---- the sensors ---- */
  const { metrics, hueOf, kindName } = NXStack;
  /* the places round a sensor's heart: the six that touch it, the six in the gaps between those, then the six beyond */
  const PLACES = [[1, [-60, 0, 60, 120, 180, 240]], [1.732, [150, 210, 270, 90, 330, 30]], [2, [-60, 0, 60, 120, 180, 240]]].flatMap(([far, turns]) => turns.map(a => [a, far]));
  function sensors() {
    const box = $('nx-node-sensors'), all = got.sensors || [];
    const own = all.filter(s => s.local && s.kind === 'sensor'), rest = all.filter(s => !(s.local && s.kind === 'sensor'));
    const cover = new Map((got.trust || []).map(t => [t.sensor_id, t]));
    const stats = got.stats || [], hers = new Map(own.map(s => [s.sensor_id, new Set(stats.filter(r => r.sensor_id === s.sensor_id).map(r => r.metric))]));
    /* every kind has one place round the heart, the same on every sensor, in the order the node lists them */
    const known = Object.keys(metrics()), sent = [...new Set([...hers.values()].flatMap(set => [...set]))];
    const kindsHere = [...known.filter(m => sent.includes(m)), ...sent.filter(m => !known.includes(m)).sort()];
    const one = s => {
      const t = cover.get(s.sensor_id) || {}, mine_ = stats.filter(r => r.sensor_id === s.sensor_id);
      const last = mine_.map(r => r.last_ts).filter(Boolean).sort((a, b) => Date.parse(b) - Date.parse(a))[0];
      const share = typeof t.coverage_7d === 'number' ? Math.max(0, Math.min(100, t.coverage_7d)) : null;
      const has = hers.get(s.sensor_id), petals = kindsHere.slice(0, PLACES.length).map((m, i) => {
        const [a, far] = PLACES[i], d = hex(52 + 16.5 * far * Math.cos(a * Math.PI / 180), 58 + 16.5 * far * Math.sin(a * Math.PI / 180), 9);
        return has.has(m) ? `<path class="nx-nd-petal" data-colour="${esc(hueOf(m))}" d="${d}"><title>${esc(kindName(m))}</title></path>` : `<path class="nx-nd-empty" d="${d}"/>`;
      }).join(''), more = kindsHere.slice(PLACES.length).filter(m => has.has(m)).length;
      const ring = share == null || share === 0 ? `<path class="nx-nd-ring nx-nd-none" d="${hex(52, 58, 50)}"/>`
        : `<path class="nx-nd-ring nx-nd-faint" d="${hex(52, 58, 50)}"/><path class="nx-nd-ring" pathLength="100" stroke-dasharray="${share} ${100 - share}" d="${hex(52, 58, 50)}"/>`;
      return `<button type="button" class="nx-nd-sensor" data-node-sensor="${esc(s.sensor_id)}" aria-pressed="${picked === 'sensor' + s.sensor_id}">`
        + `<svg viewBox="0 0 104 116" aria-hidden="true" focusable="false">${ring}${petals}<path class="nx-nd-heart" d="${hex(52, 58, 9)}"/></svg>`
        + `<b>${esc(s.name || 'A sensor')}</b><span>${last ? `heard ${esc(when(last))}` : 'not heard yet'}</span>`
        + `<span>${share == null ? 'hours not counted' : `${num(share, 0)} % of the week`}</span>`
        + (more ? `<span>${plural(more, 'more kind', 'more kinds')}</span>` : '')
        + (t.frozen_channels ? `<span class="nx-nd-warn">${plural(t.frozen_channels, 'channel frozen', 'channels frozen')}</span>` : '') + '</button>';
    };
    const inside = own.filter(s => s.indoor), outside = own.filter(s => !s.indoor);
    const room = (list, word, roof) => (list.length ? `<div class="nx-nd-room${roof ? ' nx-nd-house' : ''}"><p class="${roof ? 'nx-nd-roof' : 'nx-nd-where'}"><span>${word}</span></p><div class="nx-nd-rack">${list.map(one).join('')}</div></div>` : '');
    /* what the colours are: a question's own name for its kinds, a kind's own name when no question has it */
    const asked = ((NX.data || {}).issues || {}).issues || {}, legend = new Map();
    for (const m of kindsHere) {
      const about = metrics()[m], key = !about ? '?' : about.issue || `.${m}`;
      if (!legend.has(key)) legend.set(key, [hueOf(m), !about ? 'other kinds' : about.issue ? say((asked[about.issue] || {}).name) || about.issue : kindName(m)]);
    }
    const names = legend.size ? `<ul class="nx-nd-kinds">${[...legend.values()].map(([hue, word]) => `<li data-colour="${esc(hue)}"><svg viewBox="0 0 14 14" aria-hidden="true" focusable="false"><path d="${hex(7, 7, 6)}"/></svg>${esc(word)}</li>`).join('')}</ul>` : '';
    const kinds = [['sensor', 'Public stations'], ['model', 'Models for this point'], ['map', 'The map']];
    const feeds = kinds.map(([k, word]) => {
      const n = rest.filter(s => s.kind === k).length;
      const pips = `<svg class="nx-nd-pips" viewBox="0 0 ${Math.min(n, 20) * 10} 10" width="${Math.min(n, 20) * 10}" preserveAspectRatio="xMinYMid meet" aria-hidden="true" focusable="false">`
        + Array.from({length: Math.min(n, 20)}, (_, i) => `<path d="${hex(5 + i * 10, 5, 4)}"/>`).join('') + '</svg>';
      return n ? `<li data-kind="${k}"><b>${word}</b><span>${num(n, 0)}</span>${pips}</li>` : '';
    }).join('');
    const none = got.sensors === undefined ? LATER : got.sensors ? '<p class="nx-nd-quiet">No sensor of its own has reported.</p>' : `<p class="nx-nd-quiet">The key of this node shows its sensors.</p>`;
    box.innerHTML = `<div class="nx-nd-split"><div class="nx-screen nx-nd-screen">${own.length ? `<div class="nx-nd-plot"${own.length <= 6 ? ' data-one="1"' : ''}>${room(inside, home() ? 'inside' : 'indoors', true)}${room(outside, 'outside', false)}</div>${names}` : none}</div>`
      + (feeds ? `<div class="nx-nd-feeds"><h3>THE OTHER FEEDS</h3><ul>${feeds}</ul></div>` : '') + '</div>'
      + (own.length ? '<p class="nx-nd-note">The white cell is the sensor, the cells round it are what it reports, and a faint one is something another sensor here reports and this one does not. The line round them is the share of the last 168 hours with something sent. A frozen channel repeats one value.</p>' : '');
  }

  /* ---- the packs ---- */
  const colour = id => { const l = (((NX.data || {}).layers || {}).layers || []).find(x => x.pack === id); return l ? l.colour : 'ink'; };
  const packRows = () => ((got['packs/all'] || {}).packs || []).filter(p => p.installed !== false);
  const stateOf = p => (p.on === false ? 'off' : (p.shows || []).length ? 'on' : p.loaded === false ? 'stopped' : 'quiet');

  /* the first n places of a honeycomb, from the middle out, in units of one cell's radius */
  function places(n) {
    const all = [];
    for (let q = -12; q <= 12; q++) for (let r = -12; r <= 12; r++) all.push([Math.sqrt(3) * (q + r / 2), 1.5 * r]);
    const far = c => Math.hypot(c[0], c[1] * 1.05) + 0.001 * Math.atan2(c[1], c[0]);
    return all.sort((a, b) => far(a) - far(b)).slice(0, n);
  }
  /* how wide a cell can be when they all stand round one, and none when the names would no longer fit */
  function radius(at) {
    const reach = Math.max(...at.map(c => Math.abs(c[0]))) + 0.87, r = Math.min(66, ($('nx-node-packs').clientWidth || 860) * (narrow() ? 1 : 0.7) / (2 * reach));
    return !narrow() && at.length <= 91 && r >= 55 ? r : 0;
  }
  function settle(at, r) {
    const comb = $('nx-node-packs').querySelector('.nx-nd-comb'); if (!comb) return;
    const top = Math.min(...at.map(c => c[1])) - 1, foot = Math.max(...at.map(c => c[1])) + 1;
    comb.style.height = `${Math.ceil((foot - top) * r)}px`;
    comb.querySelectorAll('[data-x]').forEach(el => {
      el.style.width = `${(r * 1.732 - 4).toFixed(1)}px`; el.style.height = `${(r * 2 - 4).toFixed(1)}px`;
      el.style.left = `calc(50% + ${(el.dataset.x * r).toFixed(1)}px)`; el.style.top = `${((el.dataset.y - top) * r).toFixed(1)}px`;
    });
  }

  const SAID = { on: ['brings something today', 'bring something today'], quiet: ['has brought nothing yet', 'have brought nothing yet'],
    off: ['is switched off', 'are switched off'], stopped: ['was not loaded', 'were not loaded'] };
  const HEXAGON = 'M50 2L98 29.9V85.6L50 113.5L2 85.6V29.9Z';
  let round = 0;
  function packs() {
    const list = packRows(), box = $('nx-node-packs');
    if (!list.some(p => p.id === chosen)) chosen = null;            /* a pack that left the list is put down */
    if (!list.length) { box.innerHTML = '<p class="nx-nd-quiet">The node did not list its packs.</p>'; $('nx-node-pack').innerHTML = ''; return; }
    const cell = (p, i, c) => `<button type="button" class="nx-nd-pack" data-node-pack="${esc(p.id)}" data-state="${stateOf(p)}" data-c="${esc(colour(p.id))}"${c ? ` data-x="${c[0].toFixed(3)}" data-y="${c[1].toFixed(3)}"` : ''} aria-pressed="${chosen === p.id}">`
      + `<svg viewBox="0 0 100 115.47" aria-hidden="true" focusable="false"><path d="${HEXAGON}"/></svg><span>${esc(say(p.name))}</span></button>`;
    const order = Object.keys(SAID), sorted = list.map((p, i) => [p, i]).sort((a, b) => order.indexOf(stateOf(a[0])) - order.indexOf(stateOf(b[0])));
    const at = places(sorted.length), used = sorted.filter(([p]) => stateOf(p) === 'on'), rest = sorted.length - used.length;
    let drawn = '', more = '';
    round = radius(at);
    if (round) drawn = sorted.map(([p, k], i) => cell(p, k, at[i])).join('');
    else {
      const short = used.length && rest, shown = short && !everyPack ? used : sorted, wide = narrow() ? 3 : 5;
      for (let i = 0, r = 0; i < shown.length; r++) { const n = wide - r % 2; drawn += `<div class="nx-nd-comb-row">${shown.slice(i, i + n).map(([p, k]) => cell(p, k)).join('')}</div>`; i += n; }
      if (short) more = `<button type="button" class="nx-nd-key nx-nd-rest" data-node-rest aria-expanded="${everyPack}">${everyPack ? 'Only the ones in use' : `${num(rest, 0)} more, quiet or off`}</button>`;
    }
    const counts = order.map(s => [s, list.filter(p => stateOf(p) === s).length]).filter(c => c[1]);
    const said = ([s, n]) => SAID[s][n === 1 ? 0 : 1];
    const legend = counts.map(c => `<li data-state="${c[0]}"><svg viewBox="0 0 100 115.47" aria-hidden="true" focusable="false"><path d="${HEXAGON}"/></svg><b>${num(c[1], 0)}</b><span>${said(c)}</span></li>`).join('');
    box.innerHTML = `<p class="nx-nd-lead">${plural(list.length, 'pack on this node, a folder of its own', 'packs on this node, each one a folder')}. ${num(counts[0][1], 0)} ${said(counts[0])}.</p>`
      + `<div class="nx-nd-hive"><div><div class="nx-nd-comb${round ? ' nx-nd-round' : ''}">${drawn}</div>${more}</div><div><ul class="nx-nd-count">${legend}</ul>`
      + '<p class="nx-nd-note">Press a pack to see what it brings and where it shows. A new one takes its place here by itself, and on the other pages if it has figures.</p></div></div>';
    if (round) settle(at, round);
    pack();
  }
  function pack() {
    const p = packRows().find(x => x.id === chosen), box = $('nx-node-pack');
    if (!p) { box.innerHTML = ''; return; }
    const links = (p.shows || []).map(s => `<a class="nx-nd-key" href="${esc(s.at)}">${esc(NX.caps(s.door))}</a>`).join('');
    box.innerHTML = `<div class="nx-nd-said" data-state="${stateOf(p)}"><h3>${esc(say(p.name))}</h3><p>${esc(say(p.says))}</p>`
      + (p.description ? `<p class="nx-nd-quiet">${esc(say(p.description))}</p>` : '') + (links ? `<p class="nx-nd-links"><span>Where it shows</span>${links}</p>` : '') + '</div>';
  }

  /* ---- the Index ---- */
  function index() {
    const box = $('nx-node-index'), x = got['index/place'];
    if (!x) { box.innerHTML = '<p class="nx-nd-quiet">The node did not say what it read from the Index.</p>'; return; }
    if (!x.chosen) { box.innerHTML = '<p class="nx-nd-quiet">No place is chosen for this node, so it reads no Index.</p>'; return; }
    const place = (x.place || {}).name || x.chosen, read = x.read || {};
    if (!read.at) { box.innerHTML = `<p class="nx-nd-quiet">${esc(place)} is chosen and has not been read yet.</p>`; return; }
    const day = NX.day(read.ok ? read.tried || read.at : read.at), s = x.score || {};
    const top = `<p class="nx-nd-lede"><b>${esc(place)}</b> ${esc(read.ok ? `read ${day}.` : `The last read failed, so these are the figures of ${day}.`)}</p>`;
    const tile = (cls, value, a, b, c) => `<li class="${cls}"><svg viewBox="0 0 104 116" aria-hidden="true" focusable="false"><path d="${hex(50, 58, 52)}"/></svg><b>${value}</b><span>${a}</span><span>${b}</span><span>${c}</span></li>`;
    const score = typeof s.fci === 'number' ? tile('nx-nd-score', num(s.fci), 'Score', esc(s.status_label || ''),
      typeof s.cells_measured === 'number' && s.cells_total ? `${num(s.cells_measured, 0)} of ${num(s.cells_total, 0)} cells measured` : '') : '';
    const list = (x.indicators || []).map(i => {
      const l = i.latest || {};
      return tile(l.value == null ? 'nx-nd-empty' : '', l.value == null ? '' : num(l.value), esc(say(i.label)),
        esc([i.unit, l.year].filter(Boolean).join(', ')), esc(i.source ? 'with a source' : 'no source'));
    }).join('');
    const sources = (x.indicators || []).filter(i => i.source).map(i => `<li><b>${esc(say(i.label))}</b> ${esc(i.source)}</li>`).join('');
    const page = x.links && /^https:\/\//.test(x.links.page || '') ? `<a class="nx-nd-key" href="${esc(x.links.page)}" target="_blank" rel="noopener">The place in the Index</a>` : '';
    box.innerHTML = `${top}<div class="nx-screen nx-nd-screen"><ul class="nx-nd-tiles">${score}${list}</ul></div>`
      + (s.status_says ? `<p class="nx-nd-note">The Index calls this place's score ${esc(String(s.status_label || '').toLowerCase())}: ${esc(s.status_says)}.</p>` : '')
      + (sources ? `<details class="nx-nd-sources"><summary>Where each figure comes from</summary><ul>${sources}</ul></details>` : '') + page;
  }

  /* ---- how far back ---- */
  /* the node's kinds (docs/site/concepts.md): what a reader calls each, how it is drawn, and how its values came to be */
  const KIND = { sensor: ['Sensors', 'live', 'Measured'], child: ['Nodes that report here', 'live', 'Measured'], model: ['Models', 'model', 'Modelled'],
    map: ['The map', 'partial', 'Mapped'], portal: ['Public data', 'partial', 'Published'], peer: ['Other nodes', 'partial', 'Shared'],
    survey: ['What people told it', 'partial', 'Told'], facility: ['Places', 'partial', 'Listed'] }, OTHER = ['Other sources', 'partial', 'Kept'];
  function reach() {
    const box = $('nx-node-reach'), list = (got.reach || []).filter(r => r.oldest), e = got.earth || {};
    const years = (e.years || []).slice().sort();
    const at = Date.parse(((NX.data || {}).layers || {}).as_of) || Date.now();
    const roots = list.map(r => [r, ...(KIND[r.kind] || OTHER)]).map(([r, name, how, word]) => ({ name, how, word, from: Date.parse(r.oldest), since: monthly(r.oldest),
      sub: [r.sources != null ? plural(r.sources, 'source', 'sources') : '', r.days != null ? plural(r.days, 'day', 'days') : ''].filter(Boolean).join(', ') }));
    if (years.length) roots.push({ name: 'The satellite', from: Date.UTC(years[0], 0, 1), since: String(years[0]), sub: plural(years.length, 'year', 'years'), how: 'model', word: 'Modelled', years });
    if (!roots.length && (got.reach === undefined || got.earth === undefined)) { box.innerHTML = LATER; return; }
    if (!roots.length) { box.innerHTML = '<p class="nx-nd-quiet">Nothing is held yet.</p>'; return; }
    const W = narrow() ? 320 : 640, G = 66, D = 210, age = t => Math.max(0, at - t) / (365.25 * 24 * 36e5);
    const deepest = Math.max(1, ...roots.map(r => age(r.from))), down = y => G + 14 + Math.sqrt(y / deepest) * (D - 30);
    const lines = [[1 / 12, 'a month'], [1, 'a year'], [3, '3 years'], [5, '5 years'], [10, '10 years']].filter(([y]) => y <= deepest)
      .map(([y, w]) => `<path class="nx-nd-grid" d="M0 ${p1(down(y))}H${W}"/><text x="0" y="${p1(down(y) - 4)}">${w}</text>`).join('');
    const from = W / 2, step = (W - 80) / roots.length;
    const drawn = roots.map((r, i) => {
      const x = 80 + step * (i + .5), y = down(age(r.from));
      const beads = (r.years || []).map(yr => `<path class="nx-nd-bead" d="${hex(x, down(age(Date.UTC(yr, 0, 1))), 6)}"/>`).join('');
      return `<path class="nx-nd-root" data-p="${r.how}" d="M${p1(from)} 46C${p1(from)} ${G + 40} ${p1(x)} ${G} ${p1(x)} ${p1(y)}"/>${beads}<path class="nx-nd-tip" data-p="${r.how}" d="${hex(x, y, 6)}"/>`;
    }).join('');
    const credit = ((e.imagery || {}).credit || []).join(' ');
    box.innerHTML = `<div class="nx-screen nx-nd-screen"><svg class="nx-nd-roots" viewBox="0 0 ${W} ${G + D}" role="img" aria-label="How far back each source goes, drawn as roots under the node">`
      + `<path class="nx-nd-house-hex" d="${hex(from, 26, 22)}"/><path class="nx-nd-ground" d="M0 ${G}H${W}"/>${lines}${drawn}</svg>`
      + `<ul class="nx-nd-under">${roots.map(r => `<li><b>${esc(r.name)}</b><span>since ${esc(r.since)}</span><span>${esc(r.sub)}</span>${stamp(r.how, r.word)}</li>`).join('')}</ul></div>`
      + `<p class="nx-nd-note">The deeper a root goes, the older its first value.${credit ? ` ${esc(credit)}` : ''}</p>`;
  }

  /* ---- the nodes around ---- */
  function around() {
    const box = $('nx-node-around'), p = got.presence || {}, peers = ((health().reticulum || {}).peers || []).length;
    const listed = ((got.nodes || {}).nodes || []).map(n => n.name).filter(Boolean);
    const names = listed.length ? `<p class="nx-nd-where">Nodes the programme lists</p><ul class="nx-nd-names">${listed.map(n => `<li>${esc(n)}</li>`).join('')}</ul>` : '';
    if (got.presence === undefined) { box.innerHTML = LATER + names; return; }
    if (!p.enabled) {
      box.innerHTML = `<p class="nx-nd-quiet">This node does not announce itself, so it shows no cell here.</p>${names}`; return;
    }
    const R = 44, w = R * Math.sqrt(3);
    const ring = [[w, 0], [-w, 0], [w / 2, R * 1.5], [-w / 2, R * 1.5], [w / 2, -R * 1.5], [-w / 2, -R * 1.5]]
      .map(([x, y]) => `<path class="nx-nd-near" d="${hex(130 + x, 110 + y, R - 2)}"/>`).join('');
    const size = [p.side_km != null ? `${num(p.side_km)} km a side` : '', p.km2 != null ? `${num(p.km2)} km²` : ''].filter(Boolean).join(', ');
    box.innerHTML = `<div class="nx-screen nx-nd-screen"><div class="nx-nd-radio"><svg viewBox="0 0 260 220" role="img" aria-label="The cell the node announces by radio">${ring}<path class="nx-nd-mine" d="${hex(130, 110, R - 2)}"/><path class="nx-nd-dot" d="${hex(130, 110, 6)}"/></svg>`
      + `<ul class="nx-nd-legend"><li data-state="radio"><b>Its radio cell</b><span>${esc(size || 'size not given')}</span></li>`
      + `<li data-state="heard"><b>${num(peers, 0)}</b><span>${peers === 1 ? 'other node heard' : 'other nodes heard'} by radio</span></li></ul></div></div>${names}`;
  }

  /* ---- what is kept here: things, people and linked nodes, for a holder of the key ---- */
  function kept() {
    const box = $('nx-node-home');
    $('nx-node-home-sum').textContent = home() ? 'Things, the people of the house and the nodes linked below.' : 'The things listed at this node.';
    const KEY = `<p class="nx-nd-quiet">The ${holder()}'s key shows these.</p>`;
    const all = [got.things, got.household, got.children];
    if (mine() && all.every(a => a === undefined)) { box.innerHTML = LATER; return; }
    if (!mine() || all.every(a => a === null)) { box.innerHTML = KEY; return; }
    const things = (got.things || {}).things || [], people = got.household || {}, kids = got.children || [];
    const list = (answer, word, lines, empty) => `<div class="nx-nd-list"><h3>${word}</h3>${answer === undefined ? LATER : answer === null ? KEY : lines.length ? `<ul>${lines.join('')}</ul>` : `<p class="nx-nd-quiet">${empty}</p>`}</div>`;
    const row = (a, b) => `<li class="nx-nd-row"><b>${esc(a)}</b><span>${esc(b)}</span></li>`;
    box.innerHTML = list(got.things, 'THINGS', things.map(t => row(t.name, [t.count > 1 ? `${num(t.count, 0)} of them` : '', t.condition && t.condition !== 'works' ? t.condition : '', t.used ? `used ${t.used}` : ''].filter(Boolean).join(', '))), 'Nothing is listed yet.')
      + (home() ? list(got.household, 'WHO IS IN THE HOUSE', Object.entries(people.people || {}).filter(([, v]) => v).map(([k]) => row((people.choices || {})[k] || k, '')), 'Nobody has said yet.') : '')
      + (!home() ? '' : list(got.children, 'NODES LINKED BELOW', kids.map(c => row(c.name, c.last_seen ? `heard ${when(c.last_seen)}` : '')), 'No node is linked below this one.'));
  }

  /* ---- what can be taken ---- */
  const day = () => String(((NX.data || {}).layers || {}).as_of || '').slice(0, 10);
  const REQUEST = {
    day: origin => `curl "${origin}/export?day=${day()}"`,
    area: origin => `curl -X POST "${origin}/area" -H "authorization: Bearer <the ${holder()}'s key>" -H "content-type: application/json" -d '{"polygon": <GeoJSON>}'`,
    shapes: origin => `curl "${origin}/place/geojson?kinds=building,road,green,sat" -H "authorization: Bearer <the ${holder()}'s key>"`,
  };
  function take() {
    $('nx-node-take-sum').textContent = `Files and requests, and which of them need the ${holder()}'s key.`;
    const box = $('nx-node-take'), file = (got.exports || [])[0], origin = location.origin || '';
    const copy = key => `<button type="button" class="nx-nd-key" data-node-copy="${key}">Copy the request</button>`;
    const request = key => (copied === key ? `<pre class="nx-nd-code">${esc(REQUEST[key](origin))}</pre>` : '');
    const row = (key, title, words, act) => `<li class="nx-nd-row"><div><b>${title}</b><span>${words}</span></div>${act}${request(key)}</li>`;
    const openDay = file
      ? row('day', 'The open day', 'Hourly averages, alerts and Index figures. Anyone may take it, under CC BY 4.0.',
        `<a class="nx-nd-key" download href="/exports/${encodeURIComponent(file.node)}/${encodeURIComponent(file.name)}">Save the latest file</a>`)
      : row('day', 'The open day', 'Hourly averages, alerts and Index figures of a day. Anyone may take it, under CC BY 4.0.', copy('day'));
    box.innerHTML = `<ul class="nx-nd-list">${openDay}`
      + row('area', 'Readings for cells you choose', `The last day of readings for the cells you name. The ${holder()}'s key opens it, and the answer stays here.`, copy('area'))
      + row('shapes', 'Every shape in the kilometre', `Buildings, roads and green as GeoJSON. The ${holder()}'s key opens it. ${home() ? 'Keep the file at home.' : 'Keep the file private.'}`, copy('shapes'))
      + '</ul>';
  }

  /* ---- running ---- */
  function running() {
    const h = health(), box = $('nx-node-run');
    const hours = h.uptime_s != null ? Math.floor(h.uptime_s / 3600) : null;
    const line = (a, b) => `<li class="nx-nd-row"><b>${a}</b><span>${b}</span></li>`;
    box.innerHTML = '<ul class="nx-nd-list">'
      + (hours == null ? '' : line('Up', `${num(hours, 0)} h`))
      + (h.polls == null ? '' : line('Polls since it started', `${num(h.polls, 0)}${h.last_poll ? `, the last at ${esc(when(h.last_poll))}` : ''}`))
      + (h.ingested == null ? '' : line('Readings since it started', num(h.ingested, 0)))
      + (Object.keys(h.errors || {}).length ? line('Failed at their last run', esc(Object.keys(h.errors).join(', '))) : '')
      + (h.release ? line('Release', h.release.newer ? `A newer one is out: ${esc(h.release.latest)}` : 'The newest one') : '')
      + '</ul>';
  }

  /* ---- what it will not do ---- */
  function limits() {
    const place = home() ? 'the house' : 'the area', who = home() ? 'this house' : 'this node';
    const items = [[toHome() ? 'Raw readings go to Home Assistant only, when it is on.' : 'Raw readings stay on this machine.', `${toHome() ? 'Beyond that, only' : 'Only'} hourly averages, the area the node is in, its Index figures and the open daily file leave ${place}.`, 'flow'],
      ['Live means measured here.', 'A cell is never called live because the ones around it are.', 'sensors'],
      ['No agent acts without a yes here.', `Nothing is done for ${who} unless a person here said so.`, '#data'],
      ['It runs without a cloud company.', 'The readings, the rules and the alerts run on this machine.', 'run'],
      ['No step is skipped.', 'A city is built from nodes like this one, never declared from above.', 'around']];
    if (reader() === 'visitor') items.unshift(['Nothing from indoors is shown here.', 'A sensor inside a building stays out of every page a visitor can open.', '']);
    const there = to => to.startsWith('#') || (ORDER[reader()] || []).includes(to);
    $('nx-node-limits').innerHTML = '<ul class="nx-nd-list">' + items.map(([a, b, to]) => `<li class="nx-nd-row"><div><b>${a}</b><span>${b}</span></div>`
      + (there(to) ? `<a class="nx-nd-key" href="${to.startsWith('#') ? to : `#nx-node-${to}-card`}" data-node-to="${to.replace('#', '')}">See it</a>` : '') + '</li>').join('') + '</ul>';
  }

  /* ---- first at home: the two places a reading can go, and what each costs ---- */
  const SETUP = '/?layout=setup';
  const lines = pairs => '<dl class="nx-nd-says">' + pairs.map(([a, b]) => `<div><dt>${a}</dt><dd>${b}</dd></div>`).join('') + '</dl>';
  function choices() {
    const state = s => (s === null ? 'Not known' : s ? 'On' : 'Off');
    const ha = sends(setting('HA_DISCOVERY')), parent = known() ? !!health().parent : null;
    const inside = setting('PARENT_INDOOR'), rooms = !inside || String(inside.value).startsWith('••••') ? null : String(inside.value).trim().toLowerCase() === 'on';     /* as the node reads it: anything else is off */
    const box = (name, is, pairs) => `<section class="nx-nd-choice" data-on="${is === null ? 'unknown' : is}"><h3>${name}</h3> <b class="nx-nd-is">${state(is)}</b> ${lines(pairs)}</section>`;
    $('nx-node-choices').innerHTML = '<div class="nx-nd-two">'
      + box('Home Assistant', ha, [['It gets', 'The readings and alerts of this node, the rooms too.'],
        ['It gives', 'Home Assistant can then open, close or switch things. The node never does.'],
        ['It costs', 'Whoever can open your Home Assistant can read the rooms.']])
      + box('A community node', parent, [['It gets', rooms === null ? 'Hourly means from outside, and the times of the alerts. The node did not say whether the rooms go too.'
        : rooms ? 'Hourly means from outside and from the rooms, because you said yes to the rooms, and the times of the alerts.' : 'Hourly means from outside and the times of the alerts, under the name of this node. Never a room, and never where the house stands.'],
        ['It gives', 'Your hours stand beside those of the other nodes, and the area has a reading of its own.'],
        ['It costs', 'Whoever keeps that node sees your hours. A map you share from Place goes there as you drew it.']])
      + `</div><p class="nx-nd-links"><a class="nx-nd-key" href="${SETUP}#sharing">Set up →</a></p>`;
  }

  /* ---- first for the admin: who sends here ---- */
  function feeders() {
    const all = got.children;
    $('nx-node-feeders').innerHTML = (!mine() || all === null ? `<p class="nx-nd-quiet">The ${holder()}'s key shows these.</p>` : !all ? LATER
      : !all.length ? '<p class="nx-nd-quiet">No node sends here yet.</p>'
      : '<ul class="nx-nd-list">' + all.map(c => `<li class="nx-nd-row"><b>${esc(c.name)}</b><span>${c.last_seen ? `heard ${esc(when(c.last_seen))}` : 'not heard yet'}</span></li>`).join('') + '</ul>')
      + `<p class="nx-nd-links"><a class="nx-nd-key" href="${SETUP}">Set up →</a></p>`;
  }

  /* ---- first for somebody passing by: what this is, and how to take part ---- */
  function what() {
    const h = health(), own = (got.sensors || []).filter(s => s.local && s.kind === 'sensor'), ids = new Set(own.map(s => s.sensor_id));
    const kinds = [...new Set((got.stats || []).filter(r => ids.has(r.sensor_id)).map(r => r.metric))], on_ = packRows().filter(p => p.enabled !== false).length;
    const city = String(h.city || '').replace(/^./, c => c.toUpperCase());
    const many = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`;
    $('nx-node-what').innerHTML = `<div class="nx-screen nx-nd-screen nx-nd-hello"><div><p class="nx-nd-say">A community node${h.city ? ` for ${esc(city)}` : ''}.</p>`
      + '<p>It is a small computer that listens to the sensors of the area and to open data, and shows what they say. You need no key to read it.</p></div><div>'
      + (got.sensors || got['packs/all'] ? `<ul class="nx-nd-counts">${got.sensors ? `<li><b>${many(own.length, 'sensor')}</b><span>of its own</span></li>` : ''}${got['packs/all'] ? `<li><b>${many(on_, 'pack')}</b><span>to read them with</span></li>` : ''}</ul>` : LATER)
      + (kinds.length ? `<p class="nx-nd-kindsof"><span>It measures</span> ${kinds.map(k => esc(kindName(k))).join(', ')}.</p>` : '') + '</div></div>';
  }
  function join() {
    const docs = String(health().docs || '').replace(/\/*$/, '/');
    const way = (name, says, go, to) => `<section class="nx-nd-choice"><h3>${name}</h3><p>${says}</p>${docs === '/' ? '' : `<p class="nx-nd-links"><a class="nx-nd-key" href="${esc(docs + to)}" target="_blank" rel="noopener">${go} →</a></p>`}</section>`;
    $('nx-node-join').innerHTML = '<div class="nx-nd-two">'
      + way('Bring a sensor', 'A sensor outside your door fills a gap between the ones already here. The page lists the ones that work, and how to connect them.', 'Which sensors work', 'sensors/#connect-a-sensor')
      + way('Start a node at home', 'It runs on a computer you already have. Your rooms stay with you, and you choose whether the hours from outside come here.', 'The first ten minutes', 'first-ten-minutes/') + '</div>';
  }

  function draw() {
    if ($('nx-node').hidden || !who) return;
    head();
    for (const p of listed()) {
      const box = $(`nx-node-${p}`);
      if (drawn.has(p) || ready(p)) show(p); else if (!box.querySelector('.nx-nd-wait')) box.innerHTML = WAIT;
    }
  }
  /* ---- what is pressed ---- */
  function fold(name, open) {
    const card = $(`nx-node-${name}-card`), key = card && card.querySelector('[data-node-fold]');
    if (!card) return;
    card.classList.toggle('nx-nd-shut', !open);
    if (key) { key.setAttribute('aria-expanded', open); key.textContent = open ? 'Close' : 'Open'; }
  }
  async function press(ev) {
    const hit = name => ev.target.closest(`[data-${name}]`);
    let el;
    if ((el = hit('node-pause'))) { await pause(el.dataset.nodePause); return; }
    if ((el = hit('node-motion'))) { moving = !moving; flow(); return; }
    if ((el = hit('node-gate'))) { picked = el.dataset.nodeGate; told = ''; flow(); reading(); return; }
    if ((el = hit('node-source'))) { picked = `source${el.dataset.nodeSource}`; told = ''; flow(); reading(); return; }
    if ((el = hit('node-stays'))) { picked = 'stays'; told = ''; flow(); reading(); return; }
    if ((el = hit('node-sensor'))) { picked = picked === 'sensor' + el.dataset.nodeSensor ? null : 'sensor' + el.dataset.nodeSensor; sensors(); return; }
    if ((el = hit('node-rest'))) { everyPack = !everyPack; packs(); return; }
    if ((el = hit('node-pack'))) { chosen = chosen === el.dataset.nodePack ? null : el.dataset.nodePack; packs(); return; }
    if ((el = hit('node-copy'))) {
      copied = el.dataset.nodeCopy;
      take();
      try { await navigator.clipboard.writeText(REQUEST[copied](location.origin || '')); } catch (e) { /* the request is on the page to copy by hand */ }
      return;
    }
    if ((el = hit('node-fold'))) { fold(el.dataset.nodeFold, el.getAttribute('aria-expanded') !== 'true'); return; }
    if ((el = hit('node-to'))) fold(el.dataset.nodeTo, true);
  }

  $('nx-node').addEventListener('click', press);
  const width = matchMedia(NARROW);
  if (width.addEventListener) width.addEventListener('change', draw);
  addEventListener('resize', () => {
    const n = packRows().length; if ($('nx-node').hidden || narrow() || !n) return;
    const at = places(n), r = radius(at);
    if (!r !== !round) packs(); else if (r) { round = r; settle(at, r); }
  });
  NX.on('data', news);
  NX.door('node', { title: 'node', open: (section, rest) => { want = (rest || [])[0] || null; news(); }, close: () => { if (window.NXCells) NXCells.leave(); }, draw: () => {} });
})();
