/* The place report, at /?layout=report#place. It is made of what the node already answers anyone who may read it:
   /health, /place/reading, /forecast, /layers and /earth. Nothing here is worked out on the page. */
(() => {
  const { $, list, at, when, esc, num, badge, lines, part, read, ask, status, sheet, zone, foot, pages, DAY } = NXReport;
  const say = t => NX.say(t);
  const DAYS = { weekday: 'short', day: 'numeric', month: 'short' };
  let held = {}, waiting = 0;

  /* ---- the reading: the rules' own sentences, or a model's where one has written and the node checked its numbers ---- */
  const byline = R => (R.written && R.by && R.by.model
    ? `Written by a language model on ${R.by.where} (${R.by.model}) from the node\u2019s figures, ${at(R.written_at, DAY)}. The node checked its numbers.`
    : `Written by this node from its own figures, ${at(R.facts_at, DAY)}.`);
  const reading = R => {
    if (!R || !R.rules) return part('A reading of this place', '<p class="rp-p">This node has not written a reading of its place yet.</p>');
    const W = R.written, rules = R.rules;
    const text = s => (W ? (W.sections || {})[s.id] || '' : list(s.lines).join(' '));
    const rows = list(rules.sections).filter(text).map(s => `<div class="rp-row"><h3>${esc(s.heading)}</h3><div><p class="rp-p">${esc(text(s))}</p></div></div>`).join('');
    const found = Object.fromEntries(list(rules.avenues).map(a => [a.id, a.with]));
    const ways = list(W ? W.avenues : rules.avenues).map(a => {
      const along = a.with || (a.action === 'Experiment' ? found[a.id] : '');
      return `<li class="rp-idea"><p class="rp-mono">${esc([a.layer, a.action].filter(Boolean).join(' · '))}</p><h3>${esc(a.title)}</h3><p class="rp-p">${esc(a.why)}</p>`
        + `<p class="rp-do"><b>First step</b> ${esc(a.first_step)}</p>${along ? `<p class="rp-small">With ${esc(along)}</p>` : ''}</li>`;
    }).join('');
    return part('A reading of this place', `<p class="rp-small">${esc(byline(R))}</p>${rows}`)
      + (ways ? part('Ways to improve it', `<ul class="rp-ideas">${ways}</ul>`) : '');
  };
  const blind = R => {
    const all = list(((R || {}).rules || {}).blind);
    return all.length ? part('What this reading cannot see', '<p class="rp-small">The node does not hold these yet. Each is followed by what fills it.</p>'
      + `<ul class="rp-missing">${all.map(b => `<li>${esc(b.what)}: ${esc(b.command)}</li>`).join('')}</ul>`) : '';
  };

  /* ---- what is coming ---- */
  const coming = F => {
    const days = list((F || {}).days);
    if (!days.length) return '';
    const none = '<span class="rp-small">not held</span>';
    const cell = (v, unit, more) => (v == null ? none : `<b>${esc(num(v))}</b> ${esc(unit || '')}${more ? `<br><span class="rp-small">${esc(more)}</span>` : ''}`);
    const rows = days.map(d => {
      const { air = null, heat = null, wind_rain: rain = null, sea = null } = d.rows || {};
      return `<tr><th scope="row">${esc(d.part === 'rest' ? 'the rest of today' : at(d.date, DAYS))}</th>`
        + `<td>${air ? cell(air.peak ?? air.value, air.unit, air.hours_over ? `${num(air.hours_over)} h over the line` : '') : none}</td>`
        + `<td>${heat ? cell(heat.value, heat.unit || '\u00b0C', heat.hours_over ? `${num(heat.hours_over)} h over the line` : '') : none}</td>`
        + `<td>${rain ? cell(rain.rain_mm, 'mm', rain.rain_hours || '') : none}</td>`
        + `<td>${sea ? cell(sea.value, sea.unit || 'm') : none}</td></tr>`;
    }).join('');
    const line = key => (days.map(d => (d.rows || {})[key]).find(r => r && r.line != null) || {}).line;
    const notes = [
      `Fine dust: the highest hour of each day.${line('air') != null ? ` The line is ${num(line('air'))} \u00b5g/m\u00b3, the WHO guideline for a day\u2019s mean.` : ''}`,
      `Heat: the hottest hour as it feels, with humidity counted.${line('heat') != null ? ` ${num(line('heat'))} \u00b0C is the heat line this node is set to.` : ''}`,
      'Rain: the day\u2019s total and the hours it is expected in.', 'Sea: the highest waves of the day at the sea point the forecast reads.'];
    return part('What is coming', `<p class="rp-meta">${badge('model', true)} <span>A forecast from weather and air models for this place. It changes with every run.</span></p>`
      + `<div class="rp-wide" tabindex="0" role="region" aria-label="The days ahead"><table class="rp-table"><thead><tr>${['Day', 'Fine dust', 'Heat, as felt', 'Rain', 'Sea'].map(h => `<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>`
      + lines('rp-small', notes));
  };

  /* ---- the place in layers: one row for each that has a figure, and the rest named with their reason ---- */
  const layers = L => {
    const all = list((L || {}).layers), read_ = all.filter(x => x.figure), not = all.filter(x => !x.figure);
    if (!all.length) return '';
    const word = x => { const t = x.time || {}; return when({ ...t, word: say(t.word) }); };
    const rows = read_.map(x => `<div class="rp-layer" data-colour="${esc(x.colour || '')}"><div class="rp-face">${NXStack.cut(x, {})}</div>`
      + `<div class="rp-read"><h3>${esc(say(x.name))}</h3><p class="rp-meta">${badge(x.state, x.figure.model)} <span>${esc(word(x))}</span></p>`
      + `<p class="rp-figure"><b>${esc(num(x.figure.value, x.figure.dp, x.figure.unit))}</b> ${esc(x.figure.unit)}</p>${x.figure.label ? `<p class="rp-mono">${esc(say(x.figure.label))}</p>` : ''}</div>`
      + `<div class="rp-could">${list(x.lines).slice(0, 2).map(t => `<p class="rp-p">${esc(say(t))}</p>`).join('')}</div></div>`).join('');
    return part('The place in layers', rows || '<p class="rp-p">No layer has a figure yet.</p>')
      + (not.length ? part('What the node does not read here yet', `<ul class="rp-missing">${not.map(x => `<li>${esc(say(x.name))}${x.reason ? `: ${esc(say(x.reason))}` : ''}</li>`).join('')}</ul>`) : '');
  };

  /* ---- what changed, a year against the one before, as the satellite saw it ---- */
  const changed = E => {
    const all = list((E || {}).changes).filter(c => c.hectares_over_threshold != null && c.year_b - c.year_a === 1).sort((a, b) => b.year_b - a.year_b);
    return all.length ? part('What changed, year by year', `<div class="rp-wide"><table class="rp-table rp-short"><thead><tr><th scope="col">Between</th><th scope="col">Ground that changed</th></tr></thead><tbody>${
      all.map(c => `<tr><th scope="row">${esc(c.year_a)} and ${esc(c.year_b)}</th><td class="rp-sat"><b>${esc(num(c.hectares_over_threshold))}</b> ha</td></tr>`).join('')}</tbody></table></div>`
      + `<p class="rp-small">Seen from the satellite, in the ${esc(num(all[0].radius_m))} m around the node. It counts any large change: new roofs, cleared ground, trees that grew.</p>`) : '';
  };

  const sources = () => {
    const { h, R, F, L } = held, made = at(new Date().toISOString(), DAY);
    const owed = [...list((R || {}).credits), (F || {}).attribution, ...list((L || {}).layers).filter(x => x.figure).map(x => (x.licence || {}).credit)];
    const each = [...new Set(owed.flatMap(t => String(say(t) || '').split(' \u00b7 ')).map(t => t.trim()).filter(Boolean))];
    const own = each.filter(t => !each.some(o => o !== t && o.includes(t)));
    return `<footer class="rp-credits"><h2>Sources</h2>${lines('rp-small', own)}`
      + (own.some(t => t.includes('OpenStreetMap')) ? '<p class="rp-small">A map made from OpenStreetMap is a Produced Work under the ODbL, so it carries the credit and nothing more.</p>' : '')
      + (R && R.rules ? '<p class="rp-small">The avenues follow the Fab City Full Stack: fab.city.</p>' : '')
      + `<p class="rp-small">To cite it: ${esc([h.node, 'Place report', h.cell && h.cell.id ? `cell ${h.cell.id}` : '', h.version ? `PLANETAI ${h.version}` : '', `made ${made}`].filter(Boolean).join(', '))}.</p></footer>`;
  };

  function draw() {
    const { h, R, F, L, E } = held, made = at(new Date().toISOString(), DAY), cell = h.cell || {};
    sheet(`<header class="rp-title"><p class="rp-mono">Place report · ${esc(made)}</p><h1>${esc(h.place || h.node || 'This place')}</h1>`
      + `<p class="rp-mono">${esc([h.city, cell.caption, String(cell.caption || '').includes(cell.id) ? '' : cell.id].filter(Boolean).join(' · '))}</p></header>`
      + reading(R) + coming(F) + layers(L) + changed(E) + blind(R) + sources());
    foot(`Place report of ${h.node || 'this node'}, made ${made}`);
    $('rp-print').hidden = false;
    write();
  }

  /* ---- a model may write the reading, when the node has one and the reader holds its key ---- */
  function write() {
    const R = held.R || {}, key = $('rp-again'), on = R.state === 'writing';
    key.hidden = !(R.can_write && NXReport.token());
    key.textContent = R.written ? 'Write the reading again' : 'Have a model write the reading';
    key.disabled = on;
    status(on ? 'The model is writing the reading. This page shows it when it is done.' : R.state === 'refused' ? 'The model\u2019s reading did not pass the node\u2019s check, so the node\u2019s own stays.' : '');
    clearTimeout(waiting);
    if (on) waiting = setTimeout(async () => { held.R = await read('place/reading') || { ...held.R, state: 'none' }; draw(); }, 10000);
  }

  pages.place = async () => {
    status('The node is setting out the place.');
    $('rp-print').addEventListener('click', () => print());
    $('rp-again').addEventListener('click', async () => {
      $('rp-again').disabled = true;
      const answer = await ask('place/reading', { method: 'POST', body: '{}' }).catch(() => null);
      if (answer && answer.ok) { held.R = { ...held.R, state: 'writing' }; return write(); }
      $('rp-again').disabled = false;
      status(answer && answer.status === 409 ? 'This node has no model to write with.' : 'The node did not take it. Try again in a moment.');
    });
    const first = await ask('layers').catch(() => null);
    if (first && (first.status === 401 || first.status === 403)) return NXReport.locked();
    const [h, R, F, E, pdf] = await Promise.all([read('health'), read('place/reading'), read('forecast'), read('earth'),
      ask('place/report.pdf', { method: 'HEAD' }).catch(() => null)]);
    if (!h) { document.documentElement.dataset.preport = 'failed'; return status('The node did not answer. Try again in a moment.'); }
    held = { h, R, F, E, L: first && first.ok ? await first.json().catch(() => null) : null };
    zone(h.tz, h.kind);
    if (pdf && pdf.ok) {
      const made = pdf.headers.get('last-modified');
      $('rp-pdf').textContent = made ? `The PDF of ${at(new Date(made).toISOString(), { day: 'numeric', month: 'short' })}` : 'The PDF';
      $('rp-pdf').hidden = false;
    }
    draw();
    document.documentElement.dataset.preport = 'ready';
  };
})();
