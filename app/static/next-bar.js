/* The bar of the new page, Set up and the report: paper or dark, the words, the hints, and who reads it.
   It asks the node for nothing but the words. The page it stands on tells it the node's name and who is here. */
const NXBar = (() => {
  const $ = s => document.querySelector(s);
  const esc = t => String(t ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

  /* ---- paper or dark: one key, and its name is what a press does ---- */
  const now = () => document.documentElement.dataset.theme;
  function theme(name) {
    try { localStorage.setItem('planetai_theme', name); } catch (e) { /* a private window keeps nothing */ }
    dress(name);
  }
  function dress(name) {
    document.documentElement.dataset.theme = name;
    const says = $('#nx-themesays'); if (says) says.textContent = name === 'dark' ? 'to paper' : 'to dark';
  }
  let kept = null; try { kept = localStorage.getItem('planetai_theme'); } catch (e) { /* no store here: dark, as the page is written */ }
  dress(kept || 'dark');

  /* ---- what the page knows ---- */
  function say({ name, city, age }) {
    if (name) $('#nx-nodename').textContent = name;
    $('#nx-city').textContent = city || '';
    $('#nx-age').textContent = age || '';
  }
  /* A visitor of a community node is a reader with no word for it: no set up, no report, and the last door says how to join. */
  function reader(kind, bare) {
    const visitor = !!bare && ['community', 'district'].includes(kind);
    $('#nx-bar').dataset.reader = visitor ? 'visitor' : 'keeper';
    $('#nx-nodedoor').textContent = visitor ? 'join' : 'node';
  }
  const asks = can => { $('#nx-asker').hidden = !can; };

  /* ---- the words of the page, from the docs ---- */
  let marks = null;
  const plain = t => String(t || '').replace(/\[([^\]]*)\]\([^)]*\)/g, '$1').replace(/[`*]/g, '');
  async function words() {
    if (!marks) {
      try {
        const r = await fetch('static/learn.json');
        if (!r.ok) throw new Error(r.status);
        const book = await r.json();
        marks = book.order.map(k => book.marks[k]).filter(Boolean);
      } catch (e) { $('#nx-list').innerHTML = '<p>The node did not answer. Try again in a moment.</p>'; return; }
    }
    const find = $('#nx-find').value.trim().toLowerCase();
    const some = marks.filter(m => !find || (m.title + ' ' + m.quote).toLowerCase().includes(find));
    $('#nx-list').innerHTML = some.length ? some.map(m => `<details><summary>${esc(m.title)}</summary><p>${esc(plain(m.quote))}</p>${m.more ? `<p>${esc(plain(m.more))}</p>` : ''}<p><a href="${esc(m.url)}" target="_blank" rel="noopener">${esc(m.page_title)}</a></p></details>`).join('')
      : '<p>No word here has those letters.</p>';
  }

  /* ---- on a phone one key opens the rest ---- */
  function more(open) {
    const rest = $('#nx-more');
    if (open) rest.dataset.open = ''; else delete rest.dataset.open;
    $('#nx-opener').setAttribute('aria-expanded', String(!!open));
  }

  document.addEventListener('DOMContentLoaded', () => {
    const rail = $('#nx-bar'), opener = $('#nx-opener'), rest = $('#nx-more');
    dress(now());
    $('#nx-theme').addEventListener('click', () => theme(now() === 'dark' ? 'light' : 'dark'));
    $('#nx-worder').addEventListener('click', () => { $('#nx-words').showModal(); words(); });
    $('#nx-find').addEventListener('input', words);
    /* The question box stands on the new page. From Set up and the report the key goes there and opens it. */
    $('#nx-asker').addEventListener('click', () => { if (!document.querySelector('dialog#nx-ask')) location.href = '?layout=next&open=ask'; });
    opener.addEventListener('click', () => more(rest.dataset.open === undefined));
    rest.addEventListener('click', ev => { if (ev.target.closest('a, button')) more(false); });
    document.addEventListener('click', ev => { if (!$('#nx-tools').contains(ev.target)) more(false); });
    /* Escape shuts the phone's list, or else sends a hint away until the pointer or the keyboard is on another key. */
    document.addEventListener('keydown', ev => {
      if (ev.key !== 'Escape') return;
      if (rest.dataset.open !== undefined) { more(false); opener.focus(); } else rail.dataset.quiet = '';
    });
    for (const on of ['focusin', 'pointerover']) rail.addEventListener(on, ev => { if (ev.target.closest('.nx-sign')) delete rail.dataset.quiet; });
    setTimeout(() => { if (!rail.dataset.reader) rail.dataset.reader = 'keeper'; }, 8000);      /* the page never said */
  });

  return { theme, say, reader, asks };
})();
