/* Main Catalog Live Search + Category & Age Filter Pills */
(function () {
  const grid = document.getElementById('catalog-grid');
  if (!grid) return;

  const cards = Array.from(grid.querySelectorAll('.book-card'));
  const searchInput = document.getElementById('catalog-search');
  const clearBtn = document.getElementById('search-clear');
  const catPills = Array.from(document.querySelectorAll('[data-cat-filter]'));
  const agePills = Array.from(document.querySelectorAll('[data-age-filter]'));
  const countEl = document.getElementById('catalog-count');
  const emptyEl = document.getElementById('catalog-empty');
  const resetBtn = document.getElementById('reset-filters');

  let activeCat = 'All';
  let activeAge = 'all';
  let query = '';

  function applyFilters() {
    const q = query.trim().toLowerCase();
    let shown = 0;

    cards.forEach((card) => {
      const tags = (card.getAttribute('data-tags') || '').split('|');
      const age = card.getAttribute('data-age') || '';
      const hay = (card.getAttribute('data-search') || '').toLowerCase();

      const catOk = activeCat === 'All' || tags.includes(activeCat);
      const ageOk = activeAge === 'all' || age === activeAge;
      const qOk = !q || hay.includes(q);

      const visible = catOk && ageOk && qOk;
      card.style.display = visible ? '' : 'none';
      if (visible) shown++;
    });

    if (countEl) {
      countEl.textContent = shown === cards.length
        ? `Showing all ${cards.length} printable kids' ebooks`
        : `Showing ${shown} of ${cards.length} printable ebooks`;
    }
    if (emptyEl) emptyEl.classList.toggle('visible', shown === 0);
    if (clearBtn) clearBtn.classList.toggle('visible', q.length > 0);
  }

  if (searchInput) {
    searchInput.addEventListener('input', (e) => {
      query = e.target.value;
      applyFilters();
    });
  }
  if (clearBtn) {
    clearBtn.addEventListener('click', () => {
      query = '';
      if (searchInput) searchInput.value = '';
      applyFilters();
      if (searchInput) searchInput.focus();
    });
  }
  catPills.forEach((pill) => {
    pill.addEventListener('click', () => {
      activeCat = pill.getAttribute('data-cat-filter') || 'All';
      catPills.forEach((p) => p.classList.toggle('active', p === pill));
      applyFilters();
    });
  });
  agePills.forEach((pill) => {
    pill.addEventListener('click', () => {
      activeAge = pill.getAttribute('data-age-filter') || 'all';
      agePills.forEach((p) => p.classList.toggle('active', p === pill));
      applyFilters();
    });
  });
  if (resetBtn) {
    resetBtn.addEventListener('click', () => {
      activeCat = 'All';
      activeAge = 'all';
      query = '';
      if (searchInput) searchInput.value = '';
      catPills.forEach((p) => p.classList.toggle('active', p.getAttribute('data-cat-filter') === 'All'));
      agePills.forEach((p) => p.classList.toggle('active', p.getAttribute('data-age-filter') === 'all'));
      applyFilters();
    });
  }

  applyFilters();
})();
