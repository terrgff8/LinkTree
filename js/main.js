const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const blocks = document.querySelectorAll('.scene:not(.scene--hero), .manifest section');

if (!still && 'IntersectionObserver' in window) {
  const watch = new IntersectionObserver((entries) => {
    for (const { isIntersecting, target } of entries) {
      if (!isIntersecting) continue;
      target.classList.replace('waiting', 'arrived');
      watch.unobserve(target);
    }
  }, { threshold: 0.2 });

  for (const block of blocks) {
    if (block.getBoundingClientRect().top < innerHeight) continue;
    block.classList.add('waiting');
    watch.observe(block);
  }
}
