/* The drawing shown while the node is asked. It is run on a page of its own, loaded from the start, because every other
   check ends the drawing with a key before it looks. */
export const door = 'now';

/* In the page: what stands on the screen, read every twentieth of a second from the first script on. */
function watch() {
  const seen = window.seen = { shown: 0, gone: 0, names: 0, opened: [], faults: [], shift: 0, named: 0, lay: 0 };
  new PerformanceObserver(l => { for (const e of l.getEntries()) if ((e.sources || []).some(x => x.node && String((x.node.nodeType === 1 ? x.node : x.node.parentElement)?.className).includes('nx-load'))) seen.shift += e.value; }).observe({ type: 'layout-shift', buffered: true });
  const note = what => { if (!seen.faults.includes(what)) seen.faults.push(what); };
  const look = () => {
    const root = document.querySelector('.nx-load'), now = performance.now();
    if (!root) { if (seen.shown && !seen.gone) seen.gone = now; return; }
    seen.shown ||= now;
    /* a page on its way arrives piece by piece: the drawing is read once its last piece is there, or the page is and it never came */
    const say = root.querySelector('.nx-load-say');
    if (!say) { if (document.readyState !== 'loading') note('the drawing has no words under its pile'); return; }
    if (root.getAttribute('aria-hidden') !== 'true') note('the drawing is read aloud');
    if (document.activeElement && document.activeElement !== document.body && document.activeElement.id !== 'nx-again') note('the drawing moved the focus');
    // from the first paint on: before it the styles are still arriving and the screen is empty
    if (performance.getEntriesByType('paint').length && document.documentElement.scrollWidth > innerWidth) note('the drawing runs off the side');
    const back = root.querySelector('.nx-load-back');
    if (root.style.clipPath || back?.style.clipPath.startsWith('inset')) note('an edge cuts through the page under the drawing');
    /* the page is seen through the drawing only once the box is gone or has found its place on the page */
    if (root.style.opacity && +root.style.opacity < 1 && +root.querySelector('.nx-load-scr')?.style.opacity !== 0) note('the closing box covers the page');
    /* the characters: inside the dark screen, only on a layer with an answer from the moment the layers are named, and gone before the pile leaves */
    const scr = root.querySelector('.nx-load-scr')?.getBoundingClientRect(), named = root.querySelector('.nx-load-n'), pile = [...root.querySelectorAll('.nx-load-s')];
    seen.named ||= named ? now : 0;
    const open = named && say.style.visibility !== 'hidden';
    const list = open ? [...NX.data.layers.layers].reverse() : [];
    // from the first paint on here too: a character without its style yet lies anywhere, and nobody sees it
    if (performance.getEntriesByType('paint').length) pile.forEach((sheet, i) => {
      if (open && list[i].figure && sheet.dataset.gone === '') seen.due = true;      // a layer with a figure took its drawing: characters came first
      const lit = [...sheet.querySelectorAll('i')].filter(c => +getComputedStyle(c).opacity > .01);
      if (!lit.length) return;
      if (!scr || lit.some(c => { const b = c.getBoundingClientRect(); return b.top < scr.top - 1 || b.bottom > scr.bottom + 1 || b.left < scr.left - 1 || b.right > scr.right + 1; })) note('a character is outside the dark screen');
      if (named && !open) note('characters leave with the pile');
      if (!open) return;
      const lie = lit.some(c => c.classList.contains('lie') && +getComputedStyle(c).opacity > .99);
      if (!NXPile.drawing(list[i]) || !list[i].figure) { note('characters fall on a layer the node has no answer for'); return; }
      if (lie) seen.lay++;
    });
    const names = [...root.querySelectorAll('.nx-load-n')];
    seen.names = Math.max(seen.names, names.length);
    /* the list stands still while the pile opens; on their way to the page the names pass where they like */
    if (!root.querySelector('.nx-load-back') || root.style.clipPath || say.style.visibility === 'hidden') return;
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
/* the same, in the style sheet or the script as the node sends them: the file, what is in it and what stands there instead */
const CHANGED = {
  stuck: ['next-loading.css', 'steps(3) infinite alternate', 'steps(3) infinite alternate paused'],
  quiet: ['next-loading.css', 'animation: nx-load-fall', 'animation: none'],
  high: ['next-loading.js', '(c.h * (c.own === undefined ? gap : c.own))', '(c.h * 9)'],
  anywhere: ['next-loading.js', 'if (!l.figure || !drawing(l)) return read(i);', ''],
  carried: ['next-loading.js', 'if (r.from.chars[i] && l.figure && drawing(l))', 'if (r.from.chars[i])'],
  none: ['next-loading.js', 'if (!l.figure || !drawing(l)) return read(i);', 'return read(i);'],
  silent: ['', '<div class="nx-load-say">', '<div>'], // the page itself, at /
};
export const spoils = {
  'nothing drawn before the scripts': ["sessionStorage.setItem('wrong', 'late')", 'nothing is drawn'],
  'a drawing left behind': ["sessionStorage.setItem('wrong', 'left')", 'left behind'],
  'a first drawing that stands still': ["sessionStorage.setItem('wrong', 'stuck')", 'the first drawing does not move'],
  'first characters that stand still': ["sessionStorage.setItem('wrong', 'quiet')", 'no character moves'],
  'characters that fall from outside the screen': ["sessionStorage.setItem('wrong', 'high')", 'outside the dark screen'],
  'characters on a layer with no answer': ["sessionStorage.setItem('wrong', 'anywhere')", 'no answer for'],
  'characters carried over to a layer with no answer': ["sessionStorage.setItem('wrong', 'carried')", 'no answer for'],
  'layers that fill with no characters': ["sessionStorage.setItem('wrong', 'none')", 'no characters come down'],
  'a drawing with no words': ["sessionStorage.setItem('wrong', 'silent')", 'no words under its pile'],
  'a drawing that takes the focus': ["sessionStorage.setItem('wrong', 'focus')", 'moved the focus'],
  'a drawing that moves what is on the screen': ["sessionStorage.setItem('wrong', 'moved')", 'moved things'],
};

export async function run(page) {
  const said = [], size = page.viewportSize(), base = new URL(page.url()).origin;
  const { theme, wrong } = await page.evaluate(() => ({ theme: localStorage.getItem('planetai_theme'), wrong: sessionStorage.getItem('wrong') }));
  const layers = (await (await fetch(`${base}/layers`)).json()).layers.length;
  const change = async context => {
    if (!CHANGED[wrong]) return;
    const [file, was, is] = CHANGED[wrong];
    await context.route(u => u.pathname.endsWith(`/${file}`), async route => {
      const res = await route.fetch(), body = await res.text();
      if (!body.includes(was)) said.push(`${file || 'the page'} no longer holds what this check changes in it`);
      await route.fulfill({ response: res, body: body.replace(was, is) });
    });
  };
  const fresh = async (more = {}, hash = '') => {
    const context = await page.context().browser().newContext({ viewport: size, ...more });
    await context.addInitScript(t => { localStorage.setItem('planetai_theme', t); localStorage.setItem('planetai_act', 'a-made-up-word'); }, theme);
    await context.addInitScript(watch);
    if (WRONG[wrong]) await context.addInitScript(WRONG[wrong]);
    await change(context);
    const p = await context.newPage();
    p.on('pageerror', e => said.push(`threw ${e.message}`));
    await p.goto(`${base}/?layout=next${hash}`);
    return p;
  };
  const there = p => p.evaluate(() => !!document.querySelector('.nx-load'));

  /* before any script: the page's own html and css draw it, and it moves, or stands still with less motion */
  const early = async (more = {}) => {
    const context = await page.context().browser().newContext({ viewport: size, ...more }), p = await context.newPage();
    await change(context);
    await p.route(/\.js(\?|$)/, r => wrong === 'late' ? r.fulfill({ contentType: 'text/javascript', body: "document.getElementById('nx-load')?.remove()" }) : r.abort());
    await p.goto(`${base}/?layout=next`);
    /* the whole page is in: a piece that is not there now was never sent, and the script cannot play the drawing without it */
    const lacks = await p.evaluate(() => document.getElementById('nx-load') ? [['.nx-load-scr', 'dark screen'], ['.nx-load-say', 'words under its pile']].filter(([c]) => !document.querySelector(`#nx-load ${c}`)).map(([, name]) => name) : []);
    if (lacks.length) { await context.close(); return { lacks }; }
    /* Eight readings in two seconds, and three of them have to differ. A machine that is held up can read the same moment of
       the climb each time, so a round that saw too little is read again, seven times at most, with other steps between. */
    let poses = [], chars = new Set(), first = null;
    for (let round = 0; round < 8; round++) {
      poses = []; chars = new Set();
      for (let i = 0; i < 8; i++) {
        poses.push(await p.evaluate(() => JSON.stringify([...document.querySelectorAll('#nx-load .nx-load-s')].filter(e => e.checkVisibility() && e.getBoundingClientRect().width > 40).map(e => Math.round(e.getBoundingClientRect().top)))));
        const at = await p.evaluate(() => {
          const scr = document.querySelector('#nx-load .nx-load-scr')?.getBoundingClientRect();
          const lit = [...document.querySelectorAll('#nx-load .nx-load-s i')].filter(c => +getComputedStyle(c).opacity > .01).map(c => c.getBoundingClientRect());
          return { all: lit.map(b => `${Math.round(b.left)},${Math.round(b.top)}`).join(' '), out: lit.filter(b => b.top < scr.top - 1 || b.bottom > scr.bottom + 1 || b.left < scr.left - 1 || b.right > scr.right + 1).length };
        });
        if (at.out) said.push('before the scripts are in a character is outside the dark screen');
        if (at.all) chars.add(at.all);
        await p.waitForTimeout(round ? 130 + 35 * i : 250);
      }
      first = first || poses[0];
      if (more.reducedMotion || (new Set(poses).size > 2 && chars.size > 2)) break;
    }
    const loose = await p.evaluate(() => [...document.querySelectorAll('#nx-back,.nx-note')].filter(e => e.checkVisibility({ visibilityProperty: true })).length);
    const wide = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    await context.close();
    return { sheets: JSON.parse(first).length, poses: new Set(poses).size, chars: chars.size, loose, wide };
  };
  const moving = await early();
  if (moving.lacks) return moving.lacks.map(name => `the drawing has no ${name}`);
  const pose = await early({ reducedMotion: 'reduce' });
  if (!moving.sheets || !pose.sheets) said.push('nothing is drawn before the scripts are in');
  else {
    if (moving.poses < 3) said.push('the first drawing does not move');
    if (moving.chars < 3) said.push('no character moves in the first drawing');
    if (pose.chars) said.push('with less motion there are characters in the first drawing');
    if (pose.poses > 1) said.push('with less motion the first drawing moves');
  }
  if (moving.loose) said.push('loose links show before the page is there');
  if (moving.wide > 0) said.push(`before the scripts are in the page runs ${moving.wide} px off the side`);

  /* played to the end */
  const whole = await fresh();
  await whole.waitForFunction(() => window.seen.gone, null, { timeout: 15000 }).catch(() => said.push('the drawing never leaves'));
  await whole.waitForTimeout(wrong === 'left' ? 4000 : 300);
  const seen = await whole.evaluate(() => ({ ...window.seen, left: document.querySelectorAll('[class*="nx-load"]').length }));
  said.push(...seen.faults);
  if (!seen.shown) said.push('there is no drawing while the node is asked');
  if (seen.due && !seen.lay) said.push('no characters come down on the layers the node has answered for');
  if (seen.gone && seen.gone < 3000) said.push(`the drawing left after ${Math.round(seen.gone)} ms, under its hold`);
  if (seen.names !== layers) said.push(`the drawing names ${seen.names} layers and the node has ${layers}`);
  if (seen.opened.some((n, i) => n < seen.opened[i - 1])) said.push('a sheet closed again');
  if (seen.left) said.push(`${seen.left} pieces of the drawing were left behind`);
  if (seen.shift > 0.001) said.push(`the drawing moved things on the screen: ${seen.shift.toFixed(3)}`);
  await whole.context().close();

  /* on a tab with no pile of its own the drawing leaves before the page comes */
  const other = await fresh({}, '#node');
  await other.waitForFunction(() => window.seen.gone, null, { timeout: 15000 }).catch(() => said.push('the drawing never leaves the Node tab'));
  said.push(...await other.evaluate(() => window.seen.faults));
  await other.context().close();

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
