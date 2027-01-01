/* The foot of Now against what the node answered: the days ahead by the hour, what it watches for, and what it reads
   together. Every figure on the page has to be one the node sent, and a link has to open where it says. */
export const door = 'now';

/* read in the page, so a figure is looked for in what a person would see */
const look = async () => {
  const get = async path => { const r = await fetch(path); return r.ok ? r.json() : null; };
  const [forecast, insights] = await Promise.all([get('forecast?hours=72'), get('insights')]);
  const text = e => (e ? e.textContent.replace(/\s+/g, ' ').trim() : ''), all = (sel, on = document) => [...on.querySelectorAll(sel)];
  const said = [], figures = t => (t.replace(/(\d),(?=\d{3})/g, '$1').match(/-?\d+(\.\d+)?/g) || []).map(Number);
  /* the figure as the page may print it: rounded to the places the node gave, never to another figure */
  const holds = (t, value, dp) => figures(t).some(n => Math.abs(n - value) <= .5 * 10 ** -dp + 1e-9);
  const next = document.querySelector('#nx-next-in'), slider = document.querySelector('#nx-ahead-hour'), small = innerWidth <= 720;

  if (!forecast) {
    if (text(next.querySelector('.nx-ah-none')) !== 'No forecast is read here.') said.push(`with no forecast the page says "${text(next).slice(0, 60)}"`);
    if (document.querySelector('#nx-ahead-chart') || slider) said.push('there is a chart with no forecast behind it');
  } else if (!forecast.days.length || !forecast.figures.length) {
    /* the node answers, and nothing it reads has sent a figure yet */
    if (text(next.querySelector('.nx-ah-none')) !== 'The forecast has not arrived yet.') said.push(`with no figures yet the page says "${text(next).slice(0, 60)}"`);
    if (document.querySelector('#nx-ahead-chart') || slider) said.push('there is a chart with no figures behind it');
  } else {
    const zone = (NX.data.layers || {}).tz, date = new Intl.DateTimeFormat('en-CA', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' });
    const hour = new Intl.DateTimeFormat('en-GB', { timeZone: zone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
    const read = () => text(document.querySelector('#nx-ahead-read'));
    const days = small ? all('.nx-ah-days [data-day]').length : 1;
    let first = null, compared = 0;
    for (let d = 0; d < days; d += 1) {
      if (small) document.querySelector(`.nx-ah-days [data-day="${d}"]`).click();
      const bar = document.querySelector('#nx-ahead-hour'), from = +bar.min, to = +bar.max;
      const start = +(document.querySelector('#nx-ahead-chart').dataset.aheadFrom ?? -1);
      for (let i = from; i <= to; i += 1) {
        bar.value = String(i); bar.dispatchEvent(new Event('input', { bubbles: true }));
        const byKey = read(), spoken = bar.getAttribute('aria-valuetext').replace(/\s+/g, ' ').trim();
        document.querySelector(`[data-ahead="${i}"]`).dispatchEvent(new MouseEvent('click', { bubbles: true }));
        if (read() !== byKey) said.push(`hour ${i} reads "${byKey}" by key and "${read()}" by finger`);
        if (spoken !== byKey) said.push(`hour ${i} is read out as "${spoken}" and written as "${byKey}"`);
        /* the hour's own place in the node's answer, found by the clock on the page */
        const at = byKey.match(/(\d\d:\d\d)/), expected = /Expected by/.test(byKey);
        if (!at) { said.push(`hour ${i} names no hour: "${byKey}"`); continue; }
        if (expected && start >= 0 && i < start) said.push(`hour ${i} is called expected, before the forecast begins at ${start}`);
        if (first === null) { const t = forecast.days[0].date; first = forecast.figures.flatMap(f => f.hours).map(h => new Date(h.at)).filter(h => date.format(h) === t).map(h => +h - 36e5 * Number(hour.format(h).slice(0, 2)))[0]; }
        const when = first + i * 36e5;
        if (hour.format(new Date(when)) !== at[1]) said.push(`hour ${i} is written ${at[1]} and is ${hour.format(new Date(when))}`);
        if (!expected) continue;
        /* what each source expects, without what was measured here */
        const rest = [...byKey.replace(/^.*?\d\d:\d\d,?/, '').matchAll(/(.*?)\. (Measured here|Expected by the .*?)\.(?= |$)/g)].filter(m => m[2] !== 'Measured here').map(m => m[1]).join(' | ');
        for (const f of forecast.figures) {
          const h = f.hours.find(x => +new Date(x.at) === when);
          if (!h || typeof h.value !== 'number') continue;
          const after = t => [...t.matchAll(new RegExp(String(f.label.en || f.label).replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ' (-?[\\d,.]*\\d)', 'gi'))].map(m => m[1]), shown = after(rest);
          if (!shown.length) { if (!after(byKey).length) said.push(`${f.key} at hour ${i} is ${h.value} and the page leaves it out`); continue; }
          compared += 1;
          if (!shown.some(n => holds(n, h.value, f.dp ?? 0))) said.push(`${f.key} at hour ${i} is ${h.value} and the page reads "${rest.trim()}"`);
        }
      }
      /* the day under the chart, on a phone the one that is open */
      for (const box of all('.nx-ah-day')) {
        const day = forecast.days.find(x => x.date === box.dataset.date), t = text(box);
        if (!day) { said.push(`a day the node did not send: ${box.dataset.date}`); continue; }
        for (const [key, r] of Object.entries(day.rows)) if (typeof r.value === 'number') {
          const f = forecast.figures.find(x => x.key === key) || {};
          if (!holds(t, r.value, f.dp ?? 1)) said.push(`${key} on ${day.date} is ${r.value} and the day does not show it`);
        }
        const big = Number(text(box.querySelector('.nx-ah-big b')).replace(/,/g, '')), fits = Object.entries(day.rows).some(([key, r]) => big === r.hours_over || (typeof r.value === 'number' && Math.abs(big - r.value) <= .5 * 10 ** -((forecast.figures.find(x => x.key === key) || {}).dp ?? 1) + 1e-9));
        if (!fits) said.push(`${day.date} leads with ${big}, which the node did not send`);
      }
      if (small && all('.nx-ah-day').length !== 1) said.push(`a phone shows ${all('.nx-ah-day').length} days at once`);
    }
    if (!small && all('.nx-ah-day').length !== forecast.days.length) said.push(`${all('.nx-ah-day').length} days shown of ${forecast.days.length}`);
    if (!compared) said.push('no expected hour was compared with the node');
    const watches = all('.nx-ah-watch');
    if (watches.length !== forecast.watches.length) said.push(`${watches.length} things watched for, and the node sent ${forecast.watches.length}`);
    watches.forEach((box, i) => {
      const w = forecast.watches[i];
      if (w && !text(box).includes(w.label.en || w.label)) said.push(`the watch for ${w.key} is called "${text(box)}"`);
      if (w && !holds(text(box), w.line, 1)) said.push(`the watch for ${w.key} does not show its line, ${w.line}`);
      if (w && box.classList.contains('on') !== w.crosses.length > 0) said.push(`the watch for ${w.key} is ${box.classList.contains('on') ? 'lit' : 'dark'} with ${w.crosses.length} days past the line`);
    });
  }

  const sent = (insights && insights.insights) || [], part = document.querySelector('#nx-numbers'), tabbed = document.querySelector('#nx-numbers-tab');
  if (part.hidden !== !sent.length || tabbed.hidden !== !sent.length) said.push(`the numbers read together are ${part.hidden ? 'hidden' : 'shown'} with ${sent.length} sent`);
  /* A screen stays dark on a light page, and a word in a drawing stays inside it. */
  const lit = c => { const [r, g, b] = (c.match(/[\d.]+/g) || [255, 255, 255]).map(Number); return (r * 3 + g * 6 + b) / 10; };
  const seen = name => {
    all('.nx-screen', document.querySelector(name)).forEach(e => { const s = getComputedStyle(e); if (/, 0\)$/.test(s.backgroundColor) || lit(s.backgroundColor) > 60 || lit(s.color) < 180) said.push(`a screen in ${name} cannot be read: ${s.color} on ${s.backgroundColor}`); });
    const marks = all('.nx-screen .nx-ah-full', document.querySelector(name)), dim = marks.filter(e => lit(getComputedStyle(e).fill) < 110);
    if (dim.length) said.push(`${dim.length} marks in ${name} are too dark for a screen: ${getComputedStyle(dim[0]).fill}`);
    all('.nx-chart', document.querySelector(name)).forEach(svg => {
      const [, , w, h] = svg.getAttribute('viewBox').split(' ').map(Number);
      all('text', svg).forEach(t => { const b = t.getBBox(); if (b.x < -.5 || b.x + b.width > w + .5 || b.y + b.height > h + .5) said.push(`"${text(t)}" runs off its drawing`); });
    });
  };
  if (forecast) seen('#nx-next');
  const cards = [];
  const keep = () => seen('#nx-numbers') || all('.nx-say').forEach(c => cards.push({ text: text(c), n: text(c.querySelector('.nx-say-n')), go: c.querySelector('.nx-say-go')?.getAttribute('href') || null }));
  if (small) for (let i = 0; i < all('[data-say]').length; i += 1) { document.querySelector(`[data-say="${i}"]`).click(); keep(); } else keep();
  if (cards.length !== sent.length) said.push(`${cards.length} readings together, and the node sent ${sent.length}`);
  /* The page sets the hours of a day under the week they come from, so a reading is found by its sentence. The first one sent stays first. */
  const left = [...cards];
  sent.forEach((x, i) => {
    const at = left.findIndex(c => c.text.includes(x.says.en || x.says));
    if (at < 0) return void said.push(`no reading says sentence ${i}`);
    if (!i && at) said.push(`reading ${i} is not the first`);
    const [c] = left.splice(at, 1);
    if (!holds(c.n, x.figure.value, x.figure.dp ?? 0)) said.push(`"${c.n}" stands where the node sent ${x.figure.value}`);
    if (c.go !== (x.opens ? `#${x.opens.door}/${x.opens.at}` : null)) said.push(`reading ${i} leads to ${c.go}`);
  });
  return { said, links: [...new Set(cards.map(c => c.go).filter(Boolean))] };
};

/* Faults somebody could make, each with the words this check has to answer with. next_check.mjs makes them one by one. */
export const spoils = {
  'a reading together changed': [`document.querySelector('.nx-say-n b').textContent = '98,765.4'`, 'stands where the node sent'],
  'a watch gone dark': [`document.querySelector('.nx-ah-watch.on').classList.remove('on')`, 'is dark with'],
  'a day with another figure': [`document.querySelector('.nx-ah-big b').textContent = '98,765.4'`, 'leads with 98765.4'],
  'a word off its drawing': [`document.querySelector('.nx-say .nx-chart text').setAttribute('x', '2000')`, 'runs off its drawing'],
  'a screen left clear': [`document.querySelector('.nx-say-art').style.background = 'none'`, 'cannot be read'],
  'a link to another place': [`document.querySelector('.nx-say-go').setAttribute('href', '#now/nowhere')`, 'leads to #now/nowhere'],
};

export async function run(page) {
  const filled = await page.waitForFunction(() => document.querySelector('#nx-next-in')?.children.length > 0 && NX.data, null, { timeout: 20000 }).then(() => true, () => false);
  if (!filled) return ['the days ahead never arrived'];
  await page.waitForLoadState('networkidle');
  const { said, links } = await page.evaluate(look);
  /* A link to a part of Now has to land on it. The other doors check their own when they are built. */
  for (const go of links.filter(l => l.startsWith('#now/'))) {
    await page.evaluate(h => { const small = document.querySelectorAll('[data-say]'); for (const k of small.length ? small : [null]) { k?.click(); const a = document.querySelector(`.nx-say-go[href="${h}"]`); if (a) { a.click(); return; } } }, go);
    await page.waitForTimeout(400);
    const at = go.slice(5), open = await page.evaluate(k => { const e = document.querySelector(`.nx-key[data-layer="${k}"]`); return e ? e.getAttribute('aria-pressed') || e.getAttribute('aria-expanded') || e.className : 'no such layer'; }, at);
    if (!/true|\bon\b|open/.test(open)) said.push(`${go} does not open ${at}: ${open}`);
  }
  return said;
}
