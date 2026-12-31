/* The browser half of tools/shots.py, which starts it: open the page at one address, draw every door
   at both widths, and say which pictures have something wrong with them.

     node tools/shots.mjs <url> <out folder> [capture]

   PLAYWRIGHT_ENTRY is playwright's index.mjs, as a file: URL. PAI_TOKEN is a running node's admin token. */
import { mkdirSync } from 'node:fs';

const { chromium } = await import(process.env.PLAYWRIGHT_ENTRY);
const [URL_, OUT, CAPTURE = ''] = process.argv.slice(2);
const TOKEN = process.env.PAI_TOKEN || '';
const ORIGIN = new URL(URL_).origin;
const DOORS = ['now', 'place', 'node', 'data', 'setup', 'wall'];
const SCREENS = {
  1440: { viewport: { width: 1440, height: 900 } },
  390: { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true },
};
/* the code and the type of the page come from the node, never from another site */
const OWN = new Set(['document', 'script', 'stylesheet', 'font']);

/* software WebGL, so Place draws its map on a machine with no screen as it does on a laptop */
const browser = await chromium.launch({ args: ['--enable-unsafe-swiftshader'] });
let drawn = 0, bad = 0, share = '';

function address(layout) {
  const q = new URLSearchParams();
  if (CAPTURE) q.set('fixture', CAPTURE);
  if (layout) q.set('layout', layout);
  return `${URL_}/?${q}`;
}

/* the doors keep their loading screen in the page and switch it off; the phone page takes it out */
const opened = page => page.waitForFunction(() => { const a = document.querySelector('#asking');
  return !a || (document.querySelector('.view') && !a.classList.contains('on')); }, null, { timeout: 20000 });

/* One tab on one screen. What it throws, and what it asks another site for, is kept with it. */
async function open(width, token, layout, hash = '') {
  const ctx = await browser.newContext({ ...SCREENS[width], reducedMotion: 'reduce' });
  if (token) await ctx.addInitScript(t => localStorage.setItem('planetai_admin', t), token);
  const page = await ctx.newPage(), errors = [], outside = [];
  page.on('pageerror', e => errors.push(e.message));
  /* the page's own code and type have to arrive */
  page.on('response', r => {
    const at = new URL(r.url());
    if (at.origin === ORIGIN && r.status() >= 400 && OWN.has(r.request().resourceType())) errors.push(`${r.status()} ${at.pathname}`);
  });
  /* a pack that is off answers 404, and the browser logs that by itself: not the page's error */
  page.on('console', m => { if (m.type() === 'error' && !/^Failed to load resource/.test(m.text())) errors.push(m.text()); });
  await ctx.route(u => u.origin !== ORIGIN, r => {
    if (OWN.has(r.request().resourceType())) outside.push(new URL(r.request().url()).host);
    return r.abort();
  });
  await page.goto(address(layout) + hash, { waitUntil: 'load' });
  await opened(page).catch(() => errors.push('still loading after 20 seconds'));
  return { ctx, page, errors, outside };
}

/* What a door asks for after it opens has come in, and what it draws from that is on the page. */
async function settle(page) {
  await page.waitForLoadState('networkidle', { timeout: 8000 }).catch(() => {});
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(600);
}

/* Set up is a page of its own: going there and coming back from it are loads, the other doors a change of hash. */
async function goTo(page, door) {
  const there = await page.evaluate(() => document.body.dataset.view);
  if (there !== door && (door === 'setup' || there === 'setup')) {
    await page.goto(`${address(door === 'setup' ? 'setup' : 'doors')}#${door === 'setup' ? '' : door}`, { waitUntil: 'load' });
    await opened(page);
  } else await page.evaluate(d => { location.hash = d; }, door);
  await page.waitForFunction(d => document.body.dataset.view === d, door, { timeout: 5000 }).catch(() => {});
}

async function picture(tab, name, want, width) {
  const { page, errors, outside } = tab;
  const seen = await page.evaluate(sel => {
    const el = document.querySelector(sel);
    return { shown: !!el && el.getClientRects().length > 0, words: el ? el.innerText.trim().length : 0,
             sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth,
             height: document.documentElement.scrollHeight };
  }, want);
  const file = `${CAPTURE || 'node'}-${name}-${width}.jpg`;
  await page.screenshot({ path: `${OUT}/${file}`, fullPage: true, type: 'jpeg', quality: 80 });
  /* counted after the picture is taken, so what the page throws meanwhile counts too */
  const wrong = [
    !seen.shown && 'NOT ON SCREEN', seen.shown && seen.words < 40 && 'EMPTY',
    seen.sideways > 1 && `SCROLLS SIDEWAYS by ${seen.sideways}px`,
    outside.length && `ASKED ${[...new Set(outside)].join(', ')}`,
    errors.length && `ERROR: ${errors[0].slice(0, 160)}`,
  ].filter(Boolean);
  drawn++; if (wrong.length) bad++;
  console.log(`  ${wrong.length ? '✗' : '✓'} ${file.padEnd(48)} ${String(seen.height).padStart(6)}px tall  ${wrong.join('  ')}`);
  errors.length = 0; outside.length = 0;
}

/* Every door is drawn twice before its picture: a first draw can come out right and a second one lose something. */
async function round(token, tag = '') {
  await Promise.all([...Object.keys(SCREENS).map(async width => {
    const tab = await open(width, token, 'doors');
    for (const door of DOORS) { await goTo(tab.page, door); await settle(tab.page); }
    for (const door of DOORS) {
      await goTo(tab.page, door); await settle(tab.page);
      await picture(tab, door + tag, `.view[data-view="${door}"]`, width);
    }
    await tab.ctx.close();
  }), (async () => {
    /* no layout asked for: a node opens the new page, a capture without the sheets is sent on to the doors, and a phone's own page has a third name */
    const phone = await open(390, token, '');
    await phone.page.waitForSelector('#nx-now:not([hidden]) #nx-stack, .view[data-view="now"], #now-v', { timeout: 20000 }).catch(() => {});
    await settle(phone.page);
    await picture(phone, 'phone' + tag, '#nx-now:not([hidden]), .view[data-view="now"], #now-v', 390);
    await phone.ctx.close();
  })()]);
}

/* What a screen with no token gets from a node that shares nothing: the page says so, and offers the way in. */
async function refused() {
  for (const width of Object.keys(SCREENS)) {
    const tab = await open(width, '', 'doors');
    await tab.page.waitForSelector('#sunlock', { timeout: 8000 }).catch(() => {});
    await settle(tab.page);
    await picture(tab, 'private', '#setupv2:has(#sunlock)', width);
    await tab.ctx.close();
  }
}

mkdirSync(OUT, { recursive: true });
await round(TOKEN);
if (!CAPTURE && TOKEN) {
  /* The level the node says it is at decides which answer is right. At `off` a node running straight on this
     machine still answers its own loopback address, and no other. */
  const { runtime } = await fetch(`${URL_}/settings`).then(r => r.json());
  const level = (runtime.find(row => row.key === 'SHARE_LEVEL')?.value || 'off').trim().toLowerCase();
  const answer = await fetch(`${URL_}/issues`).then(r => r.status);
  const own = ['127.0.0.1', 'localhost', '[::1]'].includes(new URL(URL_).hostname);
  const right = level === 'open' ? answer === 200 : answer === 403 || (own && answer === 200);
  if (!right) share = `GET /issues with no token answers ${answer} at SHARE_LEVEL=${level}`;
  console.log(`\n  ${right ? '✓' : '✗'} with no token, at SHARE_LEVEL=${level}, GET /issues answers ${answer}:`);
  await (answer === 403 ? refused() : round('', '-notoken'));
}
await browser.close();
console.log(`\n  ${drawn} pictures in ${OUT}, ${bad} with something wrong${share && `, and ${share}`}`);
process.exit(bad || share || !drawn ? 1 : 0);
