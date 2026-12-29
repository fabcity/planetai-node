/* The Wall, on a screen of its size: a change of scene keeps up with the screen. */
import { bare, timed } from '../frames.mjs';

export const door = 'wall';
export const alone = true;   /* it times the page, so nothing else is drawn beside it */

const MOST = 16, LONGEST = 20;   /* ms: nine changes in ten, and all of them but one */

/* sixty presses, and how long the page takes to put each new scene together: a press that leaves the same scene is no reading */
const changes = page => page.evaluate(async () => {
  const ms = [], k = () => document.querySelector('.nx-wscene').dataset.k;
  for (let i = 0; i < 60; i++) {
    await new Promise(r => requestAnimationFrame(r));
    const was = k(), t = performance.now();
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    document.querySelector('#nx-wstage').getBoundingClientRect();
    const took = performance.now() - t;
    if (k() !== was) ms.push(took);
  }
  return ms.sort((a, b) => a - b);
});

export async function run(page) {
  const screen = page.viewportSize();
  if (screen.width !== 1920) return [];
  await page.waitForSelector('#nx-wstage .nx-wsheet');
  await page.waitForLoadState('networkidle');
  await page.keyboard.press('Space');                                    // held, so only a key changes the scene
  const scenes = await page.evaluate(() => fetch('/wall').then(r => r.json()).then(j => j.scenes.length));
  if (!(await changes(page)).length) {
    if (scenes > 1) return ['the key does not change the scene'];
    console.log('  wall: one scene, so no change to time');
    return [];
  }
  const read = [];
  const frame = async () => {
    const ms = await changes(page), nine = ms[Math.floor(ms.length * 0.9)], last = ms[Math.max(0, ms.length - 2)];
    read.push(`${nine.toFixed(1)} and ${last.toFixed(1)}`);
    return Math.max(nine / MOST, last / LONGEST);
  };
  const { verdict, plains } = await timed({ frame, slow: 1, plain: () => bare(page, screen), wait: ms => page.waitForTimeout(ms), now: Date.now });
  const said = `${read.join(', then ')} ms`, beside = plains.join(', ');
  console.log(`  wall: a change of scene takes ${said}${plains.length ? `, beside ${beside} for a plain colour` : ''}`);
  if (verdict === 'slow') return [`a change of scene takes ${said}, over ${MOST} and ${LONGEST}, while a plain colour takes ${beside}`];
  if (verdict === 'slow machine') return [`this machine is slow at everything, so a change of scene could not be timed: a plain colour takes ${beside} ms a frame`];
  return [];
}
