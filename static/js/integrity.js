(function () {
  const cfg = window.INTEGRITY;
  if (!cfg || !cfg.url || !cfg.csrf) return;

  // Detect if the user is on a mobile/touch device
  const isTouchDevice = ('ontouchstart' in window) || (navigator.maxTouchPoints > 0);

  let lastTabSwitch = 0;
  let submitted = false;
  const COOLDOWN_MS = 2000;   
  const policy = cfg.policy || {};

  function report(type, detail) {
    if (submitted) return;
    const body = new URLSearchParams();
    body.append("csrfmiddlewaretoken", cfg.csrf);
    body.append("type", type);
    if (detail) body.append("detail", detail);
    
    fetch(cfg.url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: body.toString(),
    })
    .then((r) => r.json())
    .then((data) => {
      if (data && data.auto_submitted && data.redirect) {
        submitted = true;
        window.location.href = data.redirect;
      }
    })
    .catch(() => {});
  }

  // --- Fullscreen enforcement ---
  if (policy.require_fullscreen && !isTouchDevice) {
    const reqFs = document.documentElement.requestFullscreen
      ? () => document.documentElement.requestFullscreen().catch(() => {})
      : null;
    if (reqFs) {
      document.body.addEventListener("click", function once() {
        reqFs();
        document.body.removeEventListener("click", once);
      }, { once: true });
    }
    document.addEventListener("fullscreenchange", () => {
      if (!document.fullscreenElement) report("fullscreen_exit");
    });
  }

  // --- Tab switch / window blur (Applies to ALL devices) ---
  if (policy.warn_on_tab_switch) {
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") {
        const now = Date.now();
        if (now - lastTabSwitch > COOLDOWN_MS) {
          lastTabSwitch = now;
          report("tab_switch", "visibilitychange");
        }
      }
    });
    
    window.addEventListener("blur", () => {
      const now = Date.now();
      if (now - lastTabSwitch > COOLDOWN_MS) {
        lastTabSwitch = now;
        report("window_blur", "blur");
      }
    });
  }

  // --- Copy / paste & Right click (ONLY for Desktop) ---
  if (!isTouchDevice) {
    if (policy.block_copy_paste) {
      document.addEventListener("copy", (e) => {
        e.preventDefault();
        report("copy");
      });
      document.addEventListener("paste", (e) => {
        e.preventDefault();
        report("paste");
      });
    }

    if (policy.block_right_click) {
      document.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        report("context_menu");
      });
    }
  }
  
  // --- Warn on unload ---
  window.addEventListener("beforeunload", (e) => {
    if (!submitted) {
      e.preventDefault();
      e.returnValue = "";
    }
  });
})();