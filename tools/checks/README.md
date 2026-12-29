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

A file that times what it draws asks to run by itself, after the others, in a browser of its own that draws with the Mac's graphics card:

```js
export const alone = true;
```

`tools/frames.mjs` does the timing for it: a quick reading passes, and a slow one counts only when a plain colour drawn right
after it is quick. A machine that stays slow for three
minutes fails under its own name, and after the first such failure the other timed checks of that run wait half a minute. A check with a limit of its own gives it as `slow`.

What the tab asks the node for is answered in `tools/answers/<tab>.py`.
