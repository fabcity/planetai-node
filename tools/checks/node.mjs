/* The Node tab against what the node answered: the count kept in a day, a hexagon for every pack with its own sentence,
   each sensor's share of the week, the size of the radio cell, and every link opening a part of the page. */
const look = async () => {
  const get = async path => { const r = await fetch(path, { headers: NX.auth ? NX.auth() : {} }); return r.ok ? r.json() : null; };
  const [health, packs, presence, trust] = await Promise.all(['health/sources', 'packs/all', 'presence', 'trust'].map(get));
  const said = [], all = (s, on = document) => [...on.querySelectorAll(s)], text = e => (e ? e.textContent.replace(/\s+/g, ' ').trim() : '');
  const num = v => Number(v).toLocaleString('en-US'), door = document.querySelector('#nx-node');
  all('.nx-nd-shut .nx-nd-fold').forEach(b => { if (b.checkVisibility()) b.click(); });
  all('[data-node-rest][aria-expanded="false"]').forEach(b => b.click());
  if (!text(document.querySelector('#nx-node-h'))) said.push('the tab has no heading');
  const kept = ((health || {}).kept || {}).readings;
  if (typeof kept === 'number' && !text(document.querySelector('#nx-node-flow')).includes(num(kept))) said.push(`${num(kept)} readings kept and the drawing does not say it`);
  const list = ((packs || {}).packs || []).filter(p => p.installed !== false), cells = all('.nx-nd-pack', door);
  if (cells.length !== list.length) said.push(`${cells.length} hexagons for ${list.length} packs`);
  for (const i of [0, list.length - 1]) {
    const p = list[i], at = p && `[data-node-pack="${CSS.escape(p.id)}"]`, b = p && document.querySelector(at);
    if (!b) { if (p) said.push(`pack ${i} has no hexagon to press`); continue; }
    b.click();
    const told = text(document.querySelector('#nx-node-pack')), want = [(p.says || {}).en || p.says].filter(Boolean);
    if (want.length && !want.some(w => told.includes(String(w).replace(/\s+/g, ' ').trim()))) said.push(`pressing pack ${i} does not say its sentence: "${told.slice(0, 80)}"`);
    document.querySelector(at).click();
  }
  const shares = (trust || []).filter(t => typeof t.coverage_7d === 'number').map(t => `${Math.round(t.coverage_7d)} %`);
  for (const b of all('.nx-nd-sensor', door)) {
    const m = all('span', b).map(text).join(' | ').match(/(\d+) % of the week/);
    if (m && !shares.includes(`${m[1]} %`)) said.push(`a sensor says ${m[1]} % of the week, which the node did not send`);
  }
  if (presence && presence.side_km != null && !text(document.querySelector('#nx-node-around')).includes(`${presence.side_km} km`)) said.push(`the radio cell is ${presence.side_km} km a side and the page does not say so`);
  for (const a of all('a[data-node-to][href^="#nx-"]', door)) if (!document.querySelector(a.getAttribute('href'))?.checkVisibility()) said.push(`a link to nothing: ${a.getAttribute('href')}`);
  const lit = c => { const [r, g, b] = (c.match(/[\d.]+/g) || [255, 255, 255]).map(Number); return (r * 3 + g * 6 + b) / 10; };
  all('.nx-screen', door).forEach(e => { const s = getComputedStyle(e); if (/, 0\)$/.test(s.backgroundColor) || lit(s.backgroundColor) > 60 || lit(s.color) < 180) said.push(`a screen cannot be read: ${s.color} on ${s.backgroundColor}`); });
  if (document.documentElement.scrollWidth > document.documentElement.clientWidth + 1) said.push('the tab is wider than the screen');
  /* what a finger finds on the tab, at least 24 px wide and 44 high on a phone */
  if (innerWidth <= 720) for (const b of all('button, a[href], summary', door)) {
    if (!b.checkVisibility() || b.closest('nav')) continue;
    const r = b.getBoundingClientRect();
    if (r.width && (r.width < 24 || r.height < 43.5)) said.push(`"${text(b).slice(0, 30)}" is ${Math.round(r.width)} by ${Math.round(r.height)} px`);
  }
  return said;
};

export async function run(page) {
  const filled = await page.waitForFunction(() => document.querySelector('#nx-node-packs > :not(.nx-nd-wait)') && document.querySelector('#nx-node-limits .nx-nd-row') && ![...document.querySelectorAll('#nx-node .nx-nd-wait')].some(e => e.checkVisibility()), null, { timeout: 20000 }).then(() => true, () => false);
  if (!filled) return ['the tab never filled'];
  await page.waitForLoadState('networkidle');
  return page.evaluate(look);
}
