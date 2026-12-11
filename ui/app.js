/* Inky · focus. Polls GET /state every 500 ms and renders it; push-to-talk records WAV.
 *
 * URL params (for rehearsal and review, never needed on stage):
 *   ?mock=<scene>   fake /state locally: idle, awaiting, focus, watching, l1, l2, l3, break,
 *                   bargain (old shape, no state.bargain), bargain-ask, bargain-judging,
 *                   bargain-guilt, quit-deal, report, report-weak, report-fair, report-deal,
 *                   supportive, proud, deal, excuse, down, cycle
 *   ?sheet=1        every emotion side by side, animating, for review (?sheet=furious: one, big)
 *   ?theme=dark     dark canvas (the default is paper, which projects best and suits black ink)
 *   ?overlay=1      only Inky and his caption bubble on a transparent page, for the macOS panel
 *                   that carries him around the screen (combine with ?mock=<scene>; &bubble=top|left|right)
 *   ?overlaypreview=1  the overlay at its four panel sizes on a desktop-like backdrop, for review
 *                   (&scene=l2, &bg=wallpaper|light|dark|checker, &live=1 to let the lines come and go)
 *   with ?mock:     &hold=1 keeps him speaking; &lips=estimate drops state.speaking (the old fallback)
 *
 * Lip-sync: state.speaking is the line whose audio is playing right now (null when quiet). The
 * mouth moves exactly while it is set, shaped by the line's letters. Without the field, the old
 * estimate (about 60 ms a character) stands in.
 *
 * Quitting early (the bargain): state.bargain = {step: asking|guilt|released, reason, verdict,
 * seconds_left, judging} drives the countdown and the offer; state.quit_deal = {seconds_left, free}
 * is the "five more minutes" deal, shown under the timer. Without state.bargain the countdown
 * falls back to a local 30 s estimate from when the bargain phase began.
 */
(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  const MOCK = params.get('mock');
  const SHEET = params.get('sheet');          // '1' for all, or one emotion name to see it alone
  const OVERLAY = params.get('overlay') === '1' && !SHEET;
  const PREVIEW = params.get('overlaypreview') === '1' || (params.get('overlay') === '1' && !!SHEET);
  if (params.get('theme') === 'dark') document.body.classList.add('theme-dark');

  const POLL_MS = 500;
  const BARGAIN_S = 30;          // the server's answer window (BARGAIN_REASON_S); only a fallback
  const INTENT_HOLD_MS = 9000;
  const TALK_MS_PER_CHAR = 60;
  const MIN_PTT_MS = 300;

  // ------------------------------------------------------------------ Inky
  const DROP = 'M100 6C118 46 178 92 178 152a78 78 0 0 1-156 0C22 92 82 46 100 6Z';
  // Points on the upper outline: when he boils, these bulge out of the silhouette.
  const BOIL = [[124.8, 43.8, 8], [145.8, 71.5, 11], [164.6, 101.6, 12], [176.3, 134.4, 10],
    [75.2, 43.8, 8], [54.2, 71.5, 11], [35.4, 101.6, 12], [23.7, 134.4, 10], [100, 14, 5]];
  const BUBBLES = [[92, 30, 3.5], [126, 52, 3], [66, 64, 3], [146, 86, 3.5], [104, 18, 2.5]];

  function eye(side, cx) {
    const x = side === 'l' ? 68 : 100;
    const tear = side === 'l' ? 'M76 166c1.6 3 3.4 5.2 3.4 7.2a3.4 3.4 0 0 1-6.8 0c0-2 1.8-4.2 3.4-7.2Z'
                              : 'M124 166c1.6 3 3.4 5.2 3.4 7.2a3.4 3.4 0 0 1-6.8 0c0-2 1.8-4.2 3.4-7.2Z';
    return `<g class="eye eye-${side}">
      <ellipse class="pupil" cx="${cx}" cy="160" rx="8.5" ry="8.5"/>
      <rect class="ul" x="${x}" y="129.5" width="32" height="22"/>
      <rect class="ll" x="${x}" y="168.5" width="32" height="18"/>
      <path class="arc" d="M${cx - 10} 164q10-13 20 0"/>
      <path class="tear" d="${tear}"/>
    </g>`;
  }

  let inkyCount = 0;
  function inkySVG(label) {
    const id = `inky-boil-${++inkyCount}`;
    return `<svg class="inky" viewBox="-50 -40 300 310" role="img" aria-label="${label || 'Inky'}" style="--boil-filter:url(#${id})">
  <defs>
    <filter id="${id}" x="-20%" y="-20%" width="140%" height="140%">
      <feTurbulence type="fractalNoise" baseFrequency="0.028" numOctaves="2" seed="3" result="n">
        <animate attributeName="baseFrequency" dur="1.1s" values="0.026;0.04;0.03;0.026" repeatCount="indefinite"/>
      </feTurbulence>
      <feDisplacementMap in="SourceGraphic" in2="n" scale="11" xChannelSelector="R" yChannelSelector="G"/>
    </filter>
  </defs>
  <ellipse class="shadow" cx="100" cy="244" rx="68" ry="8"/>
  <g class="mark" aria-hidden="true">
    <path d="M182 62l11 11 24-28"/>
    <path class="spark" d="M206 92l4 10 10 4-10 4-4 10-4-10-10-4 10-4z"/>
  </g>
  <g class="fx"><g class="mic"><g class="body"><g class="lean">
    <g class="hide-boil"><g class="boil">${BOIL.map(([x, y, r], i) => `<circle cx="${x}" cy="${y}" r="${r}" style="--i:${i}"/>`).join('')}</g>
    <path class="ink" d="${DROP}"/></g>
    <path class="ink ink-core" d="${DROP}"/>
    <g class="bubbles">${BUBBLES.map(([x, y, r], i) => `<circle cx="${x}" cy="${y}" r="${r}" style="--i:${i}"/>`).join('')}</g>
    <g class="eyes">${eye('l', 84)}${eye('r', 116)}</g>
    <g class="mouth-g"><ellipse class="mouth" cx="100" cy="191" rx="10" ry="6.5"/></g>
    <path class="bead" d="M100 226c3 5 5.5 9 5.5 12.5a5.5 5.5 0 0 1-11 0c0-3.5 2.5-7.5 5.5-12.5Z"/>
    <g class="drip"><path class="drip-drop" d="M150 206c3.4 6 7 10.4 7 14.6a7 7 0 0 1-14 0c0-4.2 3.6-8.6 7-14.6Z"/></g>
  </g></g></g></g>
  <g class="flicks"></g>
</svg>`;
  }

  const NO_BLINK = new Set(['sleepy', 'proud', 'furious']);
  const estimateMs = (text) => Math.max(1100, Math.min(9000, (text || '').length * TALK_MS_PER_CHAR));

  class Inky {
    constructor(host, splatHost) {
      host.innerHTML = inkySVG();
      this.svg = host.querySelector('svg');
      this.flicks = this.svg.querySelector('.flicks');
      this.splatHost = splatHost || null;
      this.mouth = this.svg.querySelector('.mouth');
      this.emo = '';
      this.placeSplat = null;     // (svgEl, scale) => void; the overlay places splats in pixels
      this.lip = null;            // {lips, t0, end, open, wide, last}
      this.raf = 0;
      this.setEmo('sleepy');
      this.scheduleBlink();
    }
    setEmo(emo) {
      if (emo === this.emo) return;
      const prev = this.emo;
      this.emo = emo;
      this.svg.dataset.emo = emo;
      this.svg.setAttribute('aria-label', `Inky, ${emo}`);
      if (prev && emo === 'proud') this.oneShot('do-hop', 650);
    }
    scheduleBlink() {
      const wait = 2200 + Math.random() * 3800;
      setTimeout(() => {
        if (!NO_BLINK.has(this.emo) && !document.hidden) {
          this.svg.classList.add('blink');
          setTimeout(() => this.svg.classList.remove('blink'), 140);
          if (Math.random() < 0.18) setTimeout(() => {           // the occasional double blink
            this.svg.classList.add('blink');
            setTimeout(() => this.svg.classList.remove('blink'), 120);
          }, 260);
        }
        this.scheduleBlink();
      }, wait);
    }
    oneShot(cls, ms) {
      this.svg.classList.remove('do-hop', 'do-shake', 'do-thud');
      void this.svg.getBoundingClientRect();                      // restart the animation
      this.svg.classList.add(cls);
      setTimeout(() => this.svg.classList.remove(cls), ms);
    }
    // A line lands without timing from the server: the mouth moves for an estimate of how
    // long it takes to say (about 60 ms a character), and the body reacts to the mood.
    speak(text) {
      this.lipsStart(text, estimateMs(text));
      this.react();
    }
    react() {
      if (this.emo === 'furious') { this.oneShot('do-thud', 800); this.flick(7); this.splat(2 + Math.floor(Math.random() * 2)); }
      else if (this.emo === 'angry') { this.oneShot('do-shake', 550); this.flick(4); }
      else if (this.emo !== 'sleepy') this.oneShot('do-hop', 650);
    }
    // Lip-sync: the mouth follows the letters of the line until lipsStop() (or `ms`, if given).
    lipsStart(text, ms) {
      const now = performance.now();
      this.lip = { lips: InkyOverlay.lips(text), t0: now, end: ms ? now + ms : Infinity,
        open: this.lip ? this.lip.open : 0, wide: this.lip ? this.lip.wide : 0.6, last: now };
      this.svg.classList.add('talk');
      if (!this.raf) this.raf = requestAnimationFrame((t) => this.lipFrame(t));
    }
    lipsStop() {
      if (this.lip) this.lip.end = 0;
    }
    get talking() { return !!this.lip && this.lip.end > performance.now(); }
    lipFrame(now) {
      const L = this.lip;
      if (!L || now >= L.end) {
        this.raf = 0;
        this.lip = null;
        this.svg.classList.remove('talk');
        this.mouth.style.removeProperty('transform');      // the CSS closes it, with its transition
        this.mouth.style.removeProperty('animation');
        this.mouth.style.removeProperty('transition');
        return;
      }
      const target = InkyOverlay.mouthAt(L.lips, now - L.t0);
      const k = 1 - Math.exp(-(now - L.last) / 38);       // ease toward the shape, ~40 ms
      L.last = now;
      L.open += (target.open - L.open) * k;
      L.wide += (target.wide - L.wide) * k;
      this.mouth.style.animation = 'none';
      this.mouth.style.transition = 'none';
      this.mouth.style.transform = `scale(${(0.42 + 0.58 * L.wide).toFixed(3)}, ${Math.max(0.02, L.open).toFixed(3)})`;
      this.raf = requestAnimationFrame((t) => this.lipFrame(t));
    }
    // Small droplets flicked off the body.
    flick(n) {
      for (let i = 0; i < n; i++) {
        const left = Math.random() < 0.5;
        const x = left ? 40 + Math.random() * 30 : 130 + Math.random() * 30;
        const y = 80 + Math.random() * 70;
        const c = document.createElementNS('http://www.w3.org/2000/svg', 'ellipse');
        c.setAttribute('class', 'flick');
        c.setAttribute('cx', x); c.setAttribute('cy', y);
        const r = 2.5 + Math.random() * 4;
        c.setAttribute('rx', r); c.setAttribute('ry', r * 1.15);
        c.style.setProperty('--dx', `${(left ? -1 : 1) * (30 + Math.random() * 50)}px`);
        c.style.setProperty('--dy', `${-20 - Math.random() * 45}px`);
        c.style.animationDelay = `${Math.random() * 80}ms`;
        this.flicks.appendChild(c);
        setTimeout(() => c.remove(), 950);
      }
    }
    // Ink splattered onto the page around him. Stays until clearSplats().
    splat(n) {
      if (!this.splatHost) return;
      const have = this.splatHost.querySelectorAll('.splat:not(.gone)').length;
      for (let i = 0; i < n && have + i < 14; i++) {
        const sp = makeSplat();
        if (this.placeSplat) this.placeSplat(sp, parseFloat(sp.style.getPropertyValue('--sc')) || 1);
        this.splatHost.appendChild(sp);
      }
    }
    clearSplats() {
      if (!this.splatHost) return;
      this.splatHost.querySelectorAll('.splat:not(.gone)').forEach((s) => {
        s.classList.add('gone');
        setTimeout(() => s.remove(), 1300);
      });
    }
    setMic(v) { this.svg.style.setProperty('--mic', v.toFixed(3)); }
  }

  // An irregular ink blot with satellite drops and one streak, placed around Inky but off his body.
  function makeSplat() {
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '-60 -60 120 120');
    svg.setAttribute('class', 'splat');
    const pts = [];
    const k = 9 + Math.floor(Math.random() * 4);
    const R = 16 + Math.random() * 10;
    for (let i = 0; i < k; i++) {
      const a = (i / k) * Math.PI * 2;
      const r = R * (0.72 + Math.random() * 0.5);
      pts.push([Math.cos(a) * r, Math.sin(a) * r]);
    }
    const mid = (p, q) => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
    let d = `M${mid(pts[k - 1], pts[0]).join(' ')}`;
    for (let i = 0; i < k; i++) {
      const p = pts[i]; const m = mid(p, pts[(i + 1) % k]);
      d += `Q${p[0].toFixed(1)} ${p[1].toFixed(1)} ${m[0].toFixed(1)} ${m[1].toFixed(1)}`;
    }
    let html = `<path d="${d}Z"/>`;
    const drops = 4 + Math.floor(Math.random() * 5);
    for (let i = 0; i < drops; i++) {
      const a = Math.random() * Math.PI * 2;
      const dist = R * (1.25 + Math.random() * 1.1);
      const r = 1.5 + Math.random() * 4.5;
      html += `<circle cx="${(Math.cos(a) * dist).toFixed(1)}" cy="${(Math.sin(a) * dist).toFixed(1)}" r="${r.toFixed(1)}"/>`;
    }
    // a few drops flung outward, stretched along the direction they flew
    const flung = 2 + Math.floor(Math.random() * 3);
    for (let i = 0; i < flung; i++) {
      const deg = Math.random() * 360;
      const dist = R * (1.9 + Math.random() * 0.9);
      const len = 3 + Math.random() * 5;
      html += `<ellipse cx="${dist.toFixed(1)}" cy="0" rx="${len.toFixed(1)}" ry="${(len * 0.42).toFixed(1)}" transform="rotate(${deg.toFixed(0)})"/>`;
    }
    svg.innerHTML = html;
    // Around him, never on his face: angle anywhere, distance past his body radius.
    // Sideways only: never on his head and never down into the subtitle.
    const side = Math.random() < 0.5 ? 0 : Math.PI;
    const a = side + (Math.random() - 0.5) * (Math.PI * 0.62);
    const dist = 0.32 + Math.random() * 0.16;
    svg.style.left = `${50 + Math.cos(a) * dist * 100}%`;
    svg.style.top = `${54 + Math.sin(a) * dist * 88}%`;
    svg.style.setProperty('--rot', `${Math.floor(Math.random() * 360)}deg`);
    svg.style.setProperty('--sc', (0.6 + Math.random() * 0.8).toFixed(2));
    return svg;
  }

  // ------------------------------------------------------------------ emotions
  // Derived from /state. watching and last_intent are optional fields; without them
  // the activity label stands in for watching, and talk responses supply the intent.
  const EMOTIONS = [
    ['sleepy', 'Sleepy', 'Idle, no session'],
    ['listening', 'Listening', 'Waiting for your task, or you hold talk'],
    ['content', 'Content', 'Focus, on task or neutral'],
    ['suspicious', 'Suspicious', 'Off task, grace period running'],
    ['annoyed', 'Annoyed', 'Level 1, nudge'],
    ['angry', 'Angry', 'Level 2, personal'],
    ['furious', 'Furious', 'Level 3, nuclear'],
    ['proud', 'Proud', 'Back on task, clean Pomodoro'],
    ['smug', 'Smug', 'Won a deal or an argument'],
    ['skeptical', 'Skeptical', 'Replying to an excuse'],
    ['relaxed', 'Relaxed', 'Break'],
    ['pleading', 'Pleading', 'Bargain: you tapped to quit, he asks why'],
    ['caring', 'Caring', 'Supportive mode after a rough day'],
  ];

  let intent = null;          // {kind, at}
  let pttHeld = false;

  function noteIntent(kind) {
    if (!kind) return;
    intent = { kind, at: Date.now() };
  }

  function currentIntent() {
    if (!intent) return null;
    const age = Date.now() - intent.at;
    if (age > INTENT_HOLD_MS) return null;
    // An excuse (or a weak reason to quit) gets a skeptical reply, then he settles into having won.
    if (intent.kind === 'excuse' || intent.kind === 'bargain_weak') return age < 3800 ? 'skeptical' : 'smug';
    return INTENT_EMO[intent.kind] || intent.kind;
  }
  // The bargain's intents, as the face they put on him.
  const INTENT_EMO = {
    bargain_ask: 'pleading', bargain: 'pleading',
    bargain_fair: 'caring', bargain_keep: 'proud', bargain_quit: 'pleading',
  };

  function isOffNow(s) {
    if (s.watching === true) return true;
    return !!(s.activity && s.activity.label === 'off_task');
  }

  function deriveEmo(s) {
    if (pttHeld) return 'listening';
    const p = s.phase;
    if (p === 'idle') return 'sleepy';
    if (p === 'awaiting_task') return 'listening';
    const it = currentIntent();
    if (p === 'bargain') {
      const bg = s.bargain || {};
      if (bg.judging) return 'skeptical';                 // weighing your reason
      if (bg.step === 'guilt') return it === 'skeptical' ? 'skeptical' : 'smug';
      if (s.supportive) return 'caring';
      // Asking. He reads along, one eyebrow up, while you type your reason.
      return el && el.input && el.input.value.trim() ? 'skeptical' : 'pleading';
    }
    if (p === 'report') {
      const r = s.report || {};
      if (it === 'pleading' || it === 'caring') return it;   // the moment you leave
      if (r.quit_verdict === 'fair') return 'caring';
      if (r.quit_verdict === 'weak') return r.supportive ? 'caring' : 'smug';
      return (r.slips || 0) <= 1 ? 'proud' : 'smug';
    }
    if (p === 'break') return s.supportive ? 'caring' : 'relaxed';
    if (s.mood === 'proud') return 'proud';
    if (s.supportive) return 'caring';
    const level = s.level || 0;
    if (it === 'allow') return 'content';
    if (it === 'rough_day' || it === 'caring') return 'caring';
    if (it === 'proud' && level < 2) return 'proud';     // took the deal, stayed: good
    if (it === 'pleading' && !isOffNow(s)) return 'pleading';
    if (it && level < 3) {
      if (it === 'deal' || it === 'smug') return 'smug';
      if (it === 'skeptical') return 'skeptical';
    }
    const offNow = isOffNow(s);
    // Anger follows the level only while you're still off task. Back at work, he cools
    // to a dry stare until the level resets.
    if (offNow) {
      if (level >= 3) return 'furious';
      if (level === 2) return 'angry';
      if (level === 1) return 'annoyed';
      return 'suspicious';
    }
    if (level >= 2) return 'annoyed';
    return 'content';
  }

  // ------------------------------------------------------------------ sheet
  if (SHEET) { buildSheet(); return; }

  function buildSheet() {
    document.title = 'Inky · emotion sheet';
    document.body.className = 'sheet-mode';
    document.body.innerHTML = `<div class="light" aria-hidden="true"></div>
      <header class="sheet-head"><div class="brand"><span>Inky</span></div><p>Every emotion, live. A line lands every few seconds so you can see the reactions.</p></header>
      <main class="sheet" id="sheet"></main>`;
    const grid = $('sheet');
    let all = [...EMOTIONS, ['talking', 'Talking', 'Any emotion while a line is spoken']];
    if (SHEET !== '1') {
      all = all.filter(([e]) => e === SHEET);
      if (!all.length) all = EMOTIONS.slice(0, 1);
      grid.classList.add('solo');
    }
    const inkies = [];
    for (const [emo, name, when] of all) {
      const cell = document.createElement('section');
      cell.className = `cell cell-${emo}`;
      cell.innerHTML = `<div class="cell-stage"><div class="spot"></div><div class="splats"></div><div class="inky-host"></div></div>
        <h3>${name}</h3><p>${when}</p>`;
      grid.appendChild(cell);
      const inky = new Inky(cell.querySelector('.inky-host'), cell.querySelector('.splats'));
      inky.setEmo(emo === 'talking' ? 'content' : emo);
      inkies.push([emo, inky]);
      if (emo === 'furious') inky.splat(5);
    }
    let t = 0;
    setInterval(() => {
      t += 1;
      for (const [emo, inky] of inkies) {
        if (emo === 'talking') inky.speak('Close the tab. You know which one.');
        if (emo === 'angry' && t % 2 === 0) inky.speak('TikTok again? Stats is due Friday.');
        if (emo === 'furious' && t % 2 === 1) {
          inky.speak('Third time. I am minimising it.');
          if (inky.splatHost.querySelectorAll('.splat:not(.gone)').length > 9) inky.clearSplats();
        }
      }
    }, 1800);
    const listen = inkies.find(([e]) => e === 'listening')[1];
    let ph = 0;
    setInterval(() => { ph += 0.35; listen.setMic(Math.max(0, Math.sin(ph) * Math.sin(ph * 2.3)) * 0.9); }, 60);
  }

  // ------------------------------------------------------------------ overlay preview
  // The overlay at the four panel sizes the macOS app uses, on a desktop-like backdrop, so the
  // transparency, the bubble and the fit can be judged by eye. Each frame is the real overlay page.
  if (PREVIEW) { buildPreview(); return; }

  function buildPreview() {
    const SCENE_BTNS = [['calm', 'Calm'], ['suspicious', 'Suspicious'], ['l1', 'Level 1'], ['l2', 'Level 2'],
      ['l3', 'Level 3'], ['proud', 'Proud'], ['phone', 'Phone slip'], ['excuse', 'Excuse'], ['long', 'Longest line'],
      ['break', 'Break'], ['bargain-ask', 'Bargain'], ['bargain-guilt', 'Guilt trip'], ['idle', 'Asleep'], ['down', 'Server down']];
    const BGS = [['wallpaper', 'Wallpaper'], ['light', 'Light window'], ['dark', 'Dark window'], ['checker', 'Checker']];
    const SLOTS = [
      ['corner', 140, 170, 'Corner', 'calm, bottom-right'],
      ['perched', 180, 220, 'Perched', 'on the offending window'],
      ['phone', 360, 300, 'Centre-bottom', 'phone slip'],
      ['big', 520, 560, 'Big, centred', 'level 3, screen dimmed'],
    ];
    const scene = params.get('scene') || 'l2';
    const bg = params.get('bg') || 'wallpaper';
    const live = params.get('live') === '1';
    document.title = 'Inky · overlay preview';
    document.documentElement.classList.add('pv-root');
    document.body.className = 'pv-mode';
    const link = (k, v) => { const q = new URLSearchParams(location.search); q.set('overlaypreview', '1'); q.delete('overlay'); q.delete('sheet'); q.set(k, v); return `?${q}`; };
    document.body.innerHTML = `
      <header class="pv-head">
        <div class="brand"><span>Inky</span><span class="pv-sub">overlay preview</span></div>
        <nav class="pv-nav" aria-label="Scene">${SCENE_BTNS.map(([k, n]) => `<a href="${link('scene', k)}" class="${k === scene ? 'on' : ''}">${n}</a>`).join('')}</nav>
        <nav class="pv-nav" aria-label="Backdrop">${BGS.map(([k, n]) => `<a href="${link('bg', k)}" class="${k === bg ? 'on' : ''}">${n}</a>`).join('')}
          <a href="${link('live', live ? '0' : '1')}" class="${live ? 'on' : ''}">${live ? 'Live lines' : 'Held line'}</a></nav>
      </header>
      <main class="pv-desk" data-bg="${bg}">
        <div class="pv-win pv-win-a" aria-hidden="true"><i></i><i></i><i></i><b>Statistics assignment.pdf</b></div>
        <div class="pv-win pv-win-b" aria-hidden="true"><i></i><i></i><i></i><b>MrBeast: I Survived 7 Days - YouTube</b></div>
        ${scene === 'l3' ? '<div class="pv-dim" aria-hidden="true"></div>' : ''}
        <div class="pv-row">${SLOTS.map(([k, w, h, name, role]) => `
          <figure class="pv-slot pv-${k}">
            <div class="pv-frame" style="width:${w}px;height:${h}px">
              <iframe title="${name} overlay" tabindex="-1" scrolling="no" width="${w}" height="${h}"
                src="?overlay=1&mock=${encodeURIComponent(scene)}${live ? '' : '&hold=1'}"></iframe>
            </div>
            ${k === 'perched' ? '<div class="pv-perch" aria-hidden="true"><i></i><i></i><i></i><b>YouTube</b></div>' : ''}
            <figcaption><b>${name}</b> ${w}×${h} · ${role}</figcaption>
          </figure>`).join('')}
        </div>
      </main>`;
  }

  // ------------------------------------------------------------------ overlay page
  // Only Inky and his bubble. Everything else on the page stays in the DOM (render() keeps
  // writing to it) but is hidden and inert, so nothing can take focus or scroll.
  let ov = null;
  if (OVERLAY) ov = buildOverlay();

  function buildOverlay() {
    document.title = 'Inky · overlay';
    document.documentElement.classList.add('ov-root');
    document.body.classList.add('ov-mode');
    for (const n of document.body.children) n.inert = true;
    const root = document.createElement('div');
    root.className = 'ov';
    root.innerHTML = `<div class="ov-spot" aria-hidden="true"></div>
      <div class="ov-inky"><div class="ov-shake"></div></div>
      <div class="ov-bubble" aria-hidden="true"><p class="ov-text"></p><span class="ov-tail"></span></div>
      <div class="ov-bubble ov-measure" aria-hidden="true"><p class="ov-text"></p></div>`;
    document.body.appendChild(root);
    const splats = $('splats');
    splats.className = 'ov-splats';
    root.insertBefore(splats, root.querySelector('.ov-inky'));
    root.querySelector('.ov-shake').appendChild($('inky-host'));
    return {
      root, splats,
      inkyBox: root.querySelector('.ov-inky'),
      spot: root.querySelector('.ov-spot'),
      bubble: root.querySelector('.ov-bubble:not(.ov-measure)'),
      text: root.querySelector('.ov-bubble:not(.ov-measure) .ov-text'),
      tail: root.querySelector('.ov-tail'),
      measureBox: root.querySelector('.ov-measure'),
      measureText: root.querySelector('.ov-measure .ov-text'),
      side: params.get('bubble') || 'auto',
      line: '', shown: false, hideAt: 0, pendingTimer: 0, layout: null,
    };
  }

  // ------------------------------------------------------------------ page
  const inky = new Inky($('inky-host'), $('splats'));
  if (ov) setupOverlay();

  // ---------- overlay: fit Inky and the bubble to whatever size the panel is
  function setupOverlay() {
    const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
    inky.placeSplat = (sp, sc) => {
      const L = ov.layout;
      if (!L) return;
      const W = innerWidth, H = innerHeight, i = L.inky;
      const size = i.w * 0.2;
      const half = size * sc * 0.5;
      const cx = i.x + i.w / 2, cy = i.y + i.h * 0.6;
      const a = (Math.random() < 0.5 ? 0 : Math.PI) + (Math.random() - 0.5) * Math.PI * 0.62;
      const d = i.w * (0.36 + Math.random() * 0.14);
      sp.style.width = `${size.toFixed(1)}px`;
      sp.style.left = `${clamp(cx + Math.cos(a) * d, half, W - half).toFixed(1)}px`;
      sp.style.top = `${clamp(cy + Math.sin(a) * d * 0.9, half, H - half).toFixed(1)}px`;
    };
    addEventListener('resize', ovLayout);
    if (window.ResizeObserver) new ResizeObserver(ovLayout).observe(document.documentElement);
    if (document.fonts) {
      document.fonts.ready.then(ovLayout);
      document.fonts.addEventListener && document.fonts.addEventListener('loadingdone', ovLayout);
    }
    setInterval(() => { if (ov.shown && performance.now() >= ov.hideAt) { ov.shown = false; ovLayout(); } }, 150);
    ovLayout();
  }

  // The bubble hugs its lines: wrap (balanced) at the width allowed, then shrink the box to
  // the longest line and measure again at exactly that width, which the real bubble then uses.
  function ovMeasure(f, maxW) {
    const b = ov.measureBox, t = ov.measureText;
    b.style.fontSize = `${f}px`;
    b.style.maxWidth = `${maxW}px`;
    const box = b.getBoundingClientRect();
    let tight = maxW;
    if (t.firstChild) {
      const range = document.createRange();
      range.selectNodeContents(t);
      let lo = Infinity, hi = -Infinity;
      for (const r of range.getClientRects()) { lo = Math.min(lo, r.left); hi = Math.max(hi, r.right); }
      if (hi > lo) tight = Math.min(maxW, Math.ceil(box.width - t.getBoundingClientRect().width + (hi - lo)) + 1);
    }
    b.style.maxWidth = `${tight}px`;
    const r = b.getBoundingClientRect();
    return { w: Math.ceil(r.width), h: Math.ceil(r.height), maxW: tight };
  }

  function ovLayout() {
    if (!ov) return;
    const W = document.documentElement.clientWidth || innerWidth;
    const H = document.documentElement.clientHeight || innerHeight;
    ov.measureText.textContent = ov.line;
    const L = InkyOverlay.fit(W, H, { speaking: ov.shown && !!ov.line, measure: ovMeasure, side: ov.side });
    ov.layout = L;
    const i = L.inky;
    ov.inkyBox.style.transform = `translate(${i.x.toFixed(2)}px, ${i.y.toFixed(2)}px) scale(${(i.w / 300).toFixed(4)})`;
    const sp = L.spot;
    ov.spot.style.width = ov.spot.style.height = `${(sp.r * 2).toFixed(1)}px`;
    ov.spot.style.transform = `translate(${(sp.cx - sp.r).toFixed(1)}px, ${(sp.cy - sp.r).toFixed(1)}px)`;
    const b = L.bubble;
    if (b) {
      const el = ov.bubble;
      if (ov.text.textContent !== ov.line) ov.text.textContent = ov.line;
      el.style.fontSize = `${b.font}px`;
      el.style.maxWidth = `${b.maxW}px`;
      el.style.left = `${b.x.toFixed(1)}px`;
      el.style.top = `${b.y.toFixed(1)}px`;
      el.dataset.tail = b.tail.side;
      el.style.setProperty('--t', `${b.tail.size.toFixed(1)}px`);
      el.style.setProperty('--at', `${b.tail.at.toFixed(1)}px`);
    }
    ov.bubble.classList.toggle('on', !!b);
    document.body.dataset.ovMode = L.mode;
  }

  // Show a line in the bubble: for as long as it is spoken (ms = Infinity, until ovQuiet), or
  // for an estimate. It lingers 2.5 s after the voice stops so the end can still be read.
  const LINGER_MS = 2500;
  function ovSay(text, ms) {
    if (!ov || !text) return;
    ov.line = text;
    ov.shown = true;
    ov.hideAt = ms === Infinity ? Infinity : performance.now() + ms + LINGER_MS;
    ovLayout();
  }
  function ovQuiet() {
    if (ov && ov.shown && ov.hideAt === Infinity) ov.hideAt = performance.now() + LINGER_MS;
  }
  function ovHide() {
    if (!ov || !ov.shown) return;
    ov.shown = false;
    ovLayout();
  }
  const el = {
    task: $('task'), taskK: $('task-k'), toggle: $('toggle'), demo: $('demo'),
    offline: $('offline'), offlineText: $('offline-text'),
    phase: $('phase'), time: $('time'), pomo: $('pomo'),
    bargain: $('bargain'), bargainN: $('bargain-n'), ring: $('ring'),
    bargainK: $('bargain-k'), bargainT: $('bargain-t'), bargainAct: $('bargain-act'),
    bargainDeal: $('bargain-deal'), bargainQuit: $('bargain-quit'), deal: $('deal'), dealT: $('deal-t'),
    line: $('line'), said: $('said'), saidV: $('said-v'),
    chip: $('chip'), chipDev: $('chip-dev'), chipApp: $('chip-app'), chipDevice: $('chip-device'),
    chipTitle: $('chip-title'), pill: $('pill'), meterN: $('meter-n'), gentle: $('gentle'),
    form: $('say-form'), input: $('say'), send: $('say-send'),
    ptt: $('ptt'), pttMain: $('ptt-main'), pttSub: $('ptt-sub'), pttLevel: $('ptt-level'),
    report: $('report'), reportClose: $('report-close'),
  };

  const ICONS = {
    laptop: '<svg viewBox="0 0 24 24"><rect x="4" y="5" width="16" height="11" rx="1.5"/><path d="M2 19h20"/></svg>',
    phone: '<svg viewBox="0 0 24 24"><rect x="7" y="2.5" width="10" height="19" rx="2.2"/><path d="M11 18.5h2"/></svg>',
    none: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="7.5"/><path d="M12 8.5v4l2.5 1.5"/></svg>',
  };
  const LABEL_TEXT = { on_task: 'On task', off_task: 'Off task', neutral: 'Neutral' };
  const PHASE_TEXT = { idle: 'Asleep', awaiting_task: 'What are we working on?', focus: 'Focus', break: 'Break', bargain: 'Bargain', report: 'Session over' };
  const PLACEHOLDER = {
    idle: 'Press Start, then tell Inky your task',
    awaiting_task: 'Your task, e.g. Stats, two Pomodoros',
    focus: "Make your case: it's for the lecture",
    break: 'Talk to Inky',
    bargain: 'Give Inky one good reason…',
    report: 'Start a new session to talk to Inky',
  };
  const PLACEHOLDER_SHORT = { idle: 'Press Start first', awaiting_task: 'Your task, e.g. Stats', focus: 'Make your case', bargain: 'One good reason…', report: 'Start a new session' };
  // The bargain's steps get their own prompts in the text box: [laptop, phone].
  const BARGAIN_PH = {
    asking: ['Give Inky one good reason…', 'One good reason…'],
    judging: ['Inky is thinking…', 'Inky is thinking…'],
    guilt: ['Argue, or take the deal', 'Argue, or take the deal'],
  };
  const narrow = () => matchMedia('(max-width: 820px)').matches;
  const LEVEL_NAME = ['Level 0', 'Level 1 · Nudge', 'Level 2 · Personal', 'Level 3 · Nuclear'];

  let S = null;                 // last state
  let prevServerLine = null;
  let prevSpeaking = null;
  let voiceTimer = 0;
  let shownLine = '';
  let prevActivityKey = null;
  let prevLabel = null;
  let prevLevel = 0;
  let prevIntent = undefined;
  let bargainStart = 0;         // fallback only: when the bargain phase began (no state.bargain)
  // The countdown, from state.bargain.seconds_left, run smoothly between polls.
  const bgc = { server: false, left: 0, at: 0, total: BARGAIN_S, step: '' };
  let down = false;
  let busy = false;

  // ---------- rendering
  function fmt(sec) {
    sec = Math.max(0, Math.round(sec || 0));
    return `${String(Math.floor(sec / 60)).padStart(2, '0')}:${String(sec % 60).padStart(2, '0')}`;
  }

  function showLine(text, opts = {}) {
    text = (text || '').trim();
    if (!text) {
      const hint = S && S.phase === 'idle' ? 'Inky is asleep. Tap the tag or press Start.' : '';
      if (el.line.textContent !== hint) { el.line.textContent = hint; el.line.className = 'spoken empty'; }
      shownLine = '';
      return;
    }
    if (text === shownLine) return;
    shownLine = text;
    el.line.className = 'spoken';
    el.line.textContent = '';
    const sr = document.createElement('span');
    sr.className = 'sr-only';
    sr.textContent = text;
    el.line.appendChild(sr);
    const words = text.split(/\s+/);
    words.forEach((w, i) => {
      const span = document.createElement('span');
      span.className = 'w';
      span.setAttribute('aria-hidden', 'true');
      span.textContent = w;
      span.style.animationDelay = `${Math.min(i * 55, 1400)}ms`;
      el.line.appendChild(span);
      if (i < words.length - 1) el.line.appendChild(document.createTextNode(' '));
    });
    if (opts.speak !== false) inky.speak(text);
  }

  let saidTimer = 0;
  function showSaid(text, thinking) {
    clearTimeout(saidTimer);
    if (!text) { el.said.hidden = true; return; }
    if (!thinking) saidTimer = setTimeout(() => { el.said.hidden = true; }, 14000);
    el.said.hidden = false;
    el.said.classList.toggle('thinking', !!thinking);
    el.saidV.textContent = text;
  }

  function render(s) {
    S = s;
    const b = document.body;
    const phase = s.phase || 'idle';
    const level = phase === 'focus' ? Math.max(0, Math.min(3, s.level || 0)) : 0;
    b.dataset.phase = phase;
    b.dataset.level = String(level);
    b.classList.toggle('supportive', !!s.supportive);
    const nuclear = level === 3 && !s.supportive && isOffNow(s);
    if (nuclear && !b.classList.contains('nuclear')) {
      b.classList.add('quake');
      inky.splat(3);
      setTimeout(() => b.classList.remove('quake'), 600);
    }
    b.classList.toggle('nuclear', nuclear);
    if (prevLevel === 3 && level < 3) inky.clearSplats();
    prevLevel = level;

    // task
    const hasTask = !!(s.task && s.task.trim());
    el.task.textContent = hasTask ? s.task : (phase === 'awaiting_task' ? 'Tell Inky your task' : 'Nothing yet');
    el.task.classList.toggle('empty', !hasTask);

    // controls
    const T = {
      idle: ['Start session', false], awaiting_task: ['End session', false], focus: ['End session', false],
      break: ['End session', false], bargain: ['Quit for real', true], report: ['New session', false],
    }[phase] || ['Start session', false];
    el.toggle.textContent = T[0];
    el.toggle.classList.toggle('danger', T[1]);
    if (document.activeElement !== el.demo) el.demo.checked = !!s.demo;
    const B = phase === 'bargain' && s.bargain && typeof s.bargain === 'object' ? s.bargain : null;
    const bstep = B ? (B.judging ? 'judging' : B.step === 'guilt' ? 'guilt' : 'asking') : '';
    const bph = BARGAIN_PH[bstep];
    const ph = (bph && bph[narrow() ? 1 : 0]) || (narrow() ? PLACEHOLDER_SHORT[phase] : null) || PLACEHOLDER[phase] || PLACEHOLDER.focus;
    if (el.input.placeholder !== ph) el.input.placeholder = ph;

    // timer
    el.phase.textContent = PHASE_TEXT[phase] || phase;
    const pomo = s.pomodoro || {};
    const running = phase === 'focus' || phase === 'break' || phase === 'bargain';
    // Before a session: the length of a Pomodoro, greyed out.
    el.time.textContent = running || (pomo.seconds_left > 0) ? fmt(pomo.seconds_left) : (s.demo ? '03:00' : '25:00');
    if (pomo.total > 0 && phase !== 'idle') {
      const dots = Array.from({ length: Math.min(pomo.total, 8) }, (_, i) =>
        `<i class="${i + 1 < pomo.index ? 'done' : i + 1 === pomo.index ? 'now' : ''}"></i>`).join('');
      el.pomo.innerHTML = `Pomodoro ${pomo.index} of ${pomo.total}<span class="pomo-dots" aria-hidden="true">${dots}</span>`;
    } else {
      el.pomo.textContent = phase === 'awaiting_task' ? 'Say or type your task' : 'No session';
    }

    // bargain: asking -> (thinking) -> guilt, with the countdown from the server
    if (phase === 'bargain') {
      if (!bargainStart) bargainStart = Date.now();
      el.bargain.hidden = false;
      renderBargain(B, bstep);
      tickBargain();
    } else {
      bargainStart = 0;
      bgc.server = false;
      bgc.step = '';
      el.bargain.hidden = true;
    }

    // the "five more minutes" deal, under the timer
    const qd = s.quit_deal && typeof s.quit_deal === 'object' ? s.quit_deal : null;
    if (qd && (running || phase === 'bargain')) {
      el.deal.hidden = false;
      el.deal.classList.toggle('free', !!qd.free);
      const sec = Math.max(0, Math.ceil(qd.seconds_left || 0));
      el.dealT.textContent = qd.free ? 'Deal kept. Next tap ends it, no questions.'
        : `Deal: ${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')} left`;
    } else {
      el.deal.hidden = true;
    }

    // activity chip
    const a = s.activity;
    const label = a ? (a.label || 'neutral') : 'none';
    const key = a ? `${a.device}|${a.app}|${a.title}|${label}` : 'none';
    if (key !== prevActivityKey) {
      el.chip.dataset.label = label;
      if (a) {
        const dev = a.device === 'phone' ? 'phone' : 'laptop';
        el.chipDev.innerHTML = ICONS[dev];
        el.chipApp.textContent = a.app || 'Unknown app';
        el.chipDevice.textContent = dev === 'phone' ? 'Phone' : 'Laptop';
        el.chipTitle.textContent = a.title || (dev === 'phone' ? 'App opened on the phone' : 'No window title');
        el.chipTitle.title = a.title || '';
        el.pill.textContent = LABEL_TEXT[label] || label;
      } else {
        el.chipDev.innerHTML = ICONS.none;
        el.chipApp.textContent = 'Nothing yet';
        el.chipDevice.textContent = '';
        el.chipTitle.textContent = 'Switch a window and Inky judges it against your task.';
        el.pill.textContent = 'Waiting';
      }
      if (prevActivityKey !== null && label !== prevLabel && a) {
        el.chip.classList.remove('changed');
        void el.chip.offsetWidth;
        el.chip.classList.add('changed');
        // he glances at what just changed
        if (label === 'off_task' || label === 'on_task') glanceAtChip();
      }
      prevActivityKey = key;
      prevLabel = label;
    }

    // level meter
    el.meterN.textContent = LEVEL_NAME[level];
    el.gentle.hidden = !s.supportive;

    // intent from state (optional field)
    if (s.last_intent !== undefined && s.last_intent !== prevIntent) {
      if ((prevIntent !== undefined || MOCK) && s.last_intent) noteIntent(s.last_intent);
      prevIntent = s.last_intent;
    }

    // emotion before the line, so the line lands with the right reaction
    inky.setEmo(deriveEmo(s));

    // line, and lip-sync. state.speaking (when the server sends it) is the line whose audio is
    // playing right now: the mouth moves exactly while it is set. Without it, an estimate.
    const timed = Object.prototype.hasOwnProperty.call(s, 'speaking');
    const speaking = timed && typeof s.speaking === 'string' && s.speaking.trim() ? s.speaking.trim() : null;
    const line = speaking || s.last_line || '';
    if (line !== prevServerLine) {
      const first = prevServerLine === null;
      prevServerLine = line;
      showLine(line, { speak: !first && !timed });
      if (!first && line && !timed) ovSay(line, estimateMs(line));
      if (!first && line && timed && !speaking) awaitVoice(line);
    } else if (!line && !shownLine) {
      showLine('');
    }
    if (timed) {
      if (speaking && speaking !== prevSpeaking) {
        clearTimeout(voiceTimer);
        inky.lipsStart(speaking);
        inky.react();
        ovSay(speaking, Infinity);
      } else if (!speaking && prevSpeaking) {
        inky.lipsStop();
        ovQuiet();
      }
      prevSpeaking = speaking;
    } else if (prevSpeaking) {             // the field went away mid-line
      inky.lipsStop();
      ovQuiet();
      prevSpeaking = null;
    }

    // report card (never in the overlay: it can't be dismissed there)
    if (phase === 'report' && s.report && !ov) showReport(s.report, s.task);
    else { el.report.hidden = true; reportDismissed = null; }
  }

  // A new line is written but its audio hasn't started. If the voice never plays it (muted,
  // or the speaker failed), still react and show it after 3 s, so the line is never lost.
  function awaitVoice(line) {
    clearTimeout(voiceTimer);
    voiceTimer = setTimeout(() => {
      if (prevSpeaking || prevServerLine !== line || down) return;
      inky.react();
      ovSay(line, estimateMs(line));
    }, 3000);
  }

  function glanceAtChip() {
    const svg = inky.svg;
    const down = narrow() || !!ov;          // in the overlay he's perched on the window: look down
    svg.classList.toggle('side-down', down);
    if (inky.emo === 'suspicious') return;  // already side-eyeing
    svg.style.setProperty('--gx', down ? '0px' : '9px');
    svg.style.setProperty('--gy', down ? '6px' : '-1px');
    setTimeout(() => { svg.style.removeProperty('--gx'); svg.style.removeProperty('--gy'); }, 1300);
  }

  // The bargain block: what Inky asks, what he's weighing, what he offers.
  const clip = (t, n) => { t = String(t || '').trim(); return t.length > n ? `${t.slice(0, n - 1).trimEnd()}…` : t; };
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  function renderBargain(B, step) {
    const box = el.bargain;
    if (!B) {                                   // an older server: the plain tap-again countdown
      box.dataset.step = 'asking';
      box.classList.remove('judging');
      setText(el.bargainK, 'Quitting?');
      setHTML(el.bargainT, 'Press the tag or <b>Quit for real</b> again to end. Otherwise Inky keeps you here.');
      el.bargainAct.hidden = true;
      bgc.server = false;
      return;
    }
    // seconds_left is whole seconds (rounded up); run it down locally and only correct when the
    // server leaves the band it could be in, so the ring never jitters back and forth.
    const v = Math.max(0, Number(B.seconds_left) || 0);
    const now = Date.now();
    const est = bgc.server ? bgc.left - (now - bgc.at) / 1000 : null;
    if (est === null || step !== bgc.step || v > est + 1.5) {
      bgc.left = v; bgc.at = now; bgc.total = Math.max(BARGAIN_S, v);
    } else if (est > v) { bgc.left = v; bgc.at = now; }
    else if (est < v - 1) { bgc.left = v - 1; bgc.at = now; }
    bgc.server = true;
    const first = bgc.step === '';
    bgc.step = step;
    box.dataset.step = step === 'judging' ? 'asking' : step;
    box.classList.toggle('judging', step === 'judging');
    const reason = clip(B.reason, 90);
    if (step === 'judging') {
      setText(el.bargainK, 'Inky is thinking…');
      setHTML(el.bargainT, reason ? `<q>${esc(reason)}</q>` : 'Weighing it up.');
      el.bargainAct.hidden = true;
    } else if (step === 'guilt') {
      setText(el.bargainK, 'Five more minutes?');
      setHTML(el.bargainT, reason ? `<q>${esc(reason)}</q> didn't convince him. Take the deal and he stops asking.`
        : "That didn't convince him. Take the deal and he stops asking.");
      el.bargainAct.hidden = false;
    } else {
      setText(el.bargainK, 'Why are you quitting?');
      setHTML(el.bargainT, 'One good reason and you can go. Say it or type it. Silence means you stay.');
      el.bargainAct.hidden = true;
      // On a laptop the reason goes straight into the text box. Not on a phone (no surprise keyboard).
      if (first && !narrow() && !ov && !typing()) el.input.focus({ preventScroll: true });
    }
  }
  function setText(n, t) { if (n.textContent !== t) n.textContent = t; }
  function setHTML(n, h) { if (n.dataset.h !== h) { n.dataset.h = h; n.innerHTML = h; } }

  function bargainLeft() {
    if (bgc.server) return Math.max(0, bgc.left - (Date.now() - bgc.at) / 1000);
    if (!bargainStart) return null;
    return Math.max(0, BARGAIN_S - (Date.now() - bargainStart) / 1000);
  }
  function tickBargain() {
    const left = bargainLeft();
    if (left === null) return;
    const total = bgc.server ? bgc.total : BARGAIN_S;
    el.bargainN.textContent = Math.ceil(left);
    el.ring.style.strokeDashoffset = String(326.7 * (1 - Math.min(1, left / total)));
  }
  setInterval(tickBargain, 200);

  let reportShownFor = null;
  function showReport(r, task) {
    const key = JSON.stringify(r);
    if (reportDismissed === key) return;
    if (reportShownFor === key && !el.report.hidden) return;
    reportShownFor = key;
    $('report-h').textContent = r.task || task || 'Your session';
    $('r-min').textContent = Math.round(r.focus_minutes || 0);
    $('r-pomo').textContent = r.pomodoros_done ?? 0;
    $('r-slips').textContent = r.slips ?? 0;
    $('r-worst').textContent = r.worst_app || 'None';
    const ex = $('r-excuse');
    if (r.best_excuse) { ex.textContent = r.best_excuse; ex.classList.remove('none'); }
    else { ex.textContent = 'None. Suspicious.'; ex.classList.add('none'); }
    const slips = r.slips || 0;
    // Why it ended early, when the bargain ended it.
    const q = $('r-quit'), qLine = $('r-quit-line'), qNote = $('r-quit-note');
    const verdict = r.quit_verdict;
    const why = clip(String(r.quit_reason || '').replace(/^["“'\s]+|["”'.!?…\s]+$/g, ''), 90);
    q.hidden = !verdict;
    q.dataset.verdict = verdict || '';
    qNote.hidden = true;
    if (verdict === 'fair') {
      qLine.innerHTML = why ? `Left early: <em>${esc(why)}</em>. Fair.` : 'Left early. Fair.';
    } else if (verdict === 'weak') {
      qLine.innerHTML = why ? `Quit because: <em>${esc(why)}</em>.` : 'Quit without a reason.';
      qNote.textContent = r.supportive ? 'Rough day. Tomorrow counts too.' : 'Inky will remember this.';
      qNote.hidden = false;
    } else if (verdict === 'deal') {
      qLine.textContent = 'Kept the deal, then left.';
    }
    const stamp = $('stamp');
    stamp.classList.toggle('danger', verdict === 'weak' && !r.supportive);
    $('stamp-t').textContent = verdict === 'weak' ? 'Quit early' : verdict === 'fair' ? 'Excused'
      : verdict === 'deal' ? 'Deal kept' : slips === 0 ? 'Clean run' : slips <= 2 ? 'Survived' : 'Messy, but done';
    // replay the stamp and the counters
    el.report.hidden = false;
    el.report.querySelectorAll('.card, .stamp, .stat dd, .quit-line, .quit-note').forEach((n) => {
      n.style.animation = 'none'; void n.offsetWidth; n.style.animation = '';
    });
  }

  // ---------- connection
  function setDown(isDown, why) {
    if (down === isDown) return;
    down = isDown;
    document.body.classList.toggle('down', isDown);
    el.offline.hidden = !isDown;
    if (isDown) {
      el.offlineText.textContent = why || `Inky can't reach the server at ${location.host || 'this address'}. Trying again…`;
      inky.setEmo('sleepy');
      inky.lipsStop();
      clearTimeout(voiceTimer);
      prevSpeaking = null;
      ovHide();
    }
  }

  async function getState() {
    if (MOCK) return mockState();
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), 2500);
    try {
      const r = await fetch('/state', { cache: 'no-store', signal: ctl.signal });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return await r.json();
    } finally { clearTimeout(t); }
  }

  async function poll() {
    let wait = POLL_MS;
    try {
      const s = await getState();
      if (s === null) throw new Error('mock down');
      setDown(false);
      render(s);
      if (prevSpeaking) wait = 250;           // close the mouth within a quarter second of the audio
    } catch (e) {
      setDown(true);
      wait = 2000;              // back off while the server is down
    }
    setTimeout(poll, wait);
  }

  async function post(path, body) {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), 30000);
    try {
      const r = await fetch(path, { method: 'POST', body, signal: ctl.signal });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const ct = r.headers.get('content-type') || '';
      return ct.includes('json') ? await r.json() : {};
    } finally { clearTimeout(t); }
  }

  // ---------- controls
  async function toggle(btn) {
    if (MOCK) return mockToggle();
    btn.disabled = true;
    try { await post('/toggle'); } catch { flashError('Start/Stop did not reach the server.'); }
    finally { btn.disabled = false; }
  }
  el.toggle.addEventListener('click', () => toggle(el.toggle));
  // The offer after a weak reason: take the five minutes (said as if out loud), or quit anyway.
  el.bargainDeal.addEventListener('click', async () => {
    if (busy) return;
    const fd = new FormData();
    fd.append('text', 'fine, five more');
    el.bargainAct.hidden = true;
    await talk(fd, 'fine, five more');
  });
  el.bargainQuit.addEventListener('click', () => toggle(el.bargainQuit));
  // Typing a reason: he reads along, skeptical.
  el.input.addEventListener('input', () => { if (S && S.phase === 'bargain') inky.setEmo(deriveEmo(S)); });
  // Closing the card only hides it; the session itself is already over.
  let reportDismissed = null;
  el.reportClose.addEventListener('click', () => { reportDismissed = reportShownFor; el.report.hidden = true; });
  el.report.addEventListener('keydown', (e) => { if (e.key === 'Escape') el.reportClose.click(); });

  el.demo.addEventListener('change', async () => {
    const on = el.demo.checked ? 1 : 0;
    if (MOCK) { mock.demo = !!on; return; }
    try { await post(`/demo?on=${on}`); } catch { el.demo.checked = !on; flashError('Demo timings did not switch: server unreachable.'); }
  });

  el.form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const text = el.input.value.trim();
    if (!text || busy) return;
    el.input.value = '';
    const fd = new FormData();
    fd.append('text', text);
    await talk(fd, text);
  });

  async function talk(fd, saidPreview) {
    busy = true;
    el.send.disabled = true;
    el.ptt.classList.add('busy');
    showSaid(saidPreview || 'Listening back…', true);
    try {
      const res = MOCK ? mockTalk(saidPreview) : await post('/talk', fd);
      const heard = (res.heard || '').trim();
      showSaid(heard || "Inky didn't catch that. Try again, closer to the mic.", false);
      if (res.intent) noteIntent(res.intent);
      if (S) inky.setEmo(deriveEmo(S));
      // With server timing, the reply's audio drives the mouth when it plays (state.speaking).
      if (res.reply) showLine(res.reply, { speak: !(S && Object.prototype.hasOwnProperty.call(S, 'speaking')) });
      return res;
    } catch (err) {
      showSaid(saidPreview || '', false);
      flashError('Inky did not answer. The server may be busy or down.');
      return null;
    } finally {
      busy = false;
      el.send.disabled = false;
      el.ptt.classList.remove('busy');
    }
  }

  let errTimer = 0;
  function flashError(msg) {
    if (down) return;
    el.offline.hidden = false;
    el.offlineText.textContent = msg;
    clearTimeout(errTimer);
    errTimer = setTimeout(() => { if (!down) el.offline.hidden = true; }, 4000);
  }

  // ------------------------------------------------------------------ push-to-talk (D2)
  const host = location.hostname;
  const micOk = !ov && !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia) &&
    (host === 'localhost' || host === '127.0.0.1' || host === '[::1]' || window.isSecureContext);
  el.ptt.hidden = !micOk;

  const rec = { ctx: null, stream: null, sink: null, chunks: [], rate: 48000, active: false, t0: 0, ready: null };

  const WORKLET = `class Tap extends AudioWorkletProcessor {
    process(inputs) { const ch = inputs[0] && inputs[0][0]; if (ch) this.port.postMessage(ch.slice(0)); return true; }
  } registerProcessor('inky-tap', Tap);`;

  function onPCM(buf) {
    if (!rec.active) return;
    rec.chunks.push(buf);
    const lvl = Math.min(1, InkyWav.rms(buf) * 7);
    el.pttLevel.style.width = `${Math.round(lvl * 100)}%`;
    inky.setMic(lvl);
  }

  function ensureMic() {
    if (rec.ready) return rec.ready;
    rec.ready = (async () => {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      const Ctx = window.AudioContext || window.webkitAudioContext;
      const ctx = new Ctx();
      const src = ctx.createMediaStreamSource(stream);
      const mute = ctx.createGain();
      mute.gain.value = 0;
      mute.connect(ctx.destination);
      let node;
      try {
        const url = URL.createObjectURL(new Blob([WORKLET], { type: 'application/javascript' }));
        await ctx.audioWorklet.addModule(url);
        URL.revokeObjectURL(url);
        node = new AudioWorkletNode(ctx, 'inky-tap');
        node.port.onmessage = (e) => onPCM(e.data);
      } catch {
        node = ctx.createScriptProcessor(4096, 1, 1);         // older browsers
        node.onaudioprocess = (e) => onPCM(new Float32Array(e.inputBuffer.getChannelData(0)));
      }
      src.connect(node);
      node.connect(mute);
      rec.ctx = ctx; rec.stream = stream; rec.rate = ctx.sampleRate;
    })();
    rec.ready.catch(() => { rec.ready = null; });
    return rec.ready;
  }

  async function pttDown() {
    if (!micOk || rec.active || busy) return;
    pttHeld = true;
    rec.active = true;
    rec.chunks = [];
    rec.t0 = performance.now();
    el.ptt.classList.add('rec');
    el.pttMain.textContent = 'Listening…';
    el.pttSub.textContent = 'release to send';
    inky.setEmo('listening');
    try {
      await ensureMic();
      if (rec.ctx.state === 'suspended') await rec.ctx.resume();
    } catch (err) {
      rec.active = false; pttHeld = false;
      resetPtt();
      flashError(err && err.name === 'NotAllowedError' ? 'Microphone blocked. Allow it in the address bar, or type instead.' : 'No microphone available. Type instead.');
    }
  }

  async function pttUp() {
    if (!rec.active) return;
    rec.active = false;
    pttHeld = false;
    const held = performance.now() - rec.t0;
    resetPtt();
    if (S) inky.setEmo(deriveEmo(S));
    if (held < MIN_PTT_MS || !rec.chunks.length) {
      if (held < MIN_PTT_MS) flashHint('Hold to talk, then release');
      return;
    }
    const pcm = InkyWav.concat(rec.chunks);
    rec.chunks = [];
    const wav = InkyWav.encodeWav(InkyWav.downsample(pcm, rec.rate, 16000), 16000);
    const fd = new FormData();
    fd.append('audio', new Blob([wav], { type: 'audio/wav' }), 'audio.wav');
    await talk(fd, 'Transcribing…');
  }

  function resetPtt() {
    el.ptt.classList.remove('rec');
    el.pttMain.textContent = 'Hold to talk';
    el.pttSub.textContent = 'or hold Space';
    el.pttLevel.style.width = '0';
    inky.setMic(0);
  }

  function flashHint(text) {
    el.pttMain.textContent = text;
    setTimeout(() => { if (!rec.active) el.pttMain.textContent = 'Hold to talk'; }, 1400);
  }

  el.ptt.addEventListener('pointerdown', (e) => { e.preventDefault(); el.ptt.setPointerCapture(e.pointerId); pttDown(); });
  el.ptt.addEventListener('pointerup', pttUp);
  el.ptt.addEventListener('pointercancel', pttUp);
  el.ptt.addEventListener('contextmenu', (e) => e.preventDefault());

  // An empty text box doesn't swallow Space: it's focused for the bargain's reason, and holding
  // Space to say the reason out loud must still work.
  function typing() {
    const a = document.activeElement;
    if (a === el.input && !el.input.value) return false;
    return a && (a.tagName === 'INPUT' && a.type !== 'checkbox' || a.tagName === 'TEXTAREA' || a.isContentEditable);
  }
  window.addEventListener('keydown', (e) => {
    if (e.code !== 'Space' || !micOk || typing()) return;
    e.preventDefault();
    if (!e.repeat) pttDown();
  });
  window.addEventListener('keyup', (e) => {
    if (e.code !== 'Space' || !micOk || typing()) return;
    e.preventDefault();
    pttUp();
  });
  window.addEventListener('blur', () => { if (rec.active) pttUp(); });

  // Self-test for the WAV path: a synthetic tone through the same encoder and POST.
  window.inkyWavSelfTest = async (seconds = 1.2, inRate = 48000) => {
    const pcm = InkyWav.tone(seconds, 440, inRate);
    const wav = InkyWav.encodeWav(InkyWav.downsample(pcm, inRate, 16000), 16000);
    const v = new DataView(wav.buffer);
    const tag = (o) => String.fromCharCode(...wav.slice(o, o + 4));
    const header = { riff: tag(0), wave: tag(8), fmt: tag(12), data: tag(36), format: v.getUint16(20, true),
      channels: v.getUint16(22, true), rate: v.getUint32(24, true), bits: v.getUint16(34, true), bytes: wav.length };
    const fd = new FormData();
    fd.append('audio', new Blob([wav], { type: 'audio/wav' }), 'audio.wav');
    const r = await fetch('/talk', { method: 'POST', body: fd });
    return { header, status: r.status, response: await r.json() };
  };

  // ------------------------------------------------------------------ mock /state
  const mock = { demo: true, scene: MOCK, t0: Date.now(), lastName: null, sceneT0: Date.now() };
  const ACT = {
    on: { device: 'laptop', app: 'Chrome', title: 'Linear regression explained in 10 minutes - YouTube', label: 'on_task' },
    off: { device: 'laptop', app: 'Chrome', title: 'MrBeast: I Survived 7 Days In An Abandoned City - YouTube', label: 'off_task' },
    tiktok: { device: 'phone', app: 'TikTok', title: '', label: 'off_task' },
    neutral: { device: 'laptop', app: 'WhatsApp', title: 'Mum', label: 'neutral' },
  };
  const SCENES = {
    idle: { phase: 'idle', task: '', level: 0, mood: 'calm', activity: null, last_line: '' },
    awaiting: { phase: 'awaiting_task', task: '', level: 0, mood: 'calm', activity: null, last_line: 'What are we working on?' },
    focus: { phase: 'focus', level: 0, mood: 'calm', activity: ACT.on, last_line: 'Stats assignment, one Pomodoro. Go.' },
    watching: { phase: 'focus', level: 0, mood: 'calm', activity: ACT.off, watching: true, last_line: 'Stats assignment, one Pomodoro. Go.' },
    l1: { phase: 'focus', level: 1, mood: 'grumpy', activity: ACT.off, last_line: 'MrBeast is not on the syllabus.' },
    l2: { phase: 'focus', level: 2, mood: 'grumpy', activity: ACT.tiktok, last_line: 'TikTok? Minute 4? Nope. Stats is due Friday.' },
    l3: { phase: 'focus', level: 3, mood: 'furious', activity: ACT.off, last_line: "Third time. I'm closing it myself." },
    proud: { phase: 'focus', level: 0, mood: 'proud', activity: ACT.on, last_line: "Look at you. Actual work. I'm proud and a little scared." },
    deal: { phase: 'focus', level: 1, mood: 'grumpy', activity: ACT.off, last_intent: 'deal', last_line: 'You said that at 14:02. Deal: two minutes, then back.' },
    excuse: { phase: 'focus', level: 1, mood: 'grumpy', activity: ACT.tiktok, last_intent: 'excuse', last_line: 'Research. On TikTok. At minute 3. Sure.' },
    supportive: { phase: 'focus', level: 2, mood: 'grumpy', supportive: true, activity: ACT.off, last_line: "Rough day. Okay. Let's do one small thing, together." },
    break: { phase: 'break', level: 0, mood: 'calm', activity: ACT.neutral, last_line: 'Five minutes. Stretch. I am timing you.' },
    bargain: { phase: 'bargain', level: 0, mood: 'grumpy', activity: ACT.on, last_line: "Quitting at minute 12? Five more minutes and I'll shut up." },
    'bargain-ask': { phase: 'bargain', level: 0, mood: 'calm', activity: ACT.on, last_intent: 'bargain_ask',
      bargain: { step: 'asking', reason: null, verdict: null, seconds_left: 30, judging: false },
      last_line: 'Quitting at minute 12? Give me one good reason.' },
    'bargain-judging': { phase: 'bargain', level: 0, mood: 'calm', activity: ACT.on, last_intent: 'bargain_ask',
      bargain: { step: 'asking', reason: "I'm just really tired", verdict: null, seconds_left: 27, judging: true },
      last_line: 'Quitting at minute 12? Give me one good reason.' },
    'bargain-guilt': { phase: 'bargain', level: 0, mood: 'calm', activity: ACT.on, last_intent: 'bargain_weak',
      bargain: { step: 'guilt', reason: "I'm bored", verdict: 'weak', seconds_left: 30, judging: false },
      last_line: "Bored isn't a reason, it's a mood. Five more minutes and I'll stop asking." },
    'quit-deal': { phase: 'focus', level: 0, mood: 'calm', activity: ACT.on, last_intent: 'bargain_keep',
      quit_deal: { seconds_left: 192, free: false }, last_line: "Deal. Five minutes, then I'll stop asking." },
    report: { phase: 'report', level: 0, mood: 'proud', activity: null, last_line: 'Fifty-one minutes. Three slips. TikTok, we need to talk.',
      report: { task: 'Statistics assignment', focus_minutes: 51, slips: 3, worst_app: 'TikTok', best_excuse: "It's for research", pomodoros_done: 2 } },
    'report-weak': { phase: 'report', level: 0, mood: 'calm', activity: null, last_intent: 'bargain_quit',
      last_line: "Noted. I'll remember this.",
      bargain: { step: 'released', reason: "I'm bored", verdict: 'weak', seconds_left: 0, judging: false },
      report: { task: 'Statistics assignment', focus_minutes: 12, slips: 1, worst_app: 'YouTube', best_excuse: null, pomodoros_done: 0,
        supportive: false, quit_reason: "I'm bored", quit_verdict: 'weak' } },
    'report-fair': { phase: 'report', level: 0, mood: 'calm', activity: null, last_intent: 'bargain_fair',
      last_line: "Fair enough. Go. I'll keep your seat warm.",
      bargain: { step: 'released', reason: 'My sister is locked out', verdict: 'fair', seconds_left: 0, judging: false },
      report: { task: 'Statistics assignment', focus_minutes: 18, slips: 0, worst_app: null, best_excuse: null, pomodoros_done: 0,
        supportive: false, quit_reason: 'My sister is locked out and I have the only key', quit_verdict: 'fair' } },
    'report-deal': { phase: 'report', level: 0, mood: 'calm', activity: null, last_intent: 'bargain_quit',
      last_line: "You kept your end. Go on, then.",
      bargain: { step: 'released', reason: "I'm bored", verdict: 'deal', seconds_left: 0, judging: false },
      report: { task: 'Statistics assignment', focus_minutes: 22, slips: 1, worst_app: 'TikTok', best_excuse: "It's for research", pomodoros_done: 0,
        supportive: false, quit_reason: "I'm bored", quit_verdict: 'deal' } },
    phone: { phase: 'focus', level: 1, mood: 'grumpy', activity: ACT.tiktok, last_line: 'Phone down. TikTok will still be there at the break.' },
    long: { phase: 'focus', level: 2, mood: 'grumpy', activity: ACT.off,
      last_line: 'Third MrBeast video this Pomodoro. Statistics is due Friday, and you are watching a stranger survive seven days in an abandoned city.' },
    down: null,
  };
  SCENES.calm = SCENES.focus;
  SCENES.suspicious = SCENES.watching;
  const CYCLE = ['idle', 'awaiting', 'focus', 'watching', 'l1', 'l2', 'l3', 'proud', 'excuse', 'deal', 'supportive', 'break',
    'bargain-ask', 'bargain-judging', 'bargain-guilt', 'quit-deal', 'report-weak', 'report-fair', 'report'];

  const MOCK_HOLD = params.get('hold') === '1';
  const MOCK_ESTIMATE = params.get('lips') === 'estimate';
  // A fake voice: the scene's line plays 0.6 s after the scene starts, then again every few
  // seconds, so lip-sync and the bubble can be watched without a server. &hold=1: always speaking.
  function mockSpeaking(line, now) {
    if (!line) return null;
    if (MOCK_HOLD) return line;
    const dur = line.length * InkyOverlay.MS_PER_CHAR + 400;
    const t = now - mock.sceneT0 - 600;
    return t >= 0 && t % (dur + 4500) < dur ? line : null;
  }
  function mockState() {
    let name = mock.scene;
    if (name === 'cycle') name = CYCLE[Math.floor((Date.now() - mock.t0) / 5000) % CYCLE.length];
    if (!(name in SCENES)) name = 'focus';
    if (name !== mock.lastName) { mock.lastName = name; mock.sceneT0 = Date.now(); }
    const sc = SCENES[name];
    if (sc === null) return null;
    const age = (Date.now() - mock.t0) / 1000;
    const sceneAge = (Date.now() - mock.sceneT0) / 1000;
    const speaking = MOCK_ESTIMATE ? {} : { speaking: mockSpeaking(sc.last_line, Date.now()) };
    // The bargain and the deal count down from when the scene began (and loop, for review).
    const ticking = (from) => Math.ceil(from - (sceneAge % from));
    const extra = {};
    if (sc.bargain) {
      const b = { ...sc.bargain, reason: mock.reason || sc.bargain.reason };
      if (b.step !== 'released') b.seconds_left = ticking(b.seconds_left);
      extra.bargain = b;
    }
    if (sc.quit_deal) extra.quit_deal = { ...sc.quit_deal, seconds_left: ticking(sc.quit_deal.seconds_left) };
    if (sc.report && sc.report.quit_verdict && mock.reason) extra.report = { ...sc.report, quit_reason: mock.reason };
    return {
      task: 'Statistics assignment', supportive: false, report: null, watching: false, last_intent: null,
      bargain: null, quit_deal: null,
      pomodoro: { index: 1, total: 2, seconds_left: sc.phase === 'break' ? Math.max(0, 60 - age) : Math.max(0, 134 - age) },
      ...sc,
      ...extra,
      ...(sc.phase === 'idle' || sc.phase === 'awaiting_task' ? { task: '', pomodoro: { index: 0, total: 0, seconds_left: 0 } } : {}),
      demo: mock.demo,
      ...speaking,
    };
  }
  function mockToggle() {
    const order = { idle: 'awaiting', awaiting: 'focus', focus: 'bargain-ask', watching: 'bargain-ask', l1: 'bargain-ask', l2: 'bargain-ask',
      l3: 'bargain-ask', break: 'bargain-ask', bargain: 'report', 'bargain-ask': 'report-weak', 'bargain-judging': 'report-weak',
      'bargain-guilt': 'report-weak', 'quit-deal': 'bargain-guilt', report: 'idle', 'report-weak': 'idle', 'report-fair': 'idle', 'report-deal': 'idle' };
    mock.scene = order[mock.scene] || 'idle';
    if (mock.scene === 'idle') mock.reason = null;
    bargainStart = 0;
  }
  // The bargain, played out without a server: a reason is "judged" for 1.6 s, then released or guilt-tripped.
  let mockJudge = 0;
  function mockTalk(said) {
    const low = (said || '').toLowerCase();
    const sc = mock.scene;
    if (sc === 'bargain-ask' || sc === 'bargain-guilt') {
      if (/\b(fine|ok(ay)?|deal|five more|keep going)\b/.test(low)) {
        mock.scene = sc === 'bargain-ask' ? 'focus' : 'quit-deal';
        return { heard: said, reply: sc === 'bargain-ask' ? 'Good call. Back to Statistics.' : "Deal. Five minutes, then I'll stop asking.", intent: 'bargain_keep' };
      }
      if (sc === 'bargain-guilt') {
        mock.scene = 'report-weak';
        return { heard: said, reply: "Noted. I'll remember this.", intent: 'bargain_quit' };
      }
      mock.reason = said;
      mock.scene = 'bargain-judging';
      clearTimeout(mockJudge);
      const fair = /\b(sick|ill|doctor|hospital|sister|brother|mum|mom|dad|emergency|locked out|exam|shift)\b/.test(low);
      mockJudge = setTimeout(() => {
        mock.scene = fair ? 'report-fair' : 'bargain-guilt';
        noteIntent(fair ? 'bargain_fair' : 'bargain_weak');
      }, 1600);
      return { heard: said, reply: '', intent: null };
    }
    if (low.includes('lecture')) return { heard: said, reply: "Fine, that video's allowed. If I catch Shorts, we're done.", intent: 'allow' };
    if (low.includes('more minute')) return { heard: said, reply: 'Deal: two minutes, then back.', intent: 'deal' };
    if (low.includes('rough day')) return { heard: said, reply: 'Okay. Gentle mode. One small step, together.', intent: 'rough_day' };
    return { heard: said, reply: 'Research. Sure. Back to work.', intent: 'excuse' };
  }

  poll();
})();
