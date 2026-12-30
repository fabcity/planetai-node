/* How quick a drawing is while somebody moves it, and whether a slow reading is the drawing's or the machine's. */

export const SLOW = 50;            /* ms: half the time a drawing moves goes to frames shorter than this */
const QUICK = 25;           /* ms: a plain colour on a quick machine. At 50 it would leave the drawing no time of its own */
const TRIES = 5;
const PATIENCE = 180000;    /* ms: how long a machine that is slow at everything gets to become quick */
const AFTER = 30000;        /* ms: the same once a check of this run has failed for it. The run is red by then, so waiting longer cannot help it */
let patience = PATIENCE;

export const TOO_SLOW = 'SLOW', NOT_TIMED = 'NOT TIMED';     /* the first word of a timed check's fault: the drawing's, or the machine's */
export const seen = { readings: 0, plains: [] };             /* what this run timed, and the plain colours of a machine that could not */

/* Counted by time: half of it goes to frames shorter than this. */
export const middle = gaps => { const g = gaps.sort((a, b) => a - b); let left = g.reduce((a, b) => a + b, 0) / 2; return g.find(ms => (left -= ms) <= 0) ?? null; };

/* The same machine at the same moment, drawing one plain colour on a canvas of the same size: it says whose the slowness is.
   `of` makes one figure of its frames, the same way as for the drawing. */
export const bare = async (page, { width, height }, of = middle) => {
  const plain = await page.context().newPage();
  const gaps = await plain.evaluate(([w, h]) => new Promise(done => {
    const canvas = document.body.appendChild(Object.assign(document.createElement('canvas'), { width: w, height: h })), gl = canvas.getContext('webgl2');
    const all = []; let last = 0;
    const tick = t => { if (last) all.push(t - last); last = t; if (gl) { gl.clearColor(all.length % 2, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT); } if (all.length < 30) requestAnimationFrame(tick); else done(all); };
    requestAnimationFrame(tick);
  }), [Math.round(width), Math.round(height)]);
  await plain.close(); await page.bringToFront();
  return Math.round(of(gaps));
};

/* A quick reading passes. A slow one counts against the drawing only when a plain colour is quick right after it, and TRIES of those
   are a slow drawing. While the plain colour is slow too it is read again, and a machine that stays slow fails under its own name,
   also when a plain colour was quick once or twice in between. The wait ends only on a slow plain colour: beside a quick one the
   drawing gets all its readings, however long each takes.
   `slow` is the longest `frame` may say, for a check with a limit of its own. */
export const timed = async ({ frame, plain, wait, now, slow = SLOW }) => {
  const gaps = [], plains = [], start = now();
  seen.readings += 1;
  let against = 0;
  for (;;) {
    gaps.push(await frame() ?? Infinity);
    if (gaps.at(-1) <= slow) return { verdict: 'quick', gaps, plains };
    plains.push(await plain());
    if (plains.at(-1) <= QUICK) against += 1;
    if (against >= TRIES) return { verdict: 'slow', gaps, plains };
    if (plains.at(-1) > QUICK && now() - start > patience) { patience = AFTER; seen.plains.push(...plains); return { verdict: 'slow machine', gaps, plains }; }
    await wait(4000);
  }
};

/* The one word a run ends on. A machine that could not time it never covers a slow drawing, and neither covers any other fault. */
export const ending = (faults, { readings, plains }) => {
  const of = word => faults.filter(f => f.includes(`: ${word}, `)).length, slow = of(TOO_SLOW), none = of(NOT_TIMED);
  if (faults.length > slow + none) return { verdict: 'FAIL', why: `${faults.length} faults` };
  if (slow) return { verdict: TOO_SLOW, why: `${slow} of ${readings} drawings over their limit` };
  if (none) return { verdict: NOT_TIMED, why: `this machine took ${Math.min(...plains)} to ${Math.max(...plains)} ms a frame for a plain colour, so ${none} of ${readings} drawings have no reading` };
  return readings ? { verdict: 'PASS', why: `${readings} drawings timed` } : { verdict: 'FAIL', why: 'nothing was timed' };
};
