/* The pages a household made, at #p/<id>. They are kept in this browser, in the place and the shape today's page keeps
   them, so a page made on either one opens on the other. Here a page is a list of layers, each drawn with Now's own
   sheet. A box of an older page becomes the layer that holds its reading; one that none holds stays in the list. */
const NXPages = (() => {
  const { esc, say, caps } = NX;
  const $ = s => document.querySelector(s);
  const KEY = 'planetai_pages_v1', MOST = 4, PLACES = 24, NAME = 24;
  const list = v => (Array.isArray(v) ? v : []);

  /* ---- the store. What cannot be read is no pages. What is written keeps everything this page does not know. ---- */
  const raw = () => { try { return list(JSON.parse(localStorage.getItem(KEY) || '[]')); } catch (e) { return []; } };
  const save = pages => { try { localStorage.setItem(KEY, JSON.stringify(pages)); return true; } catch (e) { return false; } };
  const sound = p => !!p && typeof p.id === 'string' && Array.isArray(p.tiles);
  const tiles = p => p.tiles.filter(t => t && typeof t.key === 'string');
  const all = () => raw().filter(sound).slice(0, MOST);
  const find = id => all().find(p => p.id === id);
  const change = (id, fn) => {
    const pages = raw(), me = pages.find(p => sound(p) && p.id === id);
    if (!me) return false;
    fn(me, pages); return save(pages);
  };

  /* ---- what each box of a page is, as a layer. The node says which issue a metric is of and which pack reads it. ---- */
  const layers = () => list((NX.data.layers || {}).layers);
  const issues = () => NX.data.issues || {};
  let packs = [];     /* what each pack says it reads, asked once */
  const metricOf = t => t.key.slice(t.key.lastIndexOf('|') + 1);
  const layerOf = t => {
    const every = layers(), named = key => every.find(l => l.key === key);
    if (named(t.layer)) return named(t.layer);
    if (t.key.startsWith('layer|')) return named(metricOf(t)) || null;
    const m = metricOf(t), issue = ((issues().metrics || {})[m] || {}).issue;
    if (issue) return every.find(l => l.issue === issue) || named(issue) || null;
    const holders = [...list(issues().sections).filter(s => list(s.readouts).some(r => r.metric === m)).map(s => s.pack),
      ...packs.filter(k => list(k.metrics).includes(m)).map(k => k.id)];
    const theirs = every.filter(l => holders.includes(l.pack));
    return theirs.length === 1 ? theirs[0] : null;
  };
  const places = p => tiles(p).map(t => ({ tile: t, layer: layerOf(t) }));
  const drawnOnce = p => [...new Set(places(p).map(x => x.layer).filter(Boolean))];

  /* ---- what a person does ---- */
  const clean = name => String(name || '').trim().slice(0, NAME);
  function make(name) {
    const said = clean(name);
    if (!said || all().length >= MOST) return null;
    const id = said.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 20) + '-' + Date.now().toString(36).slice(-4);
    return save([...raw(), { id, name: said, tiles: [] }]) ? id : null;
  }
  const rename = (id, name) => { if (clean(name)) change(id, me => { me.name = clean(name); }); };
  const swap = (a, i, j) => { if (i >= 0 && j >= 0 && i < a.length && j < a.length) [a[i], a[j]] = [a[j], a[i]]; };
  /* a place is counted among those the page draws, and what it cannot read stays where it is in the store */
  const at = (me, i) => me.tiles.indexOf(tiles(me)[i]);
  const move = (id, i, by) => change(id, me => swap(me.tiles, at(me, i), at(me, i + by)));
  const shift = (id, by) => change(id, (me, pages) => { const i = pages.indexOf(me); swap(pages, i, i + by); });
  /* Today's page draws a box from a reading's own key, so a layer added here takes the reading its sheet
     shows: the issue's own kind, from a sensor behind that figure, and the newest when several are. */
  function add(id, key, rows) {
    const l = layers().find(x => x.key === key), metrics = issues().metrics || {};
    if (!l) return;
    const issue = (issues().issues || {})[l.issue] || {}, behind = list(((issue.stack || {})[issue.headline] || {}).sensors);
    const near = r => (r.metric === issue.metric ? 2 : 0) + (behind.includes(r.sensor_id) ? 1 : 0);
    const found = l.issue ? list(rows).filter(r => (metrics[r.metric] || {}).issue === l.issue)
      .sort((a, b) => near(b) - near(a) || Date.parse(b.ts) - Date.parse(a.ts))[0] : null;
    change(id, me => { if (me.tiles.length < PLACES) me.tiles.push({ key: found ? `${found.sensor_id}|${found.metric}` : `layer|${l.key}`, kind: 'value', w: 1, layer: l.key }); });
  }
  /* What was deleted is held until the person leaves, newest last. */
  const gone = [];
  function drop(id, i) {
    let tile, from;
    if (change(id, me => { from = at(me, i); if (from >= 0) [tile] = me.tiles.splice(from, 1); }) && tile) gone.push({ id, i: from, tile });
  }
  function remove(id) {
    const pages = raw(), i = pages.findIndex(p => sound(p) && p.id === id);
    if (i < 0) return;
    const [page] = pages.splice(i, 1);
    if (save(pages)) gone.push({ id, i, page });
  }
  const full = id => ((find(id) || {}).tiles || []).length >= PLACES;
  const last = id => gone.map(g => g.id).lastIndexOf(id ?? (gone[gone.length - 1] || {}).id);
  function restore(id) {
    const n = last(id);
    if (n < 0) return false;
    const g = gone[n];
    if (g.page) {
      const pages = raw();
      if (all().length >= MOST) return false;
      pages.splice(g.i, 0, g.page);
      if (!save(pages)) return false;
    } else {
      let put = false;
      const saved = change(g.id, me => { put = me.tiles.length < PLACES; if (put) me.tiles.splice(g.i, 0, g.tile); });
      if (!put || !saved) return false;
    }
    gone.splice(n, 1);
    return true;
  }

  /* ---- the page's own part ---- */
  const key = (attr, words, more = '') => `<button type="button" class="nx-tool" ${attr}${more}>${words}</button>`;
  const words = t => say(((issues().metrics || {})[metricOf(t)] || {}).label) || metricOf(t).replace(/_/g, ' ');
  const called = t => { const l = layerOf(t); return esc((l && say(l.name)) || words(t)); };
  const back = id => {
    const g = gone[last(id)];
    if (!g) return '';
    if (g.page && all().length >= MOST) return `<p class="nx-pg-back" role="status">“${esc(g.page.name)}” is deleted. ${MOST} pages is the most, so delete another one to bring it back.</p>`;
    if (!g.page && full(g.id)) return `<p class="nx-pg-back" role="status">${called(g.tile)} was taken off. ${PLACES} places is the most a page takes, so there is no room to bring it back.</p>`;
    return `<p class="nx-pg-back" role="status">${g.page ? `“${esc(g.page.name)}” is deleted.` : `${called(g.tile)} was taken off.`} ${key(g.page ? 'data-back-page' : 'data-back-place', 'bring it back')}</p>`;
  };
  const module = (head, inside) => `<section class="nx-mod nx-later"><h2 class="nx-mh"><span>${head}</span></h2><div class="nx-in">${inside}</div></section>`;
  function html(id) {
    const p = find(id);
    if (!p) return (gone[last(id)] || {}).page
      ? `<h1 tabindex="-1">Page deleted</h1>${back(id)}<p><a href="#now">Back to Now</a></p>`
      : `<h1 tabindex="-1">This page is not in this browser.</h1><p class="nx-lead">A page is kept in the browser it was made in. <a href="#now">Back to Now</a>, or make one with + in the bar.</p>`;
    const at = places(p), drawn = drawnOnce(p), pages = all(), n = pages.findIndex(x => x.id === id);
    const off = i => (i ? '' : ' disabled');
    const rows = at.map((x, i) => {
      const name = x.layer ? say(x.layer.name) : words(x.tile);
      /* A box of the other page is one reading: it is named, so that two of one layer can be told apart. */
      const reading = x.layer && !x.tile.key.startsWith('layer|') ? words(x.tile) : '';
      const note = !x.layer ? 'There is no layer here for it, so it has no sheet. It stays on the page.'
        : at.findIndex(y => y.layer === x.layer) < i ? 'Its sheet is shown above.' : '';
      const small = [reading && esc(reading), note].filter(Boolean).join(' · '), told = reading ? `${name}, ${reading}` : name;
      return `<li class="nx-pg-place"><span class="nx-pg-what"><b>${esc(name)}</b>${small ? ` <span class="nx-small">${small}</span>` : ''}</span>`
        + `<span class="nx-pg-keys">${key(`data-up="${i}"`, '↑', `${off(i > 0)} aria-label="Move ${esc(told)} up"`)}`
        + `${key(`data-down="${i}"`, '↓', `${off(i < at.length - 1)} aria-label="Move ${esc(told)} down"`)}`
        + `${key(`data-off="${i}"`, 'take off', ` aria-label="Take ${esc(told)} off this page"`)}</span></li>`;
    }).join('');
    const rest = layers().filter(l => !drawn.includes(l));
    const adder = full(id) ? `<p class="nx-small">${PLACES} places is the most a page takes.</p>`
      : rest.length ? `<form class="nx-pg-form" data-add><label for="nx-pg-layer">A layer to add</label><select id="nx-pg-layer" name="layer">`
        + rest.map(l => `<option value="${esc(l.key)}">${esc(say(l.name))}</option>`).join('')
        + '</select><button type="submit" class="nx-tool">add it</button></form>' : '';
    return `<p class="nx-kick">${caps('a page of your own · kept in this browser')}</p><h1 tabindex="-1">${esc(p.name)}</h1>${back(id)}`
      + (drawn.length ? `<div class="nx-stack nx-screen">${NXStack.sheets(drawn, '-p')}</div>`
        : `<p class="nx-lead">${at.length ? 'Nothing on this page has a layer here yet.' : 'This page is empty. Add a layer below.'}</p>`)
      + module('ON THIS PAGE', (rows ? `<ol class="nx-pg-places">${rows}</ol>` : '') + adder)
      + module('THE PAGE', `<form class="nx-pg-form" data-rename><label for="nx-pg-name">Its name</label><input id="nx-pg-name" name="name" maxlength="${NAME}" value="${esc(p.name)}" autocomplete="off"><button type="submit" class="nx-tool">keep the name</button></form>`
        + `<div class="nx-pg-keys">${pages.length > 1 ? key('data-earlier', 'earlier in the bar', off(n > 0)) + key('data-later', 'later in the bar', off(n < pages.length - 1)) : ''}${key('data-delete', 'delete this page')}</div>`);
  }

  /* ---- the pages in the bar ---- */
  let here = null, making = false;
  function nav() {
    const pages = all();
    return pages.map(p => `<a class="nx-go" href="#p/${esc(p.id)}"${p.id === here ? ' aria-current="page"' : ''}>${esc(p.name)}</a>`).join('')
      + (making ? `<form class="nx-pg-form" data-new><label for="nx-pg-new">Name the new page</label><input id="nx-pg-new" name="name" maxlength="${NAME}" autocomplete="off" required><button type="submit" class="nx-tool">make it</button>${key('data-cancel', 'cancel')}</form>`
        : pages.length < MOST ? key('data-newpage', '+', ' aria-label="Add a page of your own"') : '');
  }
  /* A name being typed stays when the bar is drawn anew, and so does the focus in it. */
  function bar() {
    const el = $('#nx-pages'), was = making && el.querySelector('#nx-pg-new'), on = was && document.activeElement === was;
    el.innerHTML = nav();
    const field = was && el.querySelector('#nx-pg-new');
    if (field) { field.value = was.value; if (on) field.focus({ preventScroll: true }); }
  }

  let shown = '', shownOf = null;   /* what stands, and the page it is of */
  function draw() {
    if (here === null) return;
    const el = $('#nx-p'), next = html(here), same = here === shownOf;
    if (same && next === shown) return;
    /* The same key or field again, when the page is drawn anew under a person's hands. */
    const was = el.contains(document.activeElement) ? document.activeElement : null;
    const held = was && { id: was.id, data: Object.entries(was.dataset || {})[0], words: was.id ? was.value : null };
    /* What a person has chosen or typed and not yet sent stays too, wherever the focus is, on the page it was typed on. */
    const unsent = !same ? [] : [...el.querySelectorAll('input[id], select[id]')].filter(f => (f.tagName === 'SELECT' ? f.selectedIndex > 0 : f.value !== f.defaultValue)).map(f => [f.id, f.value]);
    el.innerHTML = shown = next; shownOf = here;
    for (const [id, value] of unsent) {
      const f = el.querySelector('#' + id);
      if (f && (!f.options || [...f.options].some(o => o.value === value))) f.value = value;
    }
    if (!held) return;
    const again = !same ? null : held.id ? el.querySelector('#' + held.id) : held.data && el.querySelector(`[data-${held.data[0].replace(/[A-Z]/g, c => '-' + c.toLowerCase())}${held.data[1] ? `="${CSS.escape(held.data[1])}"` : ''}]`);
    if (again && !again.disabled) { if (held.words !== null) again.value = held.words; again.focus({ preventScroll: true }); }
    else { const head = el.querySelector('h1'); if (head) head.focus({ preventScroll: true }); }
  }
  const redraw = () => { draw(); bar(); };

  /* A sheet or its key opens the layer on Now, where it is opened. */
  function openOnNow(layer) {
    addEventListener('hashchange', () => NX.emit('layer', layer), { once: true });
    NX.go('#now');
  }
  function press(ev) {
    const hit = ev.target.closest('button, [data-layer]');
    if (!hit) return;
    const d = hit.dataset;
    if (d.layer !== undefined) return openOnNow(d.layer);
    if (d.up !== undefined) move(here, Number(d.up), -1);
    else if (d.down !== undefined) move(here, Number(d.down), 1);
    else if (d.off !== undefined) drop(here, Number(d.off));
    else if (d.backPage !== undefined || d.backPlace !== undefined) restore(here);
    else if (d.earlier !== undefined) shift(here, -1);
    else if (d.later !== undefined) shift(here, 1);
    else if (d.delete !== undefined) remove(here);
    else return;
    redraw();
  }
  async function submit(ev) {
    ev.preventDefault();
    const form = ev.target, id = here;
    if (form.dataset.rename !== undefined) rename(id, form.elements.name.value);
    else if (form.dataset.add !== undefined) {
      const layer = form.elements.layer.value;
      add(id, layer, NX.recording() ? [] : await NX.get('observations').catch(() => []));
    }
    redraw();
  }
  $('#nx-p').addEventListener('click', press);
  $('#nx-p').addEventListener('submit', submit);
  $('#nx-pages').addEventListener('click', ev => {
    const hit = ev.target.closest('button');
    if (!hit || hit.type === 'submit') return;
    making = hit.dataset.newpage !== undefined; bar();
    const next = $(making ? '#nx-pg-new' : '[data-newpage]');
    if (next) next.focus();
  });
  $('#nx-pages').addEventListener('submit', ev => {
    ev.preventDefault();
    const id = make(ev.target.elements.name.value);
    if (!id) return;
    making = false; NX.go('#p/' + id); bar();
  });
  $('#nx-pages').addEventListener('keydown', ev => {
    if (ev.key !== 'Escape' || !making) return;
    making = false; bar();
    const plus = $('[data-newpage]');
    if (plus) plus.focus();
  });
  /* A page made or changed in another tab. */
  addEventListener('storage', ev => { if (ev.key === KEY) redraw(); });
  NX.on('sheets', draw);
  NX.door('p', {
    get title() { return (find(here) || {}).name || 'a page'; },
    open(el, rest) {
      here = rest[0] || ''; bar();
      if (!packs.length && !NX.recording()) NX.get('packs').then(said => { packs = list(said); redraw(); }).catch(() => {});
    },
    close() { here = null; shown = ''; bar(); },
    draw,
  });
  bar();

  return { all, places, html, nav, make, rename, move, shift, add, drop, remove, restore };
})();
