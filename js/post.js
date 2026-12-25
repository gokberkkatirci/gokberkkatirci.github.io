// Table of contents: marks the current section, stays open on wide screens and
// closes after a tap on small ones.
const toc = document.getElementById('toc');
const wide = window.matchMedia('(min-width: 70rem)');

if (toc) {
  const entries = [...toc.querySelectorAll('a')]
    .map((link) => ({ link, heading: document.getElementById(link.hash.slice(1)) }))
    .filter((entry) => entry.heading);
  let queued = false;

  const mark = () => {
    queued = false;
    const line = window.innerHeight * 0.25;
    let current = null;
    entries.forEach((entry) => {
      if (entry.heading.getBoundingClientRect().top < line) current = entry;
    });
    entries.forEach((entry) => entry.link.classList.toggle('active', entry === current));
  };
  const queue = () => {
    if (!queued) {
      queued = true;
      requestAnimationFrame(mark);
    }
  };
  const fit = () => { toc.open = wide.matches; };

  fit();
  mark();
  wide.addEventListener('change', fit);
  window.addEventListener('scroll', queue, { passive: true });
  window.addEventListener('resize', queue);
  toc.addEventListener('click', (event) => {
    if (event.target.closest('a') && !wide.matches) toc.open = false;
  });
}

// The list of sources is folded; a click on a citation opens it before the jump.
const sources = document.querySelector('.sources');
const openSources = (hash) => {
  if (sources && /^#ref-\d+$/.test(hash)) sources.open = true;
};
document.addEventListener('click', (event) => {
  const link = event.target.closest('a[href^="#ref-"]');
  if (link) openSources(link.hash);
});
openSources(window.location.hash);
