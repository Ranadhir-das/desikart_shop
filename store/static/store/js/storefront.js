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

    // Touch swipe support on PDP main image stage for mobile shoppers
    const stageEl = mainImg.closest('.dk-gallery-stage');
    if (stageEl && images.length > 1) {
      let touchStartX = 0;
      let touchStartY = 0;
      stageEl.addEventListener('touchstart', (e) => {
        if (!e.touches.length) return;
        touchStartX = e.touches[0].clientX;
        touchStartY = e.touches[0].clientY;
      }, { passive: true });
      stageEl.addEventListener('touchend', (e) => {
        if (!e.changedTouches.length) return;
        const dx = e.changedTouches[0].clientX - touchStartX;
        const dy = e.changedTouches[0].clientY - touchStartY;
        if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy)) {
          setSlide(dx < 0 ? activeIndex + 1 : activeIndex - 1, dx < 0 ? 1 : -1);
        }
      }, { passive: true });
    }

    // Keyboard arrow support when gallery or lightbox is active
    document.addEventListener('keydown', (e) => {
      if (images.length <= 1) return;
      if (e.target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
      if (e.key === 'ArrowRight') setSlide(activeIndex + 1, 1);
      if (e.key === 'ArrowLeft') setSlide(activeIndex - 1, -1);
    });
  }

  /* ---------- PDP Quantity Stepper & Variant Selector Sync ---------- */
  function initQuantityStepper() {
    const stepper = document.querySelector('[data-qty-stepper]');
    if (!stepper) return;

    const input = stepper.querySelector('input');
    const decBtn = stepper.querySelector('[data-qty-dec]');
    const incBtn = stepper.querySelector('[data-qty-inc]');
    const cartQtyField = document.getElementById('dkPdpCartQty');
    const variantField = document.getElementById('dkPdpVariantId');
    const buyNowLink = document.getElementById('dkPdpBuyNowLink');

    function sync(val) {
      const maxQty = Math.max(1, Number(stepper.dataset.maxStock || 1));
      const clamped = Math.max(1, Math.min(maxQty, Number(val) || 1));
      input.value = String(clamped);
      if (decBtn) decBtn.disabled = clamped <= 1;
      if (incBtn) incBtn.disabled = clamped >= maxQty;
      if (cartQtyField) cartQtyField.value = String(clamped);
      if (buyNowLink && buyNowLink.dataset.baseHref) {
        const variantParam = variantField && variantField.value
          ? `&variant=${encodeURIComponent(variantField.value)}`
          : '';
        buyNowLink.href = `${buyNowLink.dataset.baseHref}?qty=${clamped}${variantParam}`;
      }
    }

    if (decBtn) decBtn.addEventListener('click', () => sync(Number(input.value) - 1));
    if (incBtn) incBtn.addEventListener('click', () => sync(Number(input.value) + 1));
    input.addEventListener('change', () => sync(input.value));
    sync(input.value);
  }

  function initVariantSelector() {
    const dataNode = document.getElementById('pdp-variants-json');
    const buttons = Array.from(document.querySelectorAll('[data-variant-option]'));
    if (!dataNode || !buttons.length) return;

    let variants = [];
    try {
      variants = JSON.parse(dataNode.textContent) || [];
    } catch {
      return;
    }
    const byId = new Map(variants.map((v) => [String(v.id), v]));
    const variantField = document.getElementById('dkPdpVariantId');
    const labelEl = document.getElementById('dkPdpSelectedVariant');
    const skuEl = document.getElementById('dkPdpSku');
    const priceEl = document.getElementById('dkPdpPrice');
    const stockBadge = document.getElementById('dkPdpStockBadge');
    const stepper = document.querySelector('[data-qty-stepper]');
    const qtyInput = stepper ? stepper.querySelector('input') : null;

    buttons.forEach((btn) => {
      btn.addEventListener('click', () => {
        if (btn.disabled) return;
        const vid = btn.dataset.variantOption;
        const v = byId.get(String(vid));
        if (!v) return;

        buttons.forEach((b) => {
          const active = b === btn;
          b.classList.toggle('is-selected', active);
          b.setAttribute('aria-pressed', active ? 'true' : 'false');
        });

        if (variantField) variantField.value = String(v.id);
        if (labelEl) labelEl.textContent = v.label;
        if (skuEl) skuEl.textContent = `SKU: ${v.sku}`;
        if (priceEl) priceEl.textContent = `₹${v.price}`;
        if (stockBadge) {
          stockBadge.textContent = v.in_stock ? `In Stock (${v.stock} left)` : 'Out of Stock';
          stockBadge.className = v.in_stock ? 'dk-badge dk-badge-success' : 'dk-badge dk-badge-danger';
        }
        if (stepper) {
          stepper.dataset.maxStock = String(Math.max(1, v.stock));
        }
        if (qtyInput) {
          qtyInput.dispatchEvent(new Event('change'));
        }
      });
    });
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

    updateCartBadges(data.cart_count || 0);

    if (!data.items || !data.items.length) {
      const empty = document.createElement('div');
      empty.style.textAlign = 'center';
      empty.style.padding = '48px 8px';

      const title = document.createElement('p');
      title.style.fontWeight = '600';
      title.style.marginBottom = '6px';
      title.textContent = 'Your cart is empty';

      const hint = document.createElement('p');
      hint.style.fontSize = '13px';
      hint.style.color = 'var(--ink-muted)';
      hint.textContent = 'Add items to your cart — even as a guest, your bag stays saved!';

      empty.append(title, hint);
      body.appendChild(empty);
      return;
    }

    if (data.authenticated === false) {
      const note = document.createElement('div');
      note.style.cssText = 'padding:10px 12px;border-radius:8px;background:var(--dk-gold-soft);border:1px solid #f0d77d;font-size:12px;margin-bottom:14px;color:var(--dk-obsidian);';
      note.textContent = 'Guest cart active — your items will auto-sync when you sign in at checkout.';
      body.appendChild(note);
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
      title.style.marginBottom = item.variant_label ? '4px' : '6px';
      title.textContent = item.name;

      let variantPill = null;
      if (item.variant_label) {
        variantPill = document.createElement('span');
        variantPill.className = 'ud-variant-tag';
        variantPill.style.marginBottom = '6px';
        variantPill.textContent = item.variant_label;
      }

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
      if (variantPill) {
        info.append(title, variantPill, meta, controls);
      } else {
        info.append(title, meta, controls);
      }
      row.append(thumb, info);
      body.appendChild(row);
    });

    if (data.coupon_code && Number(data.coupon_discount || 0) > 0) {
      const promoRow = document.createElement('div');
      promoRow.className = 'dk-summary-row';
      promoRow.style.marginBottom = '8px';
      promoRow.style.fontSize = '13px';
      promoRow.style.color = 'var(--dk-emerald)';
      promoRow.style.fontWeight = '600';
      const pLabel = document.createElement('span');
      pLabel.textContent = `Promo (${data.coupon_code})`;
      const pVal = document.createElement('span');
      pVal.className = 'mono';
      pVal.textContent = `− ₹${data.coupon_discount}`;
      promoRow.append(pLabel, pVal);
      footer.appendChild(promoRow);
    }

    const totalRow = document.createElement('div');
    totalRow.className = 'dk-summary-row';
    totalRow.style.marginBottom = '14px';
    totalRow.style.fontWeight = '700';
    totalRow.style.color = 'var(--ink-primary)';

    const totalLabel = document.createElement('span');
    totalLabel.textContent = `Total (${data.cart_count} item${data.cart_count === 1 ? '' : 's'})`;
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
    checkoutBtn.textContent = data.authenticated ? 'Place Order' : 'Sign In & Place Order';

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

    // Delegated progressive enhancement on Quick-Add forms (supports dynamically swapped recommendation grids)
    document.addEventListener('submit', (e) => {
      const form = e.target && e.target.closest ? e.target.closest('form[data-ajax-cart]') : null;
      if (!form) return;
      e.preventDefault();
      const formData = new FormData(form);
      postCartMutation(form.action, formData, true);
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

    // Touch swipe support on hero carousel for mobile shoppers
    let heroStartX = 0;
    let heroStartY = 0;
    carousel.addEventListener('touchstart', (e) => {
      if (!e.touches.length) return;
      heroStartX = e.touches[0].clientX;
      heroStartY = e.touches[0].clientY;
    }, { passive: true });
    carousel.addEventListener('touchend', (e) => {
      if (!e.changedTouches.length) return;
      const dx = e.changedTouches[0].clientX - heroStartX;
      const dy = e.changedTouches[0].clientY - heroStartY;
      if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy)) {
        goTo(dx < 0 ? current + 1 : current - 1);
        startTimer();
      }
    }, { passive: true });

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

  /* ---------- AJAX Wishlist Heart Toggles ---------- */
  function updateWishlistBadges(count) {
    document.querySelectorAll('[data-wishlist-count]').forEach((badge) => {
      badge.textContent = String(count);
      badge.dataset.empty = count === 0 ? 'true' : 'false';
    });
  }

  function initWishlistToggles() {
    document.addEventListener('click', async (e) => {
      const btn = e.target && e.target.closest ? e.target.closest('[data-wishlist-toggle]') : null;
      if (!btn) return;
      e.preventDefault();
      e.stopPropagation();
      const url = btn.dataset.wishlistToggle;
      if (!url) return;

      try {
        const body = new FormData();
        body.append('csrfmiddlewaretoken', getCsrfToken());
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
          showToast(data.message || 'Sign in to save items to your wishlist.');
          window.setTimeout(() => {
            window.location.href = data.login_url;
          }, 600);
          return;
        }
        if (!res.ok) {
          showToast(data.message || 'Could not update wishlist.', true);
          return;
        }

        const saved = Boolean(data.wishlisted);
        document.querySelectorAll(`[data-wishlist-toggle="${url}"]`).forEach((el) => {
          el.classList.toggle('is-saved', saved);
          el.setAttribute('aria-pressed', saved ? 'true' : 'false');
          const label = el.querySelector('[data-wishlist-label]');
          if (label) label.textContent = saved ? 'Saved' : 'Save';
        });
        updateWishlistBadges(data.wishlist_count || 0);
        if (data.message) showToast(data.message);
      } catch {
        showToast('Network error updating wishlist.', true);
      }
    });
  }

  /* ---------- Interactive Smart Budget Finder (Live AJAX Recommender) ---------- */
  function initBudgetFinder() {
    const section = document.querySelector('[data-budget-finder]');
    if (!section) return;

    const apiUrl = section.dataset.apiUrl || '/api/recommendations/budget/';
    const grid = document.getElementById('dkBudgetGrid');
    const summaryEl = document.getElementById('dkBudgetSummary');
    const presets = Array.from(section.querySelectorAll('[data-budget-preset]'));
    const form = document.getElementById('dkBudgetCustomForm');
    const catSelect = document.getElementById('dkBudgetCatSelect');
    const maxInput = document.getElementById('dkBudgetMaxInput');
    if (!grid) return;

    let activeMin = '';
    let activeMax = maxInput ? maxInput.value.trim() : '';
    let requestSeq = 0;

    const syncPresetButtons = () => {
      presets.forEach((btn) => {
        const bMin = btn.dataset.min || '';
        const bMax = btn.dataset.max || '';
        const isMatch = bMin === activeMin && bMax === activeMax;
        btn.classList.toggle('is-active', isMatch);
        btn.setAttribute('aria-pressed', isMatch ? 'true' : 'false');
      });
    };

    const fetchBudgetPicks = async () => {
      const seq = ++requestSeq;
      const params = new URLSearchParams();
      if (activeMax) params.set('max_budget', activeMax);
      if (activeMin) params.set('min_budget', activeMin);
      const cat = catSelect ? catSelect.value.trim() : '';
      if (cat) params.set('category', cat);
      params.set('limit', '4');

      grid.classList.add('is-loading');
      try {
        const res = await fetch(`${apiUrl}?${params.toString()}`, {
          headers: { Accept: 'application/json' },
        });
        if (!res.ok) throw new Error('Request failed');
        const data = await res.json();
        if (seq !== requestSeq) return;
        if (data.status === 'ok' && typeof data.rendered_html === 'string') {
          grid.innerHTML = data.rendered_html;
          if (summaryEl && data.summary_label) {
            summaryEl.textContent = data.summary_label;
          }
          grid.scrollLeft = 0;
        }
      } catch {
        if (seq === requestSeq) {
          showToast('Could not refresh budget picks right now.', true);
        }
      } finally {
        if (seq === requestSeq) {
          grid.classList.remove('is-loading');
        }
      }
    };

    presets.forEach((btn) => {
      btn.addEventListener('click', () => {
        activeMin = btn.dataset.min || '';
        activeMax = btn.dataset.max || '';
        if (maxInput) maxInput.value = activeMax;
        syncPresetButtons();
        fetchBudgetPicks();
      });
    });

    if (catSelect) {
      catSelect.addEventListener('change', () => {
        fetchBudgetPicks();
      });
    }

    if (form) {
      form.addEventListener('submit', (e) => {
        e.preventDefault();
        activeMin = '';
        activeMax = maxInput ? maxInput.value.trim() : '';
        syncPresetButtons();
        fetchBudgetPicks();
      });
    }
  }

  /* ---------- Profile Live Location Studio, GPS & Pincode Autofill ---------- */
  function initProfileLocationStudio() {
    const studio = document.querySelector('[data-location-studio]');
    if (!studio) return;

    const reverseUrl = studio.dataset.reverseUrl || '/api/location/reverse-geocode/';
    const pincodeTemplate = studio.dataset.pincodeUrlTemplate || '/api/location/pincode/000000/';
    const saveLocationUrl = studio.dataset.saveLocationUrl || '/profile/location/save/';

    const detectBtn = document.getElementById('dkDetectGpsBtn');
    const fillFromLocBtn = document.getElementById('dkFillAddressFromLocBtn');
    const feedbackEl = document.getElementById('dkLocationFeedback');
    const displayEl = document.getElementById('dkCurrentLocDisplay');
    const subEl = document.getElementById('dkCurrentLocSub');
    const coordsEl = document.getElementById('dkCurrentLocCoords');
    const badgeEl = document.getElementById('dkLocStatusBadge');
    const sidebarLocEl = document.getElementById('dkSidebarLocText');
    const navLocEl = document.getElementById('dkNavDeliveryLocation');
    const mapWrap = document.getElementById('dkLocationMapWrap');
    const toggleMapBtn = document.getElementById('dkToggleMapBtn');
    const mapCanvas = document.getElementById('dkLocationMapCanvas');
    const mapTiles = document.getElementById('dkLocationMapTiles');
    const mapZoomIn = document.getElementById('dkMapZoomIn');
    const mapZoomOut = document.getElementById('dkMapZoomOut');
    const mapExternal = document.getElementById('dkLocationMapExternal');
    let mapZoom = 15;
    let mapLat = studio.dataset.initialLat ? Number(studio.dataset.initialLat) : null;
    let mapLon = studio.dataset.initialLon ? Number(studio.dataset.initialLon) : null;

    function renderRasterMap(lat, lon, zoom = mapZoom, openPanel = true) {
      if (!mapWrap || !mapCanvas || !mapTiles) return;
      if (lat === null || lon === null || Number.isNaN(lat) || Number.isNaN(lon)) return;
      mapLat = lat;
      mapLon = lon;
      mapZoom = Math.max(11, Math.min(18, zoom));
      if (toggleMapBtn) toggleMapBtn.hidden = false;
      if (openPanel) {
        mapWrap.hidden = false;
        if (toggleMapBtn) {
          toggleMapBtn.setAttribute('aria-expanded', 'true');
          toggleMapBtn.textContent = 'Hide map';
        }
      }
      if (mapWrap.hidden) return;

      const n = Math.pow(2, mapZoom);
      const latRad = (lat * Math.PI) / 180;
      const exactX = ((lon + 180) / 360) * n;
      const exactY = ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * n;
      const centerTileX = Math.floor(exactX);
      const centerTileY = Math.floor(exactY);
      const fracX = (exactX - centerTileX) * 256;
      const fracY = (exactY - centerTileY) * 256;

      const width = mapCanvas.clientWidth || 720;
      const height = mapCanvas.clientHeight || 230;
      const halfCols = Math.ceil(width / 2 / 256);
      const halfRows = Math.ceil(height / 2 / 256);
      const coords = [];
      for (let dx = -halfCols; dx <= halfCols; dx += 1) {
        for (let dy = -halfRows; dy <= halfRows; dy += 1) {
          coords.push([dx, dy, Math.abs(dx) + Math.abs(dy)]);
        }
      }
      coords.sort((a, b) => a[2] - b[2]);

      mapTiles.replaceChildren();
      const subdomains = ['a', 'b', 'c', 'd'];
      coords.forEach(([dx, dy], idx) => {
        const tx = ((centerTileX + dx) % n + n) % n;
        const ty = centerTileY + dy;
        if (ty < 0 || ty >= n) return;
        const sub = subdomains[idx % subdomains.length];
        const img = document.createElement('img');
        img.className = 'dk-location-map-tile';
        img.alt = '';
        img.decoding = 'async';
        img.src = `https://${sub}.basemaps.cartocdn.com/rastertiles/voyager/${mapZoom}/${tx}/${ty}@2x.png`;
        img.addEventListener('error', () => {
          if (!img.dataset.fallback) {
            img.dataset.fallback = '1';
            img.src = `https://tile.openstreetmap.org/${mapZoom}/${tx}/${ty}.png`;
          }
        });
        img.style.left = `${Math.round(width / 2 - fracX + dx * 256)}px`;
        img.style.top = `${Math.round(height / 2 - fracY + dy * 256)}px`;
        mapTiles.appendChild(img);
      });
      if (mapExternal) {
        mapExternal.href = `https://www.google.com/maps?q=${lat.toFixed(6)},${lon.toFixed(6)}`;
      }
    }

    if (toggleMapBtn && mapWrap) {
      toggleMapBtn.addEventListener('click', () => {
        const willOpen = mapWrap.hidden;
        mapWrap.hidden = !willOpen;
        toggleMapBtn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
        toggleMapBtn.textContent = willOpen ? 'Hide map' : 'Show map';
        if (willOpen && mapLat !== null && mapLon !== null) {
          renderRasterMap(mapLat, mapLon, mapZoom, true);
        }
      });
    }
    if (mapZoomIn) mapZoomIn.addEventListener('click', () => renderRasterMap(mapLat, mapLon, mapZoom + 1, true));
    if (mapZoomOut) mapZoomOut.addEventListener('click', () => renderRasterMap(mapLat, mapLon, mapZoom - 1, true));
    window.addEventListener('resize', () => {
      if (mapWrap && !mapWrap.hidden && mapLat !== null && mapLon !== null) {
        renderRasterMap(mapLat, mapLon, mapZoom, true);
      }
    });

    const quickPinInput = document.getElementById('dkQuickPincodeInput');
    const quickPinBtn = document.getElementById('dkQuickPincodeBtn');
    const quickPinResult = document.getElementById('dkQuickPincodeResult');

    const toggleFormBtn = document.getElementById('dkToggleAddressFormBtn');
    const addrFormWrap = document.getElementById('dkAddressFormWrap');
    const addrZipInput = document.getElementById('id_zip_code');
    const addrCityInput = document.getElementById('id_city');
    const addrStateInput = document.getElementById('id_state');
    const addrStreetInput = document.getElementById('id_shipping_address');
    const addrLatInput = document.getElementById('id_latitude');
    const addrLonInput = document.getElementById('id_longitude');
    const addrPinStatus = document.getElementById('dkAddrPincodeStatus');

    let latestDetected = (studio.dataset.initialCity || studio.dataset.initialPincode)
      ? {
          city: studio.dataset.initialCity || '',
          state: studio.dataset.initialState || '',
          pincode: studio.dataset.initialPincode || '',
          latitude: studio.dataset.initialLat || '',
          longitude: studio.dataset.initialLon || '',
        }
      : null;

    function setFeedback(text, type = '') {
      if (!feedbackEl) return;
      feedbackEl.textContent = text;
      feedbackEl.className = 'dk-loc-feedback' + (type ? ` is-${type}` : '');
      feedbackEl.hidden = !text;
    }

    function updateNavAndSummary(data) {
      const city = data.city || '';
      const state = data.state || '';
      const pin = data.pincode || data.zip_code || '';
      const summary = data.location_summary || (
        [city, state].filter(Boolean).join(', ') + (pin ? ` — ${pin}` : '')
      ) || data.location_label || 'Location updated';

      if (displayEl) displayEl.textContent = summary;
      if (subEl && data.delivery_estimate) subEl.textContent = data.delivery_estimate;
      if (sidebarLocEl) sidebarLocEl.textContent = summary;
      if (navLocEl) {
        navLocEl.replaceChildren();
        const prefix = document.createTextNode('Deliver to ');
        const strong = document.createElement('strong');
        strong.textContent = [city, pin].filter(Boolean).join(' ') || summary;
        navLocEl.append(prefix, strong);
      }
      if (badgeEl) {
        if (data.latitude && data.longitude) {
          badgeEl.textContent = 'GPS';
          badgeEl.hidden = false;
        }
      }
      if (coordsEl && data.latitude && data.longitude) {
        coordsEl.textContent = `${data.latitude}, ${data.longitude}`;
        coordsEl.hidden = false;
      }
      if (mapWrap && data.latitude && data.longitude) {
        const lat = Number(data.latitude);
        const lon = Number(data.longitude);
        if (!Number.isNaN(lat) && !Number.isNaN(lon)) {
          renderRasterMap(lat, lon, 15, true);
        }
      }
    }

    function fillAddressForm(data, scrollIntoView = true) {
      if (addrFormWrap) {
        addrFormWrap.hidden = false;
        if (toggleFormBtn) toggleFormBtn.setAttribute('aria-expanded', 'true');
      }
      if (addrStreetInput && data.street_address) addrStreetInput.value = data.street_address;
      if (addrCityInput && data.city) addrCityInput.value = data.city;
      if (addrStateInput && data.state) addrStateInput.value = data.state;
      if (addrZipInput && (data.pincode || data.zip_code)) addrZipInput.value = data.pincode || data.zip_code;
      if (addrLatInput && data.latitude) addrLatInput.value = data.latitude;
      if (addrLonInput && data.longitude) addrLonInput.value = data.longitude;
      if (scrollIntoView && addrFormWrap) {
        addrFormWrap.scrollIntoView({ behavior: prefersMotion ? 'smooth' : 'auto', block: 'nearest' });
      }
    }

    async function persistDetectedLocation(data) {
      const body = new FormData();
      body.append('csrfmiddlewaretoken', getCsrfToken());
      body.append('city', data.city || '');
      body.append('state', data.state || '');
      body.append('zip_code', data.pincode || data.zip_code || '');
      body.append('location_label', data.location_label || '');
      if (data.latitude && data.longitude) {
        body.append('latitude', data.latitude);
        body.append('longitude', data.longitude);
      }
      try {
        const res = await fetch(saveLocationUrl, {
          method: 'POST',
          headers: { 'X-Requested-With': 'XMLHttpRequest', Accept: 'application/json' },
          body,
        });
        const saved = await res.json();
        if (res.ok && saved.status === 'success') {
          updateNavAndSummary(saved);
        }
      } catch {
        // Non-blocking: UI already shows detected location
      }
    }

    async function runGpsDetection(autoFillForm = false) {
      if (!('geolocation' in navigator)) {
        setFeedback('Your browser does not support GPS location. Enter your 6-digit pincode below instead.', 'error');
        return;
      }

      const gpsLabel = detectBtn ? detectBtn.querySelector('[data-gps-label]') : null;
      if (detectBtn) detectBtn.disabled = true;
      if (gpsLabel) gpsLabel.textContent = 'Detecting GPS...';
      setFeedback('Requesting your current location from the browser...');

      navigator.geolocation.getCurrentPosition(
        async (position) => {
          const lat = position.coords.latitude.toFixed(6);
          const lon = position.coords.longitude.toFixed(6);
          setFeedback('Location coordinates found — resolving street & pincode...');
          try {
            const url = `${reverseUrl}?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`;
            const res = await fetch(url, { headers: { Accept: 'application/json' } });
            const data = await res.json();
            if (!res.ok || data.status !== 'success') {
              setFeedback(data.message || 'Could not resolve your street address. Try pincode lookup below.', 'error');
              return;
            }
            latestDetected = data;
            updateNavAndSummary(data);
            if (quickPinInput && data.pincode) quickPinInput.value = data.pincode;
            if (fillFromLocBtn) fillFromLocBtn.hidden = false;
            setFeedback(`Detected location: ${data.location_label || data.city || 'Pin saved'}.`, 'success');
            await persistDetectedLocation(data);
            if (autoFillForm) {
              fillAddressForm(data, true);
              showToast('Address fields auto-filled from your GPS location.');
            } else {
              showToast('Current delivery location updated!');
            }
          } catch {
            setFeedback('Network error while resolving coordinates. Please enter your 6-digit pincode below.', 'error');
          } finally {
            if (detectBtn) detectBtn.disabled = false;
            if (gpsLabel) gpsLabel.textContent = 'Use My Current Location';
          }
        },
        (err) => {
          let msg = 'Unable to retrieve your current location. Enter your 6-digit pincode below instead.';
          if (err.code === err.PERMISSION_DENIED) {
            msg = 'Location access was denied. Enable location permission in your browser bar or enter your 6-digit pincode below.';
          } else if (err.code === err.TIMEOUT) {
            msg = 'GPS location timed out. Try again or use quick 6-digit pincode lookup below.';
          }
          setFeedback(msg, 'error');
          if (detectBtn) detectBtn.disabled = false;
          if (gpsLabel) gpsLabel.textContent = 'Use My Current Location';
        },
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
      );
    }

    async function runPincodeLookup(rawPin, { persist = false, fillForm = false, statusTarget = null } = {}) {
      const pin = String(rawPin || '').replace(/\D/g, '').slice(0, 6);
      if (!/^[1-9]\d{5}$/.test(pin)) {
        if (persist) setFeedback('Please enter a valid 6-digit Indian pincode (e.g. 713301).', 'error');
        return null;
      }
      if (statusTarget) statusTarget.textContent = 'Checking...';
      try {
        const url = pincodeTemplate.replace('000000', encodeURIComponent(pin));
        const res = await fetch(url, { headers: { Accept: 'application/json' } });
        const data = await res.json();
        if (!res.ok || data.status !== 'success') {
          if (statusTarget) statusTarget.textContent = '';
          if (persist) setFeedback(data.message || 'Pincode not found.', 'error');
          return null;
        }
        if (statusTarget) statusTarget.textContent = `✓ ${data.city}, ${data.state}`;
        if (fillForm) {
          if (addrCityInput && data.city) addrCityInput.value = data.city;
          if (addrStateInput && data.state) addrStateInput.value = data.state;
        }
        if (persist) {
          latestDetected = data;
          updateNavAndSummary(data);
          if (quickPinResult) {
            quickPinResult.replaceChildren();
            const span = document.createElement('span');
            span.textContent = `✓ Deliverable to ${data.city}, ${data.state} (${data.pincode}) · ${data.delivery_estimate}`;
            quickPinResult.appendChild(span);
            quickPinResult.hidden = false;
          }
          setFeedback(`Delivery zone set to ${data.city}, ${data.state} (${data.pincode}).`, 'success');
          await persistDetectedLocation(data);
          if (addrZipInput && !addrZipInput.value) {
            addrZipInput.value = data.pincode;
            if (addrCityInput && !addrCityInput.value) addrCityInput.value = data.city;
            if (addrStateInput && !addrStateInput.value) addrStateInput.value = data.state;
          }
          showToast(`Delivery location set to ${data.city} ${data.pincode}`);
        }
        return data;
      } catch {
        if (statusTarget) statusTarget.textContent = '';
        if (persist) setFeedback('Could not reach pincode lookup service right now.', 'error');
        return null;
      }
    }

    if (detectBtn) detectBtn.addEventListener('click', () => runGpsDetection(false));
    document.querySelectorAll('[data-trigger-gps-fill]').forEach((btn) => {
      btn.addEventListener('click', () => runGpsDetection(true));
    });
    if (fillFromLocBtn) {
      fillFromLocBtn.addEventListener('click', () => {
        if (latestDetected) {
          fillAddressForm(latestDetected, true);
          showToast('Filled delivery address form with your detected location.');
        }
      });
    }

    if (quickPinBtn && quickPinInput) {
      quickPinBtn.addEventListener('click', () => runPincodeLookup(quickPinInput.value, { persist: true }));
      quickPinInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          runPincodeLookup(quickPinInput.value, { persist: true });
        }
      });
    }

    if (toggleFormBtn && addrFormWrap) {
      toggleFormBtn.addEventListener('click', () => {
        const willOpen = addrFormWrap.hidden;
        addrFormWrap.hidden = !willOpen;
        toggleFormBtn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
        if (willOpen) {
          addrFormWrap.scrollIntoView({ behavior: prefersMotion ? 'smooth' : 'auto', block: 'nearest' });
        }
      });
    }

    if (addrZipInput) {
      let lastLookedUp = '';
      addrZipInput.addEventListener('input', () => {
        const clean = addrZipInput.value.replace(/\D/g, '').slice(0, 6);
        if (clean.length === 6 && clean !== lastLookedUp) {
          lastLookedUp = clean;
          runPincodeLookup(clean, { persist: false, fillForm: true, statusTarget: addrPinStatus });
        } else if (clean.length < 6 && addrPinStatus) {
          addrPinStatus.textContent = '';
        }
      });
    }
  }

  /* ---------- Profile Order Status Filters & Sidebar Active State ---------- */
  function initProfileOrderFilters() {
    const filterBtns = Array.from(document.querySelectorAll('[data-order-filter]'));
    const orderCards = Array.from(document.querySelectorAll('[data-order-card]'));
    const emptyState = document.getElementById('dkOrderFilterEmpty');

    if (filterBtns.length && orderCards.length) {
      filterBtns.forEach((btn) => {
        btn.addEventListener('click', () => {
          const bucket = btn.dataset.orderFilter;
          filterBtns.forEach((b) => {
            const active = b === btn;
            b.classList.toggle('is-active', active);
            b.setAttribute('aria-pressed', active ? 'true' : 'false');
          });
          let shown = 0;
          orderCards.forEach((card) => {
            const match = bucket === 'all' || card.dataset.orderBucket === bucket;
            card.hidden = !match;
            if (match) shown += 1;
          });
          if (emptyState) emptyState.hidden = shown > 0;
        });
      });
    }

    const navLinks = Array.from(document.querySelectorAll('[data-account-nav]'));
    if (navLinks.length) {
      navLinks.forEach((link) => {
        link.addEventListener('click', () => {
          navLinks.forEach((l) => l.classList.toggle('is-active', l === link));
        });
      });
    }
  }

  /* ---------- Checkout 1-Click Saved Address Selector & Pincode Autofill ---------- */
  function initCheckoutAddressPicker() {
    const tiles = Array.from(document.querySelectorAll('[data-checkout-addr]'));
    const form = document.querySelector('[data-checkout-form]');
    if (!form) return;

    const nameInput = document.getElementById('id_full_name');
    const phoneInput = document.getElementById('id_phone_number');
    const addrInput = document.getElementById('id_shipping_address');
    const cityInput = document.getElementById('id_city');
    const pinInput = document.getElementById('id_pincode');

    tiles.forEach((tile) => {
      tile.addEventListener('click', () => {
        tiles.forEach((t) => t.classList.toggle('is-selected', t === tile));
        if (nameInput) nameInput.value = tile.dataset.fullName || '';
        if (phoneInput) phoneInput.value = tile.dataset.phone || '';
        if (addrInput) addrInput.value = tile.dataset.address || '';
        if (cityInput) cityInput.value = tile.dataset.city || '';
        if (pinInput) pinInput.value = tile.dataset.pincode || '';
        showToast('Delivery details filled from saved address.');
      });
    });

    const pincodeTemplate = form.dataset.pincodeUrlTemplate;
    if (pinInput && cityInput && pincodeTemplate) {
      let lastPin = '';
      pinInput.addEventListener('input', async () => {
        const clean = pinInput.value.replace(/\D/g, '').slice(0, 6);
        if (/^[1-9]\d{5}$/.test(clean) && clean !== lastPin) {
          lastPin = clean;
          try {
            const url = pincodeTemplate.replace('000000', encodeURIComponent(clean));
            const res = await fetch(url, { headers: { Accept: 'application/json' } });
            const data = await res.json();
            if (res.ok && data.status === 'success' && data.city) {
              cityInput.value = data.city;
            }
          } catch {
            // Silent progressive enhancement
          }
        }
      });
    }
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
    initVariantSelector();
    initCartDrawer();
    initWishlistToggles();
    initBudgetFinder();
    initReviewDialog();
    initProfileLocationStudio();
    initProfileOrderFilters();
    initCheckoutAddressPicker();
  });
})();
