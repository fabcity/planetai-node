/* Opens the new page in a browser and reads it the way a person would.

     PLAYWRIGHT_ENTRY=file:///…/node_modules/playwright/index.mjs node tools/next_check.mjs

   A house and a community, each with this repository's packs, with every pack and with none, on paper and in the dark,
   at a phone's, a laptop's and a wall's size. Every layer is opened. A page fails when it throws, asks an address
   outside its node, runs off the side, breaks a word in two, or shows a number the node did not send.
   Every door that is built is opened by its link at four widths, and each tab's own check in tools/checks/ is run there.
   One house is then used by keyboard alone up to an answered ask, with less motion, on a machine in another time zone,
   and while its node is silent, private or turns the token down. Last, the page is spoiled on purpose, once for each rule, and every spoiling has to be found.

   PLAYWRIGHT_ENTRY names the browser, as in tools/shots.py. Without it nothing is checked, and the last line says so.

   `next_check.mjs page` leaves out what is timed, and `next_check.mjs speed` runs only that. Speed says its verdict first:
   PASS, SLOW when a drawing is over its limit, NOT TIMED when this machine is too slow for a plain colour, or FAIL for
   anything else. All but PASS are red. */
import { spawn, spawnSync } from 'node:child_process';
import { once } from 'node:events';
import { appendFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { ending, seen as timings } from './frames.mjs';

const PART = process.argv[2] || 'all', SPEED = PART === 'speed';
if (!['all', 'page', 'speed'].includes(PART)) { console.log(`next check: no part called ${PART}, only page and speed`); process.exit(2); }
const held = [], put = console.log;
if (SPEED) console.log = (...said) => held.push(said.join(' '));      // the verdict comes first
const git = (...of) => spawnSync('git', of, { cwd: new URL('..', import.meta.url), encoding: 'utf8' }).stdout?.trim();
/* On GitHub the checkout is a merge of the pull request, so the commit is named only elsewhere. */
const verdict = ({ verdict: word, why }) => {
  const on = process.env.GITHUB_ACTIONS ? '' : `, at ${git('rev-parse', 'HEAD')}${git('status', '--porcelain') ? ' with changes that are not committed' : ''}`;
  const line = `speed check: ${word}, ${why}${on}`;
  put(line); held.forEach(l => put(l));
  if (word !== 'PASS' && process.env.GITHUB_ACTIONS) put(`::error::${line}`);
  if (process.env.GITHUB_STEP_SUMMARY) appendFileSync(process.env.GITHUB_STEP_SUMMARY, `${line}\n`);
  process.exitCode = word === 'PASS' ? 0 : 1;
};
if (SPEED && !process.env.PLAYWRIGHT_ENTRY) { verdict({ verdict: 'FAIL', why: 'PLAYWRIGHT_ENTRY names no browser' }); process.exit(); }
if (!process.env.PLAYWRIGHT_ENTRY) { console.log('next check: SKIPPED, PLAYWRIGHT_ENTRY names no browser'); process.exit(0); }
const ROOT = fileURLToPath(new URL('..', import.meta.url));
const SIZES = { phone: [375, 812], laptop: [1440, 900], wall: [1920, 1080] };
const WIDTHS = { 390: [390, 844], 768: [768, 1024], 1280: [1280, 800], 1920: [1920, 1080] };     // the doors are opened at these
const AT_ONCE = 6;                          // pages open at the same time
const HERE = 'Asia/Makassar', AWAY = 'America/Los_Angeles';

/* ---- what the node sent, as the words and figures a reader may see ---- */
const NUMBER = /\d{1,2}:\d{2}|\d+(?:,\d{3})*(?:\.\d+)?/g;
const kept = new Map(), keep = (key, make) => { if (!kept.has(key)) kept.set(key, make()); return kept.get(key); };
const print = (v, dp) => keep(`n${dp}`, () => new Intl.NumberFormat('en-US', dp == null ? { maximumFractionDigits: 6 } : { minimumFractionDigits: dp, maximumFractionDigits: dp })).format(v).replace(/^-(?=[0.,]*$)/, '');    // the page writes no minus before a zero
const clock = zone => keep(`t${zone}`, () => new Intl.DateTimeFormat('en-GB', { timeZone: zone, year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }));
function known(answers) {
  const seen = new Set(), add = s => { for (const n of String(s).match(NUMBER) || []) seen.add(n); };
  const zone = answers.layers.tz || HERE, subjects = answers.issues.issues;
  const walk = (v, dp) => {
    if (typeof v === 'number') { add(print(v, dp)); if (Number.isInteger(v)) add(print(v, 0)); }
    else if (typeof v === 'string') {
      add(v);
      if (/^\d{4}-\d\d-\d\dT/.test(v)) {
        const p = Object.fromEntries(clock(zone).formatToParts(new Date(v)).map(x => [x.type, x.value]));
        add(`${p.hour}:${p.minute} ${p.hour}:00 ${p.day} ${p.year}`);
      }
    } else if (Array.isArray(v)) v.forEach(x => walk(x, dp));
    else if (v) {
      const own = Number.isInteger(v.dp) ? v.dp : (subjects[v.issue] || {}).dp ?? dp;    // an event is printed at its subject's decimals
      for (const [k, x] of Object.entries(v)) { if (k === 'sensors' && Array.isArray(x)) add(x.length); if (k.startsWith('share_') && typeof x === 'number') add(print(x * 100, 1));    // a share is printed in per cent
 walk(x, own); }
    }
  };
  Object.values(answers).forEach(x => walk(x, null));
  return seen;
}
/* The figure on a layer's key is that layer's own figure, not just any number the node sent. */
const figures = layers => Object.fromEntries(layers.layers.filter(l => l.figure && l.figure.value != null).map(l => [l.key, print(l.figure.value, l.figure.dp)]));

/* ---- what is on the page: runs in the browser ---- */
function look() {
  const out = { text: [], marks: [], broken: [], spill: [], keys: {}, dials: {}, hours: {}, day: !!document.querySelector('.nx-chart'), overs: [...document.querySelectorAll('.nx-over')].map(e => e.textContent) }, W = document.documentElement.clientWidth;
  const shown = el => el.checkVisibility({ checkVisibilityCSS: true });
  const range = document.createRange(), walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let t = walk.nextNode(); t; t = walk.nextNode()) {
    const el = t.parentElement;
    if (!t.data.trim() || !el || el.closest('script, style, dialog:not([open])') || !shown(el)) continue;
    if (el.closest('.nx-ix')) continue;                                // the number of a part of the page
    if (el.closest('.nx-pl-scale')) continue;                          // a scale bar is metres on a drawing, a round number of them
    if (el.closest('[data-mark]')) { out.marks.push([el.getAttribute('class') || (el.closest('.nx-sfoot') ? 'foot' : ''), t.data.trim()]); continue; }
    out.text.push(t.data.trim());
    for (const m of t.data.matchAll(/[\p{L}\p{N}.,]+/gu)) {        // a word is broken when it stands on two lines
      if (m[0].length > 24) continue;                              // no column holds a name that long
      range.setStart(t, m.index); range.setEnd(t, m.index + m[0].length);
      if (new Set([...range.getClientRects()].filter(r => r.width).map(r => Math.round(r.top))).size > 1) out.broken.push(m[0]);
    }
  }
  for (const el of document.body.querySelectorAll('*')) {
    if (!shown(el) || el.closest('.nx-skip')) continue;
    for (const a of ['aria-label', 'aria-valuetext', 'title', 'placeholder']) if (el.hasAttribute(a)) out.text.push(el.getAttribute(a));
    const r = el.getBoundingClientRect(), name = `${el.tagName.toLowerCase()}.${el.getAttribute('class') || el.id}`;
    if (r.width && (r.right > W + 1 || r.left < -1)) out.spill.push(name);
    else if (!(el instanceof SVGElement) && el.clientWidth && el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'visible' && getComputedStyle(el).clipPath !== 'inset(50%)') out.spill.push(name + ' hides words');
  }
  if (document.documentElement.scrollWidth > W + 1) out.spill.push('the page');
  for (const key of document.querySelectorAll('.nx-key[data-layer]')) out.keys[key.dataset.layer] = (key.querySelector('.nx-kf b') || { textContent: '' }).textContent;
  out.layer = (document.querySelector('.nx-key[aria-pressed="true"]') || { dataset: {} }).dataset.layer;
  for (const dial of document.querySelectorAll('#nx-open button[data-dial]')) out.dials[dial.dataset.dial] = dial.querySelector('.nx-fig b').textContent;
  for (const hour of document.querySelectorAll('#nx-open .nx-r[data-distance]')) out.hours[hour.dataset.distance] = hour.querySelector('b').textContent;
  return out;
}
let dials = 0;
const only = list => [...new Set(list)].slice(0, 5).join(', ');
/* The span of one subject's dials and day: from the lowest figure served to the highest, leaving out an hour that stands
   more than three times as far up as the figures of now, the line and all but the top twentieth of the hours. */
function spanOf(subject) {
  const now = [], hours = [], real = list => list.filter(v => v != null).sort((a, b) => a - b);
  for (const d of Object.keys((subject || {}).stack || {})) { now.push((subject.stack[d] || {}).value); hours.push(...((subject.series || {})[d] || [])); }
  if (subject) now.push((subject.line || {}).value);
  const kept = real(hours), every = real([...now, ...hours]), low = every[0], peak = every.at(-1);
  const usual = real([...now, ...kept.slice(0, Math.ceil(kept.length * .95))]).at(-1), near = every.filter(v => v - low <= 3 * (usual - low)).at(-1);
  const high = near > low ? near : peak, range = high - low || Math.abs(high) || 1;
  const ten = 10 ** Math.floor(Math.log10(range / 3)), step = ten * [1, 2, 5, 10].find(k => ten * k >= range / 3);
  return { low, high, peak, step, top: Math.ceil(high / step) * step };
}
/* A figure that is only a scale is still held to something: a dial's two ends are the ends of that span, its middle one is
   the line, a figure up the side of the day is a round step over the same span, and under the day stand hours of the clock. */
function scaleFaults(marks, subject, zone) {
  const dp = subject && subject.dp, { low, high, step } = spanOf(subject), line = subject && subject.line ? print(subject.line.value, dp) : null;
  const round = text => { const v = Number(text.replace(/,/g, '')); return Math.abs(v / step - Math.round(v / step)) < 1e-6 && v > low - step && v < high + 2 * step; };
  const fits = ([kind, text]) => {
    if (kind === 'foot') return text === '24';
    if (!subject) return false;
    if (kind === 'nx-end') return text === print(low, dp) || text === print(high, dp);
    if (kind === 'nx-at') return text === line;
    if (kind === 'nx-ax nx-now-t') return text === clock(zone).format(new Date(subject.buckets.at(-1))).slice(-5);
    if (kind === 'nx-ax nx-ay') return round(text);
    return kind === 'nx-ax' && (/^([01]\d|2[0-3])$/.test(text) || text === 'asks');
  };
  return marks.filter(m => !fits(m)).map(m => m[1]);
}
function faults(seen, { answers, may }) {
  const said = [], strange = seen.text.flatMap(t => (t.match(NUMBER) || []).filter(n => !may.has(n)).map(n => `${n} in "${t.slice(0, 60)}"`));
  if (strange.length) said.push(`a number the node did not send: ${only(strange)}`);
  for (const [key, figure] of Object.entries(figures(answers.layers))) if (key in seen.keys && seen.keys[key] !== figure) said.push(`the ${key} key does not show ${figure}`);
  /* The opened layer's dials and the hour under them are that subject's own values at each distance. */
  const subject = answers.issues.issues[(answers.layers.layers.find(l => l.key === seen.layer) || {}).issue];
  if (subject) {
    for (const [d, text] of Object.entries(seen.dials)) { const v = print(subject.stack[d].value, subject.dp); if (text !== v) said.push(`the ${seen.layer} dial for ${d} shows ${text} and the node says ${v}`); }
    for (const [d, text] of Object.entries(seen.hours)) { const v = subject.series[d].at(-1), want = v == null ? 'no reading' : print(v, subject.dp); if (text !== want) said.push(`the last ${seen.layer} hour for ${d} shows ${text} and the node says ${want}`); }
    dials += Object.keys(seen.dials).length + Object.keys(seen.hours).length;
  }
  if (subject && seen.day) {
    const { peak, top } = spanOf(subject);
    if (peak > top && !seen.overs.includes(print(peak, subject.dp))) said.push(`an hour cut with no figure: ${print(peak, subject.dp)}`);
    if (peak <= top && seen.overs.length) said.push(`an hour cut with no need: ${only(seen.overs)}`);
  }
  const marks = scaleFaults(seen.marks, subject, answers.layers.tz || HERE);
  if (marks.length) said.push(`a scale figure that fits no scale: ${only(marks)}`);
  if (seen.broken.length) said.push(`a broken word: ${only(seen.broken)}`);
  if (seen.spill.length) said.push(`off the side: ${only(seen.spill)}`);
  return said;
}

/* ---- the nodes and the pages ---- */
const servers = [], failed = [], START = 60e3;
const fail = (where, what) => failed.push(`${where}: ${what}`);
async function serve(kind, packs) {
  const p = spawn('python3', ['tools/next_serve.py', '--kind', kind, '--packs', packs, '--port', '0'], { cwd: ROOT, stdio: ['ignore', 'pipe', 'pipe'] });
  servers.push(p);
  let errors = ''; p.stderr.on('data', d => { errors += d; });
  const no = what => new Error(`next_serve.py ${what}: ${errors.slice(-400) || 'it said nothing'}`);
  let late;
  const first = await Promise.race([once(p.stdout, 'data').then(d => String(d[0])), once(p, 'exit').then(() => { throw no('stopped'); }),
    new Promise((_, stop) => { late = setTimeout(() => stop(no(`gave no address in ${START / 1000} seconds`)), START); })]).finally(() => clearTimeout(late));
  const base = first.match(/http:\/\/[^\s/]+/)[0], answers = {};
  await Promise.all(['health', 'layers', 'issues', 'alerts', 'actions', 'packs', 'place/kilometre?cells=small', 'place/kilometre?cells=street', 'place/kilometre/plan', 'place/gaps', 'earth'].map(async k => { answers[k] = await (await fetch(`${base}/${k}`)).json(); }));
  /* what the foot of Now reads as well; a node without the pack, or without a model of its own, answers none */
  const more = ['forecast?hours=72', 'insights', 'predict', ...answers.layers.layers.map(l => `layers/${l.key}/hours`)], also = {};
  await Promise.all(more.map(async k => { const r = await fetch(`${base}/${k}`); if (r.ok) also[k] = await r.json(); }));
  return { kind, packs, base, answers, may: known({ ...answers, ...also }) };
}
let outside = 0, opened = 0;
async function open(browser, node, size, theme, more = {}, trouble = false) {
  const [width, height] = SIZES[size] || WIDTHS[size], where = `${node.kind}, ${node.packs} packs, ${size}, ${theme}`;
  const context = await browser.newContext({ viewport: { width, height }, timezoneId: HERE, ...more });
  await context.route('**/*', r => { if (new URL(r.request().url()).origin === node.base) return r.continue(); outside += 1; fail(where, `asked ${new URL(r.request().url()).host}`); return r.abort(); });
  if (node.folded) await context.route('**/layers*', r => r.fulfill({ json: node.answers.layers }));
  await context.addInitScript(([t]) => { localStorage.setItem('planetai_theme', t); localStorage.setItem('planetai_act', 'a-made-up-word'); }, [theme]);
  /* The drawing shown while the node is asked is ended the way a person ends it, with a key. checks/loading.mjs watches it whole. */
  await context.addInitScript(() => document.addEventListener('DOMContentLoaded', () => setTimeout(() => dispatchEvent(new KeyboardEvent('keydown', { key: 'Shift' })))));
  const page = await context.newPage();
  page.on('pageerror', e => fail(where, `threw ${e.message}`));
  /* A node with no model says so with a 404 on this one route, and one with no forecast pack on the other. The browser writes each down as an error of its own. */
  const quiet = node.packs === 'none' ? ['/ask/status', '/forecast'] : ['/ask/status'];
  const none = (url, status) => status === 404 && quiet.includes(new URL(url).pathname);
  if (!trouble) page.on('console', m => { if (m.type() === 'error' && !(/\b404\b/.test(m.text()) && none(m.location().url || node.base, 404))) fail(where, `console: ${m.text().slice(0, 160)}`); });
  if (!trouble) page.on('response', r => { if (r.status() >= 400 && !none(r.url(), r.status())) fail(where, `${r.status()} for ${new URL(r.url()).pathname}`); });
  await page.goto(`${node.base}/?layout=next`);
  await page.waitForSelector('.nx-key');
  await page.evaluate(() => document.fonts.ready);
  return { page, where, close: () => context.close() };
}
async function read(node, browser, size, theme) {
  const { page, where, close } = await open(browser, node, size, theme), said = new Set(), went = new Set();
  const say = async () => { const seen = await page.evaluate(look); faults(seen, node).forEach(x => said.add(x)); return seen; };
  await say();
  if (await page.evaluate(() => { const more = document.querySelector('.nx-key[data-more][aria-expanded="false"]'); if (more) more.click(); return !!more; })) await say();
  for (const key of await page.evaluate(() => [...document.querySelectorAll('.nx-key[data-layer]')].map(k => k.dataset.layer))) {
    const at = await page.evaluate(k => {
      document.documentElement.style.scrollBehavior = 'auto';
      const b = [...document.querySelectorAll('.nx-key')].find(x => x.dataset.layer === k);
      b.scrollIntoView({ block: 'end' }); b.click();
      return [document.querySelector('#nx-open').getBoundingClientRect().top, innerHeight];
    }, key);
    if (!(at[0] > -40 && at[0] < at[1] - 80)) said.add(`pressing ${key} opens it out of sight`);
    const { layer } = await say();
    if (layer === key) { opened += 1; went.add(key); } else said.add(`pressing ${key} opens ${layer || 'nothing'}`);
  }
  const missed = node.answers.layers.layers.map(l => l.key).filter(k => !went.has(k));
  if (missed.length) said.add(`never opened: ${only(missed)}`);
  said.forEach(x => fail(where, x));
  await close();
}

/* ---- what a finger can press, on a phone 390 px wide ---- */
const FINGER = [24, 44], HAND = { viewport: { width: 390, height: 844 } };       // at least this wide and this high
/* Runs in the browser. From the middle of each thing that can be pressed it walks out until something else would take the
   press, so it measures what a finger finds and not what is drawn. The one pixel added is the middle. Then nine
   points over what is drawn must not belong to another thing that can be pressed. */
function touch([wide, high, inside]) {
  const said = new Set(), press = ':is(a[href], button, summary, input, textarea)';
  document.documentElement.style.scrollBehavior = 'auto';
  for (const el of document.querySelectorAll(`${inside} ${press}`)) {
    if (el.disabled || el.closest('.nx-skip') || !el.checkVisibility({ checkVisibilityCSS: true })) continue;
    el.scrollIntoView({ block: 'center' });
    const r = el.getClientRects()[0], x = r.left + r.width / 2, y = r.top + r.height / 2;
    const taker = (dx, dy) => { const hit = document.elementFromPoint(x + dx, y + dy); return hit && hit.closest(press); };
    const reach = (dx, dy, most) => { let n = 0; while (n < most && taker(dx * (n + 1), dy * (n + 1)) === el) n += 1; return n; };
    const across = reach(-1, 0, wide) + reach(1, 0, wide) + 1, up = reach(0, -1, high) + reach(0, 1, high) + 1;
    const name = `"${(el.innerText || el.getAttribute('aria-label') || el.id).trim().split('\n')[0].slice(0, 40)}"`;
    if (across < wide || up < high) said.add(`${name} gives a finger ${across < wide ? `${across} px across` : `${up} px up and down`}`);
    const over = [-1, 0, 1].flatMap(i => [-1, 0, 1].map(j => taker(i * (r.width / 2 - 1), j * (r.height / 2 - 1)))).find(t => t && t !== el);
    if (over) said.add(`${name} is partly under "${over.innerText.trim().slice(0, 40)}"`);
  }
  return [...said];
}
async function finger(browser, node) {
  const { page, where, close } = await open(browser, node, 'phone', 'dark', HAND), said = new Set();
  const say = async inside => (await page.evaluate(touch, [...FINGER, inside])).forEach(x => said.add(x));
  await say('body');
  for (const { key } of node.answers.layers.layers) {
    await page.evaluate(k => { const b = document.querySelector(`.nx-key[data-layer="${k}"]`); if (b) b.click(); }, key);
    await say('#nx-open');
  }
  said.forEach(x => fail(`${where}, 390 px`, x));
  await close();
}

/* ---- by keyboard alone, from the bar to an answered ask ---- */
async function keyboard(browser, node) {
  const { page, close } = await open(browser, node, 'laptop', 'dark'), where = 'keyboard alone';
  const on = () => page.evaluate(() => { const a = document.activeElement, d = a.dataset; return { tag: a.tagName, id: a.id, layer: d.layer, answer: d.answer, key: d.key || '', text: a.innerText || '' }; });
  const to = async (what, test) => { for (let i = 0; i < 90; i++) { await page.keyboard.press('Tab'); if (test(await on())) return true; } fail(where, `Tab never reaches ${what}`); return false; };
  const asks = Object.entries(node.answers.issues.issues).find(([, i]) => (i.asking || []).some(a => a.event_id != null));
  const layer = node.answers.layers.layers.find(l => l.issue === asks[0]).key;
  if (await to('the bar', a => a.tag === 'A' || a.tag === 'BUTTON') && await to('the asking layer', a => a.layer === layer)) {
    await page.keyboard.press('Enter');
    if (await to('an answer', a => a.answer === 'done')) {
      await page.keyboard.press('Enter'); await page.keyboard.type('A neighbour'); await page.keyboard.press('Enter');
      await page.waitForSelector('.nx-took', { timeout: 5000 }).catch(() => fail(where, 'the answer is not on the page'));
      const a = await on();
      if (!a.key.startsWith('took') || !a.text.includes('A neighbour')) fail(where, `after the answer the keyboard stands on ${a.tag} ${a.key}`);
    }
  }
  await close();
}
/* With less motion asked for, nothing moves behind any door. */
async function motion(browser, node, door) {
  const { page, close } = await open(browser, node, 'laptop', 'dark', { reducedMotion: 'reduce' });
  await press(page, `[data-door="${door}"]`); await page.waitForLoadState('networkidle');
  const moving = await page.evaluate(() => [...document.querySelectorAll('*')].filter(e => { const s = getComputedStyle(e); return parseFloat(s.transitionDuration) > 0 || (s.animationName !== 'none' && parseFloat(s.animationDuration) > 0); }).length + document.getAnimations().length);
  if (moving) fail(`less motion, ${node.kind}, ${door}`, `${moving} things still move`);
  if (await page.evaluate(() => [...document.querySelectorAll('button')].some(b => b.checkVisibility() && /^Moving\b/.test(b.innerText)))) fail(`less motion, ${node.kind}, ${door}`, 'a key says it moves');
  await close();
}
/* A node that stops answering, one that keeps its readings private, and one that turns down the token this screen has. */
async function trouble(browser, node) {
  const no = (status, error) => r => r.fulfill({ status, json: { error } });
  const states = {
    'a silent node': ['**/*', r => r.abort(), ['did not answer', 'last read'], ['this hour']],
    'a private node': ['**/layers*', no(403, 'this node is set to SHARE_LEVEL=off'), ['SHARE_LEVEL=off'], ['this hour']],
    'a token turned down': [/\/(alerts|actions)/, no(401, 'no'), ['did not accept the token', 'this hour'], []],
  };
  for (const [name, [path, answer, want, never]] of Object.entries(states)) {
    const { page, close } = await open(browser, node, 'phone', 'dark', {}, true);
    await page.route(path, answer);
    const now = await page.evaluate('NX.load().then(() => new Promise(r => setTimeout(r, 50))).then(() => ({ text: document.body.innerText, wide: document.documentElement.scrollWidth > innerWidth, buttons: [...document.querySelectorAll("#nx-open [data-answer], #nx-first [data-answer]")].filter(b => b.getClientRects().length).length }))');
    for (const w of want) if (!now.text.includes(w)) fail(name, `the page does not say "${w}"`);
    for (const w of never) if (now.text.includes(w)) fail(name, `the page still says "${w}"`);
    if (now.wide) fail(name, 'something runs off the side');
    if (name !== 'a silent node') {
      if (now.buttons) fail(name, 'the page still offers an answer it cannot send');
      /* A screen that can only read has the key in the bar; a node that shuts its readings has the form open already. */
      if (await page.evaluate(() => !document.querySelector('#nx-unlocker').hidden)) await press(page, '#nx-unlocker');
      await page.waitForSelector('#nx-act', { state: 'visible', timeout: 5000 }).catch(() => fail(name, `there is no way to unlock: ${now.text.slice(0, 40)}`));
    }
    await close();
  }
}
async function zone(browser, node) {
  const words = await Promise.all([HERE, AWAY].map(async timezoneId => { const o = await open(browser, node, 'laptop', 'dark', { timezoneId }); await o.page.waitForLoadState('networkidle'); const t = await o.page.evaluate(() => document.body.innerText); await o.close(); return t.split('\n'); }));
  const other = words[0].findIndex((l, i) => l !== words[1][i]);
  if (other >= 0) fail('another time zone', `"${words[0][other]}" became "${words[1][other]}"`);
}
/* ---- the doors: each one built opens by its link, one heading at a time, inside the page ---- */
const atDoor = name => {
  const said = [], seen = sel => [...document.querySelectorAll(sel)].filter(e => e.getClientRects().length);
  const open = seen('.nx-door').map(e => e.id.slice(3)), heads = seen('h1').length, wide = document.documentElement.scrollWidth - innerWidth;
  if (open.join() !== name) said.push(`the ${name} door shows ${open.join(' and ') || 'nothing'}`);
  if (heads !== 1) said.push(`${name} has ${heads} headings of the first level`);
  if (wide > 0) said.push(`${name} runs ${wide} px off the side`);
  const now = [...document.querySelectorAll('[data-door][aria-current]')].map(a => a.dataset.door).join();
  if (now !== name) said.push(`the bar marks ${now || 'nothing'} while ${name} is open`);
  return said;
};
/* On a phone part of the bar waits behind "more": a key that is not on the screen is opened first, as a hand would. */
async function press(page, key) {
  if (!(await page.isVisible(key)) && await page.isVisible('#nx-opener')) await page.click('#nx-opener');
  await page.click(key);
}
async function doors(browser, node, size) {
  const { page, where, close } = await open(browser, node, size, 'dark');
  const all = await page.evaluate(() => [...document.querySelectorAll('[data-door]')].map(a => [a.dataset.door, a.getAttribute('href')]));
  const built = all.filter(([name, href]) => href === `#${name}`).map(([name]) => name), told = await page.evaluate(() => { const o = document.querySelector('#nx-old'); return o.hidden ? '' : o.textContent.toLowerCase(); });
  if (!built.includes('now')) fail(where, 'the link to now leads out of the page');
  for (const [name] of all) if (told.includes(name) === built.includes(name)) fail(where, `the line about today's page is wrong about ${name}`);
  for (const name of [...built.filter(n => n !== 'now'), 'now']) {
    if (await page.evaluate(() => location.hash === '#wall')) await page.keyboard.press('Escape');     // the Wall covers the bar
    await press(page, `[data-door="${name}"]`);
    /* the address changes first and the page follows it a moment later; a door that never shows is found below */
    await page.waitForFunction(n => location.hash === `#${n}` && document.querySelector(`#nx-${n}`).getClientRects().length, name, { timeout: 5000 }).catch(() => {});
    (await page.evaluate(atDoor, name)).forEach(x => fail(where, x));
  }
  await close();
}
/* What one tab checks of itself: tools/checks/<tab>.mjs exports run(page, kind), given the page open at that door, and
   answers with what it found wrong, a line for each. The file has the door's name; one for a part of a door says which
   with `export const door = '<its door>'`, one that wants the graphics card says `export const alone = true`,
   and one that times what it draws says `speed = true`: it runs alone too, in the speed part. */
const TABS = readdirSync(new URL('checks/', import.meta.url)).filter(f => f.endsWith('.mjs')).map(f => f.slice(0, -4));
async function tab(browser, node, size, name, theme = 'dark') {
  const { run, door = name } = await import(new URL(`checks/${name}.mjs`, import.meta.url)), { page, where, close } = await open(browser, node, size, theme);
  await press(page, `[data-door="${door}"]`);
  (await run(page, node.kind).catch(e => [e.message.split('\n')[0]])).forEach(x => fail(`${where}, ${name}`, x));
  await close();
}
/* The faults a tab's own check says it finds, `export const spoils`, each made on a page just opened. */
async function spoilTab(browser, node, name) {
  const { run, door = name, spoils = {} } = await import(new URL(`checks/${name}.mjs`, import.meta.url));
  for (const [fault, [change, want]] of Object.entries(spoils)) {
    const { page, close } = await open(browser, node, 'laptop', 'dark');
    await press(page, `[data-door="${door}"]`); await page.waitForLoadState('networkidle');
    await page.evaluate(change);
    if (!(await run(page, node.kind)).join(' ').includes(want)) fail(`the ${name} check itself`, `${fault} was not found`);
    await close();
  }
}
/* ---- the check checks itself: each of these is a fault somebody could make ---- */
async function spoil(browser, node) {
  const { page, close } = await open(browser, node, 'phone', 'dark');
  const key = Object.keys(figures(node.answers.layers))[0];
  const ways = {
    'a figure changed': [`document.querySelector('.nx-key[data-layer="${key}"]').innerHTML = '<b>98,765.4</b>'`, ['did not send', 'does not show']],
    'a figure below zero': [`{ const b = document.querySelector('.nx-key[data-layer="${key}"] .nx-kf b'); b.textContent = '-' + b.textContent; }`, ['does not show']],
    'a dial one off': [`{ const b = document.querySelector('.nx-fig b'); b.textContent = b.textContent.replace(/\\d$/, n => (Number(n) + 1) % 10); }`, ['dial for']],
    'an hour one off': [`{ const b = document.querySelector('.nx-r[data-distance] b'); b.textContent = b.textContent.replace(/\\d$/, n => (Number(n) + 1) % 10); }`, ['hour for']],
    'a new mark': [`document.querySelector('[data-mark]').textContent = '-7'`, ['fits no scale']],
    'the last hour under another time': [`document.querySelector('.nx-now-t').textContent = '${clock(node.answers.layers.tz || HERE).format(new Date(node.answers.layers.as_of)).slice(-5)}'`, ['fits no scale']],
    'an hour up the side': [`document.querySelector('.nx-ay').textContent = '07'`, ['fits no scale']],
    'a figure among the hours': [`document.querySelector('.nx-ax:not(.nx-ay):not(.nx-now-t)').textContent = '30'`, ['fits no scale']],
    'a cut hour without its figure': [`document.querySelector('.nx-over').remove()`, ['cut with no figure']],
    'a word broken': [`document.querySelector('#nx-head').style.cssText = 'width: 2ch; word-break: break-all'`, ['broken word']],
    'a wide box': [`document.querySelector('#nx-head').style.cssText = 'width: 900px'`, ['off the side']],
  };
  for (const [name, [change, want]] of Object.entries(ways)) {
    await page.reload(); await page.waitForSelector('.nx-fig b');
    /* Changed and read in one go: the page draws its keys again when the shapes arrive, and that would put the right figure back. */
    const said = faults(await page.evaluate(`${change};\n(${look})()`), node).join(' ');
    for (const w of want) if (!said.includes(w)) fail('the check itself', `${name} was not found`);
  }
  for (const [name, [style, want]] of Object.entries({
    'a link too short for a finger': ['.nx-note a::after { content: none; }', '"Open the earlier page" gives a finger'],
    'a link that covers another': ['.nx-note a::after { inset: -900px 0; }', 'partly under'],
  })) {
    await page.reload(); await page.waitForSelector('.nx-fig b'); await page.addStyleTag({ content: style });
    if (!(await page.evaluate(touch, [...FINGER, 'body'])).join(' ').includes(want)) fail('the check itself', `${name} was not found`);
  }
  for (const [name, [change, want]] of Object.entries({
    'two doors open': [`document.querySelector('#nx-data').hidden = false`, 'the now door shows now and data'],
    'a second heading': [`document.querySelector('#nx-now').append(Object.assign(document.createElement('h1'), { textContent: 'x' }))`, '2 headings'],
    'a door too wide': [`document.querySelector('#nx-head').style.width = '900px'`, 'px off the side'],
    'the wrong door marked': [`document.querySelector('[data-door="map"]').setAttribute('aria-current', 'page')`, 'the bar marks now,map'],
  })) {
    await page.reload(); await page.waitForSelector('.nx-fig b');
    if (!(await page.evaluate(`${change};\n(${atDoor})('now')`)).join(' ').includes(want)) fail('the check itself', `${name} was not found`);
  }
  await close();
}

const from = Date.now();
/* What is timed is drawn by the machine's graphics card, as a reader's browser does. Without this the test browser draws on the processor. */
const CARD = process.platform === 'darwin' ? { args: ['--use-angle=metal'] } : {};
let chromium, browser, timing;
try {
  ({ chromium } = await import(process.env.PLAYWRIGHT_ENTRY));
  browser = await chromium.launch();
  const nodes = await Promise.all(['home', 'community'].flatMap(k => ['own', 'all', 'none'].map(p => serve(k, p))));
  const home = nodes[0], answering = await serve('home', 'own');
  const jobs = nodes.flatMap(n => Object.keys(SIZES).flatMap(s => ['dark', 'paper'].map(t => () => read(n, browser, s, t))));
  jobs.push(...nodes.map(n => () => finger(browser, n)));
  jobs.push(() => keyboard(browser, answering), () => trouble(browser, home), () => zone(browser, home), () => spoil(browser, home));
  const alone = [], apart = {}, times = {}, behind = new Set();
  for (const t of TABS) { const own = await import(new URL(`checks/${t}.mjs`, import.meta.url)); if (own.speed) times[t] = 0; apart[t] = own.alone; behind.add(own.door || t); }
  for (const n of nodes.filter(n => n.packs === 'own')) for (const d of behind) jobs.push(() => motion(browser, n, d));
  if (SPEED) jobs.length = 0;
  const add = (t, job) => {
    if (t in times) { if (PART !== 'page') alone.push(async () => { const had = timings.readings; await job(timing); times[t] += timings.readings - had; }); }
    else if (!SPEED) (apart[t] ? alone : jobs).push(() => job(apart[t] ? timing : browser));
  };
  for (const t of TABS) add(t, b => spoilTab(b, home, t));
  for (const n of nodes.filter(n => n.packs === 'own')) for (const w of Object.keys(WIDTHS)) {
    if (!SPEED) jobs.push(() => doors(browser, n, w));
    for (const t of TABS) add(t, b => tab(b, n, w, t));
  }
  for (const n of nodes.filter(n => n.packs !== 'own')) for (const w of ['phone', 'laptop']) for (const theme of ['dark', 'paper']) for (const t of TABS) add(t, b => tab(b, n, w, t, theme));
  /* No pack here fills the list, so nothing waits behind "more" on these nodes. This one is the first with its last two layers folded away. */
  const all = home.answers.layers.layers, folded = { ...home, packs: 'folded', folded: true, answers: { ...home.answers, layers: { ...home.answers.layers, layers: all.map((l, i) => ({ ...l, more: i >= all.length - 2 })) } } };
  if (!SPEED) jobs.push(() => read(folded, browser, 'phone', 'dark'), () => read(folded, browser, 'laptop', 'paper'));
  const count = jobs.length + alone.length;
  const work = async list => { for (let job = list.shift(); job; job = list.shift()) await job().catch(e => fail('the check', e.message.split('\n')[0])); };
  await Promise.all(Array.from({ length: AT_ONCE }, () => work(jobs)));
  /* one at a time, each in a browser of its own, with the other one shut */
  await browser.close();
  while (alone.length) { timing = await chromium.launch(CARD); await work([alone.shift()]); await timing.close(); }
  if (PART !== 'page') for (const [t, n] of Object.entries(times)) if (!n) fail(`the ${t} check itself`, 'it timed nothing');
  if (outside) fail('outside the node', `${outside} requests`);
  const lines = [...new Set(failed)];
  lines.slice(0, 40).forEach(l => console.log('  ' + l));
  if (SPEED) verdict(ending(lines, timings));
  else console.log(lines.length ? `next check: FAIL, ${lines.length} faults` : `next check: PASS, ${count} jobs, ${opened} layers opened, ${dials} dials and hours compared, in ${Math.round((Date.now() - from) / 1000)} s, 0 requests outside the node`);
  if (!SPEED) process.exitCode = lines.length ? 1 : 0;
} catch (e) {
  if (!SPEED) throw e;
  verdict({ verdict: 'FAIL', why: `the run broke off: ${e.message.split('\n')[0]}` });
} finally {
  try { await Promise.all([browser?.close(), timing?.close()]); } finally { servers.forEach(p => p.kill('SIGTERM')); }
}
