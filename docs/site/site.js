(function () {
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Ink reveal: each section's drip runs once it scrolls into view; the chart bars fill like ink.
  var targets = document.querySelectorAll('[data-ink], .chart');
  if (reduce || !('IntersectionObserver' in window)) {
    targets.forEach(function (el) { el.classList.add('in'); });
  } else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); }
      });
    }, { threshold: 0.12, rootMargin: '0px 0px -8% 0px' });
    targets.forEach(function (el) { io.observe(el); });
  }

  // The level 3 loop plays only while on screen.
  var lv = document.querySelectorAll('.lvl-video');
  if (!reduce && 'IntersectionObserver' in window) {
    var vio = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.play().catch(function () {}); } else { e.target.pause(); }
      });
    }, { threshold: 0.4 });
    lv.forEach(function (v) { vio.observe(v); });
  } else {
    lv.forEach(function (v) { v.controls = true; });
  }
  // Hero: play the wake-up clip, then the level 3 drop, and loop the pair.
  var hero = document.querySelector('.hero-video');
  if (hero && !reduce) {
    var list = (hero.getAttribute('data-playlist') || '').split(' ').filter(Boolean);
    var idx = 0;
    hero.addEventListener('ended', function () {
      idx = (idx + 1) % list.length;
      hero.src = list[idx];
      hero.play().catch(function () {});
    });
  }
  // Reduced motion: hold the hero on its poster frame.
  if (reduce) {
    var hv = document.querySelector('.hero-video');
    if (hv) { hv.removeAttribute('autoplay'); hv.pause(); hv.controls = true; }
  }

  // Voice players: one clip at a time, with a progress line.
  var players = document.querySelectorAll('.player');
  function stopAll(except) {
    players.forEach(function (p) {
      var a = p.querySelector('audio');
      if (p !== except && !a.paused) { a.pause(); a.currentTime = 0; }
    });
  }
  players.forEach(function (p) {
    var a = p.querySelector('audio');
    var btn = p.querySelector('.play');
    var fill = p.querySelector('.p-fill');
    var label = btn.getAttribute('aria-label');
    btn.addEventListener('click', function () {
      if (a.paused) { stopAll(p); a.play().catch(function () {}); } else { a.pause(); }
    });
    a.addEventListener('play', function () { p.classList.add('playing'); btn.setAttribute('aria-label', label.replace('Play', 'Pause')); });
    a.addEventListener('pause', function () { p.classList.remove('playing'); btn.setAttribute('aria-label', label); });
    a.addEventListener('ended', function () { fill.style.width = '0'; });
    a.addEventListener('timeupdate', function () {
      if (a.duration) { fill.style.width = (a.currentTime / a.duration * 100) + '%'; }
    });
  });
})();
