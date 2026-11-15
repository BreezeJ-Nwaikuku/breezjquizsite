(function () {
  const badge = document.getElementById('notif-badge');
  const dropdown = document.getElementById('notif-dropdown');
  const items = document.getElementById('notif-items');
  if (!badge || !dropdown || !items) return;

  let isOpen = false;
  let loaded = false;

  // Item 18: track which notification IDs have already been toasted
  const seenToastIds = new Set();

  async function updateCount() {
    try {
      const r = await fetch('/notifications/unread-count/');
      if (!r.ok) return;
      const data = await r.json();

      // Badge update
      if (data.count > 0) {
        badge.textContent = data.count > 99 ? '99+' : data.count;
        badge.style.display = '';
      } else {
        badge.style.display = 'none';
      }

      // Item 18: display toasts for new notifications
      if (Array.isArray(data.new_notifications) && typeof window.showToast === 'function') {
        for (const n of data.new_notifications) {
          if (seenToastIds.has(n.id)) continue;
          seenToastIds.add(n.id);
          window.showToast({
            title: n.verb || 'New notification',
            message: '',
            url: n.url || null,
            timeout: 5000,
          });
        }
      }
    } catch (e) {
      // Silent — network blips shouldn't break the nav
    }
  }

  async function loadItems() {
    // 1. Show skeletons while loading
    items.innerHTML = `
      <div style="padding: 0.75rem 1rem;">
        <div class="skeleton skeleton--line" style="width:80%;"></div>
        <div class="skeleton skeleton--line skeleton--line-short" style="width:40%; margin-top:0.35rem;"></div>
      </div>
      <div style="padding: 0.75rem 1rem;">
        <div class="skeleton skeleton--line" style="width:80%;"></div>
        <div class="skeleton skeleton--line skeleton--line-short" style="width:40%; margin-top:0.35rem;"></div>
      </div>
      <div style="padding: 0.75rem 1rem;">
        <div class="skeleton skeleton--line" style="width:80%;"></div>
        <div class="skeleton skeleton--line skeleton--line-short" style="width:40%; margin-top:0.35rem;"></div>
      </div>
    `;

    try {
      // 2. Fetch the actual list
      const r = await fetch('/notifications/unread-list/');
      if (!r.ok) {
        items.innerHTML = '<p class="muted" style="padding:1rem; text-align:center;">Failed to load</p>';
        return;
      }
      const data = await r.json();

      // 3. Replace skeletons with real data (or empty state)
      if (!data.notifications || !data.notifications.length) {
        items.innerHTML = '<p class="muted" style="padding:1rem; text-align:center; font-size:0.85rem;">No notifications</p>';
        return;
      }

      items.innerHTML = data.notifications.map(n => `
        <a href="/notifications/${n.id}/go/"
           style="display:block; padding:0.75rem 1rem; text-decoration:none; color:inherit; border-bottom:1px solid #f1f5f9; ${n.is_read ? '' : 'background:#f8fafc;'}">
          <div style="font-size:0.85rem; ${n.is_read ? 'color:#64748b;' : 'font-weight:600;'}">${escapeHtml(n.verb)}</div>
          <div style="font-size:0.7rem; color:#94a3b8; margin-top:0.2rem;">${n.created_at_display}</div>
        </a>
      `).join('');
    } catch (e) {
      items.innerHTML = '<p class="muted" style="padding:1rem; text-align:center;">Failed to load</p>';
    }
  }

  function escapeHtml(s) {
    const d = document.createElement('div');
    d.textContent = s;
    return d.innerHTML;
  }

  window.toggleNotif = function () {
    isOpen = !isOpen;
    dropdown.style.display = isOpen ? '' : 'none';
    if (isOpen && !loaded) {
      loadItems();
      loaded = true;
    }
    if (isOpen && loaded) {
      // Refresh on subsequent opens to catch new notifications
      loadItems();
    }
  };

  // Close on outside click
  document.addEventListener('click', (e) => {
    if (isOpen && !e.target.closest('.notif-bell-wrap')) {
      isOpen = false;
      dropdown.style.display = 'none';
    }
  });

  // Poll every 60 seconds
  updateCount();
  setInterval(updateCount, 60000);
})();