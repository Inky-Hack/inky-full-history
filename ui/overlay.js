/* Inky · pure helpers for lip-sync and the overlay layout. No DOM, so tests run them in node.
 *
 *   InkyOverlay.lips(text)            a mouth timeline for a line: [{t, open, wide}], total ms
 *   InkyOverlay.mouthAt(lips, ms)     the mouth shape at a moment (loops past the end)
 *   InkyOverlay.fit(W, H, opts)       where Inky and his caption bubble go in a W×H overlay
 */
(function (root) {
  'use strict';

  // ------------------------------------------------------------------ lip-sync
  // The server tells us *when* audio plays (state.speaking), not its waveform. So the mouth
  // reads the line itself: open on vowels, shut on m/b/p, rest on commas and full stops.
  const MS_PER_CHAR = 62;          // about what the voice speaks at
  const SHAPES = {
    a: [1, 0.92], e: [0.62, 1], i: [0.5, 1], o: [0.92, 0.55], u: [0.72, 0.45], y: [0.55, 0.9],
    m: [0.03, 0.7], b: [0.03, 0.7], p: [0.03, 0.7],
    f: [0.18, 0.85], v: [0.18, 0.85], w: [0.45, 0.42], r: [0.4, 0.6], l: [0.42, 0.8],
  };
  const PAUSE = { '.': 5, '!': 5, '?': 5, ',': 2.6, ';': 2.6, ':': 2.6, '—': 2.6, '–': 2.6, '…': 5 };

  function shape(ch, i) {
    const c = (ch || ' ').toLowerCase();
    if (c in PAUSE) return [0, 0.6, PAUSE[c]];
    if (c === ' ' || c === '\n') return [0.22, 0.7, 0.7];
    if (/[0-9]/.test(c)) return [0.6, 0.85, 2.2];          // digits are said as words
    const s = SHAPES[c] || (/[a-zÀ-ɏ]/.test(c) ? [0.38, 0.75] : [0.2, 0.7]);
    const jitter = 0.86 + 0.14 * (((i * 37) % 7) / 6);     // no two syllables quite the same
    return [s[0] * jitter, s[1], 1];
  }

  function lips(text, msPerChar = MS_PER_CHAR) {
    const t = String(text || '').trim() || 'mm';
    const frames = [];
    let at = 0;
    for (let i = 0; i < t.length; i++) {
      const [open, wide, w] = shape(t[i], i);
      at += w * msPerChar;
      frames.push({ t: at, open, wide });
    }
    // a beat of closed mouth before it loops (audio that outlasts the estimate)
    at += 3 * msPerChar;
    frames.push({ t: at, open: 0, wide: 0.6 });
    return { frames, total: at };
  }

  function mouthAt(l, ms) {
    if (!l || !l.frames.length) return { open: 0, wide: 0.6 };
    let x = ms % l.total;
    if (x < 0) x += l.total;
    // binary search for the first frame that ends after x
    let lo = 0, hi = l.frames.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (l.frames[mid].t <= x) lo = mid + 1; else hi = mid; }
    return l.frames[lo];
  }

  // ------------------------------------------------------------------ overlay layout
  // Inky's SVG viewBox is -50 -40 300 310. Around the drop there is air: 40 units above
  // (room to hop), ~50 each side. The bubble may sit in that air but never on his face.
  const VB_W = 300, VB_H = 310;
  const ASPECT = VB_H / VB_W;
  const TOP_AIR = 0.06;            // fraction of his box the bubble may overlap from above (his hops reach ~0.07)
  const SIDE_BODY = 0.79;          // the drop's right edge, as a fraction of his box width
  const EYE_Y = 0.6;               // where the bubble's tail aims, as a fraction of his box height
  const MIN_FONT = 13, FLOOR_FONT = 11;

  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  /* opts: {speaking: bool, measure(fontPx, maxWidthPx) -> {w, h}, side: 'auto'|'top'|'left'|'right'}
   * measure returns the bubble box (padding and border included, tail excluded).
   * Returns {mode, pad, full:{w,h}, inky:{x,y,w,h}, bubble:null|{x,y,w,h,font,tail}, spot} */
  function fit(W, H, opts = {}) {
    W = Math.max(40, W); H = Math.max(40, H);
    const m = Math.min(W, H);
    const pad = clamp(m * 0.03, 3, 16);
    const full = { w: Math.min(W, H / ASPECT), h: 0 };
    full.h = full.w * ASPECT;
    const calm = { x: (W - full.w) / 2, y: H - full.h, w: full.w, h: full.h };
    const out = { mode: 'calm', pad, full, inky: calm, bubble: null };
    if (!opts.speaking || typeof opts.measure !== 'function') return withSpot(out, W, H);

    const fmax = clamp(m * 0.06, MIN_FONT, 32);
    const side = opts.side && opts.side !== 'auto' ? opts.side : (W / H >= 1.1 ? 'right' : 'top');
    const fonts = [];
    for (let f = fmax; f >= FLOOR_FONT - 0.01; f -= 0.5) fonts.push(Math.round(f * 2) / 2);
    const tailOf = (f) => clamp(f * 0.5, 5, 13);

    if (side === 'top') {
      const bw = W - 2 * pad;
      // the biggest type that still leaves Inky most of his size; then readable type, then any
      const tiers = [[0.62, MIN_FONT], [0.4, MIN_FONT], [0.3, FLOOR_FONT], [0, FLOOR_FONT]];
      for (const [minFrac, minFont] of tiers) {
        for (const f of fonts) {
          if (f < minFont) break;
          const b = opts.measure(f, bw);
          const t = tailOf(f);
          let ih = (H - pad - b.h - t) / (1 - TOP_AIR);
          ih = Math.min(ih, full.h);
          if (ih < full.h * minFrac || ih <= 0) continue;
          return withSpot(placeTop(out, W, H, pad, ih, b, f, t), W, H);
        }
      }
      // nothing fits: the smallest type, Inky as small as it takes (never clipped text)
      const f = FLOOR_FONT, b = opts.measure(f, bw), t = tailOf(f);
      const ih = Math.max(0, (H - pad - b.h - t) / (1 - TOP_AIR));
      return withSpot(placeTop(out, W, H, pad, Math.min(ih, full.h), b, f, t), W, H);
    }

    // beside him: Inky on one side, bottom-aligned; the bubble level with his eyes
    for (const frac of [0.56, 0.5, 0.44, 0.38, 0.32]) {
      let iw = Math.min(W * frac, (H - pad) / ASPECT, full.w);
      const ih = iw * ASPECT;
      for (const f of fonts) {
        if (f < MIN_FONT && frac > 0.32) break;       // shrink Inky before going below 13 px
        const t = tailOf(f);
        const bw = W - pad - iw * SIDE_BODY - t;
        if (bw < f * 6) continue;
        const b = opts.measure(f, bw);
        if (b.h > H - 2 * pad) continue;
        return withSpot(placeSide(out, W, H, pad, iw, ih, b, f, t, side), W, H);
      }
    }
    const iw = W * 0.32, ih = iw * ASPECT, f = FLOOR_FONT, t = tailOf(f);
    const b = opts.measure(f, W - pad - iw * SIDE_BODY - t);
    return withSpot(placeSide(out, W, H, pad, iw, ih, b, f, t, side), W, H);
  }

  function placeTop(out, W, H, pad, ih, b, f, t) {
    const iw = ih / ASPECT;
    const inky = { x: (W - iw) / 2, y: H - ih, w: iw, h: ih };
    const by = Math.max(pad, inky.y + ih * TOP_AIR - t - b.h);
    const bx = clamp(W / 2 - b.w / 2, pad, W - pad - b.w);
    const r = f * 0.72;
    const at = clamp(inky.x + iw / 2 - bx, r + t, b.w - r - t);
    return { ...out, mode: 'top', inky, bubble: { x: bx, y: by, w: b.w, h: b.h, maxW: b.maxW || b.w, font: f, tail: { side: 'bottom', at, size: t } } };
  }

  function placeSide(out, W, H, pad, iw, ih, b, f, t, side) {
    const left = side === 'left';           // bubble on the left, Inky on the right
    const ix = left ? W - iw : 0;
    const inky = { x: ix, y: H - ih, w: iw, h: ih };
    const reach = iw * SIDE_BODY + t;        // where the bubble may start, from Inky's outer edge
    const bx = left ? Math.max(pad, W - reach - b.w) : Math.min(W - pad - b.w, reach);
    const eye = inky.y + ih * EYE_Y;
    const by = clamp(eye - b.h * 0.55, pad, H - pad - b.h);
    const r = f * 0.72;
    const at = clamp(eye - by, r + t, b.h - r - t);
    return { ...out, mode: 'side', inky, bubble: { x: bx, y: by, w: b.w, h: b.h, maxW: b.maxW || b.w, font: f, tail: { side: left ? 'right' : 'left', at, size: t } } };
  }

  // A soft light behind him (level 3, when the screen is dimmed): a circle around his body
  // that fades out before it reaches any edge, so it never shows a hard cut.
  function withSpot(out, W, H) {
    const i = out.inky;
    const cx = i.x + i.w / 2, cy = i.y + i.h * 0.62;
    const r = Math.max(0, Math.min(i.w * 0.62, cx, W - cx, cy, H - cy));
    return { ...out, spot: { cx, cy, r } };
  }

  root.InkyOverlay = { lips, mouthAt, fit, MS_PER_CHAR, MIN_FONT, FLOOR_FONT, ASPECT };
})(typeof window !== 'undefined' ? window : globalThis);
