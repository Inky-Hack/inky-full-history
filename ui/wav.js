/* WAV encoding for push-to-talk. Lemonade's Whisper accepts WAV only, so the browser
 * records raw PCM, downsamples it to 16 kHz mono and writes a 16-bit PCM WAV here.
 * Plain script (no modules) so the page and the Node test both load it. */
(function (root) {
  'use strict';

  function concat(chunks) {
    let n = 0;
    for (const c of chunks) n += c.length;
    const out = new Float32Array(n);
    let o = 0;
    for (const c of chunks) { out.set(c, o); o += c.length; }
    return out;
  }

  // Box-filter downsampling: averaging each output window doubles as a low-pass,
  // which is enough for speech going into Whisper.
  function downsample(input, inRate, outRate) {
    outRate = outRate || 16000;
    if (inRate === outRate) return Float32Array.from(input);
    if (inRate < outRate) throw new Error('cannot upsample ' + inRate + ' -> ' + outRate);
    const ratio = inRate / outRate;
    const n = Math.floor(input.length / ratio);
    const out = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const a = Math.floor(i * ratio);
      const b = Math.min(input.length, Math.floor((i + 1) * ratio));
      let sum = 0;
      for (let j = a; j < b; j++) sum += input[j];
      out[i] = b > a ? sum / (b - a) : input[a] || 0;
    }
    return out;
  }

  function encodeWav(samples, rate) {
    rate = rate || 16000;
    const bytes = samples.length * 2;
    const buf = new ArrayBuffer(44 + bytes);
    const v = new DataView(buf);
    const str = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
    str(0, 'RIFF'); v.setUint32(4, 36 + bytes, true); str(8, 'WAVE');
    str(12, 'fmt '); v.setUint32(16, 16, true);       // PCM chunk size
    v.setUint16(20, 1, true);                          // format: PCM
    v.setUint16(22, 1, true);                          // channels: mono
    v.setUint32(24, rate, true);                       // sample rate
    v.setUint32(28, rate * 2, true);                   // byte rate
    v.setUint16(32, 2, true);                          // block align
    v.setUint16(34, 16, true);                         // bits per sample
    str(36, 'data'); v.setUint32(40, bytes, true);
    let o = 44;
    for (let i = 0; i < samples.length; i++, o += 2) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      v.setInt16(o, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Uint8Array(buf);
  }

  // A synthetic tone, for the self-test.
  function tone(seconds, hz, rate) {
    const n = Math.round(seconds * rate);
    const out = new Float32Array(n);
    for (let i = 0; i < n; i++) out[i] = 0.4 * Math.sin(2 * Math.PI * hz * i / rate);
    return out;
  }

  function rms(buf) {
    let s = 0;
    for (let i = 0; i < buf.length; i++) s += buf[i] * buf[i];
    return Math.sqrt(s / (buf.length || 1));
  }

  root.InkyWav = { concat, downsample, encodeWav, tone, rms };
})(typeof globalThis !== 'undefined' ? globalThis : this);
