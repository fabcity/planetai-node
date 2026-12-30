# A tab's own check

`tools/next_check.mjs` runs every `<tab>.mjs` in this folder, on a house and on a community, at 390, 768, 1280 and 1920 px
wide. The file has the name of the door it checks and exports one function:

```js
export async function run(page, kind) { return []; }   // the page is open at that door; answer a line for each fault
```

A file for one part of a door, like the foot of Now, has the part's name and says where it stands:

```js
export const door = 'now';
```

A file that needs the Mac's graphics card asks to run by itself, after the others, in a browser of its own:

```js
export const alone = true;
```

A file that times what it draws runs like that too, and only when the speed is asked for:

```js
export const speed = true;
```

The check needs Playwright with its Chromium, and `PLAYWRIGHT_ENTRY` set to the address of its `index.mjs`, for example
`file:///path/to/node_modules/playwright/index.mjs`. The node it starts needs the Python packages from
`pip install pyyaml numpy duckdb -r app/requirements.txt`.

`node tools/next_check.mjs` runs everything, `node tools/next_check.mjs page` leaves out what is timed and
`node tools/next_check.mjs speed` runs only that. The first line of the speed check says how it ended: PASS, SLOW when a
drawing is over its limit, NOT TIMED when the machine is too slow to time every drawing, FAIL for any other fault. Only PASS is
green, and a file that timed nothing is a fault. Outside GitHub that line names the commit it ran on.

`tools/frames.mjs` does the timing for it: a quick reading passes, and a slow one counts only when a plain colour drawn right
after it is quick. A machine that stays slow for three
minutes fails under its own name, and after the first such failure the other timed checks of that run wait half a minute. A check with a limit of its own gives it as `slow`.

What the tab asks the node for is answered in `tools/answers/<tab>.py`.
