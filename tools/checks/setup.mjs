/* Set up is a page of its own. From the new page's bar it opens; a screen without the key gets the key's form and
   nothing else; with it every section opens inside the page, a secret arrives with no value, and an old address
   (`#setup/<part>`) still lands on its part. Every answer here is made up. */
export const door = 'now';

const row = (key, group, more = {}) => ({ key, group, label: `A made-up ${group} setting`, help: 'Made up.', value: 'x', source: 'env', secret: false, restart: false, ...more });
const OPEN = { unlocked: true, bootstrap: [], runtime: [row('PLACE_NAME', 'basics'), row('PACKS_ENABLED', 'packs'), row('ALERT_QUIET', 'alerts'), row('TELEGRAM_BOT_TOKEN', 'alerts', { secret: true, value: '', set: true })] };
const SHUT = { unlocked: false, bootstrap: [], runtime: [] };
const NONE = { '/packs/all': { packs: [{ id: 'a-made-up-pack', name: 'A made-up pack', kind: 'data', installed: true, description: 'Made up.' }], list: { read: true } }, '/packs/install': { state: 'none' }, '/storage': null, '/machine': null, '/actions': [], '/health/sources': { sources: [] }, '/children': [], '/subscribers/counts': { total: 0, feeds: {}, labels: {} }, '/update/status': { state: 'idle' } };
const wide = page => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);

export async function run(page, kind) {
  const said = [], base = new URL(page.url()).origin;
  if (!(await page.$('#nx-gear[href="?layout=setup"]'))) said.push('the new page has no link to Set up');
  let settings = SHUT;
  await page.route(u => u.pathname === '/settings' || u.pathname in NONE, r => {
    const at = new URL(r.request().url()).pathname;
    return r.fulfill({ json: at === '/settings' ? settings : NONE[at] });
  });

  await page.goto(`${base}/?layout=setup`);
  await page.waitForSelector('#setupv2 #sunlock');
  if (await page.$('.snav')) said.push('a screen without the key is shown the other sections');
  if ((await page.$$('#setupv2 input:not([type="password"])')).length) said.push('a screen without the key is asked for more than the key');
  if (await wide(page) > 0) said.push(`locked, it runs ${await wide(page)} px off the side`);
  if (!(await page.$('#nx-gear[aria-current="page"]'))) said.push('the bar does not mark Set up');

  settings = OPEN;
  await page.reload();
  await page.waitForSelector('.snav a');
  const parts = await page.$$eval('.snav a', a => a.map(x => x.dataset.s));
  for (const want of ['basics', 'alerts', 'machine', 'packs', 'screen', 'updates']) if (!parts.includes(want)) said.push(`there is no ${want} section`);
  for (const part of parts) {
    await page.click(`.snav a[data-s="${part}"]`);
    await page.waitForTimeout(150);
    if (await page.evaluate(() => location.hash) !== `#${part}`) said.push(`${part} did not take the address`);
    if (await wide(page) > 0) said.push(`${part} runs ${await wide(page)} px off the side`);
  }
  await page.click('.snav a[data-s="alerts"]');
  await page.waitForTimeout(150);
  const secret = await page.$$eval('#setupv2 [data-key="TELEGRAM_BOT_TOKEN"]', i => i.map(x => x.value || ''));
  if (secret.length !== 1 || secret[0] !== '') said.push('a secret is not one empty box');

  for (const from of ['next', 'doors']) {
    await page.goto(`${base}/?layout=${from}#setup/alerts`);
    await page.waitForURL(u => u.search === '?layout=setup' && u.hash === '#alerts', { timeout: 5000 }).catch(() => said.push(`#setup/alerts on the ${from} page stays where it is`));
  }
  return said;
}
