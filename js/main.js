/* ==========================================================
   外觀層：ICONS 表 + dressLinks() + GSAP CDN 失效防護
   ========================================================== */

/* 自繪簡化線稿 icon（Feather/Lucide 風，非官方精確 logo） */
const ICONS = {
  github:
    '<svg viewBox="0 0 20 20" fill="currentColor" stroke="none" aria-hidden="true"><path d="M10 1.6a8.4 8.4 0 0 0-2.66 16.37c.42.08.58-.18.58-.4v-1.4c-2.34.5-2.83-1.13-2.83-1.13-.38-.97-.93-1.23-.93-1.23-.76-.52.06-.51.06-.51.84.06 1.28.86 1.28.86.75 1.28 1.96.91 2.44.7.07-.54.29-.91.53-1.12-1.86-.21-3.82-.93-3.82-4.15 0-.92.33-1.67.86-2.26-.08-.21-.37-1.07.08-2.22 0 0 .7-.23 2.31.86a8 8 0 0 1 4.2 0c1.6-1.09 2.3-.86 2.3-.86.46 1.15.17 2.01.09 2.22.54.59.86 1.34.86 2.26 0 3.23-1.97 3.94-3.84 4.15.3.26.57.77.57 1.55v2.3c0 .22.15.48.58.4A8.4 8.4 0 0 0 10 1.6z"/></svg>',
  x:
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M4 4l12 12M16 4L4 16"/></svg>',
  instagram:
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true"><rect x="3" y="3" width="14" height="14" rx="4"/><circle cx="10" cy="10" r="3.4"/><circle cx="14.3" cy="5.7" r="0.8" fill="currentColor" stroke="none"/></svg>',
  youtube:
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="4.5" width="16" height="11" rx="3"/><path d="M8.5 7.8l4 2.2-4 2.2z" fill="currentColor" stroke="none"/></svg>',
  mail:
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="4" width="16" height="12" rx="2"/><path d="M2.5 5.5L10 11l7.5-5.5"/></svg>',
  line:
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 2.8c-4.4 0-8 2.8-8 6.3 0 3.1 2.8 5.7 6.7 6.2.5.1.6.4.5.9l-.2 1.5c0 .4.3.6.7.4 3.6-2 8.3-4.9 8.3-9 0-3.5-3.6-6.3-8-6.3z"/><path d="M6.5 9.2h.01M10 9.2h.01M13.5 9.2h.01"/></svg>',
  globe:
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><circle cx="10" cy="10" r="7.5"/><path d="M2.5 10h15"/><ellipse cx="10" cy="10" rx="3.4" ry="7.5"/></svg>',
  file:
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" aria-hidden="true"><path d="M11.5 2H5.5A1.5 1.5 0 0 0 4 3.5v13A1.5 1.5 0 0 0 5.5 18h9a1.5 1.5 0 0 0 1.5-1.5V6.5z"/><path d="M11.5 2v4.5H16"/></svg>',
  link:
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true"><path d="M8.5 11.5a4 4 0 0 0 6 .4l2-2a4 4 0 0 0-5.6-5.6L9.8 5.4"/><path d="M11.5 8.5a4 4 0 0 0-6-.4l-2 2a4 4 0 0 0 5.6 5.6l1.1-1.1"/></svg>'
};

function dressLinks() {
  document.querySelectorAll('#link-list .link-card').forEach(function (a, index) {
    const plate = a.classList.contains('is-highlight') ? 'brass' : 'carbon-' + (index % 8);
    a.style.setProperty('--shell', 'url("' + new URL('assets/mat/' + plate + '.webp', document.baseURI) + '")');
    a.style.setProperty('--shell-end', 'url("' + new URL('assets/mat/' + plate + '-end.webp', document.baseURI) + '")');
    a.style.setProperty('--disc', index % 9);

    const skin = document.createElement('span');
    skin.className = 'link-card__skin';
    skin.setAttribute('aria-hidden', 'true');
    skin.appendChild(document.createElement('i'));

    const icon = document.createElement('span');
    icon.className = 'link-card__icon';
    icon.innerHTML = ICONS[a.dataset.icon] || ICONS.link;

    a.prepend(skin, icon);
  });
}

/* 個人資料套用：profile.js 缺失時維持 HTML 靜態值（向後相容） */
(function applyProfile() {
  if (typeof PROFILE === 'undefined' || !PROFILE) return;
  function setText(sel, text) {
    var el = document.querySelector(sel);
    if (el && text) el.textContent = text;
  }
  setText('.name', PROFILE.name);
  setText('.tagline', PROFILE.tagline);
  setText('.bio', PROFILE.bio);
  setText('.avatar-frame--fallback text', PROFILE.initial);
  if (PROFILE.name) {
    document.title = PROFILE.name + ' — PERSONAL UNIT';
    setText('.copyright', '© 2026 ' + PROFILE.name);
  }
})();

dressLinks();

/* 頭像快取破壞：每小時換一次查詢串，後台換圖後最慢一小時全端更新 */
(function () {
  const avatarImg = document.querySelector('.avatar-frame--img');
  if (avatarImg) avatarImg.src = 'assets/avatar.jpg?v=' + Math.floor(Date.now() / 36e5);
})();

/* GSAP CDN 失效防護：內容照常，只是沒動畫 */
if (typeof window.gsap === 'undefined') {
  document.documentElement.classList.add('no-motion');
}
