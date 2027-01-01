/* The Wall: every scene fits its screen at full height, the keys work and go away, and a screen with no token shows
   plain hexagons. How quick a change of scene is: wall-scenes.mjs. */

/* Runs in the browser. What is wrong with the scene that is up now. */
function fits() {
  const said = [], wide = innerWidth, high = innerHeight, view = document.querySelector('#nx-wview'), r = view.getBoundingClientRect();
  const scene = view.querySelector('.nx-wscene'), k = scene ? scene.dataset.k : 'none';
  if (!scene) return ['no scene is on the screen'];
  if (Math.abs(r.width - wide) > 1 || Math.abs(r.height - high) > 1) said.push(`the Wall is ${Math.round(r.width)} by ${Math.round(r.height)} on a screen of ${wide} by ${high}`);
  const over = document.documentElement.scrollWidth - wide;
  if (over > 0) said.push(`${k}: ${over} px off the side`);
  const words = [...view.querySelectorAll('.nx-wfig, .nx-wsay, .nx-wsrc, .nx-wwhen, .nx-wband, .nx-wread, .nx-wplace')].filter(e => e.getClientRects().length);
  for (const e of words) {
    const b = e.getBoundingClientRect(), name = `${k}: ${e.getAttribute('class')}`;
    if (b.left < -1 || b.top < -1 || b.right > wide + 1 || b.bottom > high + 1) said.push(`${name} leaves the screen`);
    if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline') said.push(`${name} is wider than its place`);
  }
  for (const [i, a] of words.entries()) for (const b of words.slice(i + 1)) {
    if (a.contains(b) || b.contains(a)) continue;
    const p = a.getBoundingClientRect(), q = b.getBoundingClientRect();
    if (Math.min(p.right, q.right) - Math.max(p.left, q.left) > 2 && Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top) > 2) said.push(`${k}: ${a.getAttribute('class')} lies over ${b.getAttribute('class')}`);
  }
  return said;
}

/* The fault this check makes and then finds: tools/next_check.mjs runs it. */
export const spoils = {
  'a Wall that is stuck on its first scene': ["addEventListener('keydown', e => { if (e.key === 'ArrowRight') e.stopImmediatePropagation(); }, true)", 'never shown'],
};

const innerHeightOf = page => page.viewportSize().height;

export async function run(page) {
  const said = new Set(), add = l => l.forEach(x => said.add(x));
  await page.waitForSelector('#nx-wstage .nx-wsheet');
  await page.waitForLoadState('networkidle');
  await page.keyboard.press('Space');                                    // held, so a scene is read where it stands
  const until = (test, ms = 60000, arg = null) => page.waitForFunction(test, arg, { timeout: ms }).then(() => true, () => false);
  /* Until the node sends its scenes the Wall has one of its own, the sheets. A mark for each scene says they are in. If they
     never come, the scenes below are missed and said. */
  const sent = await page.evaluate(() => fetch('/wall').then(r => r.json()).then(j => j.scenes));
  await until(n => document.querySelectorAll('#nx-wstage .nx-wprog svg').length === n, 30000, sent.length);
  const seen = [], k = () => page.evaluate(() => (document.querySelector('.nx-wscene') || { dataset: {} }).dataset.k);
  for (let i = 0; i < 40; i++) {
    const now = await k();
    if (seen.includes(now)) break;
    seen.push(now);
    add(await page.evaluate(fits));
    add(await page.evaluate(() => { const art = document.querySelector('.nx-wart svg'), b = art && art.getBoundingClientRect(); return b && b.width > 40 && b.height > 40 ? [] : [`${document.querySelector('.nx-wscene').dataset.k}: no drawing is seen`]; }));
    await page.keyboard.press('ArrowRight');
  }
  const missed = sent.map(s => s.k).filter(x => !seen.includes(x));
  if (missed.length) said.add(`never shown: ${missed.join(', ')}`);
  const marked = sent.find(s => /<b>/.test((s.says || {}).en || ''));
  if (marked) {
    for (let i = 0; i < 40 && await k() !== marked.k; i++) await page.keyboard.press('ArrowRight');
    if (!await page.evaluate(() => document.querySelector('.nx-wsay').textContent.includes('<b>'))) said.add('the node\'s words are read as markup');
  }
  const bar = () => page.evaluate(() => document.querySelector('#nx-wview').dataset.bar);
  await page.mouse.move(40, 40); await page.mouse.move(60, 60);
  if (await bar() !== '1') said.add('the keys do not come back on a move');
  const small = await page.evaluate(() => [...document.querySelectorAll('.nx-wbar button, .nx-wbar a')].filter(e => { const r = e.getBoundingClientRect(), x = e.closest('.nx-wbar').getBoundingClientRect(); return r.height < 44 || r.width < 24 || r.left < x.left - 1 || r.right > innerWidth + 1; }).map(e => e.id));
  if (small.length) said.add(`keys too small or cut: ${small.join(', ')}`);
  const covered = () => page.evaluate(() => {
    const a = document.querySelector('.nx-wbar').getBoundingClientRect(), top = document.querySelector('.nx-wtop');
    if (getComputedStyle(top).visibility === 'hidden') return true;
    return [...top.querySelectorAll('p')].some(e => { const b = e.getBoundingClientRect(); return Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 2; });
  });
  if (await covered()) said.add('the keys lie over the header');
  await page.mouse.move(2, innerHeightOf(page) - 2);
  /* tests/test_next_wall.py holds how long they stay. The page counts twelve beats, and a busy
     machine can take more than a second for each, so here they only have to be gone within a minute. */
  if (!await until(() => document.querySelector('#nx-wview').dataset.bar === '0')) said.add('the keys do not go away');
  else if (!await until(() => getComputedStyle(document.querySelector('.nx-wbar')).opacity === '0')) said.add('the keys are still seen at rest');
  await page.keyboard.press('Tab');
  /* Any key brings them back for a moment; the one with the focus holds them after that. A key takes two pictures to show, and a busy
     machine can need seconds for each. */
  const lit = () => getComputedStyle(document.querySelector('.nx-wbar')).opacity === '1';
  if (!await page.evaluate(() => !!document.activeElement.closest('.nx-wbar'))) said.add('Tab does not reach the keys');
  else if (!await until(lit)) said.add('a key with the focus is not seen');
  else if (!await until(() => document.querySelector('#nx-wview').dataset.bar === '0')) said.add('the keys do not go away');
  else if (await until(() => getComputedStyle(document.querySelector('.nx-wbar')).opacity !== '1', 1500)) said.add('a key with the focus goes out of sight');

  /* the same screen with no token */
  const asked = [];
  page.on('request', r => { if (new URL(r.url()).pathname.startsWith('/frame/')) asked.push(r.url()); });
  await page.addInitScript(() => localStorage.removeItem('planetai_act'));
  await page.reload();
  await page.waitForSelector('#nx-wstage .nx-wscene');
  await page.waitForLoadState('networkidle');
  if (!await page.$('#nx-wstage .nx-wplain')) said.add('with no token the sheets are not plain hexagons');
  if (asked.length) said.add('with no token it asks for a sheet');
  add(await page.evaluate(fits));
  await page.keyboard.press('Escape');
  await page.waitForSelector('#nx-wview', { state: 'hidden', timeout: 3000 }).catch(() => said.add('Escape does not leave the Wall'));
  return [...said];
}
