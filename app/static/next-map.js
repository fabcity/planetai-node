/* The Map tab. It draws what the node sends: the bases it holds, the cells of the kilometre, the notes on the node's
   maps and the answers to its questions. It works out no cell, distance, area or share. A cell is read with the same
   figures as on Place, and nothing is fetched from any other host. Another part of the tab adds itself through
   NX.map.add(part): it may give panes, a row of tools, keys beside the heading, actions, and take presses and keys. */
'use strict';
(() => {
  const { esc, num, say } = NX;
  const $ = id => document.getElementById(id);
  const drawnBy = name => $(`nx-map-${name}`);
  const BASES = [['plan', 'plan'], ['streets', 'streets'], ['satellite', 'satellite'], ['drone', 'drone']];
  const SIZES = ['small', 'street'];
  const STATES = { works: 'works now', part: 'works in part', waits: 'waits for data' };
  const SHARES = { roof: 'under a roof', green: 'green cover', road: 'road', water: 'water', open: 'open ground' };
  const KINDS = 'building,green,road,poi,sat'.split(',');     /* the kinds of shape in the node's plan */
  const [BUILT, PLANTED, STREET, NAMED, SEEN] = KINDS;
  const GREEN = ['park', 'wood', 'forest', 'garden', 'grass', 'grassland', 'scrub', 'nature_reserve', 'golf_course', 'cemetery', 'meadow', 'national_park', 'protected_area', 'recreation_ground', 'village_green', 'pitch', 'playground'];
  const NOTHING = { type: 'FeatureCollection', features: [] };
  const collection = features => ({ type: 'FeatureCollection', features });
  const feature = (geometry, properties = {}) => ({ type: 'Feature', properties, geometry });

  const got = { meta: null, plan: null, km: {}, node: null, rings: {}, questions: null, marks: [], maps: [], palette: {}, earth: null, wall: undefined, wind: undefined, stats: null, covered: null };     /* no answer yet about the wall is undefined, and a node with no place is null */
  const state = { base: '', size: 'small', cell: 0, tool: 'read', year: '', seam: 0, panel: false, pane: 'read', ask: '', waits: false, off: new Set(), full: false, picked: false, failed: new Map(), shut: '' };
  const points = [];                       /* what measure was pressed at: sent to the node, printed nowhere */
  const parts = [];                        /* what other parts of the tab add */
  const written = {};                      /* what each element was last given, so a poll does not take a key from a hand */
  let section = null, built = false, map = null, over = null, ready = false, planUp = false, loading = null, whose = null, opening = null, framed = false, moved = false, measured = null, scaleWait = 0, picture = '';
  const asks = { scale: 0, path: 0, year: 0 };   /* one more with each, so only the last one asked is drawn */

  const css = name => (globalThis.getComputedStyle ? getComputedStyle(drawnBy('frame')).getPropertyValue(name).trim() : '');
  const date = iso => (iso && !Number.isNaN(Date.parse(iso)) ? new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(iso)) : '');
  const long = m => (m >= 1000 ? `${num(Math.round(m / 100) / 10)} km` : `${num(Math.round(m))} m`);
  const meta = () => (got.meta || {}).layers || {};
  const onDisk = what => !!((got.meta || {}).on_disk || {})[what];
  const planHeld = () => !!(got.plan && got.plan.features.length);
  const planHas = kind => planHeld() && got.plan.features.some(f => f.properties.kind === kind);
  const holds = base => ({ plan: planHeld(), streets: onDisk('vector'), satellite: onDisk('imagery'), drone: onDisk('drone') })[base];
  const bases = () => BASES.filter(([b]) => holds(b));
  const under = () => (holds('plan') ? 'plan' : holds('streets') ? 'streets' : '');       /* what the seam has on its left */
  const cellList = () => (got.km[state.size] || {}).list || [];
  const chosen = () => cellList().find(c => c.n === state.cell) || null;

  function set(name, html) {
    const el = drawnBy(name);
    if (written[name] === html) return;
    const at = document.activeElement, was = at && at.dataset && el.contains(at) ? at.dataset : null;
    el.innerHTML = written[name] = html;
    const again = was && was.do && el.querySelector(`[data-do="${was.do}"]${was.v ? `[data-v="${was.v}"]` : ''}`);
    if (again) again.focus({ preventScroll: true });
    else if (at && at.id && el.querySelector(`#${at.id}`)) retype(el.querySelector(`#${at.id}`), at);
  }
  /* a field somebody is typing in stays theirs when the words around it change */
  function retype(field, was) {
    field.focus({ preventScroll: true });
    try { field.setSelectionRange(was.selectionStart, was.selectionEnd); } catch (e) { /* a field with no cursor */ }
  }
  const key = (act, v, words, pressed, more = '') => `<button type="button" class="nx-tool${more}" data-do="${act}"${v === '' ? '' : ` data-v="${esc(v)}"`}${pressed === null ? '' : ` aria-pressed="${!!pressed}"`}>${words}</button>`;

  /* ---- asking. What was held stays when a read fails, and the page says which one failed. ---- */
  /* What a token gave goes when the node refuses it, and an answer asked for before the refusal is not kept. */
  const LENT = { 'the cells': () => { got.km = {}; putDown(); }, 'the questions': () => { got.questions = null; }, 'the notes': () => { got.marks = []; got.maps = []; held.clear(); },
    'the plan': () => { got.plan = null; }, 'its own cell': () => { got.node = null; }, 'the rings': () => { got.rings = {}; }, 'the wide ring': () => { delete got.rings.wide; }, 'its sensors': () => { got.stats = null; },
    'its covered cells': () => { got.covered = null; } };
  const refused = {};
  const LIST = 'the list of what it holds of the map', PLACE = 'its place and its wind', WINDS = 'the wind field';
  const closed = new Set();                /* what a reader with no key was refused */
  let lentNow = false;                     /* a token was sent for something held here */
  let emptied = 0;                         /* how many times all of it was put away */
  /* Asked before a read, it says afterwards whether what was read has been put away meanwhile.
     */
  const since = word => {
    const before = refused[word], had = !NX.state.viewOnly, when = emptied;
    return () => !!LENT[word] && (refused[word] !== before || emptied !== when || (had && NX.state.viewOnly));
  };
  /* What did not come is named until that same thing is sent. */
  async function fetched(word, ask, keep, id = word) {
    const lent = LENT[word], before = refused[word], had = !NX.state.viewOnly, old = since(word);
    try {
      const v = await (typeof ask === 'string' ? NX.get(ask) : ask());
      state.failed.delete(id); closed.delete(word);
      if (!old()) { keep(v); if (lent && had) lentNow = true; }
    } catch (e) {
      if (![401, 403, 404].includes(e.status)) { state.failed.set(id, word); return; }
      state.failed.delete(id);
      if (!lent && e.status !== 404) { closed.add(word); keep(undefined); }      /* what anybody could read goes too when the node no longer shows it */
      if (lent && e.status !== 404 && refused[word] === before) { refused[word] = (before || 0) + 1; lent(); putAway(); render(); redraw(); }
    }
  }
  /* The key can be refused while another tab is open. What it gave is put away before this one is seen, and asked for again. */
  function putAway() {
    if (!lentNow || !NX.state.viewOnly) return;
    lentNow = false;
    emptied += 1;
    for (const lent of Object.values(LENT)) lent();
    DOES.tool('read');
    if (loading) { loading = null; read(); }         /* what is on its way was asked for with that key, so it is asked for again */
  }
  /* ---- the maps kept on this node. One a pack drew starts off, one a person drew starts on, and this browser keeps what was chosen.
     Only the notes of a map that is on are asked for and held, so a map that is off is in no drawing, no key and no list. ---- */
  const KEPT_IN = 'planetai_map_kept';
  const stored = () => {
    try { const v = JSON.parse(localStorage.getItem(KEPT_IN)); return v && typeof v === 'object' && !Array.isArray(v) ? v : {}; } catch (e) { return {}; }
  };
  let choice = null;                       /* read once, when it is first needed. A browser that keeps nothing has it until the page is loaded again */
  const keptChoice = () => choice || (choice = stored());
  const isOn = m => (typeof keptChoice()[m.id] === 'boolean' ? choice[m.id] : !m.agent && !m.pack);
  const held = new Set(), coming = new Map();       /* the maps whose notes are here, and those on their way */
  function remember(id, on) {
    keptChoice()[id] = on;
    try { localStorage.setItem(KEPT_IN, JSON.stringify({ ...stored(), [id]: on })); } catch (e) { /* this browser keeps nothing */ }
  }
  const marksOf = m => NX.get(`place/maps/${encodeURIComponent(m.id)}/marks`)
    .then(r => r.marks, e => { if (e.status === 404) return []; throw e; });         /* a map deleted since the list was sent has no notes */
  async function marks() {
    const { maps, palette } = await NX.get('place/maps');
    const all = [], from = maps.filter(isOn);
    for (const m of from) all.push(...await marksOf(m));
    return { marks: all, maps, palette: palette || {}, from };
  }
  /* A switch can be pressed while the answer is on its way, so the answer is held against the switches as they are now. */
  const forgive = word => { for (const [id, w] of state.failed) if (w === word) state.failed.delete(id); };
  function hold({ maps, marks: all, from, palette = got.palette }) {
    const on = new Set(maps.filter(isOn).map(m => m.id));
    Object.assign(got, { maps, palette, marks: all.filter(k => on.has(k.map_id)) });
    held.clear();
    forgive('the notes');
    for (const m of from) if (on.has(m.id)) held.add(m.id);
    return bring();
  }
  function bring() {
    for (const m of got.maps.filter(k => isOn(k) && !held.has(k.id) && !coming.has(k.id))) {
      coming.set(m.id, fetched('the notes', () => marksOf(m), v => {
        if (!isOn(m)) return;
        got.marks = [...got.marks.filter(k => k.map_id !== m.id), ...v];
        held.add(m.id);
      }, `notes/${m.id}`).then(() => { coming.delete(m.id); redraw(); render(); }));
    }
    return Promise.all(coming.values());
  }
  function turn(m, on) {
    remember(m.id, on);
    forgive('the notes');
    if (!on) { got.marks = got.marks.filter(k => k.map_id !== m.id); held.delete(m.id); }
    redraw();
    return bring();
  }
  /* The node works the cells out from its whole map the first time, so nothing else waits for them. */
  const waits = new Set();
  /* A cell's number belongs to one radius. When the radius is another, the cell in hand is put down and the other size read again. */
  function keepCells(size, v) {
    const old = SIZES.filter(s => got.km[s] && got.km[s].radius_m !== v.radius_m);
    for (const s of old) delete got.km[s];
    got.km[size] = v;
    if (old.length) { putDown(); readCells(old.filter(s => s !== size)); }
  }
  function putDown() {
    if (!state.cell) return;
    state.cell = 0;
    if (!section.hidden && !state.full) NX.go('map');
  }
  function readCells(sizes = SIZES) {
    if (NX.state.viewOnly) return;
    for (const s of sizes.filter(s => !waits.has(s))) {
      const when = emptied;
      waits.add(s);
      fetched('the cells', `place/kilometre?cells=${s}`, v => keepCells(s, v), `cells/${s}`).then(() => {
        waits.delete(s);
        if (emptied !== when) readCells([s]);       /* put away meanwhile, so this answer was not kept */
        landed();
      });
    }
  }
  /* Each thing is drawn when it lands, and the map opens as soon as there is ground to draw and a place to draw it at. */
  function landed() {
    render(); redraw(); frameIt();
    if (!state.shut) openMap();
  }
  const part = (...of) => fetched(...of).then(landed);
  /* Who is reading is known once the node has answered, and nothing is asked for before. A reader with no key is asked for
     what the node shows to anybody, and for nothing else. */
  function read() {
    if (NX.state.phase === 'loading') return Promise.resolve();
    if (loading && whose === NX.state.viewOnly) return loading;
    whose = NX.state.viewOnly;
    readCells();
    const withKey = !NX.state.viewOnly;
    const mine = loading = Promise.all([
      part(LIST, 'ground/meta', v => { got.meta = v; }).then(() => {
        const wide = (meta().wide || {}).reach_km;
        return Promise.all([
          withKey && wide && onDisk('wide') ? part('the wide ring', `geo/rings?km=${encodeURIComponent(wide)}`, v => { got.rings.wide = v.rings[0].ring; }) : null,
          onDisk('wind') ? part(WINDS, () => NX.get('ground/wind').catch(e => { if (e.status === 404) return null; throw e; }), v => { got.wind = v || null; }) : null,
        ]);
      }),
      part(PLACE, () => NX.get('wall').catch(e => { if (e.status === 409) return null; throw e; }), v => { got.wall = v; }),
      part('the yearly pictures', 'earth', v => { got.earth = v; }),
    ].concat(withKey ? [
      together() ? part('its sensors', 'stats', v => { got.stats = v; }) : null,
      together() ? part('its covered cells', 'place/cells', v => { got.covered = v; }) : null,
      part('the plan', `place/geojson?kinds=${KINDS}`, v => { got.plan = v; }),
      part('its own cell', 'geo/grid?bbox=0,0,0.001,0.001&res=8', v => { got.node = v.node.slice(1); }),
      part('the rings', 'geo/rings?km=1,10', v => { for (const r of v.rings) got.rings[r.km] = r.ring; }),
      part('the questions', 'questions', v => { got.questions = v.questions; }),
      part('the notes', marks, hold),
    ] : [])).finally(() => { if (loading === mine) loading = null; });
    return mine;
  }

  /* ---- where the node's figures lie on the ground. The node sends the corners of its own cell and each cell's outline
     in metres from that cell's middle, and this places them. It is for drawing only. ---- */
  /* the cells the node shows to anybody: its own and the six around it */
  const around = () => (((got.wall || {}).scales || [])[0] || {}).cells || [];
  const middle = () => {
    const pairs = got.node ? [] : ((around().find(c => c.own) || {}).ring || []);
    if (got.node) for (let i = 0; i + 1 < got.node.length; i += 2) pairs.push([got.node[i + 1], got.node[i]]);
    if (!pairs.length) return null;
    const n = pairs.length - (String(pairs[0]) === String(pairs[pairs.length - 1]) ? 1 : 0);
    let lon = 0, lat = 0;
    for (const [x, y] of pairs.slice(0, n)) { lon += x / n; lat += y / n; }
    return { lon, lat, ring: pairs.concat([pairs[0]]) };
  };
  const cells = () => {
    const at = middle();
    if (!at) return NOTHING;
    const east = 111320 * Math.cos(at.lat * Math.PI / 180);
    return collection(cellList().map(c => feature({ type: 'Polygon', coordinates: [c.outline.map(([x, y]) => [at.lon + x / east, at.lat + y / 111320])] }, { n: c.n })));
  };
  const nodeCell = () => (middle() ? collection([feature({ type: 'LineString', coordinates: middle().ring })]) : NOTHING);
  const ringLine = ring => (ring ? collection([feature({ type: 'LineString', coordinates: ring.map(([lat, lon]) => [lon, lat]) })]) : NOTHING);
  const boundsOf = pairs => {
    let w = Infinity, s = Infinity, e = -Infinity, n = -Infinity;
    for (const [x, y] of pairs) { w = x < w ? x : w; e = x > e ? x : e; s = y < s ? y : s; n = y > n ? y : n; }
    return [[w, s], [e, n]];
  };
  const fit = (pairs, padding = 24) => { if (map && pairs.length) map.fitBounds(boundsOf(pairs), { padding, animate: false }); };
  /* the room left by what lies over the map: the legend above, the keys on the left, the credit and the tools below. On a phone they are all under the map */
  const clear = () => {
    const box = n => drawnBy(n).getBoundingClientRect(), gl = box('gl'), pad = { top: 24, left: 24, bottom: 24, right: 24 };
    const over = n => { const b = box(n); return b.height && b.top < gl.bottom && b.bottom > gl.top && b.left < gl.right && b.right > gl.left ? b : null; };
    const legend = over('legend'), keys = over('keys');
    if (legend) pad.top += legend.bottom - gl.top;
    if (keys) pad.left += keys.right - gl.left;
    pad.bottom += Math.max(0, ...['credit', 'dock'].map(over).map(b => (b ? gl.bottom - b.top : 0)));
    return pad;
  };
  const fitRing = ring => fit((ring || []).map(([lat, lon]) => [lon, lat]));
  const fitAround = () => fit(around().flatMap(c => c.ring));
  const fitNode = () => { const at = middle(); if (map && at) map.fitBounds(boundsOf(at.ring), { padding: 60, animate: false }); };

  /* the air: the wind, and what it brings here. Directions are where the wind comes from */
  const HOUR = 3600e3, CREDIT = 'wind: Open-Meteo, CC BY 4.0', CALM = 2, WEDGE = 45, REACH = 30;
  const COMPASS = 'N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW'.split(' ');
  const known = v => typeof v === 'number' && Number.isFinite(v);
  const compass = deg => COMPASS[Math.round(deg / 22.5) % 16];
  const apart = (a, b) => Math.abs((((a - b) % 360) + 540) % 360 - 180);
  const RAD = Math.PI / 180, KM = 111.32;
  const shift = (from, to) => [(to[0] - from[0]) * KM * Math.cos(from[1] * RAD), (to[1] - from[1]) * KM];
  const far = (from, to) => Math.hypot(...shift(from, to));
  const bearing = (from, to) => (Math.atan2(...shift(from, to)) / RAD + 360) % 360;
  const placeAt = ([lon, lat], deg, km) => [lon + km * Math.sin(deg * RAD) / (KM * Math.cos(lat * RAD)), lat + km * Math.cos(deg * RAD) / KM];

  const together = () => (NX.data.layers || {}).kind === 'community';
  const reader = () => (NX.state.viewOnly ? 'visitor' : together() ? 'admin' : 'home');
  const FOOT = { home: 'What is this land like?', admin: 'What do we know here?', visitor: 'What is this land?' };

  /* a part that was asked for and has not answered */
  const due = (word, held) => !!loading && held === undefined && !state.failed.has(word) && !closed.has(word);
  const fieldNow = () => {
    const w = got.wind, at = w && w.at_node;
    if (!at || !w.times) return null;
    const off = i => Math.abs(Date.parse(w.times[i]) - Date.now());
    const hour = w.times.map((_, i) => i).filter(i => off(i) <= 1.5 * HOUR && known(at.speed_kmh[i]) && known(at.from_deg[i])).sort((a, b) => off(a) - off(b))[0];
    return hour === undefined ? null : { kmh: at.speed_kmh[hour], from: at.from_deg[hour], at: w.times[hour], hour };
  };
  const cellNow = () => {
    const h = got.wall && got.wall.hours;
    if (!h || !h.buckets) return null;
    const age = i => Date.now() - Date.parse(h.buckets[i]);
    const i = h.buckets.map((_, n) => n).reverse().find(n => age(n) <= 3 * HOUR && age(n) >= -1.5 * HOUR && known(h.wind_kmh[n]) && known(h.wind_from[n]));
    return i === undefined ? null : { kmh: h.wind_kmh[i], from: h.wind_from[i], at: h.buckets[i] };
  };
  /* undefined while it is on its way, null when there is none: the cell's hour never stands in for a field that is still coming */
  const wind = () => fieldNow() || (due(PLACE, got.wall) || due(LIST, got.meta || undefined) || (onDisk('wind') && due(WINDS, got.wind)) ? undefined : cellNow());
  const blows = w => !!w && w.kmh >= CALM;

  const fires = () => (got.wall && got.wall.fires) || null;
  const stations = w => {
    const at = got.wall && got.wall.centre;
    return at ? (got.wall.stations || []).map(s => [s.lon, s.lat]).map((place, i) => ({
      place, up: blows(w) && apart(bearing(at, place), w.from) <= WEDGE, pm: got.wall.stations[i].now,
    })).filter(s => far(at, s.place) >= 0.2) : [];
  };

  /* the node's own outdoor sensors that stopped, by the rule the node itself uses: more than 90 minutes */
  const own = () => {
    const by = new Map();
    (!NX.state.viewOnly && together() && got.stats || []).filter(r => r.local && !r.indoor).forEach(r => {
      const s = by.get(r.sensor_id) || { name: r.name || r.sensor_id, minutes: 0, place: known(r.lon) && known(r.lat) ? [r.lon, r.lat] : null };
      if (r.silent_minutes > 90) s.minutes = s.minutes ? Math.min(s.minutes, r.silent_minutes) : r.silent_minutes;
      by.set(r.sensor_id, s);
    });
    return [...by.values()];
  };
  const quiet = () => own().filter(s => s.minutes).sort((a, b) => b.minutes - a.minutes);
  const many = (n, one, more = `${one}s`) => `${num(n)} ${n === 1 ? one : more}`;
  const quietSaid = () => {
    if (!own().length) return '';
    const gone = quiet(), lost = gone.filter(s => !s.place).length;
    if (!gone.length) return 'None of its own sensors is silent.';
    const since = m => (m < 2880 ? many(Math.floor(m / 60), 'hour') : many(Math.floor(m / 1440), 'day'));
    return `${num(gone.length)} of its own sensors ${gone.length === 1 ? 'is' : 'are'} silent: ${gone.slice(0, 5).map(s => `${esc(s.name)}, for ${since(s.minutes)}`).join('; ')}${gone.length > 5 ? `; and ${num(gone.length - 5)} more` : ''}.`
      + (lost ? ` ${lost === 1 ? 'One of them has' : `${num(lost)} of them have`} no place on the map.` : '');
  };

  /* The cells it covers with no working outdoor sensor of its own in them, and how far each one's middle is from the
     nearest that works. A place with two decimals is known to about a kilometre, as wide as a cell, so it is in no cell. */
  const exact = place => !!place && place.some(v => Math.abs(v * 100 - Math.round(v * 100)) > 1e-6);
  const inRing = ([x, y], ring) => ring.reduce((inside, [ax, ay], i) => {
    const [bx, by] = ring[(i + ring.length - 1) % ring.length];
    return (ay > y) !== (by > y) && x < (bx - ax) * (y - ay) / (by - ay) + ax ? !inside : inside;
  }, false);
  const uncovered = () => {
    if (NX.state.viewOnly || !together() || !got.stats || !got.covered) return null;
    const cells = (got.covered.cells || []).filter(c => c.state !== 'open').map(c => {
      const ring = c.ring.slice(1).reduce((out, v, i, all) => (i % 2 ? out : out.concat([[all[i + 1], v]])), []);
      return { ring, home: c.state === 'home', middle: [0, 1].map(i => ring.reduce((sum, p) => sum + p[i], 0) / ring.length) };
    });
    if (!cells.length) return null;
    const works = own().filter(s => !s.minutes), placed = works.filter(s => exact(s.place)).map(s => s.place), lost = works.length - placed.length;
    const out = { of: cells.length, working: works.length, lost, cells: [], groups: [], home: cells.find(c => c.home) };
    if (lost && !placed.length) return out;
    out.cells = cells.filter(c => !placed.some(p => inRing(p, c.ring))).map(c => ({ ...c, tenths: placed.length ? Math.round(10 * Math.min(...placed.map(p => far(p, c.middle)))) : null }));
    if (placed.length) {
      out.groups = [...new Set(out.cells.map(c => c.tenths))].sort((a, b) => b - a).map(t => ({ km: t / 10, cells: out.cells.filter(c => c.tenths === t) }));
      if (out.groups.length > 1) out.groups[0].cells.forEach(c => { c.furthest = true; });
    }
    return out;
  };
  const listed = words => (words.length > 1 ? `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}` : words[0]);
  const uncoveredSaid = () => {
    const u = uncovered();
    if (!u) return '';
    const n = u.cells.length, one = u.of === 1;
    if (u.lost === u.working && u.working) return `The node does not know exactly where its ${u.working === 1 ? 'one working outdoor sensor stands' : `${num(u.working)} working outdoor sensors stand`}, so it cannot say which of its cells have none.`;
    if (!n) return one ? 'Its one cell has a working outdoor sensor.' : `Each of its ${num(u.of)} cells has a working outdoor sensor.`;
    if (!u.working) return `No outdoor sensor of its own is working, so ${one ? 'its one cell has none.' : `none of its ${num(u.of)} cells has one, and there is no distance to put them in order by.`}`;
    const out = [`${one ? 'Its one cell has' : `${num(n)} of its ${num(u.of)} cells ${n === 1 ? 'has' : 'have'}`} no working outdoor sensor${u.lost ? ' that the node can place' : ''}.`];
    let whose = u.home ? ' of the node' : '', told = 0;
    const where = g => {
      const ways = u.home ? [...new Set(g.cells.filter(c => !c.home).map(c => compass(bearing(u.home.middle, c.middle))))] : [], to = ways.length ? `to the ${listed(ways)}${whose}` : '';
      if (to) whose = '';
      return [`${num(g.km)} km`, to, g.cells.some(c => c.home) ? "the node's own cell" : ''].filter(Boolean).join(', ');
    };
    if (u.groups.length === 1) {
      const [km, ...rest] = where(u.groups[0]).split(', ');
      out.push(`${n === 1 ? 'It is' : 'Each of them is'} ${km} from one${rest.length ? `, ${rest.join(', ')}` : ''}.`);
    } else {
      const rows = [];
      for (const g of u.groups) { if (told >= 3) break; rows.push(where(g)); told += g.cells.length; }
      out.push(`Furthest from one first: ${rows.join('; ')}${n > told ? `; and ${num(n - told)} more, nearer` : ''}.`);
    }
    out.push('This looks at distance only, and at nothing else.');
    if (u.lost) out.push(u.lost === 1 ? 'One working sensor has no exact place here, so its cell may be among these.' : `${num(u.lost)} working sensors have no exact place here, so their cells may be among these.`);
    return out.join(' ');
  };

  const airSaid = () => {
    const out = [quietSaid(), uncoveredSaid()], w = wind();
    if (got.wall === null || closed.has(PLACE)) return out.filter(Boolean).map(words => `<p>${words}</p>`).join('');
    if (w === undefined) out.push('Looking for the wind.');
    else if (!w) out.push(state.failed.has(PLACE) ? '' : 'No wind for this hour.');
    else if (!blows(w)) out.push(`There is hardly any wind, ${num(Math.round(w.kmh))} km/h at ${NX.time(w.at)}.`);
    else out.push(`<b>The wind comes from the ${compass(w.from)} at ${num(Math.round(w.kmh))} km/h, ${NX.time(w.at)}.</b>`);
    const f = blows(w) && fires(), smoke = got.wall && got.wall.smoke, near = blows(w) ? stations(w) : [];
    if (f) {
      const where = known(f.km) ? `${f.n > 1 ? ', the nearest' : ','} ${num(Math.round(f.km))} km to the ${compass(f.to)}` : '';
      out.push(f.n > 0 ? `${num(f.n)} ${f.n > 1 ? 'fires upwind' : 'fire upwind'} in the last 24 hours${where}.` : 'No fire seen upwind in the last 24 hours.');
    }
    if (smoke) out.push(`Smoke is arriving from the ${compass(smoke.sector * 45)}, ${num(smoke.from)} to ${num(smoke.to)} km away.`);
    if (near.length) {
      const up = near.filter(s => s.up), pm = up.map(s => s.pm).filter(known).map(Math.round), low = Math.min(...pm), high = Math.max(...pm);
      out.push(!up.length ? `None of ${many(near.length, 'station')} is upwind.`
        : `${num(up.length)} of ${many(near.length, 'station')} upwind.${pm.length ? ` PM2.5 there is <span class="said">${num(low)}${high > low ? ` to ${num(high)}` : ''} µg/m³</span>.` : ''}`);
    }
    return out.filter(Boolean).map(words => `<p>${words}</p>`).join('') + (w ? `<p class="nx-map-wind-by">${CREDIT}</p>` : '');
  };

  const arrow = (at, from, long_) => {
    const tail = placeAt(at, from, long_ / 2), tip = placeAt(at, from + 180, long_ / 2);
    return [[tail, tip], [placeAt(tip, from - 28, long_ * 0.32), tip, placeAt(tip, from + 28, long_ * 0.32)]];
  };
  const airDrawn = () => {
    const at = got.wall && got.wall.centre, w = wind(), out = [];
    const add = (kind, type, coordinates, more = {}) => out.push(feature({ type, coordinates }, { kind, ...more }));
    if (at && got.wall.smoke) {
      const s = got.wall.smoke, turns = [-22.5, -15, -7.5, 0, 7.5, 15, 22.5].map(d => s.sector * 45 + d);
      const ring = [...turns.map(d => placeAt(at, d, s.from)), ...turns.reverse().map(d => placeAt(at, d, s.to))];
      add('smoke', 'Polygon', [[...ring, ring[0]]]);
    }
    if (at && blows(w)) {
      [-WEDGE, WEDGE].forEach(d => add('edge', 'LineString', [at, placeAt(at, w.from + d, REACH)]));
      add('now', 'MultiLineString', arrow(at, w.from, 0.6));
      const f = fires();
      if (f && known(f.km)) add('burning', 'Point', placeAt(at, f.to, f.km));
    }
    if (blows(w) && w.hour !== undefined) {
      const { lats, lons, speed_kmh: speed, from_deg: from } = got.wind, long_ = Math.abs(lats[1] - lats[0]) * KM * 0.35;
      lats.forEach((lat, i) => lons.forEach((lon, j) => {
        const kmh = ((speed[w.hour] || [])[i] || [])[j], deg = ((from[w.hour] || [])[i] || [])[j];
        if (known(kmh) && known(deg) && kmh >= 1 && long_) add('field', 'MultiLineString', arrow([lon, lat], deg, long_));
      }));
    }
    stations(w).forEach(s => add('station', 'Point', s.place, { up: s.up ? 1 : 0 }));
    quiet().filter(s => s.place).forEach(s => add('silent', 'Point', s.place));
    const bare = uncovered();
    if (bare) bare.cells.forEach(c => add('bare', 'Polygon', [[...c.ring, c.ring[0]]], { far: c.furthest ? 1 : 0 }));
    return collection(out);
  };
  const airRows = () => {
    const kinds = airDrawn().features.map(f => f.properties), has = k => kinds.some(p => p.kind === k), near = up => kinds.some(p => p.kind === 'station' && p.up === up), bare = away => kinds.some(p => p.kind === 'bare' && p.far === away);
    return [
      (has('now') || has('field')) && ['line', 'ink', 'the wind'],
      has('edge') && ['dash', 'ink', 'upwind of here'],
      has('burning') && ['target', 'ink', 'a fire upwind'],
      near(1) && ['disc', 'ink', 'a station upwind'],
      near(0) && ['speck', 'ink', near(1) ? 'another station' : 'a station'],
      has('smoke') && ['band', 'ink', 'smoke'],
      has('silent') && ['bigring', 'ink', 'a sensor that is silent'],
      (bare(0) || bare(1)) && ['bare', 'ink', bare(1) ? 'no working sensor, furthest is brightest' : 'a cell with no working sensor'],
    ];
  };
  const flat = c => (typeof c[0] === 'number' ? [c] : c.flatMap(flat));
  const fitAir = () => fit(airDrawn().features.filter(f => !['now', 'silent', 'bare'].includes(f.properties.kind)).flatMap(f => flat(f.geometry.coordinates)), clear());
  const fitBare = () => fit(((uncovered() || {}).cells || []).flatMap(c => c.ring), clear());
  /* a drawing keeps the number of its colour, and the node sends what each number looks like */
  const kept = () => { const away = new Set(parts.flatMap(p => (p.hidden ? p.hidden() : []))); return got.marks.filter(m => !away.has(m.id)); };
  const marksDrawn = () => collection(kept().map(m => feature(m.geometry, { colour: got.palette[m.colour] || css('--nx-ink'), kind: m.kind, id: m.id })));
  const handDrawn = () => collection(parts.flatMap(p => (p.hand ? p.hand() : [])));
  const measureDrawn = () => collection(points.map(p => feature({ type: 'Point', coordinates: p }))
    .concat(points.length > 1 ? [feature({ type: 'LineString', coordinates: points })] : []));
  const chosenDrawn = () => collection(cells().features.filter(f => f.properties.n === state.cell));

  /* ---- the drawing ---- */
  function sources() {
    const at = location.origin + '/ground/';
    const raster = (name, min, max) => ({ type: 'raster', tiles: [`${at}${name}/{z}/{x}/{y}.png`], tileSize: 256, minzoom: min, maxzoom: max });
    const out = {
      plan: { type: 'geojson', data: got.plan || NOTHING }, cells: { type: 'geojson', data: cells() }, chosen: { type: 'geojson', data: chosenDrawn() },
      node: { type: 'geojson', data: nodeCell() }, ring: { type: 'geojson', data: ringLine(got.rings[1]) },
      marks: { type: 'geojson', data: marksDrawn() }, measure: { type: 'geojson', data: measureDrawn() }, hand: { type: 'geojson', data: handDrawn() },
      air: { type: 'geojson', data: airDrawn() },
    };
    if (onDisk('vector')) out.v = { type: 'vector', tiles: [at + 'vector/{z}/{x}/{y}.pbf'], maxzoom: 15 };
    if (onDisk('imagery')) out.imagery = raster('imagery', 8, 15);
    if (onDisk('drone')) out.drone = raster('drone', 14, 18);
    return out;
  }
  /* every colour is read from the page's own variables, on the dark screen the map stands on */
  function layers() {
    const ink = css('--nx-ink'), mute = css('--nx-mute'), cyan = css('--nx-cyan'), amber = css('--nx-amber'), wire = css('--nx-wire-on'),
      green = css('--layer-plants'), water = css('--layer-water'), satellite = css('--satellite-only'), ground = css('--nx-ground'), raise = css('--nx-raise');
    const kind = k => ['==', ['get', 'kind'], k], among = list => ['in', ['get', 'kind'], ['literal', list]];
    const wide = (a, b) => ['interpolate', ['exponential', 1.6], ['zoom'], 12, a, 18, b];
    const fill = (id, source, paint, more = {}) => ({ id, type: 'fill', source, paint, ...more });
    const line = (id, source, color, width, more = {}, dash = null) => ({ id, type: 'line', source, paint: { 'line-color': color, 'line-width': width, ...(dash ? { 'line-dasharray': dash } : {}) }, ...more });
    const dot = (id, source, paint, filter) => ({ id, type: 'circle', source, filter, paint });
    const from = (layer, filter, more = {}) => ({ 'source-layer': layer, ...(filter ? { filter } : {}), ...more });
    const shape = type => ['==', ['geometry-type'], type];
    const out = [{ id: 'under', type: 'background', paint: { 'background-color': ground } }];
    if (onDisk('vector')) out.push(
      fill('v-earth', 'v', { 'fill-color': raise }, from('earth')),
      fill('v-green', 'v', { 'fill-color': green, 'fill-opacity': .3 }, from('landuse', among(GREEN))),
      fill('v-water', 'v', { 'fill-color': water }, from('water', shape('Polygon'))),
      line('v-stream', 'v', water, 1, from('water', shape('LineString'))),
      line('v-path', 'v', wire, 1, from('roads', among(['path', 'other']), { minzoom: 14 }), [2, 1.5]),
      line('v-road', 'v', mute, wide(.8, 9), from('roads', among(['minor_road', 'major_road', 'highway']))),
      fill('v-bldg', 'v', { 'fill-color': ink }, from('buildings', null, { minzoom: 13 })));
    if (onDisk('imagery')) out.push({ id: 'imagery', type: 'raster', source: 'imagery', paint: { 'raster-fade-duration': 0 } });
    if (onDisk('drone')) out.push({ id: 'drone', type: 'raster', source: 'drone', paint: { 'raster-fade-duration': 0 } });
    out.push(
      fill('plan-green', 'plan', { 'fill-color': green, 'fill-opacity': .3, 'fill-outline-color': green }, { filter: kind(PLANTED) }),
      line('plan-road', 'plan', mute, wide(.8, 9), { filter: kind(STREET) }),
      fill('plan-bldg', 'plan', { 'fill-color': ink }, { filter: kind(BUILT) }),
      fill('plan-sat', 'plan', { 'fill-color': satellite }, { filter: kind(SEEN) })   /* the satellite layer's own colour */,
      line('sat-road', 'plan', ink, .8, { filter: kind(STREET) }),
      fill('cells-fill', 'cells', { 'fill-color': ink, 'fill-opacity': 0 }),
      line('cells-line', 'cells', wire, .8),
      line('ring', 'ring', ink, 1, {}, [1, 3]),
      line('node', 'node', cyan, 2),
      line('chosen', 'chosen', amber, 2.5),
      fill('air-bare', 'air', { 'fill-color': ink, 'fill-opacity': ['case', ['==', ['get', 'far'], 1], 0.34, 0.14] }, { filter: kind('bare') }),
      line('air-bare-edge', 'air', ink, ['case', ['==', ['get', 'far'], 1], 2.5, 1], { filter: kind('bare') }),
      fill('air-smoke', 'air', { 'fill-color': ink, 'fill-opacity': 0.12 }, { filter: kind('smoke') }),
      line('air-smoke-edge', 'air', ink, 1, { filter: kind('smoke') }, [2, 2]),
      line('air-field', 'air', ink, 1.2, { filter: kind('field') }),
      line('air-edge', 'air', ink, 1.5, { filter: kind('edge') }, [4, 3]),
      line('air-now-under', 'air', ground, 8, { filter: kind('now') }),
      line('air-now', 'air', ink, 3, { filter: kind('now') }),
      dot('air-station', 'air', { 'circle-radius': 4.5, 'circle-color': ['case', ['==', ['get', 'up'], 1], ink, ground], 'circle-stroke-color': ink, 'circle-stroke-width': 1.5 }, kind('station')),
      dot('air-fire-ring', 'air', { 'circle-radius': 9, 'circle-opacity': 0, 'circle-stroke-color': ink, 'circle-stroke-width': 2 }, kind('burning')),
      dot('air-fire', 'air', { 'circle-radius': 4, 'circle-color': ink }, kind('burning')),
      dot('air-silent', 'air', { 'circle-radius': 10, 'circle-opacity': 0, 'circle-stroke-color': ink, 'circle-stroke-width': 2.5 }, kind('silent')),
      dot('poi', 'plan', { 'circle-radius': 3.5, 'circle-color': ground, 'circle-stroke-color': cyan, 'circle-stroke-width': 1.5 }, kind(NAMED)),
      fill('mark-area', 'marks', { 'fill-color': ['get', 'colour'], 'fill-opacity': .25 }, { filter: shape('Polygon') }),
      line('mark-line', 'marks', ['get', 'colour'], 2.5, { filter: ['!=', ['geometry-type'], 'Point'] }),
      dot('mark-point', 'marks', { 'circle-radius': 5, 'circle-color': ['get', 'colour'], 'circle-stroke-color': ink, 'circle-stroke-width': 1.5 }, shape('Point')),
      line('measure', 'measure', amber, 2, { filter: shape('LineString') }, [2, 1]),
      dot('measure-at', 'measure', { 'circle-radius': 4, 'circle-color': amber }, shape('Point')),
      fill('hand-area', 'hand', { 'fill-color': amber, 'fill-opacity': .2 }, { filter: shape('Polygon') }),
      line('hand-line', 'hand', amber, 2.5, { filter: ['!=', ['geometry-type'], 'Point'] }),
      dot('hand-point', 'hand', { 'circle-radius': ['case', ['get', 'held'], 8, 5], 'circle-color': ['case', ['get', 'held'], amber, ground],
        'circle-stroke-color': amber, 'circle-stroke-width': 2 }, shape('Point')));
    if (onDisk('vector') && onDisk('glyphs')) {
      const words = (id, layer, size, more = {}, layout = {}) => ({ id, type: 'symbol', source: 'v', ...from(layer, ['has', 'name'], more),
        layout: { 'text-field': ['get', 'name'], 'text-font': ['Noto Sans Regular'], 'text-size': size, ...layout },
        paint: { 'text-color': ink, 'text-halo-color': ground, 'text-halo-width': 1.4 } });
      out.push(words('v-road-label', 'roads', 11, { minzoom: 14.5 }, { 'symbol-placement': 'line' }),
        words('v-poi-label', 'pois', 10.5, { minzoom: 16 }), words('v-place-label', 'places', 12));
    }
    return out;
  }
  const OWNS = {
    plan: ['plan-green', 'plan-road', 'plan-bldg', 'plan-sat'], satellite: ['imagery', 'sat-road'], drone: ['drone'],
    streets: ['v-earth', 'v-green', 'v-water', 'v-stream', 'v-path', 'v-road', 'v-bldg', 'v-road-label', 'v-poi-label', 'v-place-label'],
  };
  /* which of the drawing's parts a layer's shape is, and whether the node holds anything to draw it with. The satellite
     picture is a base, so switching it on puts it underneath. */
  const DRAWN = { buildings: ['plan-bldg', 'plan-sat', 'v-bldg'], green: ['plan-green', 'v-green'], roads: ['plan-road', 'sat-road', 'v-road', 'v-path'] };
  const HOLDS = {
    buildings: () => planHas(BUILT) || planHas(SEEN) || onDisk('vector'), green: () => planHas(PLANTED) || onDisk('vector'),
    roads: () => planHas(STREET) || onDisk('vector'), picture: () => holds('satellite'),
  };
  const shapeOf = layer => (layer.drawing || {}).shape;
  const drawn = layer => !!(HOLDS[shapeOf(layer)] || (() => false))();
  const switchedOn = layer => (shapeOf(layer) === 'picture' ? state.base === 'satellite' || !!state.seam : !state.off.has(shapeOf(layer)));
  function show() {
    if (!ready) return;
    const on = state.seam ? under() : state.base, off = new Set([...state.off].flatMap(shape => DRAWN[shape] || []));
    for (const [base, ids] of Object.entries(OWNS)) {
      for (const id of ids) if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', base === on && !off.has(id) ? 'visible' : 'none');
    }
  }
  /* What the node fetched after the map was opened is put on it, each layer under the one it belongs under. */
  const words = () => location.origin + '/ground/glyphs/{fontstack}/{range}.pbf';
  function arrived() {
    const named = onDisk('vector') && onDisk('glyphs') && !map.getLayer('v-place-label');
    if (!named && ![['vector', 'v'], ['imagery', 'imagery'], ['drone', 'drone']].some(([disk, name]) => onDisk(disk) && !map.getSource(name))) return;
    const all = sources(), list = layers();
    if (named && map.setGlyphs) map.setGlyphs(words());
    for (const name of Object.keys(all)) if (!map.getSource(name)) map.addSource(name, all[name]);
    list.forEach((l, i) => {
      if (map.getLayer(l.id)) return;
      const over = list.slice(i + 1).find(o => map.getLayer(o.id));
      map.addLayer(l, over && over.id);
    });
  }
  function redraw() {
    if (!ready) return;
    arrived();
    const put = (name, data) => { for (const m of [map, over]) { const s = m && m.getSource(name); if (s) s.setData(data); } };
    put('cells', cells()); put('chosen', chosenDrawn()); put('node', nodeCell()); put('ring', ringLine(got.rings[1]));
    put('marks', marksDrawn()); put('measure', measureDrawn()); put('hand', handDrawn()); put('air', airDrawn()); put('plan', got.plan || NOTHING);
    show();
  }

  /* The first view is the kilometre around the node. A reader who has moved the map is left where they are. */
  function frameIt() {
    if (!ready || framed || moved || !(got.rings[1] || (NX.state.viewOnly && around().length))) return;
    framed = true;
    if (got.rings[1]) fitRing(got.rings[1]); else fitAround();
  }
  /* MapLibre is this node's own copy, asked for when the tab is first opened. */
  function library() {
    if (globalThis.maplibregl) return Promise.resolve(true);
    const sheet = { href: 'static/maplibre-gl.css' }, script = { src: 'static/maplibre-gl.js' };
    const add = (tag, at) => new Promise((yes, no) => { const el = Object.assign(document.createElement(tag), at); el.onload = yes; el.onerror = no; document.head.appendChild(el); });
    return Promise.all([add('link', { rel: 'stylesheet', ...sheet }), add('script', script)]).then(() => true, () => false);
  }
  function options(into, held) {
    const at = middle(), glyphs = onDisk('glyphs') ? { glyphs: words() } : {};
    return {
      container: drawnBy(into), style: { version: 8, ...glyphs, sources: held, layers: layers().filter(l => !l.source || held[l.source]) },
      center: [at.lon, at.lat], zoom: 14, minZoom: 5, maxZoom: 18.5, dragRotate: false, pitchWithRotate: false, touchPitch: false, maxPitch: 0,
      attributionControl: false, fadeDuration: 0, canvasContextAttributes: { preserveDrawingBuffer: true },
      transformRequest: url => (url.startsWith(location.origin + '/ground/') ? { url, headers: NX.auth() } : url.startsWith(location.origin) || url.startsWith('blob:') ? { url } : { url: 'data:,' }),
    };
  }
  function openMap() {
    if (opening || map || !middle() || !bases().length) return opening || Promise.resolve();
    opening = start().finally(() => { opening = null; render(); });
    return opening;
  }
  async function start() {
    state.shut = '';
    if (!await library()) { state.shut = 'The map could not be opened just now.'; return; }
    if (map || !middle() || !bases().length) return;     /* put away while it was on its way */
    try { map = new maplibregl.Map(options('gl', sources())); }
    catch (e) { console.error(e); state.shut = 'This browser cannot draw the map.'; return; }
    map.touchZoomRotate.disableRotation();
    map.on('sourcedata', e => { if (!planUp && e.sourceId === 'plan' && e.isSourceLoaded) { planUp = true; render(); } });     /* the pictures under it can take longer */
    map.on('load', () => { ready = planUp = true; render(); redraw(); frameIt(); scale(); });
    map.on('movestart', e => { if (e && e.originalEvent) moved = true; });
    map.on('click', press);
    map.on('moveend', () => { clearTimeout(scaleWait); scaleWait = setTimeout(scale, 400); });
    map.on('move', () => { if (over) over.jumpTo({ center: map.getCenter(), zoom: map.getZoom() }); });
  }
  /* The satellite to the right of a line, over the plan or the streets. */
  function seam(at) {
    state.seam = at;
    if (!at && over) { over.remove(); over = null; }
    if (at && !over && map) {
      const all = sources(), held = { imagery: all.imagery, cells: all.cells, node: all.node };
      drawnBy('over').hidden = false;                 /* a map takes its size from its box when it is made */
      over = new maplibregl.Map({ ...options('over', held), center: map.getCenter(), zoom: map.getZoom(), interactive: false });
    }
    const frame = drawnBy('frame');
    if (at && frame.style) frame.style.setProperty('--nx-seam', at / 100);
    show();
  }
  /* The bar at the foot says what its own length is on the ground, as the node measures it. */
  const within = at => (at.wrap ? at.wrap() : at);     /* the node takes a longitude between -180 and 180 */
  async function scale() {
    if (!ready) return;
    if (NX.state.viewOnly) { asks.scale++; set('scale', ''); return; }      /* the node measures for whoever has its key */
    const mine = ++asks.scale, h = drawnBy('gl').clientHeight || 400;
    const a = within(map.unproject([16, h - 24])), b = within(map.unproject([112, h - 24]));
    try {
      const said = await NX.get(`geo/measure?path=${a.lng.toFixed(6)},${a.lat.toFixed(6)};${b.lng.toFixed(6)},${b.lat.toFixed(6)}`);
      if (mine === asks.scale) set('scale', `<span></span>${esc(long(said.total_m))}`);
    } catch (e) { if (mine === asks.scale) set('scale', ''); }
  }
  const MOST = 200;                         /* points the node takes in one path */
  async function measure() {
    const mine = ++asks.path;
    let said;
    measured = null;
    redraw(); render();
    if (points.length < 2) return;
    try { said = await NX.get(`geo/measure?path=${points.map(p => `${p[0].toFixed(6)},${p[1].toFixed(6)}`).join(';')}`); }
    catch (e) { said = { failed: true }; }
    if (mine === asks.path) { measured = said; render(); }
  }
  const lay = at => { if (points.length < MOST) { points.push(at); measure(); } };
  const lift = () => { asks.path++; points.length = 0; measured = null; redraw(); };
  const address = () => (state.cell ? `map/cell/${state.size}/${state.cell}` : 'map');
  function choose(size, n) {
    state.size = size; state.cell = n; state.panel = true; state.pane = 'read';
    NX.go(address());
  }
  function press(e) {
    if (NX.state.viewOnly) return;
    const here = within(e.lngLat), at = [here.lng, here.lat];
    if (parts.some(p => p.press && p.press(at, e))) { redraw(); render(); return; }
    if (state.tool === 'measure') { lay(at); return; }
    const hit = map.queryRenderedFeatures(e.point, { layers: ['cells-fill'] })[0];
    if (hit) choose(state.size, hit.properties.n);
  }

  /* ---- the words around the drawing ---- */
  const note = () => {
    const km = got.km[state.size], out = [];
    if (km && km.edge_m) out.push(`${num(Math.round(km.edge_m))} m cells`);
    if (km && km.map_at) out.push(`read from the plan of ${date(km.map_at)}`);
    return out.join(' · ');
  };
  function missing() {
    const how = (got.meta || {}).fetch || {};
    const line = (what, command, it) => `<p class="nx-small">No ${what} on this node. Whoever runs it fetches ${it} with <code>${esc(command)}</code>.</p>`;
    const out = [];
    if (!NX.state.viewOnly && got.plan && !planHeld()) out.push(line('plan', 'planetai run place refresh', 'one'));
    if (!NX.state.viewOnly && got.meta) {
      for (const [base, disk, words] of [['streets', 'vector', 'street map'], ['satellite', 'imagery', 'satellite picture'], ['drone', 'drone', 'drone picture']]) {
        if (!holds(base) && how[disk]) out.push(line(words, how[disk], 'one'));
      }
    }
    if (state.failed.size) out.push(`<p class="nx-small" role="status">The node did not send ${esc([...new Set(state.failed.values())].join(', '))} just now.${ready ? ' What is drawn is what it sent before.' : ''}</p>`);
    if (state.shut) out.push(`<p class="nx-small" role="alert">${esc(state.shut)}</p>${key('reopen', '', 'Try again', null)}`);
    return out.join('');
  }
  function credit() {
    const m = meta(), at = () => (got.km[state.size] || {}).map_at;
    if (state.year && picture) return (((got.earth || {}).imagery || {}).credit || [''])[0];
    const by = {
      plan: () => `© OpenStreetMap contributors${at() ? `, plan of ${date(at())}` : ''}${planHas(SEEN) ? ' · Google Open Buildings V3 (CC BY 4.0)' : ''}`,
      streets: () => { const s = m.vector || {}; return `${s.attribution || ''}${s.fetched ? `, fetched ${date(s.fetched)}` : ''}`; },
      satellite: () => { const s = m.imagery || {}; return `${s.attribution || ''}${s.from ? `, ${date(s.from)} to ${date(s.to)}` : ''}${s.metres_per_pixel ? ` · ${num(s.metres_per_pixel)} m a pixel` : ''}`; },
      drone: () => ((m.drone || {}).mosaics || []).map(d => `${d.provider}, ${d.title}, ${date(d.date)}`).join(' · '),
    };
    const base = state.seam ? `${by[under()]()} | ${by.satellite()}` : state.base ? by[state.base]() : '';
    return [base, wind() && CREDIT].filter(Boolean).join(' · ');
  }
  const group = (label, inside, mark) => (inside ? `<div class="nx-map-group"${mark ? ` data-group="${mark}"` : ''} role="group" aria-label="${label}"><p class="nx-kick">${label}</p><div>${inside}</div></div>` : '');
  const hidden = (sign, words) => `<span aria-hidden="true">${sign}</span><span class="nx-map-hid">${words}</span>`;
  function keys() {
    const years = state.base === 'satellite' ? (((got.earth || {}).imagery || {}).sentinel || []) : [];
    const sizes = SIZES.filter(s => (got.km[s] || {}).edge_m);
    const wide = got.rings.wide ? (meta().wide || {}).name : '', third = wide ? ' nx-map-third' : '';
    return [
      group('Move the map', key('zoom', '1', hidden('+', 'closer'), null) + key('zoom', '-1', hidden('−', 'further'), null)
        + key('ring', 'node', 'back to the node', null, ' nx-map-wide') + (blows(wind()) ? key('ring', 'wind', 'the wind', null, ' nx-map-wide') : '') + ((uncovered() || { cells: [] }).cells.length ? key('ring', 'bare', 'cells with no working sensor', null, ' nx-map-wide') : '') + (NX.state.viewOnly && around().length ? key('ring', 'around', 'around it', null, ' nx-map-wide') : '') + (got.rings[1] ? key('ring', '1', '1 km', null, third) : '') + (got.rings[10] ? key('ring', '10', '10 km', null, third) : '') + (wide ? key('ring', 'wide', esc(wide), null, third) : ''), 'move'),
      group('Underneath', bases().map(([b, words]) => key('base', b, words, state.base === b && !state.seam)).join('')
        + (under() && holds('satellite') ? key('seam', '', 'split view', !!state.seam, ' nx-map-wide') : '')),
      group('The satellite, by year', years.length ? key('year', '', 'last 12 months', !state.year, ' nx-map-wide') + years.map(y => key('year', String(y), esc(y), state.year === String(y), years.length > 4 ? ' nx-map-third' : '')).join('') : ''),
      group('Cell size', sizes.length > 1 ? sizes.map(s => key('size', s, `${num(Math.round(got.km[s].edge_m))} m`, state.size === s)).join('') : ''),
    ].join('');
  }
  function legend() {
    const plan = state.base === 'plan' || state.seam, built = plan && !state.off.has('buildings');
    const rows = [
      built && planHas(BUILT) && ['square', 'ink', 'building on the map'], built && planHas(SEEN) && ['square', 'satellite', 'only the satellite sees it'],
      plan && !state.off.has(PLANTED) && planHas(PLANTED) && ['hex', 'plants', 'green ground'], planHas(NAMED) && ['ring', 'home', 'place with a name on the map'],
      middle() && ['hexline', 'home', "the node's cell"], state.cell && ['hexline', 'hand', 'the cell in hand'],
      got.rings[1] && ['dots', 'ink', '1 km from the node'], kept().length && ['ring', 'ink', "notes, each in the colour its map gave it"],
      points.length && ['dash', 'hand', 'what you are measuring'],
      ...airRows(),
    ];
    return state.year ? '' : rows.filter(Boolean).map(([shape, hue, words]) => `<li><i data-shape="${shape}" data-hue="${hue}"></i>${words}</li>`).join('');
  }

  /* ---- the panel: the cell in hand, what was measured and the node's questions ---- */
  const figure = (label, value, unit = '') => `<div><dt>${label}</dt><dd><b>${esc(value)}</b>${unit ? ` <small>${unit}</small>` : ''}</dd></div>`;
  function card() {
    const km = got.km[state.size], list = cellList(), c = chosen();
    if (!km) return '';
    if (km.map_at === null) return '<p class="nx-small">This node has no map of the place yet. Whoever runs it fetches one with: <code>planetai run place refresh</code></p>';
    if (!list.length) return '';
    const steps = `<div class="nx-map-steps">${key('step', '-1', 'the cell before', null)}${key('step', '1', 'the next cell', null)}</div>`;
    if (!c) return `<p class="nx-small">Press a cell on the map to read it, or step through them here. ${num(list.length)} cells, ${num(km.edge_m)} m a side.</p>${steps}`;
    const names = c.names || [], less = c.less || {};
    const others = [less.roof != null && `${num(less.roof)} of the other cells have less under a roof.`, less.green != null && `${num(less.green)} have less green.`].filter(Boolean).join(' ');
    const why = c.held === false ? 'The map was not fetched for all of this cell, so it has no rank.' : c.inside != null && c.inside < 100 && !c.less ? 'Mostly outside the kilometre, so it has no rank.' : '';
    return `<p class="nx-kick">The cell in hand</p><h2>Cell ${num(c.n)}</h2><p class="nx-small">${esc(say(c.kind))} · ${num(km.edge_m)} m a side</p>`
      + `<dl class="nx-map-figures">${figure('buildings on the map', num(c.map))}${km.satellite_at && c.only_satellite != null ? figure('more only the satellite counts', num(c.only_satellite)) : ''}`
      + `${figure('road', num(c.road_m), 'm')}${figure('path', num(c.path_m), 'm')}${figure('places the map names', num(names.length))}</dl>`
      + (names.length ? `<p class="nx-small">${names.map(x => esc(x.name)).join(', ')}</p>` : '')
      + (c.share ? `<ul class="nx-map-shares">${Object.entries(SHARES).filter(([k]) => c.share[k] != null).map(([k, words]) => `<li><b>${num(c.share[k])} %</b> ${words}</li>`).join('')}</ul>` : '')
      + (others ? `<p class="nx-small">${others}</p>` : '') + (why ? `<p class="nx-small">${why}</p>` : '') + steps;
  }
  function measuring() {
    if (state.tool !== 'measure') return '';
    const said = !points.length ? 'Press the map where you start.' : points.length < 2 ? 'Press where you want to measure to.'
      : !measured ? '<nx-pile data-v="key"></nx-pile>Asking the node.' : measured.failed ? 'The node did not measure it. Press once more.' : '';
    return `<div class="nx-map-measure"><p class="nx-kick">Measure</p>${said ? `<p class="nx-small">${said}</p>` : `<p class="nx-map-total">${esc(long(measured.total_m))}</p>`}`
      + (points.length >= MOST ? `<p class="nx-small">That is the ${num(MOST)} points one path can have. Start again for another.</p>` : '')
      + (points.length ? key('clear', '', 'start again', null) : '') + '</div>';
  }
  /* ---- the questions, and the layers. Which layers a question reads, and how far each is held, is what the node sent. ---- */
  const layersSent = () => (NX.data.layers || {}).layers || [];
  const HELD = { live: 'held', partial: 'held in part', absent: 'not held' };
  const dated = layer => { const t = layer.time || {}; return say(t.word) || (t.at ? date(t.at) : ''); };
  /* the layers a question reads, in the order the node lists its layers */
  const readBy = q => {
    const all = layersSent(), at = k => { const i = all.findIndex(l => l.key === k); return i < 0 ? all.length : i; };
    return [...(q.reads || [])].sort((a, b) => at(a) - at(b)).map(k => all.find(l => l.key === k) || { key: k, name: k, state: 'absent' });
  };
  const nameOf = k => say((layersSent().find(l => l.key === k) || {}).name) || k;
  const marked = layer => `data-layer="${esc(layer.key)}" data-held="${HELD[layer.state] ? layer.state : 'absent'}"${layer.colour ? ` data-colour="${esc(layer.colour)}"` : ''}`;
  /* a small pile of sheets, one for each layer, the first on top */
  const pile = read => {
    const tall = 16 + Math.max(0, read.length - 1) * 7;
    return `<svg class="nx-map-pile" viewBox="0 0 38 ${tall}" width="38" height="${tall}" aria-hidden="true">`
      + `${read.map((l, i) => `<path ${marked(l)} d="M19 ${1 + i * 7}l18 7-18 7-18-7z"/>`).reverse().join('')}</svg>`;
  };
  const stands = q => (q.state === 'waits' && q.lacks ? `needs ${nameOf(q.lacks)}` : STATES[q.state] || q.state);
  function tile(q) {
    const read = readBy(q), open = state.ask === q.key;
    const spoken = `${say(q.ask)} ${stands(q)}.${read.length ? ` It reads ${read.map(l => say(l.name)).join(', ')}.` : ''}`;
    return `<li><button type="button" class="nx-map-ask" data-do="ask" data-v="${esc(q.key)}" data-state="${esc(q.state)}" aria-expanded="${open}"${open ? ' aria-controls="nx-map-answer"' : ''} aria-label="${esc(spoken)}">`
      + `<span><b>${esc(say(q.ask))}</b><small>${esc(stands(q))}</small></span>${pile(read)}</button></li>`;
  }
  function answer(q) {
    const rows = readBy(q).map(l => `<li><i ${marked(l)}></i><span><b>${esc(say(l.name))}</b><small>${[HELD[l.state] || HELD.absent, l.state === 'absent' ? '' : dated(l)].filter(Boolean).map(esc).join(' · ')}</small></span></li>`).join('');
    return `<div class="nx-map-answer" id="nx-map-answer" role="region" aria-label="Answer"><h3>${esc(say(q.ask))}</h3>`
      + `<p class="nx-small">${esc(STATES[q.state] || q.state)}${q.lacks ? `, for ${esc(nameOf(q.lacks))}` : ''}</p>`
      + `<p>${q.answer ? esc(say(q.answer)) : 'The node has no sentence for this yet.'}</p>${rows ? `<ul>${rows}</ul>` : ''}</div>`;
  }
  function questions() {
    const all = got.questions || [];
    if (!all.length) return '';
    const now = all.filter(q => q.state !== 'waits'), waiting = all.filter(q => q.state === 'waits');
    const grid = list => `<ul class="nx-map-asks">${list.map(tile).join('')}</ul>`;
    const open = all.find(q => q.key === state.ask && (q.state !== 'waits' || state.waits));
    return (now.length ? `<p class="nx-kick">Works now</p>${grid(now)}` : '')
      + (waiting.length ? `<button type="button" class="nx-tool nx-map-waits" data-do="waits" aria-expanded="${state.waits}">waits for data <b>${num(waiting.length)}</b></button>${state.waits ? grid(waiting) : ''}` : '')
      + (open ? answer(open) : '');
  }
  /* a switch for each kept map, with its colours side by side in the square */
  function keptSwitches() {
    const square = m => {
      const bands = (m.colours || []).map(c => `<span style="--h:${esc(got.palette[c] || 'var(--nx-ink)')}"></span>`).join('');
      return bands ? `<i data-held="kept">${bands}</i>` : '<i></i>';
    };
    const words = m => {
      const n = held.has(m.id) ? kept().filter(k => k.map_id === m.id).length : m.marks || 0;
      return `<span><b>${esc(m.name || `map ${m.id}`)}</b><small>${num(n)} note${n === 1 ? '' : 's'}${m.agent ? ', drawn by an agent' : m.pack ? `, drawn by the ${esc(m.pack.replace(/[-_]/g, ' '))} pack` : m.from_node ? ', from another node' : ''}</small></span>`;
    };
    return got.maps.length ? `<p class="nx-kick">Kept maps</p><ul class="nx-map-layers">${got.maps.map(m =>
      `<li><button type="button" class="nx-map-layer" data-do="kept" data-v="${esc(String(m.id))}" aria-pressed="${isOn(m)}">${square(m)}${words(m)}</button></li>`).join('')}</ul>` : '';
  }
  function layersPane() {
    const all = layersSent();
    if (!all.length) return `<p class="nx-small">The node has not sent its layers.</p>${keptSwitches()}`;
    const said = l => [dated(l), (l.licence || {}).credit].filter(Boolean).map(esc).join(' · ');
    const words = l => `<span><b>${esc(say(l.name))}</b><small>${said(l)}</small></span>`;
    const on = all.filter(drawn), not = all.filter(l => !drawn(l));
    return (on.length ? `<p class="nx-kick">On the map</p><ul class="nx-map-layers">${on.map(l => `<li><button type="button" class="nx-map-layer" data-do="layer" data-v="${esc(l.key)}" aria-pressed="${switchedOn(l)}"><i ${marked(l)}></i>${words(l)}</button></li>`).join('')}</ul>` : '')
      + keptSwitches()
      + (not.length ? `<p class="nx-kick">No drawing on this map</p><ul class="nx-map-layers">${not.map(l => `<li><div class="nx-map-layer"><i ${marked(l)}></i>${words(l)}</div></li>`).join('')}</ul>` : '');
  }
  /* without the key there are the layers, and a note somebody was still writing when the key stopped working */
  const panes = () => (NX.state.viewOnly ? Object.assign({ layers: layersPane }, ...parts.map(p => (p.unsaved ? p.unsaved() : {}))) : Object.assign({ read: () => card() + measuring() + questions(), layers: layersPane }, ...parts.map(p => p.panes || {})));
  const panel = () => {
    const all = panes(), names = Object.keys(all);
    if (!state.panel) return key('panel', '', names.join(' · '), false);
    return `<div class="nx-map-tabs">${names.map(t => key('tab', t, t, state.pane === t || names.length === 1)).join('')}<button type="button" class="nx-tool nx-map-x" data-do="panel">${hidden('×', 'close the panel')}</button></div>`
      + `<div class="nx-map-pane">${(all[state.pane] || all.read || all.layers)()}</div>`;
  };
  /* one row of tools at the foot of the map, and a line that says what to do next */
  const tool = (v, sign, words) => key('tool', v, `<span aria-hidden="true">${sign}</span><span>${words}</span>`, state.tool === v);
  function dock() {
    if (NX.state.viewOnly) return '';
    const said = parts.map(p => (p.said ? p.said() : '')).join('')
      || (state.tool === 'measure' ? 'Press the map where you start, then where you want to measure to.'
        : !got.km[state.size] && waits.has(state.size) ? 'The node is working out the cells from its map. The first time takes longer than the rest of the page.' : 'Press a cell to read it.');
    return `<p class="nx-small" role="status">${said}</p><div class="nx-map-tools" role="group" aria-label="What a press on the map does">`
      + `${tool('read', '↖', 'look')}${tool('measure', '↔', 'measure')}${parts.map(p => (p.tools ? p.tools(tool) : '')).join('')}</div>`;
  }

  function render() {
    if (!built) return;
    if (!state.picked || !holds(state.base)) state.base = (bases()[0] || [''])[0];
    if (state.base !== 'satellite' && state.year) noYear();
    if (state.seam && !(under() && holds('satellite'))) seam(0);     /* a side is gone: the seam closes, and the rest of the page is written without it */
    const open_ = NX.state.viewOnly, known = NX.state.phase !== 'loading', there = bases().length && middle(), frame = drawnBy('frame');
    const locked = open_ && known && !there && (closed.has(PLACE) || closed.has(LIST));
    const none = !locked && got.meta && (got.plan || open_) && !bases().length;
    const empty = locked ? `<p>${esc(NX.need(['token']))}</p>`
      : none ? `<p>${open_ ? 'This node has no street map or satellite picture to show yet.' : 'This node holds nothing to draw the map with yet.'}</p>`
      : got.wall !== undefined && !middle() && (open_ || !loading) ? '<p>This node has not said where it is yet, so there is no map.</p>'
      : (loading || !known) && !there ? '<div class="nx-map-wait"><nx-pile data-v="box"></nx-pile><p class="nx-small">Asking the node for its map.</p></div>' : '';
    drawnBy('meta').textContent = note();
    set('empty', empty); set('missing', locked ? '' : missing());
    const before = `${frame.hidden} ${frame.classList.contains('nx-map-shut')}`;
    frame.hidden = !!empty || !there;
    frame.classList.toggle('nx-map-big', state.full);
    frame.classList.toggle('nx-map-split', !!state.seam);
    frame.classList.toggle('nx-map-shut', !state.panel);
    if (!frame.hidden && before !== `${frame.hidden} ${frame.classList.contains('nx-map-shut')}`) resize();      /* its room has changed */
    set('opening', frame.hidden || planUp || state.shut ? '' : '<nx-pile data-v="box"></nx-pile><p class="nx-small" role="status">Drawing the map.</p>');
    set('keys', keys()); set('legend', legend()); set('panel', panel()); set('dock', dock());
    drawnBy('dock').hidden = open_;
    set('head', open_ ? '' : parts.map(p => (p.head ? p.head() : '')).join(''));
    const air = locked ? '' : airSaid();
    set('wind', air); drawnBy('wind').hidden = !air;
    set('foot', `<b>${FOOT[reader()]}</b><small>Place: what covers the ground, what is built and how it changed.</small>`);
    drawnBy('credit').textContent = credit();
    drawnBy('over').hidden = drawnBy('seam').hidden = !state.seam;
    drawnBy('seam').setAttribute('aria-valuetext', `${under() === 'plan' ? 'Plan' : 'Streets'} to the left, satellite to the right, line at ${num(state.seam)} %`);
    drawnBy('year').hidden = !state.year || !picture;
    drawnBy('fullkey').setAttribute('aria-pressed', state.full);
  }
  /* The picture before is put away first, so a year is never shown with another year's ground. */
  function noYear() {
    asks.year++;
    state.year = '';
    if (picture) { URL.revokeObjectURL(picture); picture = ''; }
    drawnBy('year').removeAttribute('src');
    drawnBy('year').setAttribute('alt', '');
  }
  function noPicture(to) { noYear(); state.failed.set('the picture', `the picture of ${to}`); render(); }
  async function year(to) {
    noYear();
    state.failed.delete('the picture');
    state.picked = true;
    state.year = to;
    render();
    if (!to) return;
    const mine = asks.year;
    try {
      const sent = await NX.get(`earth/frame.png?year=${encodeURIComponent(to)}&source=sentinel`, { as: 'picture' });
      if (mine !== asks.year) return;
      picture = URL.createObjectURL(sent.pixels);
      drawnBy('year').setAttribute('src', picture);
      drawnBy('year').setAttribute('alt', `The satellite's picture of ${to}, the ground around the node`);
      render();
    } catch (e) { if (mine === asks.year) noPicture(to); }
  }
  function step(by) {
    const list = cellList(), i = list.findIndex(c => c.n === state.cell);
    if (list.length) choose(state.size, list[i < 0 ? 0 : (i + by + list.length) % list.length].n);
  }
  const DOES = {
    reopen: openMap,
    base: v => { state.picked = true; state.base = v; noYear(); if (state.seam) seam(0); show(); },
    zoom: v => { moved = true; if (map) (v === '1' ? map.zoomIn() : map.zoomOut()); },
    ring: v => { moved = true; (v === 'node' ? fitNode() : v === 'around' ? fitAround() : v === 'wind' ? fitAir() : v === 'bare' ? fitBare() : fitRing(got.rings[v])); },
    tool: v => {
      state.tool = v;
      for (const p of parts) if (p.tool) p.tool(v);
      if (v === 'measure') { state.panel = true; state.pane = 'read'; redraw(); } else lift();
    },
    clear: lift,
    size: v => { state.size = v; if (state.cell) { state.cell = 0; NX.go('map'); } redraw(); },
    step: v => step(Number(v)),
    seam: () => { state.picked = true; if (state.seam) seam(0); else { state.base = under(); noYear(); seam(50); drawnBy('seam').value = '50'; } },
    year: v => year(v || ''),
    panel: () => { state.panel = !state.panel; },
    tab: v => { state.pane = v; },
    ask: v => { state.ask = state.ask === v ? '' : v; },
    waits: () => { state.waits = !state.waits; },
    layer: v => {
      const layer = layersSent().find(l => l.key === v), shape = layer && shapeOf(layer);
      if (shape === 'picture') {
        const to = switchedOn(layer) ? under() : 'satellite';
        if (to) DOES.base(to);
      } else if (shape) { state.off[state.off.has(shape) ? 'delete' : 'add'](shape); show(); }
    },
    kept: v => { const m = got.maps.find(k => String(k.id) === v); if (m) turn(m, !isOn(m)); },
    full: () => NX.go(state.full ? address() : 'map/full'),
  };
  const action = name => DOES[name] || (parts.find(p => p.does && p.does[name]) || { does: {} }).does[name];
  const resize = () => { for (const m of [map, over]) if (m) m.resize(); };
  function pressed(ev) {
    const t = ev.target.closest && ev.target.closest('[data-do]');
    const does = t && action(t.dataset.do);
    if (!does) return;
    does(t.dataset.v);
    render();
    resize();
  }
  const centre = () => { const c = within(map.getCenter()); return [c.lng, c.lat]; };
  /* Escape goes back one step: the drawing, the tool, the panel, the full screen. Enter puts a point in the middle of the map. */
  const windowOpen = on => !!(on.closest && on.closest('dialog')) || ['nx-words', 'nx-ask'].some(id => (document.getElementById(id) || {}).open);
  function typed(ev) {
    if (!section || section.hidden || windowOpen(ev.target || {})) return;     /* a window over the map has the keys */
    const on = ev.target || {}, field = /^(INPUT|TEXTAREA|SELECT)$/.test(on.tagName || ''), press_ = /^(BUTTON|A)$/.test(on.tagName || '');
    const took = () => { if (ev.preventDefault) ev.preventDefault(); if (ev.stopPropagation) ev.stopPropagation(); redraw(); render(); };
    if (ev.key === 'Escape') {
      if (parts.some(p => p.escape && p.escape(field))) return took();
      if (state.tool !== 'read') { DOES.tool('read'); return took(); }
      if (state.panel) { state.panel = false; took(); resize(); return; }
      if (state.full) NX.go(address());
      return;
    }
    if (field || NX.state.viewOnly) return;
    if (parts.some(p => p.typed && p.typed(ev))) return took();
    if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
    const to = { v: 'read', m: 'measure' }[ev.key];
    if (to) { DOES.tool(to); return took(); }
    if (ev.key === 'Enter' && !press_ && map && state.tool !== 'read') {
      const at = centre();
      if (!parts.some(p => p.press && p.press(at, null)) && state.tool === 'measure') lay(at);
      took();
    }
  }

  function build(el) {
    section = el;
    el.innerHTML = '<div class="nx-map-top"><div><p class="nx-kick" id="nx-map-kick">MAP</p><h1 id="nx-map-h" tabindex="-1">The map</h1></div>'
      + '<div id="nx-map-head" class="nx-map-head"></div><div class="nx-map-said"><p class="nx-small" id="nx-map-meta"></p><div id="nx-map-missing"></div></div></div><section class="nx-map-wind" id="nx-map-wind" aria-label="The wind and what is upwind"></section><div id="nx-map-empty"></div>'
      + '<div class="nx-map-frame nx-screen" id="nx-map-frame">'
      + '<div class="nx-map-stage"><div class="nx-map-gl" id="nx-map-gl" role="region" aria-label="The map. Drag or use the arrow keys to move it, plus and minus to zoom."></div>'
      + '<div class="nx-map-gl nx-map-over" id="nx-map-over" hidden></div><img class="nx-map-year" id="nx-map-year" alt="" hidden>'
      + '<input class="nx-map-seam" id="nx-map-seam" type="range" min="1" max="99" value="50" aria-label="The line between the plan and the satellite" hidden>'
      + '<div class="nx-map-scale" id="nx-map-scale"></div><div class="nx-map-opening" id="nx-map-opening"></div>'
      + `<button type="button" class="nx-tool nx-map-fullkey" id="nx-map-fullkey" data-do="full" aria-pressed="false">${hidden('⛶', 'full screen')}</button></div>`
      + '<div class="nx-map-dock" id="nx-map-dock"></div>'
      + '<p class="nx-map-credit" id="nx-map-credit"></p>'
      + '<div class="nx-map-keys" id="nx-map-keys"></div><ul class="nx-map-legend" id="nx-map-legend"></ul><aside class="nx-map-panel" id="nx-map-panel" aria-label="What the node says about the place"></aside></div><a class="nx-go nx-map-foot" id="nx-map-foot" href="#place"></a>';
    el.addEventListener('click', pressed);
    el.addEventListener('input', ev => {
      if (ev.target.id === 'nx-map-seam') { seam(Number(ev.target.value)); render(); return; }
      for (const p of parts) if (p.input) p.input(ev.target);
    });
    el.addEventListener('change', ev => { for (const p of parts) if (p.changed) p.changed(ev.target); });
    drawnBy('year').addEventListener('error', () => { if (picture) noPicture(state.year); });
    document.addEventListener('keydown', typed, true);   /* before the map's own arrow keys */
    built = true;
  }
  function open(el, rest) {
    if (!built) build(el);
    const [what, size, n] = rest || [];
    state.full = what === 'full';
    if (what === 'cell' && SIZES.includes(size) && Number(n) > 0) { state.size = size; state.cell = Number(n); state.panel = true; }
    else if (!what) state.cell = 0;
    putAway(); render(); redraw();
    resize();
  }
  async function draw() {
    drawnBy('kick').textContent = NX.caps(['Map', (NX.data.health || {}).city].filter(Boolean).join(' · '));
    putAway();
    const asked = read();
    render();                                        /* the empty pane says it is waiting */
    await asked;
    render(); redraw();
    await openMap();
    render();
  }

  NX.map = {
    add: part => { parts.push(part); render(); }, draw: render, redraw, address, got, since,
    reload: async () => { if (loading) await loading; await read(); redraw(); render(); },
    hold, isOn,
    /* a note is kept on this map, so it is shown. The id can be of a map made a moment ago, which the list does not have yet */
    turnOn: async id => { const m = got.maps.find(k => k.id === id) || { id }; if (!isOn(m)) await turn(m, true); },
    tool: () => state.tool, take: v => { DOES.tool(v); },
    pane: () => (state.panel ? state.pane : ''),
    show: name => { state.panel = true; state.pane = name; },
    ready: () => ready,
    centre: () => (map ? centre() : null),
    pixel: at => map.project(at), lonlat: p => { const l = within(map.unproject(p)); return [l.lng, l.lat]; },
    under: (point, layers) => (map.queryRenderedFeatures(point, { layers })[0] || {}).properties || null,
  };
  NX.door('map', { title: 'map', open, draw });
})();
