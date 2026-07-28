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

  /* 單發傳送音 — 唯一的合成邏輯，線上播放與離線算繪共用
     ac: AudioContext 或 OfflineAudioContext；at: 絕對時間；i: 第幾張卡（微調音高） */
  function voice(ac, dest, noise, at, i) {
    var detune = 1 + (i % 4) * 0.06;

    // 低頻主體：下掃 sine
    var osc = ac.createOscillator();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(124 * detune, at);
    osc.frequency.exponentialRampToValueAtTime(38, at + 0.42);

    var g = ac.createGain();
    g.gain.setValueAtTime(0.0001, at);
    g.gain.exponentialRampToValueAtTime(0.9, at + 0.025);
    g.gain.exponentialRampToValueAtTime(0.0001, at + 0.55);

    osc.connect(g);
    g.connect(dest);
    osc.start(at);
    osc.stop(at + 0.6);

    // 中頻起振層：手機喇叭推不出 200Hz 以下，沒這層等於整個音效消失
    var mid = ac.createOscillator();
    mid.type = 'triangle';
    mid.frequency.setValueAtTime(560 * detune, at);
    mid.frequency.exponentialRampToValueAtTime(150, at + 0.14);

    var mg = ac.createGain();
    mg.gain.setValueAtTime(0.0001, at);
    mg.gain.exponentialRampToValueAtTime(0.34, at + 0.012);
    mg.gain.exponentialRampToValueAtTime(0.0001, at + 0.22);

    mid.connect(mg);
    mg.connect(dest);
    mid.start(at);
    mid.stop(at + 0.25);

    // 空氣感：白噪過 lowpass，起點留在中頻才有「咻」的質感
    var src = ac.createBufferSource();
    src.buffer = noise;

    var lp = ac.createBiquadFilter();
    lp.type = 'lowpass';
    lp.Q.value = 4;
    lp.frequency.setValueAtTime(2600, at);
    lp.frequency.exponentialRampToValueAtTime(160, at + 0.35);

    var ng = ac.createGain();
    ng.gain.setValueAtTime(0.0001, at);
    ng.gain.exponentialRampToValueAtTime(0.42, at + 0.015);
    ng.gain.exponentialRampToValueAtTime(0.0001, at + 0.4);

    src.connect(lp);
    lp.connect(ng);
    ng.connect(dest);
    src.start(at);
    src.stop(at + 0.45);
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
    var lead = 0.06; // 給排程一點餘裕，避免起音被截掉
    voice(ctx, master, noiseBuf, ctx.currentTime + lead, 0);
    return lead;
  }

  /* 測試探針：用同一份 voice() 離線算繪，回傳 AudioBuffer（無副作用、不出聲） */
  function renderOffline(n, each, seconds) {
    var rate = 44100;
    var off = new (window.OfflineAudioContext || window.webkitOfflineAudioContext)(1, Math.ceil(rate * seconds), rate);
    var bus = buildBus(off);
    var noise = buildNoise(off);
    for (var i = 0; i < n; i++) voice(off, bus, noise, 0.05 + i * each, i);
    return off.startRendering();
  }

  return {
    unlock: unlock,
    teleport: teleport,
    renderOffline: renderOffline,
    isRunning: function () { return !!ctx && ctx.state === 'running'; }
  };
})();
