/* World Driver live updates. Injected by the local proxy; adds no visible UI.
 * Polls /__wd/version every 2 s (it counts only the world's changes, not the person's own clicks and reads).
 * When the world changes, the page refreshes its data in place, like HMR: nothing reloads, nothing flashes.
 *  1. React Query apps: the app's own QueryClient is found in the running React tree and told to re-fetch what is
 *     on screen (invalidateQueries), even when the app turned focus re-fetch off.
 *  2. SWR (and React Query) apps: online + focus + visibilitychange events make them re-fetch.
 *  3. Last resort, only for "reload" apps where no client was found: reload once the person has been idle >= 5 s,
 *     nothing typed is unsent, no dialog is open, and the last reload was >= 15 s ago; scroll is restored.
 */
(function () {
  if (window.__wdLive) return;
  window.__wdLive = true;
  var POLL_MS = 2000, IDLE_MS = 5000, GAP_MS = 15000, SCROLL_KEY = "__wd_scroll:" + location.pathname + location.search;
  var last = null, pending = false, lastInput = Date.now(), clients = [], missed = false;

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

  // React Query clients, found from rendered elements up through React's fiber tree (QueryClientProvider's props).
  function findQueryClients() {
    var found = [];
    var els = [document.body].concat(Array.prototype.slice.call(document.querySelectorAll("body *"), 0, 300));
    for (var i = 0; i < els.length && !found.length; i++) {
      var el = els[i], key = null;
      for (var k in el) { if (k.indexOf("__reactFiber$") === 0) { key = k; break; } }
      if (!key) continue;
      for (var f = el[key], hops = 0; f && hops < 500; f = f.return, hops++) {
        var p = f.memoizedProps;
        if (p && p.client && typeof p.client.invalidateQueries === "function" && found.indexOf(p.client) < 0) {
          found.push(p.client);
        }
      }
    }
    return found;
  }

  function refreshInPlace() {
    if (!clients.length) clients = findQueryClients();
    clients.forEach(function (c) { try { c.invalidateQueries(); } catch (e) {} });
    window.dispatchEvent(new Event("online"));   // SWR skips focus revalidation while it thinks it is offline
    window.dispatchEvent(new Event("focus"));
    document.dispatchEvent(new Event("visibilitychange"));
    return clients.length > 0;
  }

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

  function lastReload() {
    try { return Number(sessionStorage.getItem("__wd_last_reload") || 0); } catch (e) { return 0; }
  }

  function tryReload() {
    if (Date.now() - lastInput < IDLE_MS || hasUnsentText() || dialogOpen() || Date.now() - lastReload() < GAP_MS) {
      setTimeout(tryReload, 1000);
      return;
    }
    try {
      sessionStorage.setItem(SCROLL_KEY, JSON.stringify([window.scrollX, window.scrollY]));
      sessionStorage.setItem("__wd_last_reload", String(Date.now()));
    } catch (e) {}
    location.reload();
  }

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible" && missed) {
      missed = false;
      setTimeout(refreshInPlace, 50);  // the world changed while this tab was in the background
    }
  });
  function poll() {
    fetch("/__wd/version", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (v) {
        if (!v) return;
        if (last !== null && v.version !== last) {
          // SWR ignores focus re-fetches while the tab is hidden: catch up when it is shown again
          if (document.visibilityState === "hidden") missed = true;
          var inPlace = refreshInPlace();
          if (!inPlace && v.mode === "reload" && !pending) { pending = true; tryReload(); }
        }
        last = v.version;
      })
      .catch(function () {})
      .finally(function () { setTimeout(poll, POLL_MS); });
  }
  poll();
})();
