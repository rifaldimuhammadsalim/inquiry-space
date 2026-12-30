/* Interactive 6-Page Preview Reader + Scroll-Reveal + Subtle Cover Tilt */
(function () {
  const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // 1. Scroll-Reveal Benefit Cards
  const revealCards = document.querySelectorAll('.benefit-card');
  if (revealCards.length) {
    if (reducedMotion || !('IntersectionObserver' in window)) {
      revealCards.forEach((c) => c.classList.add('is-visible'));
    } else {
      const io = new IntersectionObserver((entries) => {
        entries.forEach((e) => {
          if (e.isIntersecting) {
            e.target.classList.add('is-visible');
            io.unobserve(e.target);
          }
        });
      }, { threshold: 0.14 });
      revealCards.forEach((c) => io.observe(c));
    }
  }

  // 2. Interactive 6-Page Preview Reader
  const reader = document.getElementById('preview-reader');
  if (!reader) return;

  const pages = JSON.parse(reader.getAttribute('data-pages') || '[]');
  const total = pages.length || 6;
  let current = 0; // 0..5, locked state = total (6)

  const imgEl = document.getElementById('reader-img');
  const counterEl = document.getElementById('reader-counter');
  const prevBtn = document.getElementById('reader-prev');
  const nextBtn = document.getElementById('reader-next');
  const lockOverlay = document.getElementById('lock-overlay');
  const backToOneBtn = document.getElementById('lock-back-btn');
  const dotsWrap = document.getElementById('reader-dots');

  // Preload next page quietly for instant flips
  function preload(idx) {
    if (idx >= 0 && idx < total) {
      const im = new Image();
      im.src = pages[idx];
    }
  }

  function renderDots() {
    if (!dotsWrap) return;
    dotsWrap.innerHTML = '';
    for (let i = 0; i < total; i++) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'progress-dot' + (i === current ? ' active' : '');
      b.setAttribute('aria-label', 'Go to preview page ' + (i + 1));
      b.addEventListener('click', () => goTo(i, i > current ? 'next' : 'prev'));
      dotsWrap.appendChild(b);
    }
  }

  function triggerFlip(dir) {
    if (reducedMotion || !imgEl) return;
    imgEl.classList.remove('flip-next', 'flip-prev');
    void imgEl.offsetWidth; // restart CSS keyframe
    imgEl.classList.add(dir === 'prev' ? 'flip-prev' : 'flip-next');
  }

  function updateUI(dir) {
    const isLocked = current >= total;
    if (lockOverlay) {
      lockOverlay.classList.toggle('is-open', isLocked);
      lockOverlay.setAttribute('aria-hidden', isLocked ? 'false' : 'true');
    }
    if (!isLocked && imgEl && pages[current]) {
      imgEl.src = pages[current];
      imgEl.alt = 'Preview page ' + (current + 1) + ' of ' + total;
      if (dir) triggerFlip(dir);
      preload(current + 1);
    }
    if (counterEl) {
      counterEl.textContent = isLocked ? 'Preview Complete' : (current + 1) + ' / ' + total;
    }
    if (prevBtn) prevBtn.disabled = current <= 0;
    if (nextBtn) {
      nextBtn.textContent = isLocked ? 'Unlock Full PDF' : (current === total - 1 ? 'Next →' : 'Next Page →');
    }
    renderDots();
  }

  function goTo(targetIdx, dir) {
    current = Math.max(0, Math.min(total, targetIdx));
    updateUI(dir);
  }

  if (prevBtn) {
    prevBtn.addEventListener('click', () => {
      if (current >= total) goTo(total - 1, 'prev');
      else if (current > 0) goTo(current - 1, 'prev');
    });
  }
  if (nextBtn) {
    nextBtn.addEventListener('click', () => {
      if (current < total) goTo(current + 1, 'next');
      else {
        const payhipLink = lockOverlay && lockOverlay.querySelector('a.btn-payhip');
        if (payhipLink) payhipLink.click();
      }
    });
  }
  if (backToOneBtn) {
    backToOneBtn.addEventListener('click', () => goTo(0, 'prev'));
  }

  // Keyboard navigation when reader is in view
  document.addEventListener('keydown', (ev) => {
    if (ev.target && /input|textarea/i.test(ev.target.tagName)) return;
    if (ev.key === 'ArrowRight') {
      if (current < total) goTo(current + 1, 'next');
    } else if (ev.key === 'ArrowLeft') {
      if (current > 0) goTo(current === total ? total - 1 : current - 1, 'prev');
    }
  });

  // Mobile swipe support
  let touchStartX = null;
  const vp = reader.querySelector('.reader-viewport');
  if (vp) {
    vp.addEventListener('touchstart', (e) => {
      touchStartX = e.changedTouches[0].clientX;
    }, { passive: true });
    vp.addEventListener('touchend', (e) => {
      if (touchStartX === null) return;
      const dx = e.changedTouches[0].clientX - touchStartX;
      touchStartX = null;
      if (Math.abs(dx) < 42) return;
      if (dx < 0 && current < total) goTo(current + 1, 'next');
      if (dx > 0 && current > 0) goTo(current === total ? total - 1 : current - 1, 'prev');
    }, { passive: true });
  }

  updateUI(null);
})();
