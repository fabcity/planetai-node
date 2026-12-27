/* The drawing shown while the node is asked. It is run on a page of its own, loaded from the start, because every other
   check ends the drawing with a key before it looks. */
export const door = 'now';

/* In the page: what stands on the screen, read every twentieth of a second from the first script on. */
function watch() {
  const seen = window.seen = { shown: 0, gone: 0, names: 0, opened: [], faults: [], shift: 0 };
  new PerformanceObserver(l => { for (const e of l.getEntries()) if ((e.sources || []).some(x => x.node && String((x.node.nodeType === 1 ? x.node : x.node.parentElement)?.className).includes('nx-load'))) seen.shift += e.value; }).observe({ type: 'layout-shift', buffered: true });
  const note = what => { if (!seen.faults.includes(what)) seen.faults.push(what); };
  const look = () => {
    const root = document.querySelector('.nx-load'), now = performance.now();
    if (!root) { if (seen.shown && !seen.gone) seen.gone = now; return; }
    seen.shown ||= now;
    if (root.getAttribute('aria-hidden') !== 'true') note('the drawing is read aloud');
    if (document.activeElement && document.activeElement !== document.body && document.activeElement.id !== 'nx-again') note('the drawing moved the focus');
    if (document.documentElement.scrollWidth > innerWidth) note('the drawing runs off the side');
    const names = [...root.querySelectorAll('.nx-load-n')];
    seen.names = Math.max(seen.names, names.length);
    /* the list stands still while the pile opens; on their way to the page the names pass where they like */
    if (!root.querySelector('.nx-load-back') || root.style.clipPath || root.querySelector('.nx-load-say').style.visibility === 'hidden') return;
    if (names.length) seen.opened.push(root.querySelectorAll('.nx-load-s:not(.wait)').length);
    const boxes = names.map(n => n.getBoundingClientRect()).sort((a, b) => a.top - b.top);
    if (boxes.some(b => b.left < 0 || b.right > innerWidth || b.top < 0 || b.bottom > innerHeight)) note('a name is off the screen');
    if (boxes.some((b, i) => i && b.top < boxes[i - 1].bottom - 1)) note('two names lie on each other');
  };
  setInterval(look, 50);
}
/* the faults this check says it finds: each is made in the page it loads */
const WRONG = {
  left: () => setTimeout(() => document.body.append(Object.assign(document.createElement('div'), { className: 'nx-load-n' })), 6000),
  focus: () => { const t = setInterval(() => { const a = document.querySelector('.nx-load') && document.querySelector('a[href]'); if (a) { a.focus(); clearInterval(t); } }, 20); },
  moved: () => setTimeout(() => { const say = document.querySelector('.nx-load-say'); if (say) say.style.marginTop = '120px'; }, 1500),
};
export const spoils = {
  'a drawing left behind': ["sessionStorage.setItem('wrong', 'left')", 'left behind'],
  'a drawing that takes the focus': ["sessionStorage.setItem('wrong', 'focus')", 'moved the focus'],
  'a drawing that moves what is on the screen': ["sessionStorage.setItem('wrong', 'moved')", 'moved things'],
};

export async function run(page) {
  const said = [], size = page.viewportSize(), base = new URL(page.url()).origin;
  const { theme, wrong } = await page.evaluate(() => ({ theme: localStorage.getItem('planetai_theme'), wrong: sessionStorage.getItem('wrong') }));
  const layers = (await (await fetch(`${base}/layers`)).json()).layers.length;
  const fresh = async (more = {}) => {
    const context = await page.context().browser().newContext({ viewport: size, ...more });
    await context.addInitScript(t => { localStorage.setItem('planetai_theme', t); localStorage.setItem('planetai_act', 'a-made-up-word'); }, theme);
    await context.addInitScript(watch);
    if (wrong) await context.addInitScript(WRONG[wrong]);
    const p = await context.newPage();
    p.on('pageerror', e => said.push(`threw ${e.message}`));
    await p.goto(`${base}/?layout=next`);
    return p;
  };
  const there = p => p.evaluate(() => !!document.querySelector('.nx-load'));

  /* played to the end */
  const whole = await fresh();
  await whole.waitForFunction(() => window.seen.gone, null, { timeout: 15000 }).catch(() => said.push('the drawing never leaves'));
  await whole.waitForTimeout(wrong === 'left' ? 4000 : 300);
  const seen = await whole.evaluate(() => ({ ...window.seen, left: document.querySelectorAll('[class*="nx-load"]').length }));
  said.push(...seen.faults);
  if (!seen.shown) said.push('there is no drawing while the node is asked');
  if (seen.gone && seen.gone < 3000) said.push(`the drawing left after ${Math.round(seen.gone)} ms, under its hold`);
  if (seen.names !== layers) said.push(`the drawing names ${seen.names} layers and the node has ${layers}`);
  if (seen.opened.some((n, i) => n < seen.opened[i - 1])) said.push('a sheet closed again');
  if (seen.left) said.push(`${seen.left} pieces of the drawing were left behind`);
  if (seen.shift > 0.001) said.push(`the drawing moved things on the screen: ${seen.shift.toFixed(3)}`);
  await whole.context().close();

  /* a key, and a press on it, show the page at once */
  for (const [how, press] of [['a key', p => p.keyboard.press('Tab')], ['a press', p => p.mouse.click(size.width / 2, size.height / 2)]]) {
    const p = await fresh();
    await p.waitForSelector('.nx-load-n', { timeout: 5000 }).catch(() => said.push('no layer is named'));
    await press(p);
    if (await there(p)) said.push(`${how} leaves the drawing there`);
    if (how === 'a press' && await p.evaluate(() => document.activeElement !== document.body)) said.push('a press on the drawing moved the focus');
    await p.context().close();
  }

  /* with less motion there is no hold */
  const still = await fresh({ reducedMotion: 'reduce' });
  await still.waitForSelector('.nx-key');
  await still.waitForTimeout(200);
  if (await there(still)) said.push('with less motion the drawing still holds the page');
  await still.context().close();

  /* the node goes quiet and is asked again by hand: the page's own pile steps out to the middle */
  const quiet = await fresh();
  await quiet.waitForFunction(() => window.seen.gone, null, { timeout: 15000 }).catch(() => {});
  const asked = /\/(health|layers|issues)(\?|$)/;
  if (await quiet.evaluate(() => !document.getElementById('nx-again').hidden)) said.push('the key to ask again shows while the node answers');
  await quiet.route(asked, r => r.abort());
  await quiet.evaluate(() => NX.load());
  if (!await quiet.isVisible('#nx-again')) said.push('a silent node has no key to ask it again');
  else {
    await quiet.unroute(asked);
    let let_go; const held = new Promise(r => { let_go = r; });
    await quiet.route(asked, async r => { await held; await r.continue(); });
    const from = await quiet.evaluate(() => { scrollTo(0, 0); const b = document.querySelector('#nx-stack .nx-plate[data-layer]').closest('svg').getBoundingClientRect(); return { left: b.left, top: b.top, stack: document.getElementById('nx-stack').getBoundingClientRect().top }; });
    await quiet.focus('#nx-again');
    await quiet.keyboard.press('Enter');
    const start = await quiet.evaluate(() => { const e = document.querySelector('.nx-load-s'); if (!e) return null; const b = e.getBoundingClientRect(); return { left: b.left, top: b.top }; });
    if (!start) said.push('asking again draws nothing');
    else if (from.stack <= size.height * .75) {
      await quiet.waitForTimeout(700);
      const mid = await quiet.evaluate(() => { const e = document.querySelector('.nx-load-s'); if (!e) return null; const b = e.getBoundingClientRect(); return { left: b.left, top: b.top, full: document.querySelectorAll('.nx-load-s:not(.wait)').length }; });
      if (!mid) said.push('the drawing left before the node answered');
      else {
        if (Math.abs(mid.left - start.left) + Math.abs(mid.top - start.top) < 8) said.push('the pile does not step out of the page');
        if (mid.full) said.push(`${mid.full} sheets still hold the old figures while the node is asked`);
      }
    }
    let_go();
    await quiet.waitForFunction(() => !document.querySelector('.nx-load'), null, { timeout: 15000 }).catch(() => said.push('the drawing never leaves after asking again'));
    await quiet.waitForTimeout(300);
    const after = await quiet.evaluate(() => ({ left: document.querySelectorAll('[class*="nx-load"]').length, key: !document.getElementById('nx-again').hidden, focus: document.activeElement && document.activeElement.tagName }));
    if (after.left) said.push(`asking again left ${after.left} pieces of the drawing behind`);
    if (after.key) said.push('the key to ask again stays after the node answers');
    if (after.focus !== 'H1') said.push(`asking again left the focus on ${after.focus}`);
  }
  await quiet.context().close();
  return [...new Set(said)];
}
