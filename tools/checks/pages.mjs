/* A household's own pages: made from the bar, one sheet a layer with the node's own figures, ordered and deleted by
   finger and by keys, kept through a reload and read by today's page. A broken store gives no pages and no fault. */
export const door = 'now';

const wide = page => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
const small = page => page.$$eval('#nx-pages a, #nx-pages button, #nx-pages input, #nx-p button, #nx-p input, #nx-p select',
  all => all.map(e => ({ e: e.textContent || e.name, b: e.getBoundingClientRect() })).filter(x => x.b.width && (x.b.width < 43.5 || x.b.height < 43.5)).map(x => `${x.e} ${Math.round(x.b.width)}x${Math.round(x.b.height)}`));
const places = page => page.$$eval('.nx-pg-what b', a => a.map(b => b.textContent));

export async function run(page) {
  const said = [], base = new URL(page.url()).origin, name = 'The <b> garden by the back door';
  /* With no page yet the key stands beside the doors, and the unlock key does not break a laptop's bar in two. */
  const size = page.viewportSize();
  if (size.width > 1180) await page.setViewportSize({ width: 1280, height: size.height });
  const bar = await page.evaluate(() => {
    const top = s => Math.round(document.querySelector(s).getBoundingClientRect().top), unlock = document.querySelector('#nx-unlocker'), was = unlock.hidden,
      name = document.querySelector('.nx-name strong'), called = name.textContent;
    unlock.hidden = false;
    name.textContent = 'casa-del-mar-norte';
    const at = { doors: top('#nx-doors'), pages: top('#nx-pages'), tools: top('#nx-tools') };
    unlock.hidden = was;
    name.textContent = called;
    return { ...at, wide: innerWidth };
  });
  await page.setViewportSize(size);
  if (Math.abs(bar.pages - bar.doors) > 4) said.push(`the key for a new page is ${bar.pages - bar.doors} px under the doors`);
  if (bar.wide > 1180 && Math.abs(bar.tools - bar.doors) > 4) said.push(`with the unlock key the bar is in two rows, ${bar.tools - bar.doors} px apart`);
  await page.click('#nx-pages [data-newpage]');
  await page.fill('#nx-pg-new', name);
  await page.press('#nx-pg-new', 'Enter');
  await page.waitForSelector('#nx-p h1');
  const address = await page.evaluate(() => location.hash), kept = name.slice(0, 24);
  if (!address.startsWith('#p/')) said.push(`a new page is at ${address}`);
  if (await page.textContent('#nx-p h1') !== kept) said.push(`the page is headed ${await page.textContent('#nx-p h1')}`);
  if ((await page.$$('#nx-pages a[aria-current="page"]')).length !== 1) said.push('the bar does not mark the page');
  if (await page.$('[data-door][aria-current]')) said.push('a door is marked while a page is open');

  const layers = await page.evaluate(() => NX.data.layers.layers.map(l => ({ key: l.key, figure: l.figure ? NX.num(l.figure.value, l.figure.dp) : null })));
  if (layers.length < 3) return said;                          // a node with no pack has next to nothing to put on a page
  /* A choice made and not yet sent stays when the page is drawn again under it. */
  await page.selectOption('#nx-pg-layer', layers[2].key);
  await page.evaluate(() => {
    const all = JSON.parse(localStorage.getItem('planetai_pages_v1'));
    all[0].name = 'Drawn again';
    localStorage.setItem('planetai_pages_v1', JSON.stringify(all));
    dispatchEvent(new StorageEvent('storage', { key: 'planetai_pages_v1' }));
  });
  if (await page.textContent('#nx-p h1') !== 'Drawn again') said.push('a change from another tab is not shown');
  if (await page.inputValue('#nx-pg-layer') !== layers[2].key) said.push('a redraw loses the layer a person had chosen');
  await page.evaluate(n => {
    const all = JSON.parse(localStorage.getItem('planetai_pages_v1'));
    all[0].name = n;
    localStorage.setItem('planetai_pages_v1', JSON.stringify(all));
    dispatchEvent(new StorageEvent('storage', { key: 'planetai_pages_v1' }));
  }, kept);

  const added = layers.slice(0, 24);                             // the most places a page takes
  for (const l of added) {
    await page.selectOption('#nx-pg-layer', l.key);
    await page.click('#nx-p [data-add] [type="submit"]');
    await page.waitForSelector(`#nx-p .nx-key[data-layer="${l.key}"]`);
  }
  await page.waitForLoadState('networkidle');
  for (const l of added) {
    const shown = await page.$eval(`#nx-p .nx-key[data-layer="${l.key}"]`, k => (k.querySelector('.nx-kf b') || {}).textContent || null);
    if (shown !== l.figure) said.push(`${l.key} shows ${shown}, the node sent ${l.figure}`);
  }
  if ((await places(page)).length !== added.length) said.push('not as many places as layers added');
  if (await wide(page) > 0) said.push(`a full page runs ${await wide(page)} px off the side`);
  (await small(page)).forEach(x => said.push(`too small for a finger: ${x}`));

  const before = await places(page);
  await page.focus('#nx-p [data-down="0"]');
  await page.keyboard.press('Enter');
  const after = await places(page);
  if (after[1] !== before[0]) said.push('moving a place down by keys does nothing');
  if (!(await page.evaluate(() => document.querySelector('#nx-p').contains(document.activeElement)))) said.push('the keyboard is lost after moving a place');
  await page.click('#nx-p [data-off="0"]');
  if ((await places(page)).length !== added.length - 1) said.push('a place is not taken off');
  await page.click('#nx-p [data-back-place]');
  if ((await places(page)).join() !== after.join()) said.push('a place does not come back where it was');

  await page.reload();
  await page.waitForSelector('#nx-p .nx-pg-place');
  if ((await places(page)).join() !== after.join()) said.push('a reload loses the page');
  await page.click('#nx-p [data-delete]');
  if (await page.$('#nx-pages a')) said.push('a deleted page is still in the bar');
  await page.click('#nx-p [data-back-page]');
  if ((await places(page)).join() !== after.join()) said.push('a deleted page does not come back');

  await page.goto(`${base}/?layout=next${address}`);
  await page.waitForSelector('#nx-p .nx-key');
  const first = await page.getAttribute('#nx-p .nx-key', 'data-layer');
  await page.click(`#nx-p .nx-key[data-layer="${first}"]`);
  await page.waitForSelector(`#nx-stack .nx-key[data-layer="${first}"][aria-pressed="true"]`, { timeout: 5000 }).catch(() => said.push('a key on a page does not open its layer on Now'));

  await page.evaluate(() => localStorage.setItem('planetai_pages_v1', '{broken'));
  await page.goto(`${base}/?layout=next${address}`);
  await page.reload();
  await page.waitForSelector('#nx-p h1');
  if ((await page.$$('#nx-pages a')).length || !(await page.$('#nx-pages [data-newpage]'))) said.push('a broken store gives more than no pages');
  return said;
}
