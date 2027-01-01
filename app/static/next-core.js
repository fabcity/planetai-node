/* The new page's core: it asks the node, keeps the answers, says how the asking went and runs the bar.
   Read in the head, so paper or dark is set before anything is drawn. The figures and the words about a reading are
   the node's; this file picks the language and the clock they are read in. Everything else hangs on NX.on('data'). */
'use strict';
const NX = (() => {
  const $ = s => document.querySelector(s);
  const EVERY = 5 * 60 * 1000, SOON = 15 * 1000, PATIENCE = 20 * 1000,
    LONG = 90 * 1000;   /* for the kilometre: the node works it out from the whole map, then keeps it */
  const held = k => { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } };
  const keep = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* a private window keeps nothing */ } };

  /* The token stays where today's page keeps it, so a screen unlocked there is unlocked here. */
  const refusedTokens = new Set();   /* not sent again until somebody types one: another tab may still hold a good one */
  const token = () => ['planetai_admin', 'planetai_act'].map(held).find(t => t && !refusedTokens.has(t)) || '';
  const auth = () => (token() ? { authorization: 'Bearer ' + token() } : {});

  const data = { health: null, layers: null, issues: null, alerts: null, actions: null };
  const state = { phase: 'loading', viewOnly: true, why: '', missed: {}, has: {} };   /* has: what a tab asked the node for and did not get, `map: false` */
  let starting = false, soon = 0;                          /* a 503: just after a restart, for a moment */
  let fault = false;                                       /* silent, but it did answer: with an error of its own */

  const heard = {};
  const on = (name, fn) => { (heard[name] = heard[name] || []).push(fn); };
  const emit = (name, value) => { (heard[name] || []).forEach(fn => fn(value)); if (name === 'data') paint(); };

  /* ---- words, hours and figures ---- */
  const esc = t => String(t ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const say = t => {
    if (!t || typeof t === 'string') return t || '';
    return t[(data.health || {}).locale] || t.en || Object.values(t)[0] || '';
  };
  const num = (v, dp) => {
    if (v == null || !Number.isFinite(Number(v))) return '';
    const digits = dp == null ? { maximumFractionDigits: 6 } : { minimumFractionDigits: dp, maximumFractionDigits: dp };
    return new Intl.NumberFormat('en-US', digits).format(v).replace(/^-(?=[0.,]*$)/, '');
  };
  /* An hour is the node's. Without a zone the reading keeps the clock it was written with. */
  const clock = (at, zone) => {
    const words = new Intl.DateTimeFormat('en-US', { timeZone: zone, weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
    return Object.fromEntries(words.formatToParts(at).map(p => [p.type, p.value]));
  };
  const parts = iso => {
    if (!iso || Number.isNaN(Date.parse(iso))) return null;
    const zone = /^\d{4}-\d\d-\d\d$/.test(iso) ? 'UTC' : (data.health || {}).tz;   /* a date with no hour is that day everywhere */
    if (zone) { try { return clock(new Date(iso), zone); } catch (e) { /* a zone this browser does not know */ } }
    return clock(new Date(String(iso).replace(/(Z|[+-]\d\d:?\d\d)$/, '') + 'Z'), 'UTC');
  };
  const time = iso => { const p = parts(iso); return p ? `${p.hour}:${p.minute}` : ''; };
  const day = iso => { const p = parts(iso); return p ? `${p.weekday} ${p.day} ${p.month}` : ''; };
  /* The newest reading any layer has. A layer that looks ahead gives an hour still to come, and that is no reading. */
  const newest = () => {
    const { layers, as_of } = data.layers || {}, end = as_of ? Date.parse(as_of) : Infinity;
    return (layers || []).map(l => (l.time || {}).at).filter(at => at && Date.parse(at) <= end)
      .sort((a, b) => Date.parse(b) - Date.parse(a))[0] || null;
  };
  /* Today is the node's day while it answers. When it stops, its last answer grows old and today is this screen's. */
  const silent = () => state.phase === 'silent';
  const when = iso => (day(iso) === day(silent() ? new Date().toISOString() : (data.layers || {}).as_of) ? time(iso) : `${day(iso)}, ${time(iso)}`);
  /* When a layer was read. "This hour" and the node's other words count from its last answer, so a silent node's layers say the hour itself. */
  const recent = l => !silent() && !!(l.time || {}).this_hour;
  /* A pack may name its figure by when it was read. Those words are said only while they are true; the layer's own time says the rest. */
  const labelOf = l => {
    const label = (l.figure || {}).label, en = String((label || {}).en || label || '').trim().toLowerCase();
    return (en === 'this hour' && !recent(l)) || (en === 'in the last day' && silent()) ? '' : say(label);
  };
  const readAt = l => { const t = l.time || {}; return recent(l) ? 'this hour' : silent() && t.at ? when(t.at) : say(t.word); };

  /* ---- what packs ask: an alert with buttons waits three days, a row with an answer is closed, and "not now" closes them all.
     `answers` holds what this page sent, until a load brings it back. ---- */
  const answers = [];
  const asks = pack => { // of one pack, or of every pack when none is named; a layer of no pack (null) has none
    const { kind, as_of } = data.layers || {}, now = Date.parse(as_of) || Date.now(), said = [...(data.actions || []), ...answers];
    if (kind === 'community') return [];
    return (data.alerts || []).filter(a => (a.buttons || []).length && now - Date.parse(a.ts) <= 72 * 36e5 && (pack === undefined || String(a.rule_id).split('/')[0] === pack)).map(a => {
      const all = a.buttons.flat(), hits = said.filter((x, i) => x.alert_id === a.id && x.choice && said.findIndex(y => y.alert_id === a.id && y.choice === x.choice) === i);
      const hit = b => hits.some(x => x.choice === b.value), held = all.some(b => b.stage === 'acknowledged' && hit(b));
      return { alert: a, rows: held ? [] : a.buttons.filter(r => !r.some(hit)), answers: hits.map(x => ({ ...x, button: all.find(b => b.value === x.choice) || null })) };
    });
  };

  /* ---- asking ---- */
  const readBy = new WeakMap();   /* each answer and the token that got it: what one token read is not kept for a screen that lost it */
  async function get(path, opt = {}) {
    const stream = opt.as === 'stream';   /* a model writes for longer than any other answer takes */
    const patience = !stream && globalThis.AbortSignal && AbortSignal.timeout ? { signal: AbortSignal.timeout(path.startsWith('place/kilometre') ? LONG : PATIENCE) } : {};
    const sent = token(), r = await fetch('/' + path, { cache: 'no-store', ...patience, ...opt, headers: { ...auth(), ...opt.headers } });
    if (sent && !opt.mayRefuse && (r.status === 401 || r.status === 403)) {   /* some paths are the holder's own: a no there says nothing of the key */
      refusedTokens.add(sent);
      if (token()) return get(path, opt);
      state.viewOnly = true; draw();
    }
    if (!r.ok) {
      const no = await r.json().catch(() => null), why = no && (no.detail || no.error);   /* a route says `detail`, the gate before it says `error` */
      throw Object.assign(new Error(typeof why === 'string' ? why : ''), { status: r.status });
    }
    if (stream) return r;
    if (opt.as !== 'picture') { const v = await r.json(); if (v && typeof v === 'object') readBy.set(v, sent); return v; }
    return { pixels: await r.blob(), half: Number(r.headers.get('x-half')) || null };   /* metres from the middle to the square's edge, when it is the square */
  }
  /* A read that did not arrive takes nothing away: what was held stays, and undefined says nothing ever came. A no is an answer. */
  const kept = (path, was, opt) => get(path, opt).then(v => [v, false],
    e => (e.status && e.status < 500 ? [null, false] : [was && readBy.get(was) === token() ? was : undefined, true]));
  const LATE = 'The node did not answer everything this page asked just now. What it sent before stays, and the page asks again in a few minutes.';
  const recording = () => new URLSearchParams(location.search).get('fixture');
  const named = () => new URLSearchParams(location.search).has('layout');   /* the address says which page it wants */

  const shut = e => e.status === 401 || e.status === 403;
  let readAs = null;   /* the token that read the layers and the issues on this page, null when they came without one */
  async function live() {
    const by = token(), may = !!by, own = (path, was) => (may ? kept(path, was) : [null, false]);   /* missed: which of the two did not arrive this time */
    const came = (what, asked) => asked.then(v => { emit('came', what); return v; });    /* said as each one arrives, for the drawing that waits */
    const [health, layers, issues, alerts, actions] = await Promise.allSettled([came('health', get('health')), came('layers', get('layers')), came('issues', get('issues')),
      own('alerts?limit=500', data.alerts), own('actions?limit=2000', data.actions)]);
    if (by !== token()) return live();   /* the token went on the way: every answer is asked for again as who is left */
    if (health.status === 'fulfilled') data.health = health.value;
    state.viewOnly = !token();
    if (state.viewOnly) data.alerts = data.actions = null;
    const no = [layers, issues].filter(a => a.status === 'rejected').map(a => a.reason);
    if (no.length) throw no.find(shut) || no[0];
    Object.assign(data, { layers: layers.value, issues: issues.value }); readAs = by;
    if (!state.viewOnly) [data.alerts, data.actions] = [alerts.value[0], actions.value[0]];
    state.missed = state.viewOnly ? {} : { alerts: alerts.value[1], actions: actions.value[1] };
    state.phase = 'ready';
  }
  async function recorded(name) {
    const snap = await get('issues/fixtures/' + encodeURIComponent(name));
    for (const k of Object.keys(data)) data[k] = snap[k] ?? null;
    readAs = null;
    if (!token()) data.alerts = data.actions = null;
    Object.assign(state, { phase: 'recording', viewOnly: true });
  }
  let leaving = false;     /* another page is on its way, so a late answer sends nobody anywhere */
  async function ask() {
    const name = recording();
    clearTimeout(soon); starting = false;
    try {
      await (name ? recorded(name) : live());
      /* a recording made for the earlier page holds no layers, so that page plays it */
      if (!leaving && name && !data.layers && !named()) { location.replace(played(earlier(location.hash, here.name, here.rest || []))); return; }
      Object.assign(state, { why: '' }); fault = false;
    } catch (e) {
      /* A public link passes on only the paths it names. One made for the earlier page has none for the layers, so its
         addresses open that page. Asked for by name, this one stays and says what is wrong. */
      if (!leaving && e.status === 404 && !name && !data.layers && !named()) { location.replace(earlier(location.hash, here.name, here.rest || [])); return; }
      starting = e.status === 503; fault = !!e.status && !starting && !shut(e);
      Object.assign(state, { phase: shut(e) ? 'refused' : 'silent', why: e.status ? e.message : '' });
      if (shut(e) || (readAs && readAs !== token())) Object.assign(data, { layers: null, issues: null, alerts: null, actions: null });   /* what it took back is not kept on a screen, nor what a token read once that token is gone */
    }
    draw(); emit('data', data);
    if (starting && !document.hidden) soon = setTimeout(() => (document.hidden ? null : round()), SOON);   /* one that is hidden by then asks when it is looked at again */
  }
  let going = null;
  const load = () => (going = going || ask().finally(() => { going = null; }));

  /* ---- how the asking went, in one sentence ---- */
  const sentence = () => ({
    loading: () => 'Asking the node for its readings.',
    silent: () => {
      if (starting) return 'The node is starting. This page asks again in a moment.';
      const last = newest(), what = fault ? 'The node answered with a fault' : 'The node did not answer';
      if (last) return `${what}, so these are its figures from ${when(last)}.`;
      return fault ? `${what}. This page asks again in a few minutes.` : `${what}. Check that this screen is on the same network as the node.`;
    },
    refused: () => `${(data.health || {}).node || 'This node'} keeps its readings private.`,
    recording: () => `A recording from ${day((data.layers || {}).as_of)}. Nothing on this page is live.`,
    ready: () => (!state.viewOnly ? '' : refusedTokens.size ? 'The node did not accept the token this screen has, so it can read the node and cannot answer it.' : 'This screen can read the node and cannot answer it.'),
  })[state.phase]();

  /* Words in capitals, for the name of a part. A word with a figure, a slash or a micro sign in it is left as it is
     written: a unit in capitals is another unit. */
  const caps = s => String(s == null ? '' : s).split(' ').map(w => (/[\d/\u00b5\u03bc]/.test(w) ? w : w.toLocaleUpperCase())).join(' ');

  function draw() {
    const h = data.health || {}, at = newest(), line = sentence();
    if (h.node) { $('#nx-nodename').textContent = h.node; entitle(); }
    $('#nx-city').textContent = h.city || '';
    $('#nx-age').textContent = at ? caps('as of ' + when(at)) : '';
    $('#nx-say').textContent = line; $('#nx-state').dataset.phase = state.phase;
    $('#nx-again').hidden = state.phase !== 'silent' || starting || !!recording();
    $('#nx-why').textContent = state.why; $('#nx-why').hidden = !state.why;
    const can = state.phase === 'ready' && state.viewOnly;
    $('#nx-unlocker').hidden = !can;
    if (!can) unlock(state.phase === 'refused');
    strip();
    show();
  }

  /* ---- the doors: one section each, and the address says which is open. A tab puts its own name here. A door nobody
     put here is not built yet, and its address leads to today's page. ---- */
  const DOORS = ['now', 'place', 'map', 'node', 'data', 'wall'], TITLE = { now: 'Now', place: 'Place', map: 'Map', node: 'Node', data: 'Data', wall: 'Wall' };
  const doors = { now: { title: 'now' } }, here = { name: 'now', rest: null };
  const today = (name, rest = []) => '?layout=doors#' + (name === 'map' ? 'place' : [name, ...rest].join('/'));   /* today's map is a part of its Place */
  /* That page knows its sections by the names an address was written with, so a door's address goes over as it is. */
  const earlier = (address, name, rest) => { const [word, ...part] = address.replace(/^#/, '').split('/'); return DOORS.includes(word) ? today(word, part) : today(name, rest); };
  /* The earlier page goes on playing the recording this one was opened with. */
  const played = at => (recording() && at.startsWith('?layout=doors') ? at.replace('?', `?fixture=${encodeURIComponent(recording())}&`) : at);
  /* Set up is a document of its own; a section of it is named after the # */
  const setupAt = rest => '/?layout=setup' + (rest.length ? '#' + rest.join('/') : '');
  const section = name => $('#nx-' + name);
  function door(name, does) { doors[name] = does; bar(); }
  /* A fault in one tab stays in that tab: the page still asks the node, and the other doors still open. */
  function tell(name, what, ...said) { try { if (doors[name][what]) doors[name][what](...said); } catch (e) { console.error(e); } }
  function paint() { if (data.layers) tell(here.name, 'draw'); }
  function show() { for (const name of new Set([...DOORS, ...Object.keys(doors)])) section(name).hidden = name !== here.name || !data.layers; }
  function entitle() { const h = data.health || {}; if (h.node) document.title = h.node + ' · ' + doors[here.name].title; }
  /* The links of the bar lead to today's page as they are written, so they still lead somewhere when a script fails. */
  function bar() {
    for (const a of document.querySelectorAll('[data-door]')) {
      if (doors[a.dataset.door]) a.setAttribute('href', '#' + a.dataset.door);
      if (a.dataset.door === here.name) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    }
    const old = DOORS.filter(n => !doors[n]).map(n => TITLE[n]), last = old.pop();
    $('#nx-old').hidden = !last;
    if (last) $('#nx-old').textContent = old.length ? `${old.join(', ')} and ${last} open today's page.` : `${last} opens today's page.`;
  }
  /* Addresses that were written before the page had these doors, in a bookmark, a message or the node's own pages. Each
     opens what it opened before, or the nearest door. A target that starts with / is a page of its own. */
  const WEEKLY = '?layout=doors#data/report', REPORT = '?layout=doors#place/report', BENCH = '/workbench';
  const old = { 'now/next': 'now/next', 'place/figures': 'place', 'place/report': REPORT,
    'node/flow': 'node/flow', 'node/nodes': 'node/around', 'node/cells': 'node/cells', 'node/remember': 'node',
    'data/ledger': 'data/ledger', 'data/dnote': 'data/ledger', 'data/report': WEEKLY, 'data/d-smoke': WEEKLY,
    'data/models': 'data/age', 'data/predict': 'data/age', 'data/calibrate': 'data/read', 'data/corrections': 'data/read',
    'data/readings': 'data/read', 'data/d-readings': 'data/read', 'data/metrics': 'data/read', 'data/sensors': 'data/read',
    'data/issues7': 'data/week', 'data/perday': 'data/week', 'data/cells': 'node/cells', 'data/d-learned': 'node',
    'data/d-usual': 'node', 'data/d-diary': 'node', 'data/d-things': 'node/home', 'data/home': 'node/home', 'data/d-images': 'map',
    'data/api': 'node/take', 'data/warn': 'now/next', 'data/workbench': BENCH };
  /* Where an address goes now: a door and a part of it, without the #, or a path. One nobody knows comes back as it was. */
  function where(address) {
    const to = address.replace(/^#/, ''), [path, ...query] = to.split('?'), [word, ...rest] = path.split('/');
    if (word === 'setup') return setupAt(rest);
    const key = `${word}/${rest[0]}`;
    if (!Object.hasOwn(old, key)) return /^[/?]/.test(to) ? '' : to;      /* a typed slash is never a place to be sent */
    const at = old[key];
    if (at === BENCH) return rest[1] ? `${at}#${rest.slice(1).join('/')}` : at;
    return /^[/?]/.test(at) && query.length ? `${at}?${query.join('?')}` : at;
  }
  /* A part of the page (#nx-…) belongs to the door it stands in; one outside every door leaves the open door as it is. */
  function route(person) {
    const hash = location.hash, part = hash.startsWith('#nx-') ? document.getElementById(hash.slice(1)) : null, inside = part && part.closest('.nx-door');
    let at = where(hash);
    if (/^[/?]/.test(at)) { leaving = true; location.replace(played(at)); if (here.rest) return; at = ''; }       /* replaced, so the back key does not bring a person here again */
    const [word, ...rest] = at.split('/');
    const name = inside ? inside.id.slice(3) : hash.startsWith('#nx-') ? here.name : DOORS.includes(word) || Object.hasOwn(doors, word) ? word : 'now';   /* a door outside the bar's six: a household's page */
    if (!doors[name]) { leaving = true; location.replace(played(earlier(hash, name, rest))); if (here.rest) return; }
    const to = doors[name] ? name : 'now', was = here.name, first = !here.rest, same = to === was && !first;
    if (same && (hash.startsWith('#nx-') || rest.join('/') === here.rest.join('/'))) return;
    if (!first && !same) tell(was, 'close');
    here.name = to; here.rest = to === word ? rest : [];
    show(); bar(); entitle();
    tell(to, 'open', section(to), here.rest);
    paint();
    if (same || !person) return;
    const head = section(to).querySelector('h1');
    if (head) head.focus({ preventScroll: true });
    if (inside && part !== inside) part.scrollIntoView(); else scrollTo(0, 0);
  }
  function go(address) {
    const to = where(address), [word, ...rest] = to.split('/');
    const away = /^[/?]/.test(to) ? to : DOORS.includes(word) && !doors[word] ? earlier(address, word, rest) : '';
    if (away) { leaving = true; location.assign(played(away)); } else location.hash = '#' + to;
  }

  /* What a tab lacks, and what would bring it, in the same words on every tab. Only what the node said it lacks counts. */
  const LACKS = {
    token: 'This screen can only read. Press unlock in the bar and type the word that whoever runs the node has.',
    map: 'This node has no street map of the place yet. Whoever runs it brings one with: planetai run place basemap.',
    satellite: 'This node has no satellite picture of the place yet. Whoever runs it brings one with: planetai run earth-engine basemap.',
    sensor: 'This node has no sensor of its own yet. Add one in Set up and its readings show here.',
    model: 'No model is set up on this node. Whoever runs it can choose one in Set up.',
  };
  const lacking = what => (what === 'token' ? state.viewOnly : state.has[what] === false);
  const need = list => { const what = list.find(lacking); return what ? LACKS[what] : ''; };

  /* A node that shuts its readings gets the form at once. A screen that can only read has a key in the bar, and the
     sentence comes with the form. */
  function strip() {
    const calm = state.phase === 'ready' && !refusedTokens.size && !state.why;
    $('#nx-state').hidden = !sentence() || calm && $('#nx-unlock').hidden;
  }
  function unlock(open) { $('#nx-unlock').hidden = !open; $('#nx-unlocker').setAttribute('aria-expanded', open); strip(); }

  /* ---- paper or dark ---- */
  function theme(name) {
    keep('planetai_theme', name);
    document.documentElement.dataset.theme = name;
    for (const b of document.querySelectorAll('[data-register]')) b.setAttribute('aria-pressed', b.dataset.register === name);
  }
  document.documentElement.dataset.theme = held('planetai_theme') || 'dark';

  /* ---- a question: the model set up for this node, or its docs ---- */
  /* A stream arrives in pieces, so a block still open at the end waits for the next piece. */
  const events = text => {
    const blocks = text.split('\n\n'), rest = blocks.pop();
    return { rest, done: blocks.map(b => ({ event: (/^event: (.+)$/m.exec(b) || [])[1], data: JSON.parse((/^data: (.+)$/m.exec(b) || [])[1] || 'null') })) };
  };
  async function docs(q, most = 5) {
    let hits;
    try { hits = await get('docs/search?q=' + encodeURIComponent(q.slice(0, 200))); } catch (e) { return '<p>The node did not answer. Try again in a moment.</p>'; }
    if (!hits.length) return '<p>Nothing in the docs has those words. They are written in English.</p>';
    const base = (data.health || {}).docs;
    const link = h => base ? `<a href="${esc(base + String(h.page || '').replace(/\.md$/, '/') + (h.anchor ? '#' + h.anchor : ''))}" target="_blank" rel="noopener">${esc(h.title || h.page)}</a>` : `<strong>${esc(h.title || h.page)}</strong>`;
    return `<ol class="nx-hits">${hits.slice(0, most).map(h => `<li>${link(h)}<p>${esc(h.snippet)}…</p></li>`).join('')}</ol>`;
  }
  /* The keeper can take the ask off this node's pages (UI_ASK), so its key shows when the node has said it is on. A read
     that fails, or a value the node masks for a screen with no token, leaves the key as it was until the next round. */
  async function asking() {
    const set = await get('settings').catch(() => null), row = set && (set.runtime || []).find(x => x.key === 'UI_ASK');
    const is = row ? String(row.value).trim() : '';
    if (!set || is.startsWith('•')) return;
    $('#nx-asker').hidden = is === 'off';
    if (is === 'off') $('#nx-ask').close();
  }
  let model = null;   /* 404 is the node's word for no model; after any other failure it is asked again */
  async function mode() {
    if (model === null) model = await get('ask/status').then(() => true, e => e.status === 404 ? false : null);
    if (model !== null) state.has.model = model;
    $('#nx-mode').textContent = model ? 'The model set up for this node answers.' : model === false ? 'No model is set up here, so this searches the docs.'
      : 'The node did not say whether it has a model, so this searches the docs.';
    return model;
  }
  /* What the model proposed. The node ran none of it: the card says what it was and opens the place where a person does it. */
  function card(p) {
    const id = (p.args || {}).alert_id;
    const [head, words, href, go] = p.tool === 'act' ? ['Say what you did' + (id == null ? '' : ` about alert ${id}`), 'The node keeps it in your own words.', '?layout=doors', 'Open the earlier page']
      : p.tool === 'place_report' ? ['The place report', 'It opens on Place, to print or save as PDF.', '?layout=doors#place/report', 'Open the report']
      : p.setting ? [`Change ${p.setting}`, [`Now: ${p.current || 'blank'}.`, p.proposed != null ? `Proposed: ${p.proposed}.` : (p.choices || []).length ? `It can be ${p.choices.join(', ')}.` : '', say(p.leaves), say(p.undo)].filter(Boolean).join(' '), '/?layout=setup', 'Open Set up']
      : [p.tool, 'The model asked for this and the page did not run it.', '/?layout=setup', 'Open Set up'];
    return `<div class="nx-plan"><p><strong>${esc(head)}</strong></p><p>${esc(words)}</p><p><a href="${esc(href)}">${esc(go)}</a></p></div>`;
  }
  const ran = d => d.where === 'online' ? `runs online at ${d.host}` : d.where === 'your network' ? `runs on ${d.host}, on your network` : 'runs on this machine';
  async function answer(q, out) {
    if (!await mode()) { out.innerHTML = await docs(q); return; }
    let cards = '';
    try {
      const r = await get('ask', { as: 'stream', method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ messages: [{ role: 'user', content: q }], view: here.name, mode: 'advanced', focus: null }) });
      if (!r.body) throw new Error('empty');
      const piece = r.body.getReader(), decode = new TextDecoder();
      let rest = '', text = '', by = null;
      for (;;) {
        const { value, done } = await piece.read(); if (done) break;
        const got = events(rest + decode.decode(value, { stream: true })); rest = got.rest;
        for (const e of got.done) {
          if (e.event === 'token') { text += e.data.text; out.textContent = text; }
          else if (e.event === 'retry') text = '';
          else if (e.event === 'proposal') cards += card(e.data);
          else if (e.event === 'done') by = e.data;
          else if (e.event === 'error') throw new Error('stopped');
        }
      }
      if (!text && !cards) throw new Error('empty');
      out.innerHTML = esc(text) + cards + (by ? `<p class="nx-by">${esc(by.model)}, ${esc(ran(by))}</p>` : '');
    } catch (e) { out.innerHTML = '<p>The model did not answer. This is what the docs say.</p>' + await docs(q) + cards; }
  }
  async function question(ev) {
    ev.preventDefault();
    const q = $('#nx-q').value.trim(), send = $('#nx-qsend');
    if (!q || send.disabled || $('#nx-asker').hidden) return;
    $('#nx-thread').insertAdjacentHTML('beforeend', `<p class="nx-mine">${esc(q)}</p><div class="nx-said said"><nx-pile data-v="key"></nx-pile>…</div>`);
    const out = $('#nx-thread').lastElementChild;
    $('#nx-q').value = ''; send.disabled = true;
    try { await answer(q, out); } finally { send.disabled = false; out.scrollIntoView({ block: 'nearest' }); $('#nx-q').focus(); }
  }

  /* ---- the words of the page, from the docs ---- */
  let marks = null;
  const plain = t => String(t || '').replace(/\[([^\]]*)\]\([^)]*\)/g, '$1').replace(/[`*]/g, '');
  async function words() {
    if (!marks) {
      try { const book = await get('static/learn.json'); marks = book.order.map(k => book.marks[k]).filter(Boolean); }
      catch (e) { $('#nx-list').innerHTML = '<p>The node did not answer. Try again in a moment.</p>'; return; }
    }
    const find = $('#nx-find').value.trim().toLowerCase();
    const some = marks.filter(m => !find || (m.title + ' ' + m.quote).toLowerCase().includes(find));
    $('#nx-list').innerHTML = some.length ? some.map(m => `<details><summary>${esc(m.title)}</summary><p>${esc(plain(m.quote))}</p>${m.more ? `<p>${esc(plain(m.more))}</p>` : ''}<p><a href="${esc(m.url)}" target="_blank" rel="noopener">${esc(m.page_title)}</a></p></details>`).join('')
      : '<p>No word here has those letters.</p>';
  }

  /* ---- when it asks, and what the bar does ---- */
  let beat = 0;
  /* whether a model is set up here is known without anybody asking it, so a tab that needs one can say it has none */
  async function modelled() { const was = state.has.model; await mode(); if (state.has.model !== was) paint(); }
  const round = () => Promise.all([load(), asking(), modelled()]);
  /* with a token just typed: what is on its way was asked without it, so the page asks again once that is in */
  const again = () => (going ? going.then(() => { refusedTokens.clear(); return round(); }) : round());
  /* A person asks again, or the network is back. A poll never comes this way. */
  let busy = false;
  function askNow() {
    if (busy) return null;
    busy = true; emit('again', !!going);                  /* told first, and whether an older asking is still on its way */
    $('#nx-again').setAttribute('aria-disabled', 'true');   /* not `disabled`: a keyboard stays on the key while it waits */
    return again().finally(() => { busy = false; $('#nx-again').removeAttribute('aria-disabled'); });
  }
  function wake() {
    clearInterval(beat);
    if (document.hidden) return null;
    beat = setInterval(round, EVERY);
    return round();
  }
  document.addEventListener('visibilitychange', wake);
  addEventListener('pageshow', e => { if (e.persisted) { leaving = false; round(); } });       /* the back key brought this page back as it was left */
  addEventListener('online', () => { if (state.phase === 'silent' && !recording()) askNow(); });
  document.addEventListener('DOMContentLoaded', () => {
    theme(document.documentElement.dataset.theme);
    if (typeof NXLoad === 'undefined') $('#nx-load').remove();       /* without its script the drawing would stay over the page */
    for (const b of document.querySelectorAll('[data-register]')) b.addEventListener('click', () => theme(b.dataset.register));
    $('#nx-asker').addEventListener('click', () => { $('#nx-ask').showModal(); $('#nx-q').focus(); mode(); });
    $('#nx-qform').addEventListener('submit', question);
    $('#nx-q').addEventListener('keydown', ev => { if (ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing && ev.keyCode !== 229) question(ev); });
    $('#nx-worder').addEventListener('click', () => { $('#nx-words').showModal(); words(); });
    $('#nx-find').addEventListener('input', words);
    $('#nx-again').addEventListener('click', ev => { ev.stopPropagation(); askNow(); });   /* the drawing it starts must not take this press for one that ends it */
    /* A bar with no room for all keeps the name, the doors, the words and the two registers; the other keys stand at the foot. */
    const narrow = matchMedia('(max-width: 1180px)');
    const place = () => (narrow.matches ? $('#nx-foot') : $('#nx-tools')).prepend($('#nx-more'));
    narrow.addEventListener('change', place); place();
    $('#nx-unlocker').addEventListener('click', () => { unlock($('#nx-unlock').hidden); if (!$('#nx-unlock').hidden) $('#nx-admin').focus(); });
    $('#nx-unlock').addEventListener('submit', ev => {
      ev.preventDefault();
      const admin = $('#nx-admin').value.trim(), act = $('#nx-act').value.trim();
      if (admin) keep('planetai_admin', admin);
      if (act) keep('planetai_act', act);
      if (admin || act) { refusedTokens.clear(); model = null; $('#nx-admin').value = $('#nx-act').value = ''; unlock(false); again(); }
    });
    /* Said on the page a node opens by itself, until it is closed: where the earlier one still is. */
    const way = $('#nx-back');
    way.hidden = new URLSearchParams(location.search).has('layout') || !!held('planetai_nx_back');
    $('#nx-backshut').addEventListener('click', () => { keep('planetai_nx_back', '1'); way.hidden = true; $('#nx-main').focus(); });
    addEventListener('hashchange', () => route(true));
    route(false);
    return wake();
  });

  return { data, state, answers, asks, get, kept, LATE, load, recording, on, emit, say, caps, time, day, when, recent, readAt, labelOf, silent, num, esc, newest, sentence, theme, auth, events, docs, door, go, need, old, where };
})();
