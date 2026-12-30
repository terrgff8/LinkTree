(function () {
  'use strict';

  const cards = Array.from(document.querySelectorAll('.link-card'));
  if (!cards.length) return;

  const root = document.documentElement;
  const links = document.getElementById('links');
  const PANEL = 480;

  function seat() {
    const seam = (links.offsetTop - 24) % PANEL;
    root.style.setProperty('--seam', seam + 'px');
    root.style.setProperty('--bracket', (seam > 38 && seam < 90 ? seam + 14 : 44) + 'px');
  }

  const still = window.matchMedia('(prefers-reduced-motion: reduce)');
  const visible = new Set();
  let pointer = 0;
  let queued = false;

  function clamp(v) {
    return Math.max(-1, Math.min(1, v));
  }

  function paint() {
    queued = false;
    const mid = window.innerHeight / 2;
    const boxes = [];
    visible.forEach(function (card) {
      boxes.push([card, card.parentNode.getBoundingClientRect()]);
    });
    boxes.forEach(function (pair) {
      const box = pair[1];
      const rise = still.matches ? 0 : clamp((box.top + box.height / 2 - mid) / mid);
      const view = clamp(rise * 0.8 + pointer * 0.5);
      pair[0].style.setProperty('--turn', (0.5 - view * 0.5).toFixed(3));
      pair[0].style.setProperty('--glide', (view * 30).toFixed(2) + '%');
    });
  }

  function queue() {
    if (queued) return;
    queued = true;
    requestAnimationFrame(paint);
  }

  const watcher = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) visible.add(entry.target.firstElementChild);
      else visible.delete(entry.target.firstElementChild);
    });
    queue();
  }, { rootMargin: '80px' });
  cards.forEach(function (card) { watcher.observe(card.parentNode); });

  window.addEventListener('scroll', queue, { passive: true });
  window.addEventListener('resize', function () {
    seat();
    queue();
  });
  seat();
  if (document.fonts) document.fonts.ready.then(seat);
  window.addEventListener('pointermove', function (e) {
    if (e.pointerType !== 'mouse' || still.matches) return;
    pointer = clamp((e.clientX / window.innerWidth) * 2 - 1);
    queue();
  }, { passive: true });
})();
