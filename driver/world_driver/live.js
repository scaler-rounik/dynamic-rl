/* World Driver live updates. Injected by the local proxy; adds no visible UI.
 * Polls /__wd/version every 2 s. When the world changes:
 *  - mode "focus":  fire online + focus + visibilitychange, so SWR / React Query re-fetch what is on screen;
 *  - mode "reload": reload the page, but only when the person has been idle >= 5 s, nothing typed is unsent,
 *                   and no dialog is open; the scroll position is restored after the reload.
 */
(function () {
  if (window.__wdLive) return;
  window.__wdLive = true;
  var POLL_MS = 2000, IDLE_MS = 5000, SCROLL_KEY = "__wd_scroll:" + location.pathname + location.search;
  var last = null, pending = false, lastInput = Date.now();

  try {
    var saved = sessionStorage.getItem(SCROLL_KEY);
    if (saved) {
      sessionStorage.removeItem(SCROLL_KEY);
      var pos = JSON.parse(saved);
      var restore = function () { window.scrollTo(pos[0], pos[1]); };
      window.addEventListener("load", function () { restore(); setTimeout(restore, 300); });
    }
  } catch (e) { /* storage blocked: reload still works, scroll just resets */ }

  ["keydown", "mousedown", "touchstart", "wheel", "mousemove", "scroll"].forEach(function (t) {
    window.addEventListener(t, function () { lastInput = Date.now(); }, { capture: true, passive: true });
  });

  function hasUnsentText() {
    var fields = document.querySelectorAll("input, textarea");
    for (var i = 0; i < fields.length; i++) {
      var el = fields[i], type = (el.type || "text").toLowerCase();
      if (["hidden", "checkbox", "radio", "submit", "button", "file", "range", "color"].indexOf(type) >= 0) continue;
      if (el.value && el.value !== el.defaultValue) return true;
    }
    var editable = document.querySelectorAll("[contenteditable=''], [contenteditable='true']");
    for (var j = 0; j < editable.length; j++) {
      if ((editable[j].textContent || "").trim()) return true;
    }
    return false;
  }

  function dialogOpen() {
    return !!document.querySelector("dialog[open], [role='dialog'], [role='alertdialog'], [aria-modal='true']");
  }

  function nudge() {
    // "online" first: SWR skips focus revalidation while it believes it is offline (a background tab can leave
    // it there), and "online" also triggers SWR's / React Query's reconnect re-fetch, which has no throttle.
    window.dispatchEvent(new Event("online"));
    window.dispatchEvent(new Event("focus"));
    document.dispatchEvent(new Event("visibilitychange"));
  }

  function tryReload() {
    if (Date.now() - lastInput < IDLE_MS || hasUnsentText() || dialogOpen()) {
      setTimeout(tryReload, 1000);
      return;
    }
    try { sessionStorage.setItem(SCROLL_KEY, JSON.stringify([window.scrollX, window.scrollY])); } catch (e) {}
    location.reload();
  }

  function poll() {
    fetch("/__wd/version", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (v) {
        if (!v) return;
        if (last !== null && v.version !== last) {
          if (v.mode === "reload") {
            if (!pending) { pending = true; tryReload(); }
          } else {
            nudge();
          }
        }
        last = v.version;
      })
      .catch(function () {})
      .finally(function () { setTimeout(poll, POLL_MS); });
  }
  poll();
})();
