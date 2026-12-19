/* ==========================================================================
   DESIKART ADMIN STUDIO SCRIPTS
   Interactive Analytics Charts (Line, Area, Donut, Bar), Live Bell Notification
   Center, Global ⌘K Quick Search, Bulk Order Controls, Multi-Image Uploader
   ========================================================================== */

(function () {
  'use strict';

  function getCsrfToken() {
    const cookie = document.cookie
      .split('; ')
      .find((row) => row.startsWith('csrftoken='));
    if (cookie) return decodeURIComponent(cookie.split('=')[1]);
    const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return input ? input.value : '';
  }

  function formatINR(value) {
    return `₹${Number(value || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
  }

  /* ---------- Executive Visual Analytics Suite (Chart.js) ---------- */
  function initAnalyticsCharts() {
    const payloadNode = document.getElementById('admin-charts-payload-json');
    if (!payloadNode || typeof window.Chart === 'undefined') return;

    let payload = null;
    try {
      payload = JSON.parse(payloadNode.textContent);
    } catch {
      return;
    }
    if (!payload) return;

    const monoFont = { family: 'JetBrains Mono, monospace', size: 11 };
    const tooltipBase = {
      backgroundColor: '#141414',
      titleColor: '#ffffff',
      bodyColor: '#f3f4f6',
      padding: 10,
      cornerRadius: 8,
    };

    // 1. Dual-Axis Revenue (Area Line) + Order Count (Subtle Bar) with Monthly / 30D / 7D switcher
    const revCanvas = document.getElementById('dkAdminRevenueChart');
    if (revCanvas && payload.monthly) {
      let activeRange = 'monthly';
      const buildDatasets = (rangeKey) => {
        const src = payload[rangeKey] || payload.monthly;
        return {
          labels: src.labels || [],
          datasets: [
            {
              type: 'line',
              label: 'Revenue (₹)',
              data: src.revenue || [],
              yAxisID: 'yRev',
              borderColor: '#135bc6',
              backgroundColor: 'rgba(19, 91, 198, 0.12)',
              borderWidth: 2.5,
              tension: 0.34,
              fill: true,
              pointRadius: rangeKey === 'daily30' ? 2.5 : 4,
              pointHoverRadius: 6,
              pointBackgroundColor: '#f5b700',
              pointBorderColor: '#141414',
              pointBorderWidth: 1.5,
              order: 1,
            },
            {
              type: 'bar',
              label: 'Orders',
              data: src.orders || [],
              yAxisID: 'yOrders',
              backgroundColor: 'rgba(245, 183, 0, 0.38)',
              hoverBackgroundColor: 'rgba(245, 183, 0, 0.72)',
              borderRadius: 5,
              maxBarThickness: 22,
              order: 2,
            },
          ],
        };
      };

      const revChart = new window.Chart(revCanvas.getContext('2d'), {
        type: 'bar',
        data: buildDatasets(activeRange),
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: 'index', intersect: false },
          plugins: {
            legend: {
              display: true,
              position: 'top',
              align: 'end',
              labels: { boxWidth: 10, usePointStyle: true, font: { size: 11.5 } },
            },
            tooltip: {
              ...tooltipBase,
              callbacks: {
                label(ctx) {
                  if (ctx.dataset.yAxisID === 'yRev') {
                    return ` Revenue: ${formatINR(ctx.parsed.y)}`;
                  }
                  return ` Orders: ${ctx.parsed.y || 0}`;
                },
              },
            },
          },
          scales: {
            yRev: {
              type: 'linear',
              position: 'left',
              beginAtZero: true,
              grid: { color: 'rgba(20, 20, 20, 0.06)' },
              border: { display: false },
              ticks: {
                color: '#6b7280',
                font: monoFont,
                callback: (val) => formatINR(val),
              },
            },
            yOrders: {
              type: 'linear',
              position: 'right',
              beginAtZero: true,
              grid: { drawOnChartArea: false },
              border: { display: false },
              ticks: {
                precision: 0,
                color: '#9ca3af',
                font: monoFont,
              },
            },
            x: {
              grid: { display: false },
              border: { display: false },
              ticks: { color: '#6b7280', font: monoFont, maxRotation: 0, autoSkipPadding: 14 },
            },
          },
        },
      });

      document.querySelectorAll('[data-rev-range]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const nextRange = btn.dataset.revRange;
          if (!nextRange || nextRange === activeRange) return;
          activeRange = nextRange;
          document.querySelectorAll('[data-rev-range]').forEach((b) => {
            b.classList.toggle('is-active', b.dataset.revRange === activeRange);
          });
          revChart.data = buildDatasets(activeRange);
          revChart.update();
        });
      });
    }

    // 2. Order Fulfillment Pipeline Donut Chart
    const statusCanvas = document.getElementById('dkOrderStatusDonut');
    if (statusCanvas && payload.orderStatus) {
      const statusColors = ['#f5b700', '#135bc6', '#0f766e', '#15803d', '#dc2626'];
      const vals = payload.orderStatus.data || [];
      const hasAny = vals.some((v) => v > 0);
      new window.Chart(statusCanvas.getContext('2d'), {
        type: 'doughnut',
        data: {
          labels: hasAny ? payload.orderStatus.labels : ['No Orders Yet'],
          datasets: [
            {
              data: hasAny ? vals : [1],
              backgroundColor: hasAny ? statusColors : ['#e5e7eb'],
              borderWidth: 2,
              borderColor: '#ffffff',
              hoverOffset: 5,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: '70%',
          plugins: {
            legend: { display: false },
            tooltip: {
              ...tooltipBase,
              enabled: hasAny,
              callbacks: {
                label(ctx) {
                  return ` ${ctx.label}: ${ctx.parsed} order${ctx.parsed === 1 ? '' : 's'}`;
                },
              },
            },
          },
          onClick(_evt, elements) {
            if (!hasAny || !elements.length) return;
            const statusName = payload.orderStatus.labels[elements[0].index];
            if (statusName) {
              const url = new URL('/admin-panel/orders/', window.location.origin);
              url.searchParams.set('status', statusName);
              window.location.href = url.toString();
            }
          },
        },
      });
    }

    // 3. Revenue by Department Vertical Bar Chart
    const catCanvas = document.getElementById('dkCategoryBarChart');
    if (catCanvas && payload.categories && payload.categories.labels.length) {
      const barColors = ['#135bc6', '#f5b700', '#15803d', '#0f766e', '#141414', '#ea580c'];
      new window.Chart(catCanvas.getContext('2d'), {
        type: 'bar',
        data: {
          labels: payload.categories.labels,
          datasets: [
            {
              label: 'Revenue (₹)',
              data: payload.categories.revenue,
              backgroundColor: payload.categories.labels.map((_, i) => barColors[i % barColors.length]),
              borderRadius: 7,
              maxBarThickness: 36,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              ...tooltipBase,
              callbacks: {
                label(ctx) {
                  const units = (payload.categories.units || [])[ctx.dataIndex] || 0;
                  return ` ${formatINR(ctx.parsed.y)} (${units} sold)`;
                },
              },
            },
          },
          scales: {
            y: {
              beginAtZero: true,
              grid: { color: 'rgba(20, 20, 20, 0.06)' },
              border: { display: false },
              ticks: { color: '#6b7280', font: monoFont, callback: (v) => formatINR(v) },
            },
            x: {
              grid: { display: false },
              border: { display: false },
              ticks: { color: '#374151', font: { size: 11 } },
            },
          },
        },
      });
    }

    // 4. Top Selling Products Horizontal Bar Chart
    const prodCanvas = document.getElementById('dkTopProductsBarChart');
    if (prodCanvas && payload.topProducts && payload.topProducts.labels.length) {
      new window.Chart(prodCanvas.getContext('2d'), {
        type: 'bar',
        data: {
          labels: payload.topProducts.labels,
          datasets: [
            {
              label: 'Revenue (₹)',
              data: payload.topProducts.revenue,
              backgroundColor: '#141414',
              hoverBackgroundColor: '#135bc6',
              borderRadius: 6,
              maxBarThickness: 20,
            },
          ],
        },
        options: {
          indexAxis: 'y',
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              ...tooltipBase,
              callbacks: {
                title(items) {
                  const idx = items[0]?.dataIndex ?? 0;
                  return (payload.topProducts.fullNames || [])[idx] || items[0]?.label || '';
                },
                label(ctx) {
                  const units = (payload.topProducts.units || [])[ctx.dataIndex] || 0;
                  return ` ${formatINR(ctx.parsed.x)} · ${units} unit${units === 1 ? '' : 's'}`;
                },
              },
            },
          },
          scales: {
            x: {
              beginAtZero: true,
              grid: { color: 'rgba(20, 20, 20, 0.06)' },
              border: { display: false },
              ticks: { color: '#6b7280', font: monoFont, callback: (v) => formatINR(v) },
            },
            y: {
              grid: { display: false },
              border: { display: false },
              ticks: { color: '#374151', font: { size: 11 } },
            },
          },
        },
      });
    }

    // 5. Inventory Health Donut Chart
    const invCanvas = document.getElementById('dkInventoryDonutChart');
    if (invCanvas && payload.inventoryHealth) {
      const vals = payload.inventoryHealth.data || [];
      const hasAny = vals.some((v) => v > 0);
      new window.Chart(invCanvas.getContext('2d'), {
        type: 'doughnut',
        data: {
          labels: hasAny ? payload.inventoryHealth.labels : ['No Products'],
          datasets: [
            {
              data: hasAny ? vals : [1],
              backgroundColor: hasAny ? ['#15803d', '#f5b700', '#dc2626'] : ['#e5e7eb'],
              borderWidth: 2,
              borderColor: '#ffffff',
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: '68%',
          plugins: {
            legend: { display: false },
            tooltip: {
              ...tooltipBase,
              enabled: hasAny,
              callbacks: {
                label(ctx) {
                  return ` ${ctx.label}: ${ctx.parsed} SKU${ctx.parsed === 1 ? '' : 's'}`;
                },
              },
            },
          },
        },
      });
    }

    // 6. Top Delivery Cities Horizontal Bar (Executive Reports page)
    const cityCanvas = document.getElementById('dkTopCitiesBarChart');
    if (cityCanvas && payload.topCities && payload.topCities.labels.length) {
      new window.Chart(cityCanvas.getContext('2d'), {
        type: 'bar',
        data: {
          labels: payload.topCities.labels,
          datasets: [
            {
              label: 'Revenue (₹)',
              data: payload.topCities.revenue,
              backgroundColor: '#0f766e',
              hoverBackgroundColor: '#135bc6',
              borderRadius: 6,
              maxBarThickness: 22,
            },
          ],
        },
        options: {
          indexAxis: 'y',
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              ...tooltipBase,
              callbacks: {
                label(ctx) {
                  const ord = (payload.topCities.orders || [])[ctx.dataIndex] || 0;
                  return ` ${formatINR(ctx.parsed.x)} · ${ord} order${ord === 1 ? '' : 's'}`;
                },
              },
            },
          },
          scales: {
            x: {
              beginAtZero: true,
              grid: { color: 'rgba(20, 20, 20, 0.06)' },
              border: { display: false },
              ticks: { color: '#6b7280', font: monoFont, callback: (v) => formatINR(v) },
            },
            y: {
              grid: { display: false },
              border: { display: false },
              ticks: { color: '#374151', font: { size: 11.5 } },
            },
          },
        },
      });
    }

    // 7. Customer Rating Distribution Bar (5★ -> 1★)
    const ratingsCanvas = document.getElementById('dkRatingsBarChart');
    if (ratingsCanvas && payload.ratings) {
      new window.Chart(ratingsCanvas.getContext('2d'), {
        type: 'bar',
        data: {
          labels: payload.ratings.labels,
          datasets: [
            {
              label: 'Reviews',
              data: payload.ratings.data,
              backgroundColor: ['#15803d', '#22c55e', '#f5b700', '#f97316', '#dc2626'],
              borderRadius: 7,
              maxBarThickness: 34,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              ...tooltipBase,
              callbacks: {
                label(ctx) {
                  return ` ${ctx.parsed.y} review${ctx.parsed.y === 1 ? '' : 's'}`;
                },
              },
            },
          },
          scales: {
            y: {
              beginAtZero: true,
              grid: { color: 'rgba(20, 20, 20, 0.06)' },
              border: { display: false },
              ticks: { precision: 0, color: '#6b7280', font: monoFont },
            },
            x: {
              grid: { display: false },
              border: { display: false },
              ticks: { color: '#374151', font: { size: 12, weight: '600' } },
            },
          },
        },
      });
    }
  }

  /* ---------- Live Admin Notification Bell Center ---------- */
  function initNotificationCenter() {
    const wrap = document.querySelector('[data-admin-notifications]');
    const bellBtn = document.getElementById('dkNotifBellBtn');
    const panel = document.getElementById('dkNotifPanel');
    const badge = document.getElementById('dkNotifBadge');
    const unreadLbl = document.getElementById('dkNotifUnreadLabel');
    const listEl = document.getElementById('dkNotifList');
    const readAllBtn = document.getElementById('dkNotifReadAllBtn');
    const clearReadBtn = document.getElementById('dkNotifClearReadBtn');
    const initialNode = document.getElementById('admin-notifications-initial-json');

    if (!wrap || !bellBtn || !panel || !listEl) return;

    const pollUrl = wrap.dataset.pollUrl || '/admin-panel/api/notifications/';
    const readAllUrl = wrap.dataset.readAllUrl || '/admin-panel/api/notifications/read-all/';
    const clearReadUrl = wrap.dataset.clearReadUrl || '/admin-panel/api/notifications/clear-read/';

    let activeTab = 'all';
    let state = { unread_count: 0, counts_by_cat: { all: 0, order: 0, inventory: 0, task: 0 }, items: [] };

    if (initialNode) {
      try {
        state = JSON.parse(initialNode.textContent) || state;
      } catch {
        // Ignore parse error, live fetch will refresh
      }
    }

    function updateCounters() {
      const count = Number(state.unread_count || 0);
      if (badge) {
        badge.textContent = count > 99 ? '99+' : String(count);
        badge.hidden = count <= 0;
      }
      if (unreadLbl) {
        unreadLbl.textContent = `${count} unread`;
      }
      bellBtn.setAttribute('aria-label', `Notifications (${count} unread)`);
      const byCat = state.counts_by_cat || {};
      wrap.querySelectorAll('[data-notif-count]').forEach((el) => {
        const key = el.dataset.notifCount;
        el.textContent = String(byCat[key] || 0);
      });
    }

    function renderList() {
      updateCounters();
      listEl.replaceChildren();

      const filtered = (state.items || []).filter((item) => {
        if (activeTab === 'all') return true;
        return item.tab_group === activeTab;
      });

      if (!filtered.length) {
        const empty = document.createElement('div');
        empty.className = 'dk-notif-empty';
        empty.textContent =
          activeTab === 'all'
            ? 'All caught up! No operational alerts right now.'
            : 'No notifications in this category.';
        listEl.appendChild(empty);
        return;
      }

      filtered.forEach((item) => {
        const row = document.createElement('div');
        row.className = `dk-notif-item${item.is_read ? ' is-read' : ' is-unread'}`;

        const dot = document.createElement('span');
        dot.className = `dk-sev-dot is-${item.severity || 'info'}`;
        dot.setAttribute('aria-hidden', 'true');

        const body = document.createElement('div');
        body.className = 'dk-notif-item-body';

        const top = document.createElement('div');
        top.className = 'dk-notif-item-top';

        const link = document.createElement('a');
        link.href = item.action_url || '/admin-panel/orders/';
        link.className = 'dk-notif-item-title';
        link.textContent = item.title;
        link.addEventListener('click', (e) => {
          if (!item.is_read && item.mark_read_url) {
            e.preventDefault();
            postNotifAction(item.mark_read_url).finally(() => {
              window.location.href = link.href;
            });
          }
        });

        const time = document.createElement('span');
        time.className = 'dk-notif-time mono';
        time.textContent = item.time_ago || '';

        top.append(link, time);

        const msg = document.createElement('p');
        msg.className = 'dk-notif-item-msg';
        msg.textContent = item.message || '';

        const actions = document.createElement('div');
        actions.className = 'dk-notif-item-actions';

        const goLink = document.createElement('a');
        goLink.href = item.action_url || '/admin-panel/orders/';
        goLink.className = 'dk-notif-action-link';
        goLink.textContent = `${item.action_label || 'View'} →`;
        actions.appendChild(goLink);

        // Inline 1-click +10 Restock directly inside low-stock notification!
        if (item.restock_url) {
          const restockForm = document.createElement('form');
          restockForm.method = 'POST';
          restockForm.action = item.restock_url;
          restockForm.style.margin = '0';

          const csrf = document.createElement('input');
          csrf.type = 'hidden';
          csrf.name = 'csrfmiddlewaretoken';
          csrf.value = getCsrfToken();

          const delta = document.createElement('input');
          delta.type = 'hidden';
          delta.name = 'delta';
          delta.value = '10';

          const nextIn = document.createElement('input');
          nextIn.type = 'hidden';
          nextIn.name = 'next';
          nextIn.value = window.location.pathname + window.location.search;

          const rBtn = document.createElement('button');
          rBtn.type = 'submit';
          rBtn.className = 'dk-inline-pill-btn';
          rBtn.textContent = '+10 Restock';

          restockForm.append(csrf, delta, nextIn, rBtn);
          actions.appendChild(restockForm);
        }

        if (!item.is_read && item.mark_read_url) {
          const markBtn = document.createElement('button');
          markBtn.type = 'button';
          markBtn.className = 'dk-notif-text-btn';
          markBtn.textContent = 'Mark read';
          markBtn.addEventListener('click', () => postNotifAction(item.mark_read_url));
          actions.appendChild(markBtn);
        }

        body.append(top, msg, actions);
        row.append(dot, body);
        listEl.appendChild(row);
      });
    }

    async function fetchNotifications() {
      try {
        const res = await fetch(pollUrl, { headers: { Accept: 'application/json' } });
        if (!res.ok) return;
        const data = await res.json();
        if (data.status === 'ok') {
          state = data;
          renderList();
        }
      } catch {
        // Silent background poll
      }
    }

    async function postNotifAction(url) {
      try {
        const body = new FormData();
        body.append('csrfmiddlewaretoken', getCsrfToken());
        const res = await fetch(url, {
          method: 'POST',
          headers: { 'X-Requested-With': 'XMLHttpRequest', Accept: 'application/json' },
          body,
        });
        if (!res.ok) return;
        const data = await res.json();
        if (data.status === 'ok') {
          state = data;
          renderList();
        }
      } catch {
        // Ignore network hiccup
      }
    }

    function setOpen(open) {
      panel.hidden = !open;
      bellBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
      if (open) fetchNotifications();
    }

    bellBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      setOpen(panel.hidden);
    });

    document.addEventListener('click', (e) => {
      if (!panel.hidden && !wrap.contains(e.target)) {
        setOpen(false);
      }
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !panel.hidden) {
        setOpen(false);
        bellBtn.focus();
      }
    });

    wrap.querySelectorAll('[data-notif-tab]').forEach((tab) => {
      tab.addEventListener('click', () => {
        activeTab = tab.dataset.notifTab || 'all';
        wrap.querySelectorAll('[data-notif-tab]').forEach((t) => {
          const active = t === tab;
          t.classList.toggle('is-active', active);
          t.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        renderList();
      });
    });

    if (readAllBtn) {
      readAllBtn.addEventListener('click', () => postNotifAction(readAllUrl));
    }
    if (clearReadBtn) {
      clearReadBtn.addEventListener('click', () => postNotifAction(clearReadUrl));
    }

    renderList();
    // Auto-poll live operational notifications every 30s
    window.setInterval(() => {
      if (!document.hidden) fetchNotifications();
    }, 30000);
  }

  /* ---------- Global ⌘K Admin Quick Search Palette ---------- */
  function initAdminQuickSearch() {
    const trigger = document.getElementById('dkAdminSearchTrigger');
    const dialog = document.getElementById('dkAdminSearchDialog');
    const input = document.getElementById('dkAdminSearchInput');
    const resultsEl = document.getElementById('dkAdminSearchResults');
    const closeBtn = document.getElementById('dkAdminSearchClose');
    if (!trigger || !dialog || !input || !resultsEl) return;

    const searchUrl = trigger.dataset.searchUrl || '/admin-panel/api/search/';
    let timer = null;

    function renderResults(items) {
      resultsEl.replaceChildren();
      if (!items || !items.length) {
        const empty = document.createElement('div');
        empty.className = 'dk-notif-empty';
        empty.textContent = 'No matching orders, products, customers, or commands.';
        resultsEl.appendChild(empty);
        return;
      }

      let lastGroup = '';
      items.forEach((item) => {
        if (item.group && item.group !== lastGroup) {
          lastGroup = item.group;
          const groupHd = document.createElement('div');
          groupHd.className = 'dk-search-group-label';
          groupHd.textContent = lastGroup;
          resultsEl.appendChild(groupHd);
        }
        const a = document.createElement('a');
        a.href = item.url;
        a.className = 'dk-search-result-row';

        const title = document.createElement('span');
        title.className = 'dk-search-result-title';
        title.textContent = item.title;

        const meta = document.createElement('span');
        meta.className = 'dk-search-result-meta';
        meta.textContent = item.meta || '';

        a.append(title, meta);
        resultsEl.appendChild(a);
      });
    }

    async function runSearch(query) {
      try {
        const res = await fetch(`${searchUrl}?q=${encodeURIComponent(query)}`, {
          headers: { Accept: 'application/json' },
        });
        if (!res.ok) return;
        const data = await res.json();
        if (data.status === 'ok') renderResults(data.results);
      } catch {
        // Silent
      }
    }

    function openPalette() {
      if (!dialog.open) dialog.showModal();
      input.value = '';
      input.focus();
      runSearch('');
    }

    trigger.addEventListener('click', openPalette);
    if (closeBtn) closeBtn.addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', (e) => {
      if (e.target === dialog) dialog.close();
    });

    input.addEventListener('input', () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => runSearch(input.value.trim()), 160);
    });

    document.addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        if (dialog.open) dialog.close();
        else openPalette();
      }
    });
  }

  /* ---------- Bulk Order Selection Bar ---------- */
  function initBulkOrderSelection() {
    const selectAll = document.getElementById('dkOrdersSelectAll');
    const bulkForm = document.getElementById('dkBulkOrderForm');
    const countEl = document.getElementById('dkBulkOrderCount');
    const checkboxes = Array.from(document.querySelectorAll('[data-order-checkbox]'));
    if (!bulkForm || !checkboxes.length) return;

    function sync() {
      const checkedCount = checkboxes.filter((cb) => cb.checked).length;
      bulkForm.hidden = checkedCount === 0;
      if (countEl) {
        countEl.textContent = `${checkedCount} order${checkedCount === 1 ? '' : 's'} selected`;
      }
      if (selectAll) {
        selectAll.checked = checkedCount > 0 && checkedCount === checkboxes.length;
        selectAll.indeterminate = checkedCount > 0 && checkedCount < checkboxes.length;
      }
    }

    if (selectAll) {
      selectAll.addEventListener('change', () => {
        checkboxes.forEach((cb) => {
          cb.checked = selectAll.checked;
        });
        sync();
      });
    }
    checkboxes.forEach((cb) => cb.addEventListener('change', sync));
  }

  /* ---------- Native Confirmation Dialog for Order Cancel & Deletes ---------- */
  function initConfirmDialog() {
    const dialog = document.getElementById('dkAdminConfirmDialog');
    const titleEl = document.getElementById('dkConfirmTitle');
    const bodyEl = document.getElementById('dkConfirmMessage');
    const proceedBtn = document.getElementById('dkConfirmProceed');
    const cancelBtn = document.getElementById('dkConfirmCancel');

    if (!dialog || !titleEl || !bodyEl || !proceedBtn || !cancelBtn) return;

    let pendingAction = null;
    let revertAction = null;

    function askConfirm({ title, message, confirmLabel, onConfirm, onCancel }) {
      titleEl.textContent = title;
      bodyEl.textContent = message;
      proceedBtn.textContent = confirmLabel || 'Confirm';
      pendingAction = onConfirm;
      revertAction = onCancel || null;
      dialog.showModal();
    }

    proceedBtn.addEventListener('click', () => {
      const fn = pendingAction;
      pendingAction = null;
      revertAction = null;
      dialog.close();
      if (fn) fn();
    });

    cancelBtn.addEventListener('click', () => {
      const fn = revertAction;
      pendingAction = null;
      revertAction = null;
      dialog.close();
      if (fn) fn();
    });

    dialog.addEventListener('cancel', () => {
      const fn = revertAction;
      pendingAction = null;
      revertAction = null;
      if (fn) fn();
    });

    document.querySelectorAll('[data-order-status-select]').forEach((select) => {
      select.addEventListener('change', () => {
        const previous = select.dataset.current;
        if (select.value === 'Cancelled' && previous !== 'Cancelled') {
          askConfirm({
            title: 'Cancel order',
            message: 'Cancelling this order will automatically restore product stock.',
            confirmLabel: 'Cancel order',
            onConfirm: () => select.form.submit(),
            onCancel: () => {
              select.value = previous;
            },
          });
        } else {
          select.form.submit();
        }
      });
    });

    document.querySelectorAll('form[data-confirm-message]').forEach((form) => {
      form.addEventListener('submit', (e) => {
        e.preventDefault();
        askConfirm({
          title: form.dataset.confirmTitle || 'Confirm action',
          message: form.dataset.confirmMessage,
          confirmLabel: form.dataset.confirmLabel || 'Confirm',
          onConfirm: () => form.submit(),
        });
      });
    });
  }

  /* ---------- Multi-Image Drag-and-Drop Uploader with Live Previews ---------- */
  function initMultiImageUploader() {
    const dropzone = document.getElementById('dkGalleryDropzone');
    const fileInput = document.getElementById('dkGalleryFileInput');
    const previewGrid = document.getElementById('dkGalleryPreviewGrid');
    if (!dropzone || !fileInput || !previewGrid) return;

    let pendingFiles = [];

    function syncInputFiles() {
      if (typeof DataTransfer === 'undefined') return;
      const dt = new DataTransfer();
      pendingFiles.forEach((file) => dt.items.add(file));
      fileInput.files = dt.files;
    }

    function renderPreviews() {
      previewGrid.replaceChildren();
      pendingFiles.forEach((file, index) => {
        const tile = document.createElement('div');
        tile.className = 'dk-media-tile';

        const img = document.createElement('img');
        img.alt = file.name;
        const objectUrl = URL.createObjectURL(file);
        img.src = objectUrl;
        img.addEventListener('load', () => URL.revokeObjectURL(objectUrl));

        const tag = document.createElement('span');
        tag.className = 'dk-media-tag';
        tag.textContent = 'Queued';

        const removeBtn = document.createElement('button');
        removeBtn.type = 'button';
        removeBtn.className = 'dk-media-delete';
        removeBtn.setAttribute('aria-label', `Remove queued image ${file.name}`);
        removeBtn.textContent = '×';
        removeBtn.addEventListener('click', () => {
          pendingFiles.splice(index, 1);
          syncInputFiles();
          renderPreviews();
        });

        tile.append(img, tag, removeBtn);
        previewGrid.appendChild(tile);
      });
    }

    function appendFiles(fileList) {
      Array.from(fileList || []).forEach((file) => {
        if (file.type && file.type.startsWith('image/')) {
          pendingFiles.push(file);
        }
      });
      syncInputFiles();
      renderPreviews();
    }

    dropzone.addEventListener('click', () => fileInput.click());
    dropzone.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        fileInput.click();
      }
    });

    fileInput.addEventListener('change', () => appendFiles(fileInput.files));

    ['dragenter', 'dragover'].forEach((evt) => {
      dropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        dropzone.classList.add('is-dragover');
      });
    });

    ['dragleave', 'drop'].forEach((evt) => {
      dropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        dropzone.classList.remove('is-dragover');
      });
    });

    dropzone.addEventListener('drop', (e) => {
      if (e.dataTransfer && e.dataTransfer.files) {
        appendFiles(e.dataTransfer.files);
      }
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    initAnalyticsCharts();
    initNotificationCenter();
    initAdminQuickSearch();
    initBulkOrderSelection();
    initConfirmDialog();
    initMultiImageUploader();

    document.querySelectorAll('[data-dismiss-alert]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const alert = btn.closest('.dk-alert');
        if (alert) alert.remove();
      });
    });
  });
})();
