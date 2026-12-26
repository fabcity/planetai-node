/* The Wall: a screen that stays on. The sheets of the place land one after another, then the scenes the node put
   together follow, one at a time. /wall says what each scene shows. This file places it, keeps time and answers the
   keys, and works out no figure. A scene it has no drawing of its own for gets the general one. */
const NXWall = (() => {
  const { esc, say, num } = NX;
  const $ = s => document.querySelector(s);
  const TICK = 250, LAND = 1500, HOLD = 6 * LAND, SCENE = 14000, IDLE = 4000, LOST = 36e5, SWAP = 450;
  const WORDS = { live: 'live', partial: 'partial', model: 'model', cached: 'cached', example: 'made-up example', absent: 'not read' };
  const HOME = { room: 'house', yard: 'street', ring: 'around it', region: 'region' };
  const SHARED = { room: 'indoors', yard: 'outdoors', ring: 'around it', region: 'region' };

  let on = false, scenes = [], at = 0, elapsed = 0, paused = false, idle = 0, beat = 0, seen = '', version = 0;
  let good = 0, failed = false, asking = null, asked = 0, faces = new Map(), covering = [];

  /* one still picture, changed by key: for a screen that asks for less motion, and for one too old to move well */
  const old = () => !(window.CSS && CSS.supports && CSS.supports('clip-path', 'inset(50%)') && window.Path2D);
  const still = () => old() || matchMedia('(prefers-reduced-motion: reduce)').matches;
  const tall = () => innerHeight > innerWidth * 1.05;
  const layers = () => ((NX.data.layers || {}).layers) || [];
  const layerOf = key => layers().find(l => l.key === key);
  const issueOf = l => (l && (((NX.data.issues || {}).issues) || {})[l.issue]) || null;
  const community = () => (NX.data.layers || {}).kind === 'community';
  const colourOf = hue => String(hue || '').replace('--d-', '');     // the node's hue; the sheet of styles gives it a colour

  /* Before the node has sent the scenes there is still the place: its sheets. */
  const list = () => (scenes.length ? scenes : layers().length
    ? [{ k: 'sheets', hue: '--d-ground', title: { en: 'The sheets' }, figure: { value: layers().length, unit: '' }, says: { en: 'The layers of this place.' }, word: '', src: {}, layers: layers().map(l => ({ key: l.key, figure: l.figure, state: l.state, at: (l.time || {}).at })) }]
    : []);
  const now = () => list()[at] || list()[0];
  const sheetCount = s => (s.layers || []).length;
  const length = s => (s.k === 'sheets' ? sheetCount(s) * LAND + HOLD : SCENE);
  const landed = s => (still() ? sheetCount(s) : Math.min(sheetCount(s), 1 + Math.floor(elapsed / LAND)));

  /* ---- drawing ---- */
  const hex = (x, y, r, cls, extra = '') => `<path class="${cls}"${extra} d="M${[0, 1, 2, 3, 4, 5].map(i => `${(x + r * Math.sin(i * Math.PI / 3)).toFixed(1)} ${(y - r * Math.cos(i * Math.PI / 3)).toFixed(1)}`).join('L')}Z"/>`;
  const svg = (box, inside, label) => `<svg class="nx-wsvg" viewBox="${box}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${esc(label)}">${inside}</svg>`;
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

  /* the hours the node sent, as lines, with its own line across them */
  function chart(issue, label) {
    const series = issue.series || {}, top = (issue.line || {}).value, ids = ['yard', 'room'].filter(p => (series[p] || []).some(v => v != null));
    if (!ids.length) return '';
    const all = ids.flatMap(p => series[p]).filter(v => v != null).concat(top == null ? [] : [top]);
    const low = Math.min(...all) - 1, high = Math.max(...all) + 1, y = v => 380 - (v - low) / (high - low) * 340;
    const words_ = community() ? SHARED : HOME;
    let inside = '';
    ids.forEach(p => {
      const n = series[p].length, pts = series[p].map((v, i) => (v == null ? null : `${(i / Math.max(n - 1, 1) * 720).toFixed(1)} ${y(v).toFixed(1)}`)).filter(Boolean);
      inside += `<path class="nx-wline" d="M${pts.join('L')}"/>`;
      const last = series[p].filter(v => v != null).slice(-1)[0];
      inside += words(730, y(last).toFixed(0), 'nx-wlabel nx-wleft', `${num(last, issue.dp)}${issue.unit || ''} ${words_[p]}`);
    });
    if (top != null) inside += `<path class="nx-wover" d="M0 ${y(top).toFixed(1)}L720 ${y(top).toFixed(1)}"/>` + words(8, (y(top) - 10).toFixed(0), 'nx-wovert', `${num(top)}${issue.unit || ''}`);
    return svg('0 0 920 400', inside, label);
  }

  /* one sheet, from the node's own shapes. A screen with no token has a plain hexagon instead. */
  function face(l) {
    if (!l) return '';
    if (NX.state.viewOnly) return hex(0, 0, 38, 'nx-wplain');
    if (!faces.has(l.key)) faces.set(l.key, NXStack.face(l).replace(/nx-own/g, 'nx-wown'));
    return faces.get(l.key);
  }
  const SHEET = 'M0 -66.5L175 0L0 66.5L-175 0Z', SIDE = 'M-175 0L0 66.5L175 0L175 9L0 75.5L-175 9Z';
  const plate = (l, cls) => `<g class="nx-wsheet${cls}" data-colour="${esc((l || {}).colour || 'ground')}"><path class="nx-wside" d="${SIDE}"/><path class="nx-plate" d="${SHEET}"/>${face(l)}<path class="nx-edge" d="${SHEET}"/></g>`;
  const figureOf = f => (f && f.value != null ? `${num(f.value, f.dp)}${f.unit ? ` ${f.unit}` : ''}` : '');

  function pile(scene) {
    const all = scene.layers || [], n = all.length, high = tall(), k = landed(scene), dx = 90, dy = 48, step = 66;
    const spot = i => (high ? [0, i * step] : [(n - 1 - i) * dx, -(n - 1 - i) * dy]);
    const inside = all.slice(0, k).map((s, i) => {
      const l = layerOf(s.key) || { key: s.key, name: s.key }, [x, y] = spot(i), [tx, ty] = high ? [188, -2] : [118, 56];
      const name = say(l.name), figure = figureOf(s.figure), state = WORDS[s.state] || s.state || '';
      const lead = high ? `M175 0L${tx - 4} 0` : `M80 36L${tx - 4} ${ty - 6}`;
      const text = high ? `<text class="nx-wname" x="${tx}" y="${ty}"><tspan class="nx-wn">${esc(name)}</tspan><tspan x="${tx}" dy="26">${esc([figure, state].filter(Boolean).join(' '))}</tspan></text>`
        : `<text class="nx-wname" x="${tx}" y="${ty}"><tspan class="nx-wn">${esc(name)}</tspan> <tspan>${esc(figure)}</tspan> <tspan class="nx-wst">${esc(state)}</tspan></text>`;
      return `<g transform="translate(${x} ${y})" data-colour="${esc(l.colour || 'ground')}">${plate(l, i === k - 1 && k < n ? ' landing' : '')}<path class="nx-wlead" d="${lead}"/>${text}</g>`;
    }).join('');
    const box = high ? `-185 -80 ${185 + 188 + 300} ${(n - 1) * step + 170}` : `-185 ${-(n - 1) * dy - 80} ${(n - 1) * dx + 185 + 460} ${(n - 1) * dy + 170}`;
    return svg(box, inside, say(scene.says));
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

  function drawing(scene) {
    if (scene.k === 'sheets') return pile(scene);
    const first = (scene.layers || []).map(s => layerOf(s.key)).find(Boolean), issue = issueOf(first), f = scene.figure || {}, label = say(scene.says);
    const count = typeof f.value === 'number' ? Math.round(f.value) : null;
    let art = '';
    if (issue && scene.k === 'feels') art = nested(issue, label);
    else if (issue && scene.k === 'day') art = chart(issue, label);
    if (!art && count !== null && count >= 0) {
      if (f.unit === 'h' && count <= 400) art = cluster(count, count, scene.k === 'day' ? 'nx-wfill' : 'nx-wred', label);
      else if (f.unit === '%' && count <= 100) art = cluster(count, 100, 'nx-wfill', label);
      else if (issue && /g\/m/.test(f.unit) && count <= 400) {
        const top = (issue.line || {}).value;
        art = cluster(count, top > count && top <= 400 ? Math.round(top) : count, 'nx-wfill', label);
      }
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
    const big = sheets ? '' : `<p class="nx-wfig${textual ? ' text' : ''}"${long}>${esc(textual ? f.value : figure)}${f.unit === '°' || f.unit === '%' ? `<span>${esc(f.unit)}</span>` : ''}</p>`
      + `<p class="nx-wunit">${esc([f.unit === '°' || f.unit === '%' ? '' : f.unit === 'h' ? 'hours' : f.unit, say(scene.title)].filter(Boolean).join(' \u00b7 '))}</p>`;
    const dated = scene.at ? NX.day(scene.at) : '';
    const word = WORDS[scene.word] || scene.word;
    const text = `<div class="nx-wwords">${big}<p class="nx-wsay">${esc(say(scene.says))}</p>`
      + (sheets ? `<p class="nx-wunit">${esc(figure)}, each with its own day</p>` : '')
      + `<p class="nx-wsrc">${dated ? `<b>${esc(dated)}</b> ` : ''}${word ? `<span data-word="${esc(scene.word)}">${esc(word.charAt(0).toUpperCase() + word.slice(1))}</span>` : ''}</p>`
      + `<p class="nx-wsrc">${esc(say(scene.src))}</p></div>`;
    const marks = list_.map((s, i) => `<span class="${i < at ? 'done' : i === at ? 'here' : 'next'}"><svg viewBox="-10 -11 20 22" aria-hidden="true">${hex(0, 0, 9, '')}</svg></span>`).join('');
    return `<article class="nx-wscene${sheets ? ' sheets' : ''}${at % 2 ? ' flip' : ''}" data-k="${esc(scene.k)}" data-colour="${esc(colourOf(scene.hue))}">${text}<div class="nx-wart">${drawing(scene)}</div></article>`
      + ask() + `<p class="nx-wprog"><span class="nx-wtitle">${esc(say(scene.title))}</span> ${marks}</p>`;
  }

  function render() {
    if (!on) return;
    const all = list(), scene = now();
    const key = scene ? [version, at, scene.k, scene.k === 'sheets' ? landed(scene) : 0, tall(), lost(), NX.state.viewOnly].join() : `none${version}`;
    if (key === seen) return;
    seen = key;
    $('#nx-wstage').innerHTML = scene ? head() + body(scene, all) : `${head()}<p class="nx-wsay">${esc(NX.sentence())}</p>`;
  }

  /* ---- the scenes ---- */
  function took(got) {
    const k = (now() || {}).k, next = got.scenes || [], same = next.findIndex(s => s.k === k);
    scenes = next;
    if (same >= 0) at = same; else { at = Math.min(at, Math.max(list().length - 1, 0)); elapsed = 0; }
  }
  function fetchWall() {
    if (!on || asking || NX.recording()) return asking;
    asked = Date.now();
    asking = NX.get('wall').then(got => { good = Date.now(); failed = false; took(got); }, e => {
      failed = true;
      if (e.status === 401 || e.status === 403) scenes = [];
    }).finally(() => { asking = null; version++; render(); });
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
    covering = [setTimeout(() => show(to), SWAP), setTimeout(hold, 2 * SWAP + 100)];
    return null;
  }
  function tick() {
    idle += TICK;
    if (idle >= IDLE) $('#nx-wview').dataset.bar = '0';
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
  const AROUND = ['.nx-bar', '#nx-state', '#nx-foot', '.nx-note'];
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
    faces = new Map(); version++;
    if (NX.state.phase === 'refused') scenes = [];
    if (!on) return;
    if (!asking && (!good || Date.now() - asked >= 60000)) fetchWall();
    render();
  });
  NX.on('frame', () => { faces = new Map(); version++; render(); });
  NX.door('wall', { title: 'Wall', open, close, draw: render });
  return { render };
})();
