/* ==========================================================
   動效層 — 全部 GSAP
   Fail-safe：內容 CSS 預設可見，只用 from/fromTo；
   GSAP 沒載入 → 直接 return，頁面是完整靜態頁。
   單一 gsap.matchMedia() 實例、三次 mm.add()：
     A: prefers-reduced-motion → 不註冊任何動畫
     B: 允許動效的所有裝置（含手機）→ 開場序列
     C: 桌機（pointer:fine + >=768px）→ 磁吸 + 頭像傾斜
   ========================================================== */
(function () {
  'use strict';
  if (!window.gsap) return;

  const mm = gsap.matchMedia();
  const CARD_STAGGER = 0.035;

  /* 連結卡飛入的參數 —— 只在開場序列用一次
     每張卡隨機決定從左或從右水平飛入，退到自己完全出畫面為止 */
  function cardFlyInVars(delay) {
    return {
      x: function (i, target) {
        var r = target.getBoundingClientRect();
        return Math.random() < 0.5
          ? -(r.right + 40)
          : (window.innerWidth - r.left + 40);
      },
      autoAlpha: 0,
      duration: 0.36,
      ease: 'expo.out', // 前段極快、尾段硬煞住 —— 參考片就是這種減速曲線
      stagger: CARD_STAGGER,
      delay: delay || 0
    };
  }

  /* ---- Context A：reduced motion，什麼都不做（CSS 端另有保險） ---- */
  mm.add('(prefers-reduced-motion: reduce)', function () {});

  /* ---- Context B：基準動效（含手機） ---- */
  mm.add('(prefers-reduced-motion: no-preference)', function () {
    const boot = gsap.timeline({ defaults: { ease: 'expo.out' } });

    boot
      .from('.avatar', { autoAlpha: 0, duration: 0.6 }, 0)
      .from('.tagline', { y: 12, autoAlpha: 0, duration: 0.58 }, 0.08)
      .from('.name', { y: 20, autoAlpha: 0, duration: 0.58 }, 0.14)
      .from('.bio', { y: 12, autoAlpha: 0, duration: 0.58 }, 0.22)
      .from('.link-card', cardFlyInVars(), 0.3)
      .from('#spec', { autoAlpha: 0, duration: 0.58 }, 0.8);

    /* 這裡原本掛了一組全域 pointerdown/touchstart 監聽，
       在首次手勢時解鎖音訊並「帶著音效重播一次卡片飛入」。
       副作用是使用者第一次點連結時，卡片會在 pointerdown 當下被
       gsap.from 瞬間移出畫面，click 因此不成立 —— 也就是「第一下沒反應、
       要點第二下」。音效已整組移除，這段監聽一併拿掉。 */

    return function () {
      boot.kill();
    };
  });

  /* ---- Context C：桌機增強 ---- */
  mm.add('(prefers-reduced-motion: no-preference) and (pointer: fine) and (min-width: 768px)', function () {
    const cleanups = [];

    // 磁吸按鈕：quickTo 免 tween 重複配置，位移上限 ±1.4px
    document.querySelectorAll('.link-card').forEach(function (btn) {
      btn.style.willChange = 'transform';
      const xTo = gsap.quickTo(btn, 'x', { duration: 0.35, ease: 'power3' });
      const yTo = gsap.quickTo(btn, 'y', { duration: 0.35, ease: 'power3' });

      function onMove(e) {
        const r = btn.getBoundingClientRect();
        const relX = (e.clientX - r.left - r.width / 2) / (r.width / 2);
        const relY = (e.clientY - r.top - r.height / 2) / (r.height / 2);
        xTo(gsap.utils.clamp(-1.4, 1.4, relX * 1.4));
        yTo(gsap.utils.clamp(-1.4, 1.4, relY * 1.4));
      }
      function onLeave() { xTo(0); yTo(0); }

      btn.addEventListener('pointermove', onMove);
      btn.addEventListener('pointerleave', onLeave);
      cleanups.push(function () {
        btn.removeEventListener('pointermove', onMove);
        btn.removeEventListener('pointerleave', onLeave);
        btn.style.willChange = '';
        gsap.set(btn, { x: 0, y: 0 });
      });
    });

    // 頭像指標傾斜 ±3deg
    const avatar = document.querySelector('.avatar');
    if (avatar) {
      const rxTo = gsap.quickTo(avatar, 'rotationX', { duration: 0.4, ease: 'power2' });
      const ryTo = gsap.quickTo(avatar, 'rotationY', { duration: 0.4, ease: 'power2' });
      const zone = document.getElementById('identity');

      function onTilt(e) {
        const r = zone.getBoundingClientRect();
        const relX = (e.clientX - r.left - r.width / 2) / (r.width / 2);
        const relY = (e.clientY - r.top - r.height / 2) / (r.height / 2);
        ryTo(gsap.utils.clamp(-3, 3, relX * 3));
        rxTo(gsap.utils.clamp(-3, 3, -relY * 3));
      }
      function onTiltLeave() { rxTo(0); ryTo(0); }

      zone.addEventListener('pointermove', onTilt);
      zone.addEventListener('pointerleave', onTiltLeave);
      cleanups.push(function () {
        zone.removeEventListener('pointermove', onTilt);
        zone.removeEventListener('pointerleave', onTiltLeave);
        gsap.set(avatar, { rotationX: 0, rotationY: 0 });
      });
    }

    return function () {
      cleanups.forEach(function (fn) { fn(); });
    };
  });
})();
