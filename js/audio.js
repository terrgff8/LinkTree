/* ==========================================================
   音效層 — Web Audio 現場合成的「傳送陣」低沉音，無音檔
   構成：低頻 sine 下掃（124→38Hz）＋ lowpass 白噪衝擊，
        過壓縮器避免多發齊射時破音。
   瀏覽器政策：AudioContext 必須在使用者手勢裡 resume，
        所以本檔只提供 unlock()／teleportSwarm()，何時呼叫由 motion.js 決定。
   ========================================================== */
window.LudensAudio = (function () {
  'use strict';

  var AC = window.AudioContext || window.webkitAudioContext;
  var ctx = null;
  var master = null;
  var noiseBuf = null;

  function buildNoise(ac) {
    var len = Math.floor(ac.sampleRate * 0.8);
    var buf = ac.createBuffer(1, len, ac.sampleRate);
    var data = buf.getChannelData(0);
    for (var i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
    return buf;
  }

  /* 匯流排：壓縮器擋齊射爆音 */
  function buildBus(ac) {
    var comp = ac.createDynamicsCompressor();
    comp.threshold.value = -18;
    comp.ratio.value = 8;
    comp.attack.value = 0.003;
    comp.release.value = 0.25;
    var gain = ac.createGain();
    gain.gain.value = 0.28;
    gain.connect(comp);
    comp.connect(ac.destination);
    return gain;
  }

  /* 單發風切音 — 唯一的合成邏輯，線上播放與離線算繪共用
     頻譜照參考片實測配比：120–300Hz 為主體（約 2/3），40–120Hz 撐重量，
     300–700Hz 只在起音出現，700Hz 以上幾乎不給 —— 所以是「風」不是「電子嗶」。
     ac: AudioContext 或 OfflineAudioContext；at: 絕對時間 */
  function voice(ac, dest, noise, at) {
    // 主體：白噪過 bandpass，中心頻率 340→110Hz 下掃（參考片重心 290→95Hz）
    // Q 與各層增益是用參考片頻譜掃參數配出來的：實測 23/64/12/1 對參考 23/67/8/1
    var body = ac.createBufferSource();
    body.buffer = noise;

    var bp = ac.createBiquadFilter();
    bp.type = 'bandpass';
    bp.Q.value = 2.4;
    bp.frequency.setValueAtTime(340, at);
    bp.frequency.exponentialRampToValueAtTime(110, at + 0.32);

    var bg = ac.createGain();
    bg.gain.setValueAtTime(0.0001, at);
    bg.gain.exponentialRampToValueAtTime(11, at + 0.045);
    bg.gain.exponentialRampToValueAtTime(3.3, at + 0.16); // 兩段式衰減：先急落再留尾
    bg.gain.exponentialRampToValueAtTime(0.0001, at + 0.4);

    body.connect(bp);
    bp.connect(bg);
    bg.connect(dest);
    body.start(at);
    body.stop(at + 0.45);

    // 起音空氣層：只有前 0.15 秒的 300–700Hz，讓手機喇叭也帶得動
    var air = ac.createBufferSource();
    air.buffer = noise;

    var ap = ac.createBiquadFilter();
    ap.type = 'bandpass';
    ap.Q.value = 1.4;
    ap.frequency.setValueAtTime(620, at);
    ap.frequency.exponentialRampToValueAtTime(300, at + 0.12);

    var ag = ac.createGain();
    ag.gain.setValueAtTime(0.0001, at);
    ag.gain.exponentialRampToValueAtTime(0.25, at + 0.02);
    ag.gain.exponentialRampToValueAtTime(0.0001, at + 0.16);

    air.connect(ap);
    ap.connect(ag);
    ag.connect(dest);
    air.start(at);
    air.stop(at + 0.18);

    // 重量：低頻 sine 下掃，佔約兩成能量（參考片 40–120Hz 就是 23%）
    var sub = ac.createOscillator();
    sub.type = 'sine';
    sub.frequency.setValueAtTime(105, at);
    sub.frequency.exponentialRampToValueAtTime(52, at + 0.3);

    var sg = ac.createGain();
    sg.gain.setValueAtTime(0.0001, at);
    sg.gain.exponentialRampToValueAtTime(0.32, at + 0.035);
    sg.gain.exponentialRampToValueAtTime(0.096, at + 0.18);
    sg.gain.exponentialRampToValueAtTime(0.0001, at + 0.4);

    sub.connect(sg);
    sg.connect(dest);
    sub.start(at);
    sub.stop(at + 0.44);
  }

  /* 必須從使用者手勢事件裡呼叫，否則 resume() 不會成功 */
  function unlock() {
    if (!AC) return Promise.reject(new Error('no-webaudio'));
    if (!ctx) {
      try {
        ctx = new AC();
        master = buildBus(ctx);
        noiseBuf = buildNoise(ctx);
      } catch (e) { return Promise.reject(e); }
    }
    var p = ctx.state === 'suspended' ? ctx.resume() : Promise.resolve();
    return p.then(function () {
      if (ctx.state !== 'running') throw new Error('audio-blocked');
      return true;
    });
  }

  /* 整段飛入只響這一發；回傳相對現在的延遲（給動畫對時用） */
  function teleport() {
    if (!ctx || ctx.state !== 'running') return 0;
    var lead = 0.05; // 給排程一點餘裕，避免起音被截掉
    voice(ctx, master, noiseBuf, ctx.currentTime + lead);
    return lead;
  }

  /* 測試探針：用同一份 voice() 離線算繪，回傳 AudioBuffer（無副作用、不出聲） */
  function renderOffline(n, each, seconds) {
    var rate = 44100;
    var off = new (window.OfflineAudioContext || window.webkitOfflineAudioContext)(1, Math.ceil(rate * seconds), rate);
    var bus = buildBus(off);
    var noise = buildNoise(off);
    for (var i = 0; i < n; i++) voice(off, bus, noise, 0.05 + i * each);
    return off.startRendering();
  }

  return {
    unlock: unlock,
    teleport: teleport,
    renderOffline: renderOffline,
    isRunning: function () { return !!ctx && ctx.state === 'running'; }
  };
})();
