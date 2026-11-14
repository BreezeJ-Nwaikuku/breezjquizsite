(function () {
  const el = document.getElementById('timer');
  const form = document.getElementById('answer-form');
  if (!el || !form) return;

  let remaining = parseInt(el.dataset.remaining, 10);
  if (!Number.isFinite(remaining)) return;

  function render(s) {
    el.innerHTML = 'Time left: <strong>' + s + 's</strong>';
    if (s <= 10) el.classList.add('warn'); else el.classList.remove('warn');
  }
  function tick() {
    remaining -= 1;
    if (remaining < 0) remaining = 0;
    render(remaining);
    if (remaining <= 0) {
      clearInterval(h);
      // Auto-submit whatever is checked (or nothing). Server enforces deadline.
      form.submit();
    }
  }
  render(remaining);
  const h = setInterval(tick, 1000);
})();