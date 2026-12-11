// Checks the browser WAV encoder (ui/wav.js) without a browser.
//   node tests/test_ui_wav.mjs                      header and sample checks only
//   LEMONADE=http://localhost:13314/api/v1 node tests/test_ui_wav.mjs   + transcribe via (mock) Lemonade
//   GREMLIN=http://localhost:8104 node tests/test_ui_wav.mjs            + POST /talk like the page does
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const ctx = {};
vm.runInNewContext(readFileSync(new URL('../ui/wav.js', import.meta.url), 'utf8'), ctx);
const { InkyWav } = ctx;

const inRate = 48000;
const pcm = InkyWav.tone(1.0, 440, inRate);
const ds = InkyWav.downsample(pcm, inRate, 16000);
assert.equal(ds.length, 16000, 'one second at 16 kHz');
const wav = InkyWav.encodeWav(ds, 16000);
const v = new DataView(wav.buffer);
const tag = (o) => String.fromCharCode(...wav.slice(o, o + 4));
assert.equal(tag(0), 'RIFF'); assert.equal(tag(8), 'WAVE'); assert.equal(tag(12), 'fmt '); assert.equal(tag(36), 'data');
assert.equal(v.getUint32(4, true), wav.length - 8, 'RIFF size');
assert.equal(v.getUint16(20, true), 1, 'PCM');
assert.equal(v.getUint16(22, true), 1, 'mono');
assert.equal(v.getUint32(24, true), 16000, '16 kHz');
assert.equal(v.getUint16(34, true), 16, '16-bit');
assert.equal(v.getUint32(40, true), 32000, 'data bytes');
// the tone survives downsampling: peak near 0.4 * 32767
let peak = 0;
for (let i = 44; i < wav.length; i += 2) peak = Math.max(peak, Math.abs(v.getInt16(i, true)));
assert.ok(peak > 12000 && peak < 13500, `peak ${peak}`);
// 44.1 kHz input (common on Windows) also lands on 16 kHz
assert.equal(InkyWav.downsample(InkyWav.tone(1, 440, 44100), 44100, 16000).length, 16000);
console.log('wav.js: header and samples OK,', wav.length, 'bytes');

const blob = () => new Blob([wav], { type: 'audio/wav' });
if (process.env.LEMONADE) {
  const fd = new FormData();
  fd.append('file', blob(), 'audio.wav'); fd.append('model', 'Whisper-Base'); fd.append('response_format', 'text');
  const r = await fetch(`${process.env.LEMONADE}/audio/transcriptions`, { method: 'POST', body: fd });
  assert.equal(r.status, 200, 'Lemonade accepted the WAV');
  console.log('Lemonade heard:', JSON.stringify(await r.text()));
}
if (process.env.GREMLIN) {
  const fd = new FormData();
  fd.append('audio', blob(), 'audio.wav');
  const r = await fetch(`${process.env.GREMLIN}/talk`, { method: 'POST', body: fd });
  assert.equal(r.status, 200);
  const j = await r.json();
  assert.ok(j.heard, 'server returned what it heard');
  console.log('/talk:', JSON.stringify(j));
}
