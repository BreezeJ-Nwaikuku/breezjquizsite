(function () {
  "use strict";
  const root = document.getElementById("quiz-root");
  if (!root) return;

  const answerUrl = root.dataset.answerUrl;
  const timeoutUrl = root.dataset.timeoutUrl;
  const questionId = root.dataset.questionId;
  const ms = parseInt(root.dataset.msRemaining, 10) || 0;
  const deadline = Date.now() + ms;

  const timerEl = document.getElementById("timer");
  const timerValueEl = document.getElementById("timer-value");
  const form = document.getElementById("answer-form");
  const submitBtn = document.getElementById("submit-btn");

  let finished = false;
  let submitting = false;

  function getCsrf() {
    const el = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return el ? el.value : "";
  }

  function formatTime(msLeft) {
    const s = Math.max(0, Math.ceil(msLeft / 1000));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return (m > 0 ? m + ":" + String(r).padStart(2, "0") : r + "s");
  }

  function tick() {
    if (finished) return;
    const left = deadline - Date.now();
    timerValueEl.textContent = formatTime(left);
    if (left <= 10000) timerEl.classList.add("warning");
    if (left <= 0) {
      handleTimeout();
    }
  }

  async function postForm(url, data) {
    const body = new URLSearchParams(data);
    const res = await fetch(url, {
      method: "POST",
      headers: {
        "X-CSRFToken": getCsrf(),
        "Content-Type": "application/x-www-form-urlencoded",
      },
      body: body.toString(),
      credentials: "same-origin",
    });
    let json = null;
    try { json = await res.json(); } catch (_) { /* ignore */ }
    return { ok: res.ok, status: res.status, json };
  }

  function navigate(json) {
    if (json && json.redirect) {
      window.location.assign(json.redirect);
    } else {
      window.location.reload();
    }
  }

  async function handleTimeout() {
    if (finished || submitting) return;
    finished = true;
    if (timerEl) timerEl.classList.remove("warning");
    timerValueEl.textContent = "0s";
    try {
      const r = await postForm(timeoutUrl, {});
      if (r.json) navigate(r.json);
      else window.location.reload();
    } catch (_) {
      window.location.reload();
    }
  }

  form.addEventListener("submit", async function (e) {
    e.preventDefault();
    if (submitting || finished) return;
    submitting = true;
    submitBtn.disabled = true;
    const chosen = form.querySelector('input[name="choice_id"]:checked');
    const payload = { question_id: questionId };
    if (chosen) payload.choice_id = chosen.value;

    try {
      const r = await postForm(answerUrl, payload);
      if (r.json && r.json.finished) { finished = true; navigate(r.json); return; }
      if (r.ok && r.json) { finished = true; navigate(r.json); return; }
      // If server thinks it's expired, ask for next
      const t = await postForm(timeoutUrl, {});
      if (t.json) navigate(t.json);
      else window.location.reload();
    } catch (_) {
      submitting = false;
      submitBtn.disabled = false;
      alert("Network problem. Your answer may not have been saved. Please retry.");
    }
  });

  // Keyboard: Enter submits; Esc doesn't (avoid accidental).
  document.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && document.activeElement && document.activeElement.type === "radio") {
      e.preventDefault();
      form.requestSubmit();
    }
  });

  // Warn on unload mid-question (doesn't pause server timer).
  window.addEventListener("beforeunload", function (e) {
    if (!finished) {
      e.preventDefault();
      e.returnValue = "";
    }
  });

  setInterval(tick, 250);
  tick();
})();