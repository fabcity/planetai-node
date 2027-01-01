/* Read as soon as it arrives, so a screen kept on paper does not open dark. Nothing waits for it: next-core.js sets the same again. */
try { document.documentElement.dataset.theme = localStorage.getItem('planetai_theme') || 'dark'; } catch { /* no store here: dark, as the page is written */ }
