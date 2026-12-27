/* Prints the report from a made-up place and reads the paper.

     PLAYWRIGHT_ENTRY=file:///…/node_modules/playwright/index.mjs node tools/report_check.mjs

   A house and a community, each with this repository's packs, with every pack and with none, on A4 and on Letter.
   A house is printed twice, with its rooms and without them. The paper is opened with pdftotext and pdftocairo
   (poppler): no room name in a report that has none, no sensor id, no number near the made-up coordinates, no cell id,
   and every point of a drawing inside its frame. The page may ask the node for its own files and POST /report/write
   and nothing else. Last, the report is spoiled on purpose, and every spoiling has to be found.

   PLAYWRIGHT_ENTRY names the browser, as in tools/next_check.mjs. Without it nothing is checked, and the last line says so. */
import { execFileSync, spawn } from 'node:child_process';
import { once } from 'node:events';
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
const FRAME = '4,5,6', MARK = '1,2,3';                          // the two colours above, as red, green and blue
const made = JSON.parse(readFileSync(join(ROOT, 'app/issues/fixtures/node1-2026-10-06-events.json'), 'utf8'));
const SENSORS = made.sensors.map(s => s.sensor_id);
const ROOMS = [...new Set(made.sensors.map(s => /^Sensor ([1-9])$/.exec(s.name || '')).filter(Boolean).map(m => `Attic room ${m[1]}`))];   // as `next_serve --rooms` names them

async function serve(kind, packs) {
  const node = spawn('python3', [join(ROOT, 'tools/next_serve.py'), '--kind', kind, '--packs', packs, '--port', '0', '--rooms'], { stdio: ['ignore', 'pipe', 'ignore'] });
  const [said] = await once(node.stdout, 'data');              // the address is the first line it prints
  return { node, base: String(said).split('\n')[0].trim() };
}

/* every stroked shape of a drawing gets one colour and its frame another, so the paper can be asked where each landed */
function mark([frame, shape]) {
  for (const svg of document.querySelectorAll('#rp-sheet svg')) {
    for (const el of svg.querySelectorAll('path, line, rect, circle, ellipse, polygon, polyline')) {
      if (!el.closest('defs, clipPath')) el.setAttribute('style', `stroke:${shape}!important;stroke-opacity:1!important;opacity:1!important`);
    }
    const box = svg.viewBox.baseVal, rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
    for (const k of ['x', 'y', 'width', 'height']) rect.setAttribute(k, box[k]);
    rect.setAttribute('style', `fill:none!important;stroke:${frame}!important;stroke-width:1px!important;vector-effect:non-scaling-stroke`);
    svg.append(rect);
  }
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
  return rgb ? rgb[1].split(',').map(x => Math.round(parseFloat(x) * 2.55)).join(',') : '';
};

function drawings(pdf, pages, found) {
  let frames = 0, shapes = 0;
  for (let n = 1; n <= pages; n++) {
    const file = join(OUT, `page-${process.pid}-${found.name.replace(/\W+/g, '-')}-${n}.svg`);
    execFileSync('pdftocairo', ['-svg', '-f', String(n), '-l', String(n), pdf, file]);
    const tags = (readFileSync(file, 'utf8').match(/<path [^>]*>/g) || []).map(t => [t, stroke(t)]);
    const boxes = tags.filter(([, s]) => s === FRAME).map(([t]) => {
      const p = points(t), xs = p.map(q => q[0]), ys = p.map(q => q[1]);
      return [Math.min(...xs) - 1, Math.min(...ys) - 1, Math.max(...xs) + 1, Math.max(...ys) + 1];
    });
    frames += boxes.length;
    for (const [t, s] of tags) {
      if (s !== MARK) continue;
      shapes++;
      const p = points(t);
      if (!boxes.some(([l, u, r, b]) => p.every(([x, y]) => x >= l && x <= r && y >= u && y <= b))) {
        found.push(`page ${n}: a drawing runs outside its frame`);
        return;
      }
    }
  }
  if (!frames || !shapes) found.push(`the paper shows ${frames} frames and ${shapes} shapes, so the drawings were not looked at`);
}

function read(pdf, found, { packs, roomless }) {
  const pages = Number(/^Pages:\s+(\d+)/m.exec(execFileSync('pdfinfo', [pdf], { encoding: 'utf8' }))[1]);
  const [least, most] = PAGES[packs];
  if (pages < least || pages > most) found.push(`${pages} pages, where ${least} to ${most} were expected`);
  const text = execFileSync('pdftotext', [pdf, '-'], { encoding: 'utf8' });
  if (roomless) for (const r of ROOMS) if (text.includes(r)) found.push(`names the room ${r}`);
  for (const id of SENSORS) if (text.includes(id)) found.push(`shows the sensor id ${id}`);
  if (/\b8[0-9a-f]{14}\b/i.test(text)) found.push('shows a cell id');
  const near = (text.match(/\d+\.\d+/g) || []).filter(x => Math.abs(x - 21.5) < 0.6 || Math.abs(x - 80.3) < 0.6);
  if (near.some(x => x.split('.')[1].length > 1)) found.push(`shows a number near the made-up coordinates: ${near.join(' ')}`);
  drawings(pdf, pages, found);
  return { pages, text };
}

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
  const stray = asked.filter(a => !/^(GET (\?layout=report|static\/[\w./-]+)|POST report\/write)$/.test(a));
  if (stray.length) found.push(`asked for ${stray.join(', ')}`);
  const writes = asked.filter(a => a.startsWith('POST')).length;
  if (writes !== (rooms ? 1 : 2)) found.push(`asked for the report ${writes} times`);
  await page.evaluate(mark, ['#040506', '#010203']);
  let text = '';
  for (const format of papers) {
    const pdf = join(OUT, `${name.replace(/\W+/g, '-')}-${format}.pdf`);
    await page.pdf({ path: pdf, format, printBackground: true });
    const got = read(pdf, found, { packs, roomless: !rooms });
    sizes.push(`${format} ${got.pages}`);
    text += got.text;
  }
  await page.close();
  return { found, sizes, text };
}

/* each of these has to be found, or the check is not looking */
const SPOILS = {
  'an uncut shape': [r => { const c = Object.values(r.where.drawing.cuts)[0]; c.polygons.push([[0, 0], [9000, 0], [9000, 9000], [0, 0]]); c.lines.push([[0, 0], [-9000, 4000]]); }, 'outside its frame'],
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
  } finally { node.kill(); }
} finally {
  await browser.close();
  rmSync(OUT, { recursive: true, force: true });
}
console.log(failed.length ? `report check: FAIL\n  ${failed.join('\n  ')}` : `report check: PASS, ${printed} printed, ${Object.keys(SPOILS).length} spoilings found`);
process.exit(failed.length ? 1 : 0);
