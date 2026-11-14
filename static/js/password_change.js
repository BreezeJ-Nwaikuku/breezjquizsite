(function () {
  const form = document.querySelector('[data-password-form]');
  if (!form) return;

  const newPasswordInput = form.querySelector('input[name="new_password1"]');
  const confirmInput     = form.querySelector('input[name="new_password2"]');
  const strengthWrap     = form.querySelector('[data-strength]');
  const strengthBar      = form.querySelector('[data-strength-bar]');
  const strengthLabel    = form.querySelector('[data-strength-label]');
  const submitBtn        = form.querySelector('.pw-submit');

  // --- Show/hide toggle for every password field ---
  form.querySelectorAll('[data-toggle-visibility]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const wrap = btn.closest('.pw-input-wrap');
      const input = wrap ? wrap.querySelector('input') : null;
      if (!input) return;
      const isPassword = input.type === 'password';
      input.type = isPassword ? 'text' : 'password';
      btn.setAttribute('aria-pressed', String(isPassword));
      btn.setAttribute('aria-label', isPassword ? 'Hide password' : 'Show password');
    });
  });

  // --- Live strength meter ---
  if (newPasswordInput && strengthWrap && strengthBar && strengthLabel) {
    const checks = (v) => ({
      length:    v.length >= 10,
      lower:     /[a-z]/.test(v),
      upper:     /[A-Z]/.test(v),
      digit:     /\d/.test(v),
      symbol:    /[^A-Za-z0-9]/.test(v),
    });

    const compute = (v) => {
      if (!v) return 0;
      const c = checks(v);
      // simple score: 0..4
      let score = 0;
      if (c.length) score++;
      const kinds = [c.lower, c.upper, c.digit, c.symbol].filter(Boolean).length;
      if (kinds >= 2) score++;
      if (kinds >= 3) score++;
      if (kinds >= 4) score++;
      return Math.min(score, 4);
    };

    const labels = ['', 'Weak', 'Fair', 'Strong', 'Excellent'];
    const widths = ['0%', '25%', '50%', '75%', '100%'];

    const update = () => {
      const v = newPasswordInput.value || '';
      if (!v) { strengthWrap.hidden = true; return; }
      strengthWrap.hidden = false;
      const score = compute(v);
      strengthWrap.setAttribute('data-score', String(score));
      strengthBar.style.width = widths[score];
      strengthLabel.textContent = labels[score] || '';
    };

    newPasswordInput.addEventListener('input', update);
    update();
  }

  // --- Confirm mismatch live warning ---
  if (newPasswordInput && confirmInput) {
    const warnMismatch = () => {
      const match = newPasswordInput.value && confirmInput.value
                  && newPasswordInput.value === confirmInput.value;
      if (match) {
        confirmInput.classList.remove('invalid');
      } else if (confirmInput.value) {
        confirmInput.classList.add('invalid');
      } else {
        confirmInput.classList.remove('invalid');
      }
    };
    newPasswordInput.addEventListener('input', warnMismatch);
    confirmInput.addEventListener('input', warnMismatch);
  }

  // --- Spinner on submit ---
  if (submitBtn) {
    form.addEventListener('submit', () => {
      submitBtn.classList.add('loading');
      submitBtn.disabled = true;
    });
  }
})();