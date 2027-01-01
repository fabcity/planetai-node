/* Prints the report from a made-up place and reads the paper.

     PLAYWRIGHT_ENTRY=file:///…/node_modules/playwright/index.mjs node tools/report_check.mjs

   A house and a community, each with this repository's packs, with every pack and with none, on A4 and on Letter.
   A house is printed twice, with its rooms and without them. The paper is opened with pdftotext and pdftocairo
   (poppler): no room name in a report that has none, no sensor id, no number near the made-up coordinates, no cell id,
   and every point of a drawing inside its frame. The page may ask the node for its own files and POST /report/write
   and nothing else. The place's report and the week are printed too, from a house and from a community: the week is
   read with its rooms on the screen and printed without them, and each asks only for the reads it draws. Last, the
   reports are spoiled on purpose, and every spoiling has to be found.

   PLAYWRIGHT_ENTRY names the browser, as in tools/next_check.mjs. Without it nothing is checked, and the last line says so. */
import { execFileSync, spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

if (!process.env.PLAYWRIGHT_ENTRY) { console.log('report check: SKIPPED, PLAYWRIGHT_ENTRY names no browser'); process.exit(0); }
const { chromium } = await import(process.env.PLAYWRIGHT_ENTRY);
const ROOT = fileURLToPath(new URL('..', import.meta.url));
const OUT = mkdtempSync(join(tmpdir(), 'report-check-'));      // the paper is of a made-up place, and it goes with the check
const PAPER = ['A4', 'Letter'];
const PAGES = { own: [4, 5], none: [2, 5], all: [4, 6] };      // every pack the tests keep is far more layers than a node has
const SHAPE = 1, FRAME = 2;                                     // the red of a drawing's shapes and of its frame. Green and blue say which drawing
const START = 60000;                                           // ms: how long a made-up node gets to say its address
const made = JSON.parse(readFileSync(join(ROOT, 'app/issues/fixtures/node1-2026-10-06-events.json'), 'utf8'));
const SENSORS = made.sensors.map(s => s.sensor_id);
const ROOMS = [...new Set(made.sensors.map(s => /^Sensor ([1-9])$/.exec(s.name || '')).filter(Boolean).map(m => `Attic room ${m[1]}`))];   // as `next_serve --rooms` names them

const NODES = [];                                               // every made-up node, so none outlives the check, not even one still starting

async function serve(kind, packs) {
  const node = spawn('python3', [join(ROOT, 'tools/next_serve.py'), '--kind', kind, '--packs', packs, '--port', '0', '--rooms'], { stdio: ['ignore', 'pipe', 'pipe'] });
  NODES.push({ node, gone: new Promise(done => { node.on('close', done); node.on('error', done); }) });
  let wrong = '', timer;
  node.stderr.on('data', d => { wrong = (wrong + d).slice(-2000); });
  try {
    const said = await new Promise((yes, no) => {              // the address is the first line it prints
      let line = '';
      node.stdout.on('data', d => { line += d; if (line.includes('\n')) yes(line); });
      node.on('error', no);
      node.on('close', code => no(new Error(`it stopped with ${code}`)));
      timer = setTimeout(() => no(new Error(`it said nothing for ${START / 1000} seconds`)), START);
    });
    return { node, base: said.split('\n')[0].trim() };
  } catch (e) {
    node.kill();
    throw new Error(`the made-up ${kind} with ${packs} packs did not start: ${e.message}\n${wrong}`);
  } finally { clearTimeout(timer); }
}

/* every drawing gets a colour of its own, one for its shapes and one for its frame, so the paper can be asked where each landed.
   Returns the drawings' names, in the order of their colours. A sheet lies slanted, and its frame slants with it. The
   browser prints a drawing with a shadow as a picture and a dashed line as filled bits, and neither has a line to
   measure, so here there are no shadows and every line is solid. */
function mark([shape, frame]) {
  return [...document.querySelectorAll('#rp-sheet svg')].map((svg, i) => {
    svg.style.setProperty('filter', 'none', 'important');
    const own = red => `rgb(${red},${i >> 8},${i % 256})`;
    for (const el of svg.querySelectorAll('path, line, rect, circle, ellipse, polygon, polyline')) {
      if (el.ownerSVGElement === svg && !el.closest('defs, clipPath')) el.setAttribute('style', `stroke:${own(shape)}!important;stroke-opacity:1!important;stroke-dasharray:none!important;opacity:1!important`);
    }
    const box = svg.viewBox.baseVal, rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
    for (const k of ['x', 'y', 'width', 'height']) rect.setAttribute(k, box[k]);
    rect.setAttribute('style', `fill:none!important;stroke:${own(frame)}!important;stroke-width:1px!important;stroke-dasharray:none!important;vector-effect:non-scaling-stroke`);
    svg.append(rect);
    return svg.getAttribute('class') || 'a drawing';
  });
}

function points(tag) {
  const d = /\sd="([^"]*)"/.exec(tag), m = /matrix\(([^)]*)\)/.exec(tag);
  const [a, b, c, e, f, g] = m ? m[1].split(',').map(Number) : [1, 0, 0, 1, 0, 0];
  const n = ((d && d[1].match(/-?\d+(?:\.\d+)?(?:e-?\d+)?/g)) || []).map(Number), out = [];
  for (let i = 0; i + 1 < n.length; i += 2) out.push([a * n[i] + c * n[i + 1] + f, b * n[i] + e * n[i + 1] + g]);
  return out;
}

const stroke = tag => {                                  // pdftocairo writes each colour in per cent
  const rgb = /stroke(?:="|:)rgb\(([^)]*)\)/.exec(tag);
  return rgb ? rgb[1].split(',').map(x => Math.round(parseFloat(x) * 2.55)) : [];
};

/* Whether a point is inside a frame, or less than one unit out of it. The frame is four corners in turn, at any slant. */
const holds = (corners, [x, y]) => {
  const out = corners.map(([ax, ay], i) => {
    const [bx, by] = corners[(i + 1) % 4], long = Math.hypot(bx - ax, by - ay);
    return ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / long;
  });
  return out.every(d => d >= -1) || out.every(d => d <= 1);
};

function drawings(pdf, pages, found, names) {
  const seen = new Set();
  let shapes = 0;
  for (let n = 1; n <= pages; n++) {
    const file = join(OUT, `page-${process.pid}-${found.name.replace(/\W+/g, '-')}-${n}.svg`);
    execFileSync('pdftocairo', ['-svg', '-f', String(n), '-l', String(n), pdf, file]);
    const drawn = (readFileSync(file, 'utf8').match(/<path [^>]*>/g) || []).map(t => { const [red, g, b] = stroke(t); return { t, red, of: g * 256 + b }; });
    const framed = new Map(drawn.filter(d => d.red === FRAME && d.of < names.length).map(d => [d.of, points(d.t).slice(0, 4)]));
    const out = new Set();
    for (const of of framed.keys()) seen.add(of);
    for (const { t, red, of } of drawn) {
      if (red !== SHAPE || !(of < names.length)) continue;
      shapes++;
      const corners = framed.get(of);
      if (!corners || !points(t).every(p => holds(corners, p))) out.add(names[of]);
    }
    for (const name of out) found.push(`page ${n}: ${name} runs outside its frame`);
  }
  const missed = [...new Set(names.filter((_, i) => !seen.has(i)))];
  if (missed.length) found.push(`not looked at, because no line of it is on the paper: ${missed.join(', ')}`);
  if (!names.length || !shapes) found.push(`the paper shows ${seen.size} of ${names.length} drawings and ${shapes} shapes, so the drawings were not looked at`);
}

function words(pdf, found, { least, most, roomless, cell }) {
  const pages = Number(/^Pages:\s+(\d+)/m.exec(execFileSync('pdfinfo', [pdf], { encoding: 'utf8' }))[1]);
  if (pages < least || pages > most) found.push(`${pages} pages, where ${least} to ${most} were expected`);
  const text = execFileSync('pdftotext', [pdf, '-'], { encoding: 'utf8' });
  if (roomless) for (const r of ROOMS) if (text.includes(r)) found.push(`names the room ${r}`);
  for (const id of SENSORS) if (text.includes(id)) found.push(`shows the sensor id ${id}`);
  if (!cell && /\b8[0-9a-f]{14}\b/i.test(text)) found.push('shows a cell id');
  const near = (text.match(/\d+\.\d+/g) || []).filter(x => Math.abs(x - 21.5) < 0.6 || Math.abs(x - 80.3) < 0.6);
  if (near.some(x => x.split('.')[1].length > 1)) found.push(`shows a number near the made-up coordinates: ${near.join(' ')}`);
  return { pages, text };
}

function read(pdf, found, { packs, roomless, names }) {
  const got = words(pdf, found, { least: PAGES[packs][0], most: PAGES[packs][1], roomless });
  drawings(pdf, got.pages, found, names);
  return got;
}

/* what the place's report and the week may ask the node for, besides the page's own files */
const ASKS = { place: /^(GET (layers|place\/reading|forecast|earth)|HEAD place\/report\.pdf)$/, week: /^GET (weekly\?[^ ]*|smoke)$/ };

/* The place's report or the week, with a key in the browser, printed as the print button leaves it. `tell` writes over
   an answer of the node: it is given the address, whether a key was sent, and the answer. */
async function other(browser, base, { name, which, kind, tell }) {
  const found = Object.assign([], { name }), asked = [], sizes = [];
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.on('pageerror', e => found.push(`threw: ${e.message}`));
  page.on('request', r => { if (!r.url().startsWith('data:') && !r.url().startsWith('blob:')) asked.push(`${r.method()} ${r.url().startsWith(base) ? r.url().slice(base.length) : r.url()}`); });
  await page.addInitScript(() => { localStorage.setItem('planetai_admin', 'made-up'); window.print = () => { window.printed = true; }; });
  await page.route(/\/(weekly|place\/reading)(\?|$)/, async route => {
    const keyed = !!route.request().headers().authorization, answer = await route.fetch();
    await route.fulfill({ response: answer, body: tell(new URL(route.request().url()).pathname, keyed, await answer.text()) });
  });
  await page.goto(`${base}?layout=report#${which}`);
  await page.waitForSelector('#rp-sheet:not([hidden])', { timeout: 15000 });
  if (which === 'week' && kind === 'home' && !(await page.innerText('#rp-sheet')).includes(ROOMS[0])) found.push('names no room on the screen, so the room check proves nothing');
  await page.click('#rp-print');
  await page.waitForFunction(() => window.printed, null, { timeout: 15000 });
  const stray = asked.filter(a => !/^GET (\?layout=report|static\/[\w./-]+|health|settings)$/.test(a) && !ASKS[which].test(a));
  if (stray.length) found.push(`asked for ${stray.join(', ')}`);
  for (const format of PAPER) {
    const pdf = join(OUT, `${name.replace(/\W+/g, '-')}-${format}.pdf`);
    await page.pdf({ path: pdf, format, printBackground: true });
    sizes.push(`${format} ${words(pdf, found, { least: 1, most: 5, roomless: true, cell: which === 'place' }).pages}`);   // the place's report gives the node's own cell
  }
  await page.close();
  return { found, sizes };
}

/* the week of a house names a room to whoever holds the key, and to nobody else */
const WEEK = JSON.parse(readFileSync(join(ROOT, 'tests/visual/weekly-fixture.json'), 'utf8')).picked;
const SENSOR = WEEK.sensors.find(s => WEEK.picked.includes(s.id)).label;
const named = body => body.replaceAll(JSON.stringify(SENSOR), JSON.stringify(ROOMS[0]));
const asSent = kind => (path, keyed, body) => (path === '/weekly' && keyed && kind === 'home' ? named(body) : body);
const SPOILED = {
  'a room in the printed week': ['week', (path, keyed, body) => named(body), 'names the room'],
  'a coordinate in the place\'s report': ['place', (path, keyed, body) => body.replace('Water here', 'At -21.50412, 80.30317, water here'), 'near the made-up coordinates'],
};

async function sheet(browser, base, { name, rooms, spoil, papers = PAPER, packs }) {
  const found = Object.assign([], { name }), asked = [], sizes = [];
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.on('pageerror', e => found.push(`threw: ${e.message}`));
  page.on('request', r => { if (!r.url().startsWith('data:') && !r.url().startsWith('blob:')) asked.push(`${r.method()} ${r.url().startsWith(base) ? r.url().slice(base.length) : r.url()}`); });
  if (spoil) await page.route('**/report/write', async route => {
    const answer = await route.fetch(), report = await answer.json();
    spoil(report);
    await route.fulfill({ response: answer, json: report });
  });
  await page.goto(`${base}?layout=report`);
  await page.waitForSelector('#rp-sheet:not([hidden])', { timeout: 15000 });
  if (!rooms) {
    await page.click('#rp-rooms');
    await page.waitForFunction(() => document.getElementById('rp-rooms').textContent === 'With the rooms', null, { timeout: 15000 });
  }
  // its own files, the report, and the two reads its bar takes the node's name and its reader from
  const stray = asked.filter(a => !/^(GET (\?layout=report|static\/[\w./-]+|health|settings)|POST report\/write)$/.test(a));
  if (stray.length) found.push(`asked for ${stray.join(', ')}`);
  const writes = asked.filter(a => a.startsWith('POST')).length;
  if (writes !== (rooms ? 1 : 2)) found.push(`asked for the report ${writes} times`);
  const names = await page.evaluate(mark, [SHAPE, FRAME]);
  let text = '';
  for (const format of papers) {
    const pdf = join(OUT, `${name.replace(/\W+/g, '-')}-${format}.pdf`);
    await page.pdf({ path: pdf, format, printBackground: true });
    const got = read(pdf, found, { packs, roomless: !rooms, names });
    sizes.push(`${format} ${got.pages}`);
    text += got.text;
  }
  await page.close();
  return { found, sizes, text };
}

/* each of these has to be found, or the check is not looking */
const SPOILS = {
  'an uncut shape': [r => { const c = Object.values(r.where.drawing.cuts)[0]; c.polygons.push([[0, 0], [9000, 0], [9000, 9000], [0, 0]]); c.lines.push([[0, 0], [-9000, 4000]]); }, 'outside its frame'],
  // inside the box around a slanted sheet and outside the sheet itself
  'a shape beside its sheet': [r => { for (const c of Object.values(r.where.drawing.cuts)) { const wide = Math.max(...c.outline.flat(2).map(Math.abs)); c.lines.push([[0, 0], [1.9 * wide, 0]]); c.polygons.push([[0, 0], [1.9 * wide, 0], [0, 1], [0, 0]]); } }, 'nx-window runs outside'],
  'a coordinate': [r => r.where.text.push('At -21.50412, 80.30317.'), 'near the made-up coordinates'],
  'a cell id': [r => r.missing.push('8a1234567abcdef'), 'a cell id'],
  'a room name': [r => r.missing.push(ROOMS[0]), 'names the room'],
};

const browser = await chromium.launch();
const failed = [];
let printed = 0;
try {
  await Promise.all(['home', 'community'].flatMap(kind => ['own', 'all', 'none'].map(async packs => {
    const { node, base } = await serve(kind, packs);
    try {
      for (const rooms of kind === 'home' ? [true, false] : [true]) {
        const name = `${kind} ${packs}${kind === 'home' ? (rooms ? ' with rooms' : ' without rooms') : ''}`;
        // a community's report never names a room, so it is read as one without them
        const got = await sheet(browser, base, { name, rooms, packs });
        if (kind === 'community') for (const r of ROOMS) if (got.text.includes(r)) got.found.push(`names the room ${r}`);
        // the rooms have to be on the paper when they are asked for, or looking for them on the other one proves nothing
        if (kind === 'home' && rooms && packs === 'own' && !ROOMS.some(r => got.text.includes(r))) got.found.push('names no room, so the room check proves nothing');
        printed += got.sizes.length;
        console.log(`${name}: ${got.sizes.join(', ')} pages${got.found.length ? `, ${got.found.join('; ')}` : ''}`);
        failed.push(...got.found.map(f => `${name}: ${f}`));
      }
      for (const which of packs === 'own' ? ['place', 'week'] : []) {
        const name = `${kind}, the ${which}`, got = await other(browser, base, { name, which, kind, tell: asSent(kind) });
        printed += got.sizes.length;
        console.log(`${name}: ${got.sizes.join(', ')} pages${got.found.length ? `, ${got.found.join('; ')}` : ''}`);
        failed.push(...got.found.map(f => `${name}: ${f}`));
      }
    } finally { node.kill(); }
  })));
  const { node, base } = await serve('home', 'own');
  try {
    for (const [what, [spoil, sign]] of Object.entries(SPOILS)) {
      const got = await sheet(browser, base, { name: `spoiled with ${what}`, rooms: false, spoil, papers: ['A4'], packs: 'own' });
      const seen = got.found.some(f => f.includes(sign));
      console.log(`spoiled with ${what}: ${seen ? 'found' : 'NOT FOUND'}`);
      if (!seen) failed.push(`spoiled with ${what}, and nothing noticed`);
    }
    for (const [what, [which, tell, sign]] of Object.entries(SPOILED)) {
      const got = await other(browser, base, { name: `spoiled with ${what}`, which, kind: 'home', tell });
      const seen = got.found.some(f => f.includes(sign));
      console.log(`spoiled with ${what}: ${seen ? 'found' : 'NOT FOUND'}`);
      if (!seen) failed.push(`spoiled with ${what}, and nothing noticed`);
    }
  } finally { node.kill(); }
} finally {
  for (const { node } of NODES) node.kill();
  await Promise.all(NODES.map(n => n.gone));
  await browser.close();
  rmSync(OUT, { recursive: true, force: true });
}
console.log(failed.length ? `report check: FAIL\n  ${failed.join('\n  ')}` : `report check: PASS, ${printed} printed, ${Object.keys(SPOILS).length + Object.keys(SPOILED).length} spoilings found`);
process.exit(failed.length ? 1 : 0);
