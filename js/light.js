(function () {
  'use strict';

  const root = document.documentElement;
  const links = document.getElementById('links');
  const ART_ANCHOR = 600;

  function seat() {
    links.style.marginTop = '0px';
    const top = links.getBoundingClientRect().top + window.scrollY;
    const whole = Math.ceil(top);
    links.style.marginTop = whole - top + 'px';
    root.style.setProperty('--hull', whole - ART_ANCHOR + 'px');
  }
  seat();
  window.addEventListener('resize', seat);
  if (document.fonts) document.fonts.ready.then(seat);

  const plate = document.querySelector('.link-card.is-highlight');
  if (!plate || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

  let pointer = 0;
  let queued = false;

  function clamp(v) {
    return Math.max(-1, Math.min(1, v));
  }

  function paint() {
    queued = false;
    const box = plate.parentNode.getBoundingClientRect();
    if (box.bottom < 0 || box.top > window.innerHeight) return;
    const rise = (box.top + box.height / 2) / window.innerHeight - 0.5;
    plate.style.setProperty('--glide', (clamp(rise * 1.4 + pointer * 0.4) * 24).toFixed(2) + '%');
  }

  function queue() {
    if (queued) return;
    queued = true;
    requestAnimationFrame(paint);
  }

  queue();
  window.addEventListener('scroll', queue, { passive: true });
  window.addEventListener('pointermove', function (e) {
    if (e.pointerType !== 'mouse') return;
    pointer = clamp((e.clientX / window.innerWidth) * 2 - 1);
    queue();
  }, { passive: true });
})();
