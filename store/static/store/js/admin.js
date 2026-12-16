/* ==========================================================================
   DESI KART ADMIN STUDIO SCRIPTS
   Revenue chart, native confirmation dialogs, multi-image drag-and-drop uploader
   ========================================================================== */

(function () {
  'use strict';

  /* ---------- Single-Accent Revenue Chart ---------- */
  function initRevenueChart() {
    const canvas = document.getElementById('dkAdminRevenueChart');
    const dataNode = document.getElementById('revenue-dataset-json');
    if (!canvas || !dataNode || typeof window.Chart === 'undefined') return;

    let dataset = [];
    try {
      dataset = JSON.parse(dataNode.textContent) || [];
    } catch {
      return;
    }

    new window.Chart(canvas.getContext('2d'), {
      type: 'line',
      data: {
        labels: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
        datasets: [
          {
            label: 'Revenue (₹)',
            data: dataset,
            borderColor: '#135bc6',
            backgroundColor: 'rgba(19, 91, 198, 0.10)',
            borderWidth: 2.5,
            tension: 0.32,
            fill: true,
            pointRadius: 4,
            pointHoverRadius: 6,
            pointBackgroundColor: '#f5b700',
            pointBorderColor: '#141414',
            pointBorderWidth: 1.5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: '#171717',
            padding: 10,
            displayColors: false,
            callbacks: {
              label(ctx) {
                return `₹${Number(ctx.parsed.y || 0).toLocaleString('en-IN')}`;
              },
            },
          },
        },
        scales: {
          y: {
            beginAtZero: true,
            grid: { color: 'rgba(23, 23, 23, 0.06)' },
            border: { display: false },
            ticks: {
              color: '#737373',
              font: { family: 'JetBrains Mono, monospace', size: 11 },
              callback(value) {
                return `₹${value}`;
              },
            },
          },
          x: {
            grid: { display: false },
            border: { display: false },
            ticks: {
              color: '#737373',
              font: { family: 'JetBrains Mono, monospace', size: 11 },
            },
          },
        },
      },
    });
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

    // Order status dropdowns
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

    // Destructive POST forms (product delete / gallery image delete)
    document.querySelectorAll('form[data-confirm-message]').forEach((form) => {
      form.addEventListener('submit', (e) => {
        e.preventDefault();
        askConfirm({
          title: form.dataset.confirmTitle || 'Confirm action',
          message: form.dataset.confirmMessage,
          confirmLabel: form.dataset.confirmLabel || 'Delete',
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

    fileInput.addEventListener('change', () => {
      appendFiles(fileInput.files);
    });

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
    initRevenueChart();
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
