// Checks the overlay layout and the lip-sync timeline (ui/overlay.js) without a browser.
//   node tests/test_ui_overlay.mjs
// The bubble is measured with a rough serif model (0.5 em a character, 1.2 em a line), so the
// numbers are approximate; the browser pass (headless Chrome) checks the real text.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const ctx = {};
vm.runInNewContext(readFileSync(new URL('../ui/overlay.js', import.meta.url), 'utf8'), ctx);
const { InkyOverlay: O } = ctx;

// ---------- lip-sync
const l = O.lips('Mum. Hi!');
assert.ok(l.total > 0);
const at = (ch) => l.frames['Mum. Hi!'.indexOf(ch)];
assert.ok(at('M').open < 0.1, 'lips shut on m');
assert.ok(at('u').open > 0.5, 'open on a vowel');
assert.equal(at('.').open, 0, 'closed on a full stop');
const dot = l.frames[3].t - l.frames[2].t, letter = l.frames[1].t - l.frames[0].t;
assert.ok(dot > letter * 3, 'a full stop is a pause');
assert.deepEqual(O.mouthAt(l, 1), l.frames[0], 'starts at the first letter');
assert.deepEqual(O.mouthAt(l, l.total + 1), l.frames[0], 'loops when the audio outlasts the estimate');
assert.equal(O.lips('').frames.length > 0, true, 'empty text still gives a timeline');
const long = 'Third MrBeast video this Pomodoro. Statistics is due Friday, and you are watching a stranger survive seven days in an abandoned city.';
const ms = O.lips(long).total;
assert.ok(ms > 7000 && ms < 13000, `a 22-word line lasts about as long as it is said: ${ms}`);

// ---------- layout
function measure(f, maxW) {
  const padX = 0.66 * f * 2 + 2, padY = (0.4 + 0.48) * f + 2;
  const perLine = Math.max(1, Math.floor((maxW - padX) / (0.5 * f)));
  const words = this.text.split(' ');
  let lines = 1, cur = 0, widest = 0;
  for (const w of words) {
    const add = (cur ? 1 : 0) + w.length;
    if (cur + add > perLine && cur) { widest = Math.max(widest, cur); lines += 1; cur = w.length; } else cur += add;
  }
  widest = Math.max(widest, cur);
  return { w: Math.min(maxW, Math.ceil(widest * 0.5 * f + padX)), h: Math.ceil(lines * 1.2 * f + padY), maxW };
}

const SIZES = [[140, 170], [180, 220], [520, 560], [360, 300]];
const LINES = ['Go.', 'MrBeast is not on the syllabus.', 'TikTok? Minute 4? Nope. Stats is due Friday.', long];
const inside = (r, W, H, what) => {
  const e = 0.51;
  assert.ok(r.x >= -e && r.y >= -e && r.x + r.w <= W + e && r.y + r.h <= H + e,
    `${what} inside ${W}x${H}: ${JSON.stringify(r)}`);
};
for (const [W, H] of SIZES) {
  const calm = O.fit(W, H, {});
  inside(calm.inky, W, H, 'calm Inky');
  assert.ok(Math.abs(calm.inky.w - Math.min(W, H / O.ASPECT)) < 0.01, 'calm Inky fills the panel');
  assert.ok(Math.abs(calm.inky.y + calm.inky.h - H) < 0.01, 'calm Inky stands on the bottom edge');
  for (const text of LINES) {
    const L = O.fit(W, H, { speaking: true, measure: measure.bind({ text }) });
    const b = L.bubble, t = b.tail.size;
    inside(b, W, H, `bubble "${text.slice(0, 20)}"`);
    inside(L.inky, W, H, 'speaking Inky');
    // the tail stays inside the panel too
    if (b.tail.side === 'bottom') assert.ok(b.y + b.h + t <= H);
    if (b.tail.side === 'left') assert.ok(b.x - t >= 0);
    // readable: 13 px or more unless the line is the longest one in the smallest panel
    if (text !== long || W >= 180) assert.ok(b.font >= O.MIN_FONT, `${W}x${H} font ${b.font} for "${text.slice(0, 20)}"`);
    assert.ok(b.font >= O.FLOOR_FONT);
    // big panel: big type
    if (W >= 500) assert.ok(b.font >= 24, `level-3 type is big: ${b.font}`);
    // the bubble never covers his eyes: in the top layout it ends above them
    if (L.mode === 'top') assert.ok(b.y + b.h <= L.inky.y + L.inky.h * 0.45, 'bubble clear of his face');
    if (L.mode === 'side') assert.ok(b.x >= L.inky.x + L.inky.w * 0.75, 'bubble beside him, not on him');
    // the spot never reaches an edge (no hard cut)
    const s = L.spot;
    assert.ok(s.cx - s.r >= -0.01 && s.cy - s.r >= -0.01 && s.cx + s.r <= W + 0.01 && s.cy + s.r <= H + 0.01, 'spot inside');
  }
}
assert.equal(O.fit(360, 300, { speaking: true, measure: measure.bind({ text: 'Hi.' }) }).mode, 'side', 'wide panel: bubble beside him');
assert.equal(O.fit(140, 170, { speaking: true, measure: measure.bind({ text: 'Hi.' }) }).mode, 'top', 'tall panel: bubble above him');
assert.equal(O.fit(360, 300, { speaking: true, side: 'left', measure: measure.bind({ text: 'Hi.' }) }).bubble.tail.side, 'right');

console.log('ok: overlay layout and lip-sync');
