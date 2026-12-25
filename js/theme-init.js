// Loaded in <head> so that a saved theme applies before the first paint.
// Without a saved theme, the page follows the system setting.
(() => {
  try {
    const saved = localStorage.getItem('theme');
    if (saved === 'light' || saved === 'dark') {
      document.documentElement.dataset.theme = saved;
    }
  } catch {
    // Storage can be blocked; the system setting still applies.
  }
})();
