/* Place, in a browser: the plan draws, a cell is taken by hand and by key and put down again, the dialog holds what it
   says it holds, nothing runs off the side, and dragging the plan stays quick. */
export const alone = true;   /* it times a drag, so nothing else is drawn beside it */
export async function run(page, kind) {
  const said = [], want = (ok, what) => { if (!ok) said.push(what); };
  const cells = () => page.locator('#nx-place-over polygon[data-n]');
  await page.waitForSelector('#nx-place-over polygon[data-n]', { timeout: 15000 }).catch(() => said.push('the plan never drew its cells'));
  if (said.length) return said;
  await page.waitForTimeout(400);
  const inked = () => page.evaluate(() => {
    const c = document.querySelector('#nx-place-cv'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
    for (let i = 3; i < d.length; i += 4) if (d[i]) return true;
    return false;
  });
  want(await inked(), 'the plan under the cells is blank');

  want(/^PLACE · \S/.test(await page.locator('#nx-place-kick').innerText({ timeout: 500 }).catch(() => '')), 'no line above the heading says where and when');

  /* the plan first, under its own name, with a scale and north; the cells by kind are the second view */
  want(await page.locator('#nx-place-view-plan[aria-pressed="true"]').count() === 1, 'the plan is not the view that opens');
  want(/the node's cell, \d+ m a side/.test(await page.locator('#nx-place-mine').innerText().catch(() => '')), "the node's cell is not named on the plan");
  want(await page.locator('#nx-place-scale').isVisible() && await page.locator('#nx-place-north').isVisible(), 'no scale or north mark');
  const marks = () => page.locator('#nx-place-legend .nx-pl-sign').evaluateAll(all => all.map(e => {
    const s = getComputedStyle(e);
    return [e.innerHTML, s.fill, s.fillOpacity, s.stroke, s.strokeWidth, s.strokeDasharray, s.opacity].join('|');
  }));
  const all = await marks();
  want(all.length > 5 && new Set(all).size === all.length, 'two entries of the legend share a mark');
  const picture = () => page.evaluate(() => document.querySelector('#nx-place-cv').toDataURL());
  const before = await picture();
  await page.click('#nx-place-view-cells');
  await page.waitForTimeout(200);
  want(await picture() !== before, 'the cells view draws the same as the plan');
  await page.click('#nx-place-view-plan');

  /* by key: in, along, taken, put down, and focus back on it */
  const first = page.locator('#nx-place-over polygon[tabindex="0"]');
  want(await first.count() === 1, 'not exactly one cell is in the tab order');
  await first.focus();
  await page.keyboard.press('ArrowRight');
  const at = await page.evaluate(() => document.activeElement.id);
  await page.keyboard.press('Enter');
  want(await page.locator(`#${at}[aria-pressed="true"]`).count() === 1, 'Enter did not take the cell the arrow reached');
  want(/Cell \d/.test(await page.locator('#nx-place-hand').innerText()), 'the column says nothing of the cell in hand');
  want(await page.evaluate(() => /#place\/cell\/\d+$/.test(location.hash)), 'the address does not name the cell');
  await page.locator('#nx-place-cellpic').waitFor({ state: 'visible', timeout: 5000 }).catch(() => said.push("the cell's own drawing never came"));
  want(await page.evaluate(() => {
    const svg = document.querySelector('#nx-place-cellpic'), ring = svg && svg.querySelector('.nx-pl-c-cell');
    if (!ring) return false;
    const box = svg.getBoundingClientRect(), m = ring.getScreenCTM();
    return [...ring.points].every(p => { const q = p.matrixTransform(m); return q.x > box.left && q.x < box.right && q.y > box.top && q.y < box.bottom; });
  }), 'a corner of the cell in hand lies outside its own drawing');
  want(await page.evaluate(() => {
    const label = document.querySelector('#nx-place-mine'), hex = document.querySelector('#nx-place-over [aria-pressed="true"]');
    if (label.hidden) return true;
    const a = label.getBoundingClientRect(), b = hex.getBoundingClientRect();
    return a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom;
  }), "the node cell's label lies over the cell in hand");
  await page.keyboard.press('Escape');
  want(await page.locator('#nx-place-over [aria-pressed="true"]').count() === 0, 'Escape did not put the cell down');
  want(await page.evaluate(() => document.activeElement.id) === at, 'focus did not return to the cell');

  /* use this cell */
  await page.keyboard.press('Enter');
  await page.click('[data-do="use"]');
  const answer = await page.evaluate(() => (NX.data.layers.layers.some(l => l.pack) ? 'cell' : 'no layer to ask for'));      // a node with no pack has none
  await page.waitForFunction(w => { const t = document.querySelector('#nx-place-request'); return t && t.value.includes(w); }, answer, { timeout: 5000 })
    .catch(() => said.push('the request never came'));
  const box = await page.locator('#nx-place-use').innerText();
  for (const w of ["Neither carries the cell's figures.", 'On the Map']) want(box.includes(w), `the dialog lacks "${w}"`);
  for (const kind of ['svg', 'png']) {
    const [file] = await Promise.all([page.waitForEvent('download', { timeout: 15000 }).catch(() => null), page.click(`#nx-place-use [data-save="${kind}"]`)]);
    want(file && file.suggestedFilename().endsWith('.' + kind) && !await file.failure(), `the ${kind} key saves no file`);
  }
  await page.keyboard.press('Escape');
  want(!await page.locator('#nx-place-use[open]').count(), 'Escape left the dialog open');
  want(await page.evaluate(() => document.activeElement.id) === at, 'focus did not return to the cell from the dialog');

  /* the other size: one key that comes closer until a cell is a finger wide */
  await page.click('[data-size="street"]');
  await page.waitForFunction(() => document.querySelectorAll('#nx-place-over polygon[data-n]').length > 60, null, { timeout: 10000 }).catch(() => said.push('the street cells never came'));
  const side = () => page.evaluate(() => { const r = document.querySelector('#nx-place-over polygon[data-n]').getBoundingClientRect(); return Math.min(r.width, r.height); });
  for (let i = 0; i < 3 && await side() < 44; i += 1) await page.locator('#nx-place-over').click({ position: { x: 60, y: 60 } }).catch(() => {});
  if (await page.locator('#nx-place-whole').isVisible()) {
    const r = await page.locator('#nx-place-plan').boundingBox();
    await page.mouse.move(r.x + r.width / 2, r.y + r.height / 2);
    const times = await page.evaluate(() => { globalThis.frames_ = []; let last = performance.now(); const tick = t => { frames_.push(t - last); last = t; if (frames_.length < 40) requestAnimationFrame(tick); }; requestAnimationFrame(tick); return true; });
    await page.mouse.down();
    for (let i = 1; i <= 30; i += 1) { await page.mouse.move(r.x + r.width / 2 + i * 4, r.y + r.height / 2 + i * 2); await page.waitForTimeout(16); }
    await page.mouse.up();
    const slow = await page.evaluate(() => { const f = (globalThis.frames_ || []).slice(1).sort((a, b) => a - b); return f.length ? f[Math.floor(f.length * .9)] : 0; });
    want(times && slow < 50, `dragging the plan takes ${Math.round(slow)} ms a frame`);
    await page.click('[data-do="whole"]');
  }

  /* the years, the comparison, the names: a narrow screen keeps them folded until their key is pressed */
  for (const part of ['years', 'satellite', 'names']) {
    const key = page.locator(`#nx-place-${part}-fold`);
    if (await key.isVisible() && await key.getAttribute('aria-expanded') === 'false') await key.click();
  }
  want(await page.locator('#nx-place-years-in [data-year]').count() > 1, 'no year to press');
  await page.locator('#nx-place-year').waitFor({ state: 'visible', timeout: 5000 }).catch(() => said.push('no satellite picture'));
  /* a year whose picture comes and is no picture: the page says so, and asks again when the year is pressed */
  const other = page.locator('#nx-place-years-in [data-year][aria-pressed="false"]').first(), frames = '**/earth/frame.png*', junk = route => route.fulfill({ contentType: 'image/png', body: 'no picture' });
  const year = await other.getAttribute('data-year'), key = page.locator(`#nx-place-years-in [data-year="${year}"]`);
  await page.route(frames, junk);
  await key.click();
  await page.getByText("The node did not send this year's picture.").waitFor({ timeout: 5000 }).catch(() => said.push('a picture that cannot be read is not said'));
  want(await page.locator('#nx-place-year').isHidden(), 'a picture that cannot be read stays on the page');
  await page.unroute(frames, junk);
  await key.click();
  await page.locator('#nx-place-year').waitFor({ state: 'visible', timeout: 5000 }).catch(() => said.push('the year is not asked for again'));
  want(await page.locator('#nx-place-compare-in polygon').count() === 100, 'the comparison is not a hundred hexagons');
  want(await page.locator('#nx-place-names-in .nx-pl-go').count() > 0, 'no named place to press');
  const wide = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
  want(wide[0] <= wide[1], `the page runs ${wide[0] - wide[1]} px off the side`);
  return said;
}
