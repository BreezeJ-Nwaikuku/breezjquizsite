(function () {
  const cfg = window.INTEGRITY;
  if (!cfg || !cfg.url || !cfg.csrf) return;

  let lastTabSwitch = 0;
  let submitted = false;
  const COOLDOWN_MS = 2000;   // avoid duplicate rapid-fire events (e.g. blur+visibilitychange)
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
      .catch(() => { /* network blip — ignore */ });
  }

  // --- Fullscreen enforcement ---
  if (policy.require_fullscreen) {
    const reqFs = document.documentElement.requestFullscreen
      ? () => document.documentElement.requestFullscreen().catch(() => {})
      : null;
    if (reqFs) {
      // Best effort: try on first user interaction
      document.body.addEventListener("click", function once() {
        reqFs();
        document.body.removeEventListener("click", once);
      }, { once: true });
    }
    document.addEventListener("fullscreenchange", () => {
      if (!document.fullscreenElement) report("fullscreen_exit");
    });
  }

  // --- Tab switch / window blur ---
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

  // --- Copy / paste ---
  if (policy.block_copy_paste) {
    document.addEventListener("copy", (e) => {
      e.preventDefault();
      report("copy");
    });
    document.addEventListener("paste", (e) => {
      e.preventDefault();
      report("paste");
    });
    document.addEventListener("cut", (e) => {
      e.preventDefault();
      report("copy", "cut");
    });
  }

  // --- Right click ---
  if (policy.block_right_click) {
    document.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      report("context_menu");
    });
  }

  // --- Warn on unload (best effort) ---
  window.addEventListener("beforeunload", (e) => {
    if (!submitted) {
      e.preventDefault();
      e.returnValue = "";
    }
  });
})();