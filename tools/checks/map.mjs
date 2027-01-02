/* The Map against what the node answered: a key for each base it holds and none for the others, the credit of the
   base on screen, a cell's figures, a measured length, the seam, the addresses, and a map that moves. How fast it moves is map-speed.mjs. */

export const alone = true;   /* the map wants the graphics card, so nothing else is drawn beside it */

/* read in the page, so what is compared is what a person would see */
export const held = async () => {
  const get = async path => (await fetch(path, { headers: NX.auth() })).json();
  const [ground, plan, km, notes, wall] = await Promise.all([get('ground/meta'), get('place/geojson?kinds=building,green,road,poi,sat'),
    get('place/kilometre?cells=small'), get('place/maps'), get('wall')]);
  const hours = wall.hours || { buckets: [] }, late = at => (Date.now() - Date.parse(at)) / 36e5;
  const marks = [], packs = [];                                  // a map a pack drew is off until somebody turns it on
  for (const m of notes.maps) (m.pack ? packs : marks).push(...(await get(`place/maps/${encodeURIComponent(m.id)}/marks`)).marks);
  const plain = list => ({ notes: list.map(m => ({ id: m.id, map: m.map_id, colour: (notes.palette || {})[m.colour], at: m.geometry.coordinates.flat(9).slice(0, 2) })),
    colours: [...new Set(list.map(m => (notes.palette || {})[m.colour]))] });
  return { disk: ground.on_disk || {}, wind: hours.buckets.some((at, i) => late(at) < 3 && late(at) > -1 && hours.wind_from[i] != null && hours.wind_kmh[i] != null), plan: plan.features.length, buildings: plan.features.filter(f => ['building', 'sat'].includes(f.properties.kind)).length, cells: km.list, marks: marks.length, ...plain(marks),
    maps: notes.maps.map(m => ({ id: m.id, name: m.name, pack: m.pack })), packs: plain(packs) };
};

/* which of these colours no point of the map has */
const absent = colours => {
  const from = document.querySelector('#nx-map-gl canvas'), to = Object.assign(document.createElement('canvas'), { width: from.width, height: from.height }), g = to.getContext('2d');
  g.drawImage(from, 0, 0);
  const px = new Uint32Array(g.getImageData(0, 0, to.width, to.height).data.buffer), seen = new Set(px);
  return colours.filter(c => !c || !seen.has((0xff000000 | parseInt(c.slice(5, 7) + c.slice(3, 5) + c.slice(1, 3), 16)) >>> 0));
};

/* the notes on screen, each at its own first point, against the colour the node gives it */
const painted = notes => {
  const own = new Map(notes.map(n => [n.id, n.colour])), box = document.querySelector('#nx-map-gl canvas').getBoundingClientRect(), wrong = [];
  let seen = 0;
  for (const n of notes) {
    const p = NX.map.pixel(n.at);
    if (p.x < 0 || p.y < 0 || p.x > box.width || p.y > box.height) continue;
    const drawn = NX.map.under([p.x, p.y], ['mark-point', 'mark-line', 'mark-area']);
    if (!drawn) continue;
    seen += 1;
    if (drawn.colour !== own.get(drawn.id)) wrong.push(`${drawn.id} in ${drawn.colour}`);
  }
  return [seen, wrong];
};

/* how many of these notes a press at their own place finds */
const pressed = notes => {
  const ids = new Set(notes.map(n => n.id)), box = document.querySelector('#nx-map-gl canvas').getBoundingClientRect();
  return notes.filter(n => { const p = NX.map.pixel(n.at); return p.x >= 0 && p.y >= 0 && p.x <= box.width && p.y <= box.height && ids.has(NX.map.under([p.x, p.y], ['mark-point', 'mark-line', 'mark-area'])?.id); }).length;
};

/* which words over the map lie under something else, the handle of the split view included */
const covered = () => {
  const box = s => { const r = document.querySelector(s)?.getBoundingClientRect(); return r && r.width && r.height ? { x: r.left, y: r.top, X: r.right, Y: r.bottom } : null; };
  const line = document.querySelector('#nx-map-seam'), l = box('#nx-map-seam'), x = l.x + (l.X - l.x - 44) * (line.value - line.min) / (line.max - line.min);
  const boxes = { credit: box('#nx-map-credit'), 'length bar': box('#nx-map-scale'), legend: box('#nx-map-legend'), handle: { ...l, x, X: x + 44 }, panel: box('#nx-map-panel'), 'full screen key': box('#nx-map-fullkey'), keys: box('#nx-map-keys'), 'row of tools': box('#nx-map-dock') };
  const all = Object.entries(boxes).filter(([, b]) => b), said = [];
  for (const [name, a] of all.slice(0, 3)) for (const [other, b] of all) {
    if (name !== other && !said.includes(`the ${other} and the ${name} overlap`) && a.x < b.X - 1 && b.x < a.X - 1 && a.y < b.Y - 1 && b.y < a.Y - 1) said.push(`the ${name} and the ${other} overlap`);
  }
  return said;
};

export async function run(page) {
  const said = [];
  const drawn = await page.waitForFunction(() => document.querySelector('#nx-map-gl canvas') && document.querySelector('.nx-map-tools [data-v="point"]'), null, { timeout: 30000 }).then(() => true, () => false);
  if (!drawn) return ['the map never arrived'];
  await page.waitForLoadState('networkidle');
  const node = await page.evaluate(held);
  const text = sel => page.evaluate(s => (document.querySelector(s)?.textContent || '').replace(/\s+/g, ' ').trim(), sel);
  const press = sel => page.click(sel, { timeout: 15000 });

  if (await page.$('.nx-map-tabs')) said.push('the panel is open before anybody asked for it');
  await press('#nx-map-panel [data-do="panel"]');

  const bases = await page.evaluate(() => [...document.querySelectorAll('[data-do="base"]')].map(b => b.dataset.v));
  const want = [node.plan && 'plan', node.disk.vector && 'streets', node.disk.imagery && 'satellite', node.disk.drone && 'drone'].filter(Boolean);
  if (String(bases) !== String(want)) said.push(`the keys underneath are ${bases} and the node holds ${want}`);
  const missing = await text('#nx-map-missing');
  if (!node.disk.drone && !missing.includes('--only drone')) said.push(`no drone picture, and the page says "${missing}"`);

  if (node.wind) {                                               // the wind is read above the map, credited, and has a way to see it
    const air = await text('#nx-map-wind');
    if (!/The wind comes from|hardly any wind/.test(air)) said.push(`the node has a wind and above the map it says "${air}"`);
    if (!air.includes('Open-Meteo')) said.push('the wind has no credit beside it');
    if (!(await text('#nx-map-credit')).includes('Open-Meteo')) said.push('the credit under the map leaves out the wind');
    if (air.includes('The wind comes from') && !(await page.$('[data-do="ring"][data-v="wind"]'))) said.push('no key shows the wind on the map');
  }
  if (await page.evaluate(() => document.querySelector('#nx-map-foot')?.getAttribute('href')) !== '#place') said.push('the foot of the map does not lead to Place');

  const credits = { plan: ['OpenStreetMap', 'Copernicus'], satellite: ['Contains modified Copernicus Sentinel data', 'OpenStreetMap'] };
  for (const [base, [has, never]] of Object.entries(credits)) {
    if (!want.includes(base)) continue;
    await press(`[data-do="base"][data-v="${base}"]`);
    const credit = await text('#nx-map-credit');
    if (!credit.includes(has) || credit.includes(never)) said.push(`over the ${base} the credit reads "${credit}"`);
    if (!/\d{4}/.test(credit)) said.push(`over the ${base} the credit gives no date: "${credit}"`);
  }

  if (want.includes('plan')) {                                   // each note keeps the colour its map gave it
    await press('[data-do="base"][data-v="plan"]');
    let lost = node.colours;
    for (let i = 0; i < 25 && lost.length; i += 1) { await page.waitForTimeout(200); lost = await page.evaluate(absent, node.colours); }
    if (lost.length) said.push(`no note on the map has the colour ${lost.join(', ')}`);
    const [seen, wrong] = await page.evaluate(painted, node.notes);
    if (node.notes.length && !seen) said.push('no note was found where the node says it is');
    if (wrong.length) said.push(`notes drawn in another colour than their own: ${wrong.slice(0, 3).join(', ')}`);
  }

  await press('[data-do="step"][data-v="1"]');
  const card = await page.evaluate(() => ({ n: Number(document.querySelector('.nx-map-pane h2')?.textContent.replace(/\D/g, '')), dds: [...document.querySelectorAll('.nx-map-figures dd b')].map(b => b.textContent), hash: location.hash }));
  const cell = node.cells.find(c => c.n === card.n);
  if (!cell) said.push(`the panel reads cell ${card.n}, and the node sent no such cell`);
  else {
    const shown = t => Number(t.replace(/,/g, ''));
    if (shown(card.dds[0]) !== cell.map) said.push(`cell ${card.n} has ${cell.map} buildings and the panel says ${card.dds[0]}`);
    if (!card.dds.map(shown).includes(cell.road_m)) said.push(`cell ${card.n} has ${cell.road_m} m of road and the panel does not say it`);
    if (card.hash !== `#map/cell/small/${card.n}`) said.push(`cell ${card.n} stands at ${card.hash}`);
  }

  await press('[data-do="tool"][data-v="measure"]');
  await page.locator('#nx-map-gl').scrollIntoViewIfNeeded();
  const box = await page.locator('#nx-map-gl').boundingBox();
  const sent = [];
  /* the bar at the foot is measured too, along one latitude, so only the path between the two presses is kept */
  const keep = r => {
    const url = new URL(r.url()), ends = (url.searchParams.get('path') || '').split(';').map(p => p.split(',')[1]);
    if (url.pathname === '/geo/measure' && ends[0] !== ends[1]) sent.push(r.json().catch(() => null));
  };
  page.on('response', keep);
  for (const at of [[.45, .4], [.55, .6]]) await page.mouse.click(box.x + box.width * at[0], box.y + box.height * at[1]);
  const total = await page.waitForSelector('.nx-map-total', { timeout: 15000 }).then(e => e.textContent(), () => '');
  page.off('response', keep);
  const last = (await Promise.all(sent)).pop();
  const metres = /km$/.test(total) ? Number(total.replace(/[^\d.]/g, '')) * 1000 : Number(total.replace(/[^\d.]/g, ''));
  if (!total || !last || Math.abs(metres - last.total_m) > (/km$/.test(total) ? 50 : .5)) said.push(`the node measured ${last && last.total_m} m and the panel says "${total}"`);
  await press('[data-do="tool"][data-v="read"]');

  if (want.includes('satellite') && want.length > 1) {
    await press('[data-do="seam"]');
    const at = () => page.evaluate(() => getComputedStyle(document.querySelector('#nx-map-over')).clipPath);
    const drawn = await page.waitForFunction(() => { const c = document.querySelector('#nx-map-over canvas'); return c && c.width > 0 && c.getBoundingClientRect().width > 0; }, null, { timeout: 15000 }).then(() => true, () => false);
    if (!drawn) said.push('the map over the seam has no size');
    const [left, right] = await page.evaluate(() => ['#nx-map-gl', '#nx-map-over'].map(s => {
      const el = document.querySelector(s), b = el.getBoundingClientRect(), c = el.querySelector('canvas');
      return [b.left, b.top, b.width, b.height, c.width, c.height].map(Math.round).join(' ');
    }));
    if (left !== right) said.push(`the two halves of the split view are not the same map: ${left} and ${right}`);
    const size = page.viewportSize(), near = { 390: [375, 812], 1280: [1024, 768] }[size.width];
    for (const [width, height] of [near, [size.width, size.height]].filter(Boolean)) {
      await page.setViewportSize({ width, height });
      await page.waitForTimeout(600);                            // the length bar is measured again
      for (const panel of ['open', 'shut']) {                    // whose maps they are is read whole, and so is the length bar
        const over = await page.evaluate(covered);
        if (over.length) said.push(`in the split view at ${width} px, with the panel ${panel}, ${over.join(', ')}`);
        await press('[data-do="panel"]');
      }
    }
    const before = await at();
    await page.focus('#nx-map-seam');
    await page.keyboard.press('ArrowRight');
    if ((await at()) === before) said.push('the arrow keys do not move where the picture is cut');
    await press('[data-do="seam"]');
  }

  /* zoom by key and by the drawing's own keys: the bar at the foot says a new length */
  const bar = () => text('#nx-map-scale');
  for (const [how, move] of [['the zoom key', () => press('[data-do="zoom"][data-v="1"]')], ['the keyboard', async () => { await page.focus('#nx-map-gl canvas'); await page.keyboard.press('Equal'); }]]) {
    const before = await bar();
    await move();
    const changed = await page.waitForFunction(b => (document.querySelector('#nx-map-scale').textContent || '').replace(/\s+/g, ' ').trim() !== b, before, { timeout: 15000 }).then(() => true, () => false);
    if (!changed) said.push(`${how} does not zoom the map`);
  }
  await press('[data-do="ring"][data-v="1"]');

  if (page.viewportSize().width <= 900) {                        // the tools go under the map here, so the bar sits at its foot
    const gap = await page.evaluate(() => document.querySelector('.nx-map-stage').getBoundingClientRect().bottom - document.querySelector('#nx-map-scale').getBoundingClientRect().bottom);
    if (gap < 0 || gap > 48) said.push(`the length bar is ${Math.round(gap)} px above the foot of the map`);
  } else {                                                        // whose map it is, is read without scrolling
    const under = await page.evaluate(() => Math.round(document.querySelector('#nx-map-credit').getBoundingClientRect().bottom + scrollY - innerHeight));
    if (under > 0) said.push(`the credit ends ${under} px under the window`);
  }

  /* the questions are tiles two across, one opens its answer under them, and the layers switch what is drawn */
  const tiles = await page.evaluate(() => [...document.querySelectorAll('.nx-map-asks')].filter(u => u.children.length > 1)
    .map(u => [...u.querySelectorAll('.nx-map-ask')].slice(0, 2).map(b => b.getBoundingClientRect()).map(r => [Math.round(r.top), r.height])));
  if (!tiles.length) said.push('no question is drawn as a tile');
  for (const [a, b] of tiles) if (a[0] !== b[0] || a[1] < 44) said.push(`the question tiles are not two across and 44 px high: ${JSON.stringify([a, b])}`);
  await page.focus('.nx-map-ask');
  await page.keyboard.press('Enter');
  if (!(await page.$('.nx-map-ask[aria-expanded="true"]')) || !(await page.$('#nx-map-answer'))) said.push('Enter on a question does not open its answer');
  await page.keyboard.press('Enter');
  if (await page.$('#nx-map-answer')) said.push('the answer does not close');
  await press('[data-do="tab"][data-v="layers"]');
  const rows = await page.evaluate(() => [...document.querySelectorAll('button.nx-map-layer')].map(b => [b.dataset.v, b.getBoundingClientRect().height, b.dataset.do]));
  if (!rows.length && await page.evaluate(() => NX.data.layers.layers.some(l => l.pack))) said.push('the layers part switches no layer');
  if (rows.some(([, h]) => h < 44)) said.push('a layer switch is under 44 px high');
  for (const [v, , does] of rows) {
    if (does === 'kept') continue;                               // these ask the node for their notes, and are read below
    const at = `button.nx-map-layer[data-v="${v}"]`, was = await page.getAttribute(at, 'aria-pressed');
    await press(at);
    if ((await page.getAttribute(at, 'aria-pressed')) === was) said.push(`the ${v} switch does not move`);
    else await press(at);
  }

  /* the kept maps: each has its switch, and one a pack drew is nowhere on the map until it is turned on, here with the keyboard alone */
  const sw = id => `button.nx-map-layer[data-do="kept"][data-v="${id}"]`;
  const settled = async (want, colours) => {
    let lost = [];
    for (let i = 0; i < 40; i += 1) {
      lost = await page.evaluate(absent, colours);
      if (want ? !lost.length : lost.length === colours.length) return '';
      await page.waitForTimeout(200);
    }
    return colours.filter(c => lost.includes(c) === want).join(', ');
  };
  for (const m of node.maps) {
    const is = await page.$(sw(m.id)) && await page.getAttribute(sw(m.id), 'aria-pressed');
    if (is !== String(!m.pack)) said.push(`the switch of the map "${m.name}" reads ${is}`);
  }
  const base = await page.evaluate(() => document.querySelector('[data-do="base"][aria-pressed="true"]')?.dataset.v);
  if (want.includes('plan')) await press('[data-do="base"][data-v="plan"]');
  const pack = node.maps.find(m => m.pack), packed = node.packs;
  if (pack && await page.$(sw(pack.id))) {
    const wrong = async on => {
      const colours = await settled(on, packed.colours), n = await page.evaluate(pressed, packed.notes);
      if (colours) said.push(`"${pack.name}" is ${on ? 'on' : 'off'}, and the map ${on ? 'has not' : 'still has'} its ${colours}`);
      if (on ? !n : n) said.push(`"${pack.name}" is ${on ? 'on' : 'off'}, and a press on the map finds ${n} of its notes`);
      const kept = await page.evaluate(id => (JSON.parse(localStorage.getItem('planetai_map_kept')) || {})[id], pack.id);
      if (kept !== on && !(kept === undefined && !on)) said.push(`"${pack.name}" is ${on ? 'on' : 'off'}, and the browser keeps ${kept}`);
    };
    await wrong(false);
    for (const [k, on] of [['Enter', true], ['Space', false]]) {
      await page.focus(sw(pack.id));
      await page.keyboard.press(k);
      if (!await page.evaluate(s => document.activeElement === document.querySelector(s), sw(pack.id))) said.push(`${k} on the switch of "${pack.name}" loses the place of the keyboard`);
      await wrong(on);
    }
  }
  const sizes = await page.evaluate(() => [...document.querySelectorAll('[data-do="size"]')].length);
  if (sizes === 1) said.push('"cell size" offers one size');
  if (base && want.includes('plan')) await press(`[data-do="base"][data-v="${base}"]`);
  await press('[data-do="tab"][data-v="read"]');

  /* a note: three corners drawn with the keyboard alone, kept, taken away and brought back */
  await press('[data-do="tab"][data-v="notes"]');
  const before = await page.$$eval('.nx-notes-list li', l => l.length);
  if (before < 200) said.push(`the notes list holds ${before}`);
  await page.focus('[data-do="tool"][data-v="area"]');
  await page.keyboard.press('Enter');
  await page.focus('#nx-map-gl canvas');
  /* the map glides after an arrow key, so a corner is added once it has come to rest */
  for (const k of [null, 'ArrowRight', 'ArrowDown', 'same']) {
    if (k && k !== 'same') await page.keyboard.press(k);
    await page.waitForTimeout(700);
    await page.keyboard.press('Enter');
  }
  if (!(await page.$('#nx-notes-words'))) said.push('an area drawn with the keyboard asks for no words');
  else {
    /* the widths share one made node and run at once, so this note is found by its own words */
    const words = `a made-up yard ${Math.random().toString(36).slice(2, 8)}`, mine = `.nx-notes-list li:has-text("${words}")`;
    await page.fill('#nx-notes-words', words);
    await page.fill('#nx-notes-who', 'Made');
    await press('[data-do="keep"]');
    const kept = await page.waitForSelector(mine, { timeout: 5000 }).then(() => true, () => false);
    if (!kept) said.push('a note kept does not join the list');
    else {
      await press(`${mine} [data-do="remove"]`);
      await press('#nx-map-dock [data-do="undoremove"]');
      if (!(await page.$(mine))) said.push('undo does not give the note back');
      await press(`${mine} [data-do="remove"]`);
      await page.evaluate(() => window.dispatchEvent(new Event('pagehide')));
      await page.waitForFunction(async w => !(await (await fetch('place/maps/1/marks', { headers: NX.auth() })).json()).marks.some(m => m.note === w), words, { timeout: 5000 }).catch(() => said.push('the note taken away is still in the node'));
    }
  }
  const tools = await page.evaluate(() => [...document.querySelectorAll('.nx-map-tools .nx-tool')].map(b => b.getBoundingClientRect()).filter(r => r.height < 44 || r.width < 44).length);
  if (tools) said.push('a tool under the map is under 44 px');
  await press('[data-do="tool"][data-v="read"]');
  await press('#nx-map-panel [data-do="panel"]');

  /* the keys beside the heading and the files; the editor's address is read and never opened */
  await press('[data-do="missing"]');
  const door = await page.waitForSelector('.nx-notes-missing a', { timeout: 5000 }).then(a => a.evaluate(e => [e.href, e.rel, e.target]), () => null);
  if (!door || !door[0].startsWith('https://www.openstreetmap.org/edit') || !door[1].includes('noreferrer') || door[2] !== '_blank') said.push(`the editor's link is ${JSON.stringify(door)}`);
  await press('[data-do="missing"]');
  await press('[data-do="redraw"]');
  await page.waitForFunction(() => (document.querySelector('.nx-notes-state') || {}).textContent?.startsWith('Drawn again.'), null, { timeout: 12000 }).catch(() => said.push('a redraw never says how it ended'));
  await press('#nx-map-panel [data-do="panel"]');
  /* nothing in the open panel is wider than it, also where the scroll bar takes 16 px of it: this browser hides its own */
  for (const v of await page.evaluate(() => [...document.querySelectorAll('.nx-map-tabs [data-do="tab"]')].map(b => b.dataset.v))) {
    await press(`[data-do="tab"][data-v="${v}"]`);
    const over = await page.evaluate(() => { const p = document.querySelector('.nx-map-panel'), w = p.offsetWidth; p.style.width = `${w - 16}px`; const o = p.scrollWidth - p.clientWidth; p.style.width = ''; return o; });
    if (over > 0) said.push(`the panel's ${v} is ${over} px wider than the panel`);
  }
  await press('[data-do="tab"][data-v="files"]');
  for (const [v, name] of [['frame/cell.svg', 'cell.svg'], ['frame/cell.png', 'cell.png'], ['place/maps/1/notes.csv', 'notes-1.csv']]) {
    const [file] = await Promise.all([page.waitForEvent('download', { timeout: 5000 }).catch(() => null), press(`[data-do="save"][data-v="${v}"]`)]);
    if (!file || file.suggestedFilename() !== name) said.push(`${v} does not save as ${name}`);
  }
  if (await page.evaluate(() => [...document.querySelectorAll('#nx-map-head .nx-tool, .nx-notes-files .nx-tool')].some(b => b.getBoundingClientRect().height < 44))) said.push('a key for the files is under 44 px high');
  await press('#nx-map-panel [data-do="panel"]');

  await page.evaluate(() => { location.hash = '#map/full'; });
  if (!(await page.waitForSelector('#nx-map-frame.nx-map-big', { timeout: 15000 }).then(() => true, () => false))) said.push('#map/full does not fill the screen');
  await page.keyboard.press('Escape');
  if (!(await page.waitForSelector('#nx-map-frame:not(.nx-map-big)', { timeout: 15000 }).then(() => true, () => false))) said.push('Escape does not leave the full screen');

  const page_ = await page.evaluate(() => ({
    words: document.querySelector('#nx-map-frame').closest('section').innerText,
    wide: document.documentElement.scrollWidth > document.documentElement.clientWidth,
    small: [...document.querySelectorAll('#nx-map-frame .nx-tool')].filter(b => b.getClientRects().length).map(b => [b.textContent.trim(), b.getBoundingClientRect()]).filter(([, r]) => r.height < 44 || r.width < 24).map(([t]) => t),
  }));
  if (/-?\d{1,3}\.\d{4,}|\b8[0-9a-f]{14}\b/.test(page_.words)) said.push('a coordinate or a cell id is written on the page');
  if (page_.wide) said.push('the map runs off the side');
  if (page_.small.length) said.push(`keys too small for a finger: ${page_.small.join(', ')}`);
  return said;
}
