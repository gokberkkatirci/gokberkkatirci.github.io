export function initNavigation() {
  const header = document.getElementById('site-header');
  const button = document.getElementById('menu-button');
  const menu = document.getElementById('nav-links');
  if (!header || !button || !menu) return;

  const updateHeader = () => header.classList.toggle('scrolled', window.scrollY > 8);
  updateHeader();
  window.addEventListener('scroll', updateHeader, { passive: true });

  const setOpen = (open) => {
    button.setAttribute('aria-expanded', String(open));
    menu.classList.toggle('open', open);
    document.body.classList.toggle('nav-open', open);
  };

  button.addEventListener('click', () => {
    setOpen(button.getAttribute('aria-expanded') !== 'true');
  });
  menu.addEventListener('click', (event) => {
    if (event.target.closest('a')) setOpen(false);
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && menu.classList.contains('open')) {
      setOpen(false);
      button.focus();
    }
  });
  window.matchMedia('(min-width: 60rem)').addEventListener('change', () => setOpen(false));

  // Mark the section that is on screen (home page only)
  const links = new Map(
    [...menu.querySelectorAll('a[href^="#"]')].map((link) => [link.hash.slice(1), link])
  );
  if (!links.size) return;
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      links.forEach((link, id) => link.classList.toggle('active', id === entry.target.id));
    });
  }, { rootMargin: '-30% 0px -65% 0px' });
  document.querySelectorAll('main > section[id]').forEach((section) => observer.observe(section));
}
