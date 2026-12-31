/* How long the Map takes to draw while a hand moves it, over the plan and over the satellite. */

import { NOT_TIMED, TOO_SLOW, bare, middle, timed } from '../frames.mjs';
import { held } from './map.mjs';

export const door = 'map', speed = true;

/* Counted by time. A slow map draws a short frame after each long one, so the middle frame of the row can be a short one. */
const frames = async (page, box) => {
  await page.evaluate(() => {
    window.__gaps = []; let last = 0;
    const tick = t => { if (last) window.__gaps.push(t - last); last = t; if (window.__gaps.length < 600) window.__frame = requestAnimationFrame(tick); };
    window.__frame = requestAnimationFrame(tick);
  });
  const x = box.x + box.width / 2, y = box.y + box.height / 2;
  await page.mouse.move(x, y); await page.mouse.down();
  for (let i = 1; i <= 60; i += 1) await page.mouse.move(x + 90 * Math.sin(i / 8), y + 60 * Math.cos(i / 8), { steps: 1 });
  await page.mouse.up();
  return middle(await page.evaluate(() => { cancelAnimationFrame(window.__frame); return window.__gaps; }));
};

export async function run(page) {
  if (page.viewportSize().width !== 1280) return [];
  const drawn = await page.waitForFunction(() => document.querySelector('#nx-map-gl canvas') && document.querySelector('.nx-map-tools [data-v="point"]'), null, { timeout: 30000 }).catch(() => null);
  if (!drawn) return ['the map never arrived'];
  const drawer = await page.evaluate(() => { const g = document.createElement('canvas').getContext('webgl'), e = g?.getExtension('WEBGL_debug_renderer_info'); return e ? g.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'not named'; });
  await page.waitForLoadState('networkidle');
  const said = [], node = await page.evaluate(held), press = sel => page.click(sel, { timeout: 15000 });
  if (node.buildings < 5000 || node.marks < 200) said.push(`the map is timed with ${node.buildings} buildings and ${node.marks} notes`);
  await press('#nx-map-panel [data-do="panel"]');
  for (const base of [node.plan && 'plan', node.disk.imagery && 'satellite'].filter(Boolean)) {
    await press(`[data-do="base"][data-v="${base}"]`);
    await page.locator('#nx-map-gl').scrollIntoViewIfNeeded();
    const box = await page.locator('#nx-map-gl').boundingBox();
    const { verdict, gaps, plains } = await timed({ frame: () => frames(page, box), plain: () => bare(page, box), wait: ms => page.waitForTimeout(ms), now: Date.now });
    const ms = gaps.map(Math.round).join(', then '), beside = plains.length ? `, a plain colour ${plains.join(', then ')} ms` : '';
    console.log(`  the map over the ${base}: ${ms} ms a frame${beside}, drawn by ${drawer}`);
    if (verdict === 'slow') said.push(`${TOO_SLOW}, moving over the ${base} takes ${ms} ms a frame${beside}`);
    if (verdict === 'slow machine') said.push(`${NOT_TIMED}, the map over the ${base}: ${ms} ms a frame${beside}`);
  }
  return said;
}
