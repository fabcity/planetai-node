/* The Cells part of the Node tab. The same server answers every page of the run, so nothing here changes what it holds:
   a limit is drawn with the keys and reviewed, and the last press is left alone. */
export const door = 'node';

/* Nothing drawn after the drawing may lie over it, and a key on a phone is 44 px high. */
const look = () => {
  const said = [], map = document.querySelector('#nx-node-cells .nx-c-map').getBoundingClientRect();
  for (const e of document.querySelectorAll('#nx-node-cells :is(.nx-c-dock, .nx-c-list, .nx-c-count)')) {
    const r = e.getBoundingClientRect();
    if (r.width && r.height && r.left < map.right - 1 && r.right > map.left + 1 && r.top < map.bottom - 1 && r.bottom > map.top + 1) said.push(`${e.className} lies over the drawing`);
  }
  if (innerWidth <= 720) for (const b of document.querySelectorAll('#nx-node-cells :is(button, summary)')) {
    if (b.checkVisibility() && b.getBoundingClientRect().height < 43.5) said.push(`"${b.textContent.trim()}" is ${Math.round(b.getBoundingClientRect().height)} px high`);
  }
  if (document.documentElement.scrollWidth > document.documentElement.clientWidth + 1) said.push('the cells make the tab wider than the screen');
  return said;
};

export async function run(page, kind) {
  const said = [], part = page.locator('#nx-node-cells'), press = act => part.locator(`[data-cells-do="${act}"]`).first().click();
  const there = sel => part.locator(sel).first().waitFor({ timeout: 8000 }).then(() => true, () => false);
  if (!(await there('.nx-c-count'))) return ['the cells never arrived'];
  const read = async () => said.push(...(await page.evaluate(look)));
  if (page.viewportSize().width <= 390) await page.setViewportSize({ width: 375, height: 812 });
  await read();
  if (kind !== 'community') {
    const six = await part.locator('.nx-c-six li').count();
    if (six !== 6) said.push(`a private node shows ${six} cells to add or give back, not 6`);
    if (await part.locator('[data-cells-do="mode-draw"]').count()) said.push('a private node is offered a limit');
    return said;
  }
  let posted = 0;
  page.on('request', r => { if (r.method() === 'POST' && r.url().endsWith('/place/cells')) posted++; });
  await press('mode-draw');
  const surface = part.locator('[data-cells-do="surface"]');
  const key = async (name, times = 1) => { for (let i = 0; i < times; i++) await surface.press(name); };
  await key('Shift+ArrowLeft', 2); await key('Shift+ArrowUp', 2); await key('Enter');
  await key('Shift+ArrowRight', 4); await key('Enter');
  await key('Shift+ArrowDown', 3); await key('Enter');
  await key('Shift+ArrowLeft', 4); await key('Enter');
  await key('Backspace'); await key('Enter');
  await key('c');
  if (!(await there('[data-cells-do="rule-touch"] span'))) return [...said, 'a limit drawn with the keys is never counted'];
  await read();
  await press('review');
  if (!(await there('.nx-c-tick'))) return [...said, 'the review of a drawn limit lists no cell'];
  await read();
  const ticks = await part.locator('.nx-c-tick').count();
  await part.locator('.nx-c-tick').first().click();
  const words = await part.locator('[data-cells-do="add"]').textContent();
  if (ticks > 2 && !words.includes(`${ticks - 1} cells`)) said.push(`${ticks - 1} cells are ticked and the key says "${words}"`);
  if (posted) said.push('the cells were sent before the last press');
  await press('cancel');
  if (!(await part.locator('.nx-c-limit').count())) said.push('the limit is gone after "Not now"');
  await press('mode-take');
  if (!(await there('.nx-c-why li'))) said.push('at nineteen cells, nothing says why none can be taken away');
  await read();
  return said;
}
