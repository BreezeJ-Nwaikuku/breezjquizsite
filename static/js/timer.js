(function () {
  const el = document.getElementById('timer');
  const form = document.getElementById('answer-form');
  if (!el || !form) return;

  const deadlineStr = el.dataset.deadline;
  if (!deadlineStr) return;

  // Convert the server's ISO timestamp to a JS Date object
  const deadline = new Date(deadlineStr).getTime();
  let submitted = false;

  function render() {
    const now = new Date().getTime();
    let remaining = Math.floor((deadline - now) / 1000);
    
    // Safety check: never show negative numbers
    if (remaining < 0) remaining = 0;

    el.innerHTML = 'Time left: <strong>' + remaining + 's</strong>';
    
    if (remaining <= 10) {
      el.classList.add('warn');
    } else {
      el.classList.remove('warn');
    }

    // If time is up and we haven't submitted yet
    if (remaining <= 0 && !submitted) {
      submitted = true;
      clearInterval(handle);
      
      // Auto-submit whatever is currently selected on the page
      form.submit();
    }
  }

  // Render immediately, then update every 1 second
  render();
  const handle = setInterval(render, 1000);

  // Also submit when the form is manually submitted, to stop the timer
  form.addEventListener('submit', () => {
    submitted = true;
  });
})();