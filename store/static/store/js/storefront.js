/* ==========================================================================
   DESI KART STOREFRONT INTERACTIONS
   3D perspective tilt, multi-image 3D gallery, native <dialog> cart drawer
   ========================================================================== */

(function () {
  'use strict';

  const prefersMotion = window.matchMedia('(prefers-reduced-motion: no-preference)').matches;
  const canHover = window.matchMedia('(hover: hover)').matches;

  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && meta.content) return meta.content;
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  /* ---------- Toast Stack ---------- */
  function showToast(message, isError = false) {
    let stack = document.getElementById('dkToastStack');
    if (!stack) {
      stack = document.createElement('div');
      stack.id = 'dkToastStack';
      stack.className = 'dk-toast-stack';
      stack.setAttribute('aria-live', 'polite');
      document.body.appendChild(stack);
    }

    const toast = document.createElement('div');
    toast.className = 'dk-toast' + (isError ? ' dk-toast-error' : '');
    toast.textContent = message;
    stack.appendChild(toast);

    requestAnimationFrame(() => toast.classList.add('is-visible'));
    window.setTimeout(() => {
      toast.classList.remove('is-visible');
      window.setTimeout(() => toast.remove(), 260);
    }, 3200);
  }

  /* ---------- Native <dialog closedby="any"> fallback for Safari ---------- */
  function initDialogLightDismissFallback() {
    if ('closedBy' in HTMLDialogElement.prototype) return;
    const outside = (e, dialog) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    document.querySelectorAll('dialog[closedby="any"]').forEach((dialog) => {
      let pressedOutside = false;
      dialog.addEventListener('pointerdown', (e) => {
        pressedOutside = outside(e, dialog);
      });
      dialog.addEventListener('pointerup', (e) => {
        if (pressedOutside && outside(e, dialog)) dialog.close();
      });
    });
  }

  /* ---------- 3D Perspective Pointer Tilt ---------- */
  function init3DTilt() {
    if (!prefersMotion || !canHover) return;

    document.querySelectorAll('[data-tilt-3d]').forEach((el) => {
      const maxDeg = Number(el.dataset.tiltMax || 4.5);
      let rafId = null;

      el.addEventListener('pointermove', (e) => {
        if (rafId) return;
        rafId = requestAnimationFrame(() => {
          rafId = null;
          const rect = el.getBoundingClientRect();
          if (!rect.width || !rect.height) return;
          const px = (e.clientX - rect.left) / rect.width;
          const py = (e.clientY - rect.top) / rect.height;
          const rx = (0.5 - py) * (maxDeg * 2);
          const ry = (px - 0.5) * (maxDeg * 2);

          el.style.setProperty('--mx', `${(px * 100).toFixed(1)}%`);
          el.style.setProperty('--my', `${(py * 100).toFixed(1)}%`);
          el.style.transform = `perspective(1000px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) translateZ(0)`;
        });
      });

      el.addEventListener('pointerleave', () => {
        if (rafId) {
          cancelAnimationFrame(rafId);
          rafId = null;
        }
        el.style.transform = '';
      });
    });
  }

  /* ---------- Account Menu & Alert Dismiss ---------- */
  function initHeaderMenus() {
    const trigger = document.getElementById('dkAccountTrigger');
    const menu = document.getElementById('dkAccountMenu');
    if (trigger && menu) {
      trigger.addEventListener('click', (e) => {
        e.stopPropagation();
        const open = menu.classList.toggle('is-open');
        trigger.setAttribute('aria-expanded', open ? 'true' : 'false');
      });
      document.addEventListener('click', (e) => {
        if (!menu.contains(e.target) && !trigger.contains(e.target)) {
          menu.classList.remove('is-open');
          trigger.setAttribute('aria-expanded', 'false');
        }
      });
      document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && menu.classList.contains('is-open')) {
          menu.classList.remove('is-open');
          trigger.setAttribute('aria-expanded', 'false');
          trigger.focus();
        }
      });
    }

    document.querySelectorAll('[data-dismiss-alert]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const alert = btn.closest('.dk-alert');
        if (alert) alert.remove();
      });
    });
  }

  /* ---------- 3D Multi-Image Product Detail Gallery & Lightbox ---------- */
  function initProductGallery() {
    const dataNode = document.getElementById('pdp-gallery-json');
    const mainImg = document.getElementById('dkGalleryMainImg');
    if (!dataNode || !mainImg) return;

    let images = [];
    try {
      images = JSON.parse(dataNode.textContent) || [];
    } catch {
      return;
    }
    if (!images.length) return;

    let activeIndex = 0;
    const counter = document.getElementById('dkGalleryCounter');
    const thumbButtons = Array.from(document.querySelectorAll('[data-gallery-thumb]'));
    const prevBtn = document.getElementById('dkGalleryPrev');
    const nextBtn = document.getElementById('dkGalleryNext');
    const zoomBtn = document.getElementById('dkGalleryZoom');

    const lightbox = document.getElementById('dkLightbox');
    const lightboxImg = document.getElementById('dkLightboxImg');
    const lightboxCounter = document.getElementById('dkLightboxCounter');
    const lightboxPrev = document.getElementById('dkLightboxPrev');
    const lightboxNext = document.getElementById('dkLightboxNext');
    const lightboxClose = document.getElementById('dkLightboxClose');

    function syncLightbox() {
      const current = images[activeIndex];
      if (!current) return;
      if (lightboxImg) {
        lightboxImg.src = current.url;
        lightboxImg.alt = current.alt || '';
      }
      if (lightboxCounter) {
        lightboxCounter.textContent = `${activeIndex + 1} / ${images.length}`;
      }
    }

    function setSlide(newIndex, direction = 0) {
      const total = images.length;
      activeIndex = ((newIndex % total) + total) % total;
      const target = images[activeIndex];

      thumbButtons.forEach((btn, idx) => {
        const active = idx === activeIndex;
        btn.classList.toggle('is-active', active);
        btn.setAttribute('aria-current', active ? 'true' : 'false');
      });

      if (counter) {
        counter.textContent = `${activeIndex + 1} / ${total}`;
      }

      if (prefersMotion && direction !== 0) {
        const turnClass = direction > 0 ? 'is-turning-next' : 'is-turning-prev';
        mainImg.classList.add(turnClass);
        window.setTimeout(() => {
          mainImg.src = target.url;
          mainImg.alt = target.alt || '';
          mainImg.classList.remove(turnClass);
        }, 160);
      } else {
        mainImg.src = target.url;
        mainImg.alt = target.alt || '';
      }

      if (lightbox && lightbox.open) {
        syncLightbox();
      }
    }

    thumbButtons.forEach((btn) => {
      btn.addEventListener('click', () => {
        const idx = Number(btn.dataset.galleryThumb);
        if (idx !== activeIndex) {
          setSlide(idx, idx > activeIndex ? 1 : -1);
        }
      });
    });

    if (prevBtn) prevBtn.addEventListener('click', () => setSlide(activeIndex - 1, -1));
    if (nextBtn) nextBtn.addEventListener('click', () => setSlide(activeIndex + 1, 1));

    function openLightbox() {
      if (!lightbox) return;
      syncLightbox();
      lightbox.showModal();
    }

    mainImg.addEventListener('click', openLightbox);
    if (zoomBtn) zoomBtn.addEventListener('click', openLightbox);
    if (lightboxPrev) lightboxPrev.addEventListener('click', () => setSlide(activeIndex - 1, -1));
    if (lightboxNext) lightboxNext.addEventListener('click', () => setSlide(activeIndex + 1, 1));
    if (lightboxClose && lightbox) lightboxClose.addEventListener('click', () => lightbox.close());

    // Keyboard arrow support when gallery or lightbox is active
    document.addEventListener('keydown', (e) => {
      if (images.length <= 1) return;
      if (e.target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
      if (e.key === 'ArrowRight') setSlide(activeIndex + 1, 1);
      if (e.key === 'ArrowLeft') setSlide(activeIndex - 1, -1);
    });
  }

  /* ---------- PDP Quantity Stepper Sync ---------- */
  function initQuantityStepper() {
    const stepper = document.querySelector('[data-qty-stepper]');
    if (!stepper) return;

    const input = stepper.querySelector('input');
    const decBtn = stepper.querySelector('[data-qty-dec]');
    const incBtn = stepper.querySelector('[data-qty-inc]');
    const cartQtyField = document.getElementById('dkPdpCartQty');
    const buyNowLink = document.getElementById('dkPdpBuyNowLink');
    const maxQty = Number(stepper.dataset.maxStock || 1);

    function sync(val) {
      const clamped = Math.max(1, Math.min(maxQty, Number(val) || 1));
      input.value = String(clamped);
      if (decBtn) decBtn.disabled = clamped <= 1;
      if (incBtn) incBtn.disabled = clamped >= maxQty;
      if (cartQtyField) cartQtyField.value = String(clamped);
      if (buyNowLink && buyNowLink.dataset.baseHref) {
        buyNowLink.href = `${buyNowLink.dataset.baseHref}?qty=${clamped}`;
      }
    }

    if (decBtn) decBtn.addEventListener('click', () => sync(Number(input.value) - 1));
    if (incBtn) incBtn.addEventListener('click', () => sync(Number(input.value) + 1));
    input.addEventListener('change', () => sync(input.value));
    sync(input.value);
  }

  /* ---------- Slide-Over Cart Drawer & AJAX Cart ---------- */
  function updateCartBadges(count) {
    document.querySelectorAll('[data-cart-count]').forEach((badge) => {
      badge.textContent = String(count);
      badge.dataset.empty = count === 0 ? 'true' : 'false';
    });
  }

  function renderCartDrawer(data) {
    const body = document.getElementById('dkCartDrawerBody');
    const footer = document.getElementById('dkCartDrawerFooter');
    if (!body || !footer) return;

    body.replaceChildren();
    footer.replaceChildren();

    if (data.authenticated === false) {
      const wrap = document.createElement('div');
      wrap.style.textAlign = 'center';
      wrap.style.padding = '36px 8px';

      const heading = document.createElement('p');
      heading.style.fontWeight = '500';
      heading.style.marginBottom = '8px';
      heading.textContent = 'Sign in to view your cart';

      const sub = document.createElement('p');
      sub.style.fontSize = '13px';
      sub.style.color = 'var(--ink-muted)';
      sub.style.marginBottom = '20px';
      sub.textContent = 'Your saved cart items and delivery history stay synced to your account.';

      const btn = document.createElement('a');
      btn.href = data.login_url || '/user_login/';
      btn.className = 'dk-btn dk-btn-primary dk-btn-block';
      btn.textContent = 'Sign in';

      wrap.append(heading, sub, btn);
      body.appendChild(wrap);
      return;
    }

    updateCartBadges(data.cart_count || 0);

    if (!data.items || !data.items.length) {
      const empty = document.createElement('div');
      empty.style.textAlign = 'center';
      empty.style.padding = '48px 8px';

      const title = document.createElement('p');
      title.style.fontWeight = '500';
      title.style.marginBottom = '6px';
      title.textContent = 'Your cart is empty';

      const hint = document.createElement('p');
      hint.style.fontSize = '13px';
      hint.style.color = 'var(--ink-muted)';
      hint.textContent = 'Add clothes or personal care essentials to begin checkout.';

      empty.append(title, hint);
      body.appendChild(empty);
      return;
    }

    data.items.forEach((item) => {
      const row = document.createElement('div');
      row.className = 'dk-drawer-item';

      const thumb = document.createElement('a');
      thumb.href = item.detail_url;
      thumb.className = 'dk-drawer-thumb';
      if (item.image_url) {
        const img = document.createElement('img');
        img.src = item.image_url;
        img.alt = item.name;
        thumb.appendChild(img);
      }

      const info = document.createElement('div');
      const title = document.createElement('a');
      title.href = item.detail_url;
      title.style.fontWeight = '500';
      title.style.fontSize = '14px';
      title.style.display = 'block';
      title.style.marginBottom = '4px';
      title.textContent = item.name;

      const meta = document.createElement('div');
      meta.style.display = 'flex';
      meta.style.justifyContent = 'space-between';
      meta.style.alignItems = 'center';
      meta.style.marginBottom = '10px';

      const unit = document.createElement('span');
      unit.style.fontSize = '12px';
      unit.style.color = 'var(--ink-muted)';
      unit.textContent = `₹${item.unit_price} each`;

      const subtotal = document.createElement('span');
      subtotal.className = 'mono';
      subtotal.style.fontSize = '14px';
      subtotal.style.fontWeight = '600';
      subtotal.textContent = `₹${item.subtotal}`;
      meta.append(unit, subtotal);

      const controls = document.createElement('div');
      controls.style.display = 'flex';
      controls.style.alignItems = 'center';
      controls.style.justifyContent = 'space-between';

      const stepper = document.createElement('div');
      stepper.style.display = 'inline-flex';
      stepper.style.alignItems = 'center';
      stepper.style.border = '1px solid var(--hairline-strong)';
      stepper.style.borderRadius = '6px';
      stepper.style.overflow = 'hidden';

      const decBtn = document.createElement('button');
      decBtn.type = 'button';
      decBtn.textContent = '−';
      decBtn.setAttribute('aria-label', `Decrease quantity of ${item.name}`);
      decBtn.style.cssText = 'border:none;background:transparent;width:28px;height:28px;cursor:pointer;';
      decBtn.addEventListener('click', () => postCartMutation(item.decrement_url));

      const qtySpan = document.createElement('span');
      qtySpan.className = 'mono';
      qtySpan.style.cssText = 'padding:0 10px;font-size:13px;';
      qtySpan.textContent = String(item.quantity);

      const incBtn = document.createElement('button');
      incBtn.type = 'button';
      incBtn.textContent = '+';
      incBtn.disabled = item.quantity >= item.stock;
      incBtn.setAttribute('aria-label', `Increase quantity of ${item.name}`);
      incBtn.style.cssText = 'border:none;background:transparent;width:28px;height:28px;cursor:pointer;';
      incBtn.addEventListener('click', () => postCartMutation(item.increment_url));

      stepper.append(decBtn, qtySpan, incBtn);

      const removeBtn = document.createElement('button');
      removeBtn.type = 'button';
      removeBtn.textContent = 'Remove';
      removeBtn.style.cssText = 'border:none;background:transparent;color:var(--danger);font-size:12px;cursor:pointer;padding:4px;';
      removeBtn.addEventListener('click', () => postCartMutation(item.remove_url));

      controls.append(stepper, removeBtn);
      info.append(title, meta, controls);
      row.append(thumb, info);
      body.appendChild(row);
    });

    const totalRow = document.createElement('div');
    totalRow.className = 'dk-summary-row';
    totalRow.style.marginBottom = '14px';
    totalRow.style.fontWeight = '600';
    totalRow.style.color = 'var(--ink-primary)';

    const totalLabel = document.createElement('span');
    totalLabel.textContent = `Subtotal (${data.cart_count} item${data.cart_count === 1 ? '' : 's'})`;
    const totalVal = document.createElement('span');
    totalVal.className = 'mono';
    totalVal.style.fontSize = '17px';
    totalVal.textContent = `₹${data.total_price}`;
    totalRow.append(totalLabel, totalVal);

    const actions = document.createElement('div');
    actions.style.display = 'grid';
    actions.style.gap = '8px';

    const checkoutBtn = document.createElement('a');
    checkoutBtn.href = data.checkout_url;
    checkoutBtn.className = 'dk-btn dk-btn-buy dk-btn-block';
    checkoutBtn.textContent = 'Place Order';

    const cartBtn = document.createElement('a');
    cartBtn.href = data.cart_url;
    cartBtn.className = 'dk-btn dk-btn-secondary dk-btn-block';
    cartBtn.textContent = 'View full cart';

    actions.append(checkoutBtn, cartBtn);
    footer.append(totalRow, actions);
  }

  async function postCartMutation(url, formData = null, openDrawerAfter = false) {
    try {
      const body = formData || new FormData();
      if (!body.has('csrfmiddlewaretoken')) {
        body.append('csrfmiddlewaretoken', getCsrfToken());
      }
      const res = await fetch(url, {
        method: 'POST',
        headers: {
          'X-Requested-With': 'XMLHttpRequest',
          Accept: 'application/json',
        },
        body,
      });
      const data = await res.json();

      if (res.status === 401 && data.login_url) {
        showToast(data.message || 'Sign in to add items to your cart.');
        window.setTimeout(() => {
          window.location.href = data.login_url;
        }, 500);
        return;
      }

      if (!res.ok) {
        showToast(data.message || 'Could not update cart.', true);
        if (data.items) renderCartDrawer(data);
        return;
      }

      renderCartDrawer(data);
      if (data.message) showToast(data.message);
      if (openDrawerAfter) {
        const drawer = document.getElementById('dkCartDrawer');
        if (drawer && !drawer.open) drawer.showModal();
      }
    } catch {
      showToast('Network error while updating cart.', true);
    }
  }

  function initCartDrawer() {
    const drawer = document.getElementById('dkCartDrawer');
    const openBtns = document.querySelectorAll('[data-open-cart-drawer]');
    const closeBtn = document.getElementById('dkCartDrawerClose');

    async function openCartDrawer() {
      if (!drawer) return;
      drawer.showModal();
      const summaryUrl = drawer.dataset.summaryUrl;
      if (!summaryUrl) return;
      try {
        const res = await fetch(summaryUrl, {
          headers: { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
        });
        const data = await res.json();
        renderCartDrawer(data);
      } catch {
        showToast('Could not load cart summary.', true);
      }
    }

    openBtns.forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.preventDefault();
        openCartDrawer();
      });
    });

    if (closeBtn && drawer) {
      closeBtn.addEventListener('click', () => drawer.close());
    }

    // Progressive enhancement on Quick-Add forms
    document.querySelectorAll('form[data-ajax-cart]').forEach((form) => {
      form.addEventListener('submit', (e) => {
        e.preventDefault();
        const formData = new FormData(form);
        postCartMutation(form.action, formData, true);
      });
    });
  }

  /* ---------- Profile Native Review Modal ---------- */
  function initReviewDialog() {
    const dialog = document.getElementById('dkReviewDialog');
    const title = document.getElementById('dkReviewDialogTitle');
    const form = document.getElementById('dkReviewForm');
    if (!dialog || !title || !form) return;

    document.querySelectorAll('[data-open-review-product]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const pid = btn.dataset.openReviewProduct;
        const name = btn.dataset.productName || 'Product';
        title.textContent = `Review: ${name}`;
        form.action = `/product/${pid}/add-review/`;
        dialog.showModal();
      });
    });

    const closeBtn = document.getElementById('dkReviewDialogClose');
    if (closeBtn) closeBtn.addEventListener('click', () => dialog.close());
  }

  /* ---------- Flipkart-Style 3D Promotional Hero Carousel ---------- */
  function initHeroCarousel() {
    const carousel = document.getElementById('fkHeroCarousel');
    if (!carousel) return;

    const slides = Array.from(carousel.querySelectorAll('[data-carousel-slide]'));
    const dots = Array.from(carousel.querySelectorAll('[data-carousel-dot]'));
    const prevBtn = document.getElementById('fkCarouselPrev');
    const nextBtn = document.getElementById('fkCarouselNext');
    const pauseBtn = document.getElementById('fkCarouselPause');
    if (slides.length <= 1) return;

    let current = 0;
    let isPaused = !prefersMotion;
    let timerId = null;

    function goTo(index) {
      current = ((index % slides.length) + slides.length) % slides.length;
      slides.forEach((slide, i) => {
        const active = i === current;
        slide.classList.toggle('is-active', active);
        slide.setAttribute('aria-hidden', active ? 'false' : 'true');
      });
      dots.forEach((dot, i) => {
        const active = i === current;
        dot.classList.toggle('is-active', active);
        dot.setAttribute('aria-current', active ? 'true' : 'false');
      });
    }

    function stopTimer() {
      if (timerId) {
        window.clearInterval(timerId);
        timerId = null;
      }
    }

    function startTimer() {
      stopTimer();
      if (isPaused) return;
      timerId = window.setInterval(() => goTo(current + 1), 5500);
    }

    if (prevBtn) {
      prevBtn.addEventListener('click', () => {
        goTo(current - 1);
        startTimer();
      });
    }
    if (nextBtn) {
      nextBtn.addEventListener('click', () => {
        goTo(current + 1);
        startTimer();
      });
    }
    dots.forEach((dot) => {
      dot.addEventListener('click', () => {
        goTo(Number(dot.dataset.carouselDot));
        startTimer();
      });
    });

    if (pauseBtn) {
      pauseBtn.textContent = isPaused ? 'Play' : 'Pause';
      pauseBtn.addEventListener('click', () => {
        isPaused = !isPaused;
        pauseBtn.textContent = isPaused ? 'Play' : 'Pause';
        if (isPaused) stopTimer();
        else startTimer();
      });
    }

    carousel.addEventListener('mouseenter', stopTimer);
    carousel.addEventListener('mouseleave', startTimer);
    startTimer();
  }

  /* ---------- Responsive Mobile Filters Collapse ---------- */
  function initResponsiveFilters() {
    const details = document.querySelector('[data-responsive-filters]');
    if (!details) return;
    const isFiltered = details.dataset.isFiltered === 'true';
    function sync() {
      if (window.innerWidth > 1120) {
        details.open = true;
      } else if (!isFiltered) {
        details.open = false;
      }
    }
    sync();
    window.matchMedia('(min-width: 1121px)').addEventListener('change', sync);
  }

  /* ---------- Live Flipkart Search Autocomplete (XSS-safe + Keyboard) ---------- */
  function initSearchAutocomplete() {
    const input = document.getElementById('fkSearchInput');
    const panel = document.getElementById('fkAutocompleteList');
    if (!input || !panel) return;

    const endpoint = input.dataset.autocompleteUrl || '/api/autocomplete/';
    let debounceTimer = null;
    let activeController = null;
    let activeIndex = -1;

    function closePanel() {
      panel.hidden = true;
      panel.replaceChildren();
      input.setAttribute('aria-expanded', 'false');
      activeIndex = -1;
    }

    function appendHighlighted(container, text, query) {
      const safeText = String(text || '');
      const q = String(query || '').trim();
      if (!q) {
        container.textContent = safeText;
        return;
      }
      const escaped = q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      const regex = new RegExp(`(${escaped})`, 'ig');
      safeText.split(regex).forEach((part, idx) => {
        if (!part) return;
        if (idx % 2 === 1) {
          const strong = document.createElement('strong');
          strong.textContent = part;
          container.appendChild(strong);
        } else {
          container.appendChild(document.createTextNode(part));
        }
      });
    }

    function setActiveRow(nextIdx) {
      const items = Array.from(panel.querySelectorAll('.fk-autocomplete-item'));
      if (!items.length) return;
      activeIndex = ((nextIdx % items.length) + items.length) % items.length;
      items.forEach((item, idx) => {
        item.classList.toggle('is-active', idx === activeIndex);
        item.setAttribute('aria-selected', idx === activeIndex ? 'true' : 'false');
      });
    }

    function renderResults(results, query) {
      panel.replaceChildren();
      activeIndex = -1;
      if (!results || !results.length) {
        closePanel();
        return;
      }

      results.forEach((item) => {
        const link = document.createElement('a');
        link.href = item.url;
        link.className = 'fk-autocomplete-item';
        link.setAttribute('role', 'option');
        link.setAttribute('aria-selected', 'false');

        const thumb = document.createElement('div');
        thumb.className = 'fk-autocomplete-thumb';
        if (item.image_url) {
          const img = document.createElement('img');
          img.src = item.image_url;
          img.alt = item.name || '';
          img.loading = 'lazy';
          thumb.appendChild(img);
        }

        const meta = document.createElement('div');
        meta.style.minWidth = '0';
        const nameEl = document.createElement('div');
        nameEl.className = 'fk-autocomplete-name';
        appendHighlighted(nameEl, item.name, query);
        const catEl = document.createElement('div');
        catEl.className = 'fk-autocomplete-cat';
        catEl.textContent = item.category || 'DesiKart';
        meta.append(nameEl, catEl);

        const priceWrap = document.createElement('div');
        priceWrap.className = 'fk-autocomplete-price';
        const now = document.createElement('div');
        now.className = 'mono';
        now.style.fontWeight = '700';
        now.style.fontSize = '13px';
        now.textContent = `₹${item.price}`;
        priceWrap.appendChild(now);
        if (item.discount_pct && Number(item.discount_pct) > 0) {
          const off = document.createElement('div');
          off.style.fontSize = '11px';
          off.style.fontWeight = '700';
          off.style.color = 'var(--fk-green)';
          off.textContent = `${item.discount_pct}% off`;
          priceWrap.appendChild(off);
        }

        link.append(thumb, meta, priceWrap);
        panel.appendChild(link);
      });

      const footerBtn = document.createElement('button');
      footerBtn.type = 'button';
      footerBtn.className = 'fk-autocomplete-footer';
      footerBtn.textContent = `See all results for "${query}" →`;
      footerBtn.addEventListener('click', () => {
        closePanel();
        if (input.form) input.form.submit();
      });
      panel.appendChild(footerBtn);

      panel.hidden = false;
      input.setAttribute('aria-expanded', 'true');
    }

    input.addEventListener('input', () => {
      const query = input.value.trim();
      window.clearTimeout(debounceTimer);
      if (activeController) {
        activeController.abort();
        activeController = null;
      }
      if (query.length < 2) {
        closePanel();
        return;
      }

      debounceTimer = window.setTimeout(async () => {
        activeController = new AbortController();
        try {
          const res = await fetch(`${endpoint}?term=${encodeURIComponent(query)}`, {
            signal: activeController.signal,
            headers: { Accept: 'application/json' },
          });
          if (!res.ok) {
            closePanel();
            return;
          }
          const data = await res.json();
          if (input.value.trim() === query) {
            renderResults(data.results || [], query);
          }
        } catch (err) {
          if (err && err.name !== 'AbortError') closePanel();
        }
      }, 200);
    });

    input.addEventListener('keydown', (e) => {
      if (panel.hidden) return;
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        setActiveRow(activeIndex + 1);
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        setActiveRow(activeIndex <= 0 ? -1 : activeIndex - 1);
      } else if (e.key === 'Enter' && activeIndex >= 0) {
        const items = panel.querySelectorAll('.fk-autocomplete-item');
        if (items[activeIndex]) {
          e.preventDefault();
          window.location.href = items[activeIndex].href;
        }
      } else if (e.key === 'Escape') {
        closePanel();
      }
    });

    document.addEventListener('click', (e) => {
      if (!panel.hidden && !input.contains(e.target) && !panel.contains(e.target)) {
        closePanel();
      }
    });
  }

  /* ---------- Live Daily Deal Countdown (ticks to local midnight) ---------- */
  function initDealCountdown() {
    const badges = Array.from(document.querySelectorAll('[data-deal-countdown]'));
    if (!badges.length) return;

    function pad(num) {
      return String(num).padStart(2, '0');
    }

    function update() {
      const now = new Date();
      const endOfDay = new Date(now);
      endOfDay.setHours(23, 59, 59, 999);
      const diffSec = Math.max(0, Math.floor((endOfDay.getTime() - now.getTime()) / 1000));
      const hrs = Math.floor(diffSec / 3600);
      const mins = Math.floor((diffSec % 3600) / 60);
      const secs = diffSec % 60;
      const text = `${pad(hrs)}h : ${pad(mins)}m : ${pad(secs)}s`;
      badges.forEach((el) => {
        el.textContent = text;
      });
    }

    update();
    window.setInterval(update, 1000);
  }

  document.addEventListener('DOMContentLoaded', () => {
    initDialogLightDismissFallback();
    initHeaderMenus();
    initSearchAutocomplete();
    initDealCountdown();
    initResponsiveFilters();
    initHeroCarousel();
    init3DTilt();
    initProductGallery();
    initQuantityStepper();
    initCartDrawer();
    initReviewDialog();
  });
})();
