/* Place, in a browser: somebody comes closer to the plan and drags it, and it stays quick. */
import { SLOW, bare, timed } from '../frames.mjs';

export const door = 'place';
export const alone = true;   /* it times the plan, so nothing else is drawn beside it */

const most = gaps => { const g = gaps.slice(1).sort((a, b) => a - b); return g[Math.floor(g.length * .9)] ?? null; };   /* nine frames in ten are shorter */

export async function run(page) {
  const cells = '#nx-place-over polygon[data-n]';
  if (!await page.waitForSelector(cells, { timeout: 15000 }).then(() => true, () => false)) return ['the plan never drew its cells'];
  await page.click('[data-size="street"]');
  if (!await page.waitForFunction(s => document.querySelectorAll(s).length > 60, cells, { timeout: 10000 }).then(() => true, () => false)) return ['the street cells never came'];
  const side = await page.evaluate(s => { const r = document.querySelector(s).getBoundingClientRect(); return Math.min(r.width, r.height); }, cells);
  if (side >= 44) return [];                  /* a cell is a finger wide already: a press takes it, and the plan stands still */
  const whole = page.locator('#nx-place-whole');
  await page.locator(cells).nth(30).click();
  await whole.waitFor({ timeout: 5000 }).catch(() => {});
  if (!await whole.isVisible()) return ['a press on the plan never came closer, so there is nothing to drag'];
  await page.waitForLoadState('networkidle');

  const box = await page.locator('#nx-place-plan').boundingBox(), x = box.x + box.width / 2, y = box.y + box.height / 2;
  const at = () => page.evaluate(s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.x, r.y]; }, cells);
  let way = 1, moved = false;
  const frame = async () => {
    await page.mouse.move(x, y);
    const from = String(await at());
    await page.evaluate(() => { window.__gaps = []; let last = performance.now(); const tick = t => { window.__gaps.push(t - last); last = t; if (window.__gaps.length < 40) requestAnimationFrame(tick); }; requestAnimationFrame(tick); });
    await page.mouse.down();
    for (let i = 1; i <= 30; i += 1) { await page.mouse.move(x + way * i * 4, y + way * i * 2); await page.waitForTimeout(16); }
    moved = moved || String(await at()) !== from;
    await page.mouse.up();
    way = -way;                                /* the next drag brings the plan back */
    return most(await page.evaluate(() => window.__gaps));
  };
  const { verdict, gaps, plains } = await timed({ frame, plain: () => bare(page, box, most), wait: ms => page.waitForTimeout(ms), now: Date.now });
  const read = gaps.map(g => Math.round(g)).join(', ');
  console.log(`  place: ${read} ms a frame dragged${plains.length ? `, beside ${plains.join(', ')} for a plain colour` : ''}`);
  if (!moved) return ['a drag did not move the plan'];
  if (verdict === 'slow') return [`dragging the plan takes ${read} ms a frame, over ${SLOW}, while a plain colour takes ${plains.join(', ')}`];
  if (verdict === 'slow machine') return [`this machine is slow at everything, so the plan could not be timed: a plain colour takes ${plains.join(', ')} ms a frame`];
  return [];
}
