/* Inky · proof panel. Polls GET /proof and shows, live, that the AI runs on this laptop:
 * internet connections (Inky + Lemonade), local AI calls, tokens, and how fast the judge decides.
 * Separate from app.js on purpose: if /proof is missing (older server), the panel just stays hidden.
 * ?mock=... shows sample numbers so the layout can be reviewed without a server. */
(() => {
  'use strict';
  const POLL_MS = 3000;
  const el = (id) => document.getElementById(id);
  const box = el('proof');
  if (!box) return;
  const params = new URLSearchParams(location.search);
  if (params.get('sheet')) return;

  const MOCK = params.get('mock') ? {
    calls: 128, tokens: 9412,
    connections: { checked: true, loopback: 3, lan: 1, internet: 0 },
    models: [{ model: 'extra.gremlin-judge', kind: 'judge', calls: 96, median_ms: 140 }],
  } : null;

  const fmt = (n) => Number(n || 0).toLocaleString('en-US');

  function render(p) {
    const c = p.connections || {};
    const net = c.checked === false ? null : (c.internet || 0);
    box.dataset.state = net === null ? 'unknown' : net === 0 ? 'clean' : 'leak';
    el('pf-net').textContent = net === null ? '?' : fmt(net);
    el('pf-net-l').textContent = net === 1 ? 'internet connection' : 'internet connections';
    el('pf-calls').textContent = fmt(p.calls);
    el('pf-tokens').textContent = fmt(p.tokens);
    el('pf-tok-row').hidden = !p.tokens;
    const judge = (p.models || []).filter((m) => m.kind === 'judge' && m.median_ms != null)
      .sort((a, b) => b.calls - a.calls)[0];
    el('pf-judge-row').hidden = !judge;
    if (judge) el('pf-judge').textContent = `${Math.round(judge.median_ms)} ms`;
    box.hidden = false;
  }

  async function poll() {
    try {
      if (MOCK) render(MOCK);
      else {
        const r = await fetch('/proof', { cache: 'no-store' });
        if (r.ok) render(await r.json());
        else box.hidden = true;
      }
    } catch { box.hidden = true; }
    setTimeout(poll, POLL_MS);
  }
  poll();
})();
