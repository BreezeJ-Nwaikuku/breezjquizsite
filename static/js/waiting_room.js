(function () {
  const cfg = window.WAITING_ROOM;
  if (!cfg || !cfg.statusUrl) return;

  const list   = document.getElementById('waiting-list');
  const count  = document.getElementById('waiting-count');
  const empty  = document.getElementById('waiting-empty');
  const banner = document.getElementById('waiting-banner');
  let redirected = false;

  async function poll() {
    try {
      const res = await fetch(cfg.statusUrl, { headers: { 'Accept': 'application/json' } });
      if (!res.ok) return;
      const data = await res.json();

      count.textContent = data.count;
      list.innerHTML = '';
      for (const reg of data.reg_numbers) {
        const li = document.createElement('li');

        let h = 0;
        for (let i = 0; i < reg.length; i++) {
          h = (h * 31 + reg.charCodeAt(i)) >>> 0;
        }
        li.style.setProperty('--hue', h % 360);

        // Left accent strip (visual identity)
        const strip = document.createElement('span');
        strip.className = 'reg-strip';
        li.appendChild(strip);

        // Reg number in the middle
        const num = document.createElement('span');
        num.className = 'reg-number';
        num.textContent = reg;
        li.appendChild(num);

        // Small circular avatar on the right
        const avatar = document.createElement('span');
        avatar.className = 'reg-avatar';
        avatar.textContent = reg.charAt(0).toUpperCase();
        li.appendChild(avatar);

        list.appendChild(li);
      }
      empty.hidden = data.count > 0;

      if (data.started && !redirected) {
        redirected = true;
        if (banner) {
          banner.textContent = 'Quiz started — students are being released.';
          banner.classList.add('ok');
        }
        // Only students auto-redirect. Admin/teacher stays and watches.
        if (!cfg.adminView && data.take_url) {
          window.location.href = data.take_url;
        }
      }
    } catch (e) { /* network blip — retry next interval */ }
  }

  window.addEventListener('pagehide', () => {
    if (!cfg.leaveUrl) return;
    const body = new URLSearchParams();
    body.append('csrfmiddlewaretoken', cfg.csrf);
    navigator.sendBeacon(cfg.leaveUrl, body);
  });

  poll();
  setInterval(poll, 2500);
})();