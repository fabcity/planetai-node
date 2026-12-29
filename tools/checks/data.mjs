/* Data: every part says something, the longer ones open on a phone, an hour reads the same under a finger and under an
   arrow key, the petals are the node's own answers, and going quiet and coming back leaves the page as it was. */
const PARTS = ['read', 'week', 'who', 'age', 'ledger', 'use', 'now'];
export async function run(page) {
  const said = [], fault = x => said.push(x);
  const settled = () => page.waitForLoadState('networkidle').then(() => page.waitForTimeout(150));
  const week = () => page.locator('#nx-data-in-week').innerText({ timeout: 1000 }).then(t => t.trim().replace(/\s+/g, ' ').slice(0, 120), () => 'nothing');
  /* the page says it is asking until the node has answered: that sentence is not the week */
  await page.waitForFunction(() => { const e = document.querySelector('#nx-data-in-week'); return e && e.textContent.trim() && !e.textContent.includes('Asking the node'); }, null, { timeout: 30000 })
    .catch(async () => fault(`the week never arrived, its part says "${await week()}"`));
  await settled();
  for (const k of PARTS) {
    const open = page.locator(`#nx-data-${k} button[data-open]`);
    if (await open.isVisible()) await open.click();
  }
  await settled();
  for (const k of PARTS) {
    const words = await page.locator(`#nx-data-in-${k}`).innerText().catch(() => '');
    if (words.trim().length < 20) fault(`the part ${k} is empty`);
  }
  (await page.evaluate(() => {
    const out = [], door = document.querySelector('#nx-data'), shown = e => e.getClientRects().length;
    if (document.documentElement.scrollWidth > innerWidth) out.push('something runs off the side');
    for (const e of door.querySelectorAll('button, summary, a, input')) {
      const box = e.getBoundingClientRect();
      if (shown(e) && box.height < 43.5) out.push(`"${(e.textContent || e.type).trim().slice(0, 30)}" gives a finger ${Math.round(box.height)} px`);
    }
    for (const t of door.querySelectorAll('svg text')) {
      const box = t.getBoundingClientRect(), room = t.closest('.nx-d-screen, .nx-in').getBoundingClientRect();
      if (box.width && (box.left < room.left - 1 || box.right > room.right + 1)) out.push(`the drawn word "${t.textContent.slice(0, 30)}" is cut at the side`);
    }
    const layers = (NX.data.layers || {}).layers || [];
    for (const li of door.querySelectorAll('li[data-layer]')) {
      const l = layers.find(x => x.id === li.dataset.layer || x.key === li.dataset.layer), v = l && l.usable;
      if (!v) continue;
      for (const s of li.querySelectorAll('[data-q]')) {
        const real = v[s.dataset.q], want = real == null ? 'unsaid' : real ? 'yes' : 'no';
        if (s.dataset.v !== want) out.push(`${li.dataset.layer} draws ${s.dataset.q} as ${s.dataset.v}, the node says ${want}`);
      }
    }
    return out;
  })).forEach(fault);

  const range = page.locator('#nx-data input[data-week]').first();
  if (await range.count()) {
    const key = await range.getAttribute('data-week'), out = page.locator(`#nx-data-out-${key}`);
    await range.focus();
    for (let i = 0; i < 30; i++) await page.keyboard.press('ArrowLeft');
    const byKey = await out.textContent();
    await page.keyboard.press('ArrowLeft');
    if (await out.textContent() === byKey) fault('an arrow key does not move the hour');
    await page.keyboard.press('ArrowRight');
    const line = await page.locator(`#nx-data-cur-${key} line`).boundingBox(), plot = await page.locator(`[data-plot="${key}"]`).boundingBox();
    await page.mouse.move(plot.x + 2, plot.y + plot.height / 2);
    await page.mouse.move(line.x + line.width / 2, plot.y + plot.height / 2);
    const byFinger = await out.textContent();
    if (byFinger !== byKey) fault(`the same hour reads "${byFinger}" under the finger and "${byKey}" under the key`);
  } else if (await page.evaluate(() => NX.data.layers.layers.some(l => l.pack))) fault(`there is no hour to read, the week says "${await week()}"`);     // without a pack nothing is read every hour

  const rows = () => page.locator('#nx-data-in-now .nx-d-rows').innerText();
  if (await page.locator('#nx-data [data-quiet="P1D"]').count()) {
    const before = await rows();
    const press = async (q, want) => {
      await page.click(`#nx-data [data-quiet="${q}"]`);
      for (let i = 0; i < 50 && (await rows() === before) !== want; i++) await page.waitForTimeout(100);
      return (await rows() === before) === want;
    };
    if (!(await press('P1D', false))) fault('a day of quiet changes nothing');
    if (!(await press('', true))) fault('coming back does not put the page as it was');
  }
  return said;
}
