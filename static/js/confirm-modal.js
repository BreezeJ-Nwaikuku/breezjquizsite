/**
 * Confirmation modal — replaces browser confirm() with a styled <dialog>.
 *
 * Usage in any template:
 *   <form method="post" data-confirm="Are you sure?" data-confirm-detail="Optional subtitle" data-confirm-danger>
 *
 * - data-confirm        → title of the modal
 * - data-confirm-detail → subtitle (optional)
 * - data-confirm-danger → makes the confirm button red (for destructive actions)
 */

(function () {
  const modal = document.getElementById('confirm-modal');
  if (!modal) return;

  const titleEl  = modal.querySelector('#confirm-title');
  const detailEl = modal.querySelector('#confirm-detail');
  const okBtn    = modal.querySelector('[data-confirm-ok]');
  const cancelBtn = modal.querySelector('[data-confirm-cancel]');

  let pendingForm = null;

  function open(form) {
    pendingForm = form;
    const title   = form.dataset.confirm || 'Are you sure?';
    const detail  = form.dataset.confirmDetail || '';
    const isDanger = form.hasAttribute('data-confirm-danger');

    titleEl.textContent = title;
    detailEl.textContent = detail;
    detailEl.style.display = detail ? '' : 'none';

    okBtn.classList.toggle('danger', isDanger);
    okBtn.classList.toggle('primary', !isDanger);
    okBtn.textContent = form.dataset.confirmOk || 'Confirm';

    // Focus Cancel by default (safer — Enter won't confirm accidentally)
    modal.showModal();
    requestAnimationFrame(() => cancelBtn.focus());
  }

  function close() {
    pendingForm = null;
    modal.close();
  }

  function confirm() {
    if (!pendingForm) return;
    const form = pendingForm;
    pendingForm = null;
    modal.close();
    // Submit the form natively, bypassing the confirm handler
    form.submit();
  }

  // Cancel via button, Escape, or click outside the dialog
  cancelBtn.addEventListener('click', close);
  modal.addEventListener('cancel', (e) => { e.preventDefault(); close(); });
  modal.addEventListener('click', (e) => {
    // Click on the backdrop (target === modal, not modal__inner)
    if (e.target === modal) close();
  });
  okBtn.addEventListener('click', confirm);

  // Enter on the OK button confirms
  okBtn.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { e.preventDefault(); confirm(); }
  });

  // Intercept all forms with data-confirm
  document.addEventListener('submit', (e) => {
    const form = e.target.closest('form[data-confirm]');
    if (!form) return;
    e.preventDefault();
    open(form);
  });
})();