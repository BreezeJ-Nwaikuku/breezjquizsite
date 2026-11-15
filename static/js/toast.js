/**
 * Toast component — small floating notifications at bottom-right.
 *
 * Public API:
 *   window.showToast({
 *     title:    "Quiz published",         // required
 *     message:  "Backend Quiz is live.",  // optional
 *     url:      "/quizzes/<uuid>/",       // optional — makes toast clickable
 *     timeout:  5000,                     // optional, ms, default 5000
 *   })
 *
 * Toast container is created lazily on first call.
 */

(function () {
  'use strict';

  function ensureContainer() {
    let c = document.querySelector('.toast-container');
    if (!c) {
      c = document.createElement('div');
      c.className = 'toast-container';
      c.setAttribute('role', 'status');
      c.setAttribute('aria-live', 'polite');
      c.setAttribute('aria-atomic', 'false');
      document.body.appendChild(c);
    }
    return c;
  }

  function showToast(options) {
    const opts = options || {};
    const title = String(opts.title || 'Notification');
    const message = String(opts.message || '');
    const url = opts.url ? String(opts.url) : null;
    const timeout = Number.isFinite(opts.timeout) ? opts.timeout : 5000;

    const container = ensureContainer();
    const toast = document.createElement('div');
    toast.className = 'toast';
    if (url) toast.classList.add('toast--clickable');

    // Build DOM with textContent (no innerHTML → no XSS risk)
    const icon = document.createElement('div');
    icon.className = 'toast__icon';
    icon.setAttribute('aria-hidden', 'true');
    icon.innerHTML = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>';
    // The SVG above is a static string we control. User content goes below via textContent.

    const body = document.createElement('div');
    body.className = 'toast__body';

    const titleEl = document.createElement('p');
    titleEl.className = 'toast__title';
    titleEl.textContent = title;

    const messageEl = document.createElement('p');
    messageEl.className = 'toast__message';
    messageEl.textContent = message;

    body.appendChild(titleEl);
    if (message) body.appendChild(messageEl);

    const closeBtn = document.createElement('button');
    closeBtn.className = 'toast__close';
    closeBtn.type = 'button';
    closeBtn.setAttribute('aria-label', 'Dismiss notification');
    closeBtn.textContent = '×';

    toast.appendChild(icon);
    toast.appendChild(body);
    toast.appendChild(closeBtn);

    function dismiss() {
      if (!toast.parentNode) return;
      toast.classList.add('toast--out');
      setTimeout(function () {
        if (toast.parentNode) toast.parentNode.removeChild(toast);
      }, 320);
    }

    closeBtn.addEventListener('click', function (e) {
      e.stopPropagation();
      dismiss();
    });

    if (url) {
      toast.addEventListener('click', function () {
        window.location.href = url;
      });
    }

    container.appendChild(toast);
    if (timeout > 0) setTimeout(dismiss, timeout);

    return toast;
  }

  // Expose globally
  window.showToast = showToast;
})();