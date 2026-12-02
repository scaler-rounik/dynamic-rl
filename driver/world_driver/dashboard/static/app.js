/* World Driver dashboard: vanilla ES2020, no build step, no external assets. Endpoints: see ../API.md. */
'use strict';
(() => {
  // ═══ basics: escaping and templating ═══════════════════════════════════════
  // Every interpolated value is HTML-escaped unless it is a Raw (built by `html`). API text is untrusted.
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ESC[c]);
  class Raw { constructor(s) { this.s = s; } toString() { return this.s; } }
  const raw = (s) => new Raw(String(s));
  const val = (v) => (v == null || v === false ? '' : v instanceof Raw ? v.s : Array.isArray(v) ? v.map(val).join('') : esc(v));
  function html(strings, ...vals) {
    let out = strings[0];
    for (let i = 0; i < vals.length; i++) out += val(vals[i]) + strings[i + 1];
    return new Raw(out);
  }
  const join = (items, sep) => raw(items.map(val).join(val(sep)));

  const enc = encodeURIComponent;
  const henc = (s) => encodeURIComponent(String(s)).replace(/%40/g, '@');
  const safeDecode = (s) => { try { return decodeURIComponent(s); } catch (e) { return s; } };
  const H = {
    clone: (n) => '#/clone/' + henc(n),
    tasks: (n) => '#/tasks/' + henc(n),
    task: (c, id) => '#/task/' + henc(c) + '/' + henc(id),
    run: (id) => '#/run/' + henc(id),
    features: (n) => '#/features/' + henc(n),
    job: (id) => '#/job/' + henc(id),
    worldRun: (id) => '#/world-run/' + henc(id),
    wizard: (repo, variant) => '#/new' + (repo ? '?repo=' + enc(repo) + (variant ? '&variant=' + enc(variant) : '') : ''),
  };
  const API = { clone: (n) => '/api/clones/' + enc(n) };
  const safeUrl = (u) => (/^https?:\/\//i.test(String(u || '')) ? String(u) : null);

  // ═══ formatting ═════════════════════════════════════════════════════════════
  const ACTIVE = new Set(['queued', 'running', 'waiting-for-person', 'grading']);
  const num = (n) => (n == null || n === '' || isNaN(Number(n)) ? '–' : Number(n).toLocaleString());
  const money = (x) => (x == null ? '–' : '$' + (Number(x) < 1 ? Number(x).toFixed(4) : Number(x).toFixed(2)));
  const rew = (r) => (r == null ? '–' : Number(r) === 0 || Number(r) === 1 ? Number(r).toFixed(1) : Number(r).toFixed(2));
  const parseT = (iso) => (iso ? Date.parse(iso) : NaN);
  const sumObj = (o) => Object.values(o || {}).reduce((a, b) => a + (Number(b) || 0), 0);
  const trunc = (s, n) => { s = String(s == null ? '' : s); return s.length > n ? s.slice(0, n - 1) + '…' : s; };
  const plural = (n, w, ws) => `${num(n)} ${Number(n) === 1 ? w : ws || w + 's'}`;
  function secs(s) {
    if (s == null || isNaN(s)) return '–';
    s = Math.max(0, Number(s));
    if (s < 10) return s.toFixed(1) + ' s';
    if (s < 60) return Math.round(s) + ' s';
    const m = Math.floor(s / 60), r = Math.round(s % 60);
    if (m < 60) return `${m} m ${r} s`;
    return `${Math.floor(m / 60)} h ${m % 60} m`;
  }
  function fmtTime(iso) {
    const t = parseT(iso);
    if (isNaN(t)) return iso ? String(iso) : '–';
    const d = new Date(t);
    const hm = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
    return d.toDateString() === new Date().toDateString() ? hm : d.toLocaleDateString([], { month: 'short', day: 'numeric' }) + ' ' + hm;
  }
  function fmtDate(iso) {
    const t = parseT(iso);
    return isNaN(t) ? (iso || '–') : new Date(t).toLocaleDateString([], { year: 'numeric', month: 'short', day: 'numeric' });
  }
  function ago(iso) {
    const t = parseT(iso);
    if (isNaN(t)) return '';
    const s = (Date.now() - t) / 1000;
    if (s < 5) return 'just now';
    if (s < 60) return Math.round(s) + ' s ago';
    if (s < 3600) return Math.round(s / 60) + ' min ago';
    if (s < 86400) return Math.round(s / 3600) + ' h ago';
    return Math.round(s / 86400) + ' d ago';
  }
  const when = (iso) => (iso ? html`<time datetime="${iso}" title="${iso} (${ago(iso)})">${fmtTime(iso)}</time>` : html`<span class="faint">–</span>`);
  // virtual (world) times are shown as the app's clock string, without converting time zones
  const vtime = (iso) => (iso ? String(iso).replace('T', ' ').replace(/(\.\d{1,2})\d*/, '$1').replace(/(\+00:00|Z)$/, '') : '–');
  const dur = (a, b) => { const x = parseT(a), y = b ? parseT(b) : Date.now(); return isNaN(x) || isNaN(y) ? null : (y - x) / 1000; };
  const shortRef = (ref) => String(ref || '').replace(/^refs\/remotes\/origin\//, '').replace(/^refs\/heads\//, '');
  function shortSource(s) {
    s = String(s || '');
    const m = s.match(/^(branch|generated):(.*)$/);
    return m ? `${m[1]} ${m[2].replace(/^atomic-feature-tasks__/, '')}` : s || '–';
  }
  const fmtv = (v, n = 80) => trunc(typeof v === 'string' ? v : JSON.stringify(v), n);
  function keyStr(k) {
    if (k == null) return '';
    if (typeof k === 'object') return Object.entries(k).map(([a, b]) => `${a}=${b}`).join(', ');
    return String(k);
  }
  function parseMaybe(s) {
    try { const v = JSON.parse(s); return typeof v === 'string' ? v : JSON.stringify(v, null, 1); } catch (e) { return s; }
  }
  const countBy = (arr, f) => arr.reduce((m, x) => { const k = typeof f === 'function' ? f(x) : x[f]; m[k] = (m[k] || 0) + 1; return m; }, {});

  // ═══ chips ══════════════════════════════════════════════════════════════════
  const TONE = {
    ok: 'ok', pass: 'ok', passed: 'ok', running: 'ok', done: 'ok', alive: 'ok', live: 'ok', yes: 'ok', on: 'ok',
    up: 'ok', synced: 'ok', initialised: 'ok', present: 'ok',
    partial: 'warn', waiting: 'warn', 'waiting-for-person': 'warn', context: 'warn', queued: 'warn', grading: 'warn',
    starting: 'warn', 'passes-at-start': 'warn', 'passes-before-acting': 'warn', 'not synced': 'warn',
    'fully dynamic': 'warn', 'grader-too-strict': 'warn',
    related: 'hot', 'world-caused': 'hot',
    fail: 'bad', failed: 'bad', error: 'bad', mismatch: 'bad', 'data-mismatch': 'bad', target: 'bad', 'grader-error': 'bad',
    'agent-error': 'bad', 'task-impossible': 'bad',
    unknown: 'muted', untouched: 'muted', stopped: 'muted', off: 'muted', none: 'muted', noop: 'muted', no: 'muted',
    down: 'muted', exited: 'muted', protected: 'info', 'running elsewhere': 'info', dynamic: 'info', static: 'muted',
  };
  function toneOf(v) {
    if (v == null) return 'muted';
    const s = String(v).toLowerCase();
    if (TONE[s]) return TONE[s];
    if (s.startsWith('failed') || s.startsWith('not-runnable')) return 'bad';
    if (s.startsWith('passed')) return 'ok';
    return 'muted';
  }
  const chip = (label, tone, title) =>
    html`<span class="chip ${tone || toneOf(label)}"${title ? raw(` title="${esc(title)}"`) : ''}>${label == null || label === '' ? '–' : label}</span>`;
  const httpChip = (st) => (st == null ? '' : chip(String(st), st < 300 ? 'ok' : st < 400 ? 'muted' : st < 500 ? 'warn' : 'bad', 'HTTP ' + st));
  const VERDICT_HELP = {
    passed: 'The grader passed and the world never came near this task.',
    'passed-despite-world': 'The grader passed although the world changed rows this task uses.',
    'failed-because-of-world': 'Failed with the world on, passed with it off, and the world touched this task: the world caused it.',
    'failed-only-with-world': 'Failed with the world on and passed with it off, but the world did not touch the task\'s rows.',
    'failed-even-without-world': 'Failed with the world off too: the world did not cause this failure.',
    failed: 'The grader failed; the world did not touch this task (no static baseline to compare).',
    'failed-world-touched-task': 'The grader failed and the world touched this task (no static baseline to compare).',
    'passes-before-acting': 'The grader already passes before anyone acts, so the task measures nothing here.',
    'data-mismatch': 'The task was written for other data: none of its target rows exist in this database.',
  };
  const RUNNABLE_HELP = {
    ok: 'Every target id/slug the grader names exists in this database.',
    partial: 'Some target ids/slugs the grader names are missing in this database.',
    'data-mismatch': 'None of the grader\'s targets exist here: it was written for other data.',
    'passes-at-start': 'The grader already passes before anyone acts.',
    'grader-error': 'The grader raises an error on the current data.',
    unknown: 'Not checked against a running clone yet (run "Sync tasks" with the clone up).',
  };
  const IMPACT_HELP = {
    target: 'The world changed a row the task names.',
    related: 'The world changed a row pointing at one the task names (e.g. that doctor\'s slot).',
    context: 'The world changed a table the task reads.',
    untouched: 'The world did not come near this task.',
  };
  const AIM_HELP = {
    none: 'none: nothing is aimed at this task; the world only runs its normal schedule.',
    light: 'light: about 3 extra events per world process, aimed at the rows this task names (or rows pointing at them) and fired early.',
    heavy: 'heavy: about 60 aimed events per process; the task\'s rows will very likely change while it runs.',
    all: 'all: up to 400 per process; drains every related row (for example every open slot of that doctor).',
  };
  const verdictChip = (v, big) => (v ? html`<span class="chip ${toneOf(v)}${big ? ' big' : ''}" title="${VERDICT_HELP[v] || ''}">${v}</span>` : chip('no verdict yet', 'muted'));
  const runnableChip = (st) => chip(st || 'unknown', null, RUNNABLE_HELP[st]);
  const impactChip = (lvl) => (lvl ? chip(lvl, null, IMPACT_HELP[lvl]) : html`<span class="faint">–</span>`);
  const protectChip = (p) => (p ? chip('protected', 'info', 'The world never touches rows that grader tasks use (protected.json).')
    : chip('fully dynamic', 'warn', 'Unprotected: the world may change rows grader tasks use; the impact is tracked.'));
  function statusTone(k) { return k === 'ok' ? 'ok' : k === 'noop' ? 'muted' : 'bad'; }
  const firedChips = (f) => (sumObj(f) ? html`<span class="chips">${Object.entries(f || {}).map(([k, v]) => chip(`${k} ${num(v)}`, statusTone(k)))}</span>` : html`<span class="faint">none yet</span>`);
  function impactCounts(imp) {
    if (!imp) return html`<span class="faint" title="Impact is tracked only for fully dynamic runs">not tracked</span>`;
    const order = ['target', 'related', 'context', 'untouched'];
    const parts = order.filter((k) => imp[k]).map((k) => chip(`${k} ${num(imp[k])}`, toneOf(k), IMPACT_HELP[k]));
    return parts.length ? html`<span class="chips">${parts}</span>` : html`<span class="faint">no tasks known</span>`;
  }
  function readinessChip(rd) {
    if (!rd) return chip('not checked', 'muted', 'Press Check to prove each process changes the app');
    const tone = rd.passed === rd.total ? 'ok' : rd.passed > 0 ? 'warn' : 'bad';
    return chip(`${rd.passed}/${rd.total} checks`, tone, 'Readiness: processes proven to change the app');
  }

  // ═══ small view helpers ═════════════════════════════════════════════════════
  const empty = (msg) => html`<div class="empty">${msg}</div>`;
  const emptyInline = (msg) => html`<div class="empty inline">${msg}</div>`;
  const tile = (k, v, s) => html`<div class="tile"><div class="k">${k}</div><div class="v">${v}</div>${s ? html`<div class="s">${s}</div>` : ''}</div>`;
  // heads: strings, Raw html, or {t: label, c: cell class}
  function tbl(heads, rows, cls) {
    const spec = (h) => !!h && typeof h === 'object' && !(h instanceof Raw);
    const hc = (i) => (spec(heads[i]) ? heads[i].c || '' : '');
    return html`<div class="tw"><table class="t ${cls || ''}"><thead><tr>${heads.map((h, i) => html`<th scope="col" class="${hc(i)}">${spec(h) ? h.t : h}</th>`)}</tr></thead>
      <tbody>${rows.map((r) => html`<tr>${r.map((c, i) => html`<td class="${hc(i)}">${c}</td>`)}</tr>`)}</tbody></table></div>`;
  }
  function errBox(e, title) {
    const msg = e && e.message ? e.message : String(e);
    return html`<div class="err" role="alert"><strong>${title || 'Error'}:</strong> ${msg}${e && e.traceback ? html`<details><summary>Traceback</summary><pre>${e.traceback}</pre></details>` : ''}</div>`;
  }
  const codeLines = (text) => html`<pre class="code" tabindex="0">${String(text == null ? '' : text).replace(/\n$/, '').split('\n').map((l) => html`<span class="l">${l}</span>`)}</pre>`;
  function diffView(diff) {
    if (!diff) return html`<p class="muted">No changes.</p>`;
    const lines = String(diff).replace(/\n$/, '').split('\n');
    return html`<pre class="diff" tabindex="0" aria-label="Unified diff">${lines.map((l) => {
      const c = l.startsWith('+++') || l.startsWith('---') ? 'file' : l.startsWith('@@') ? 'hunk' : l.startsWith('+') ? 'add' : l.startsWith('-') ? 'del' : '';
      return html`<span class="${c}">${l || ' '}</span>`;
    })}</pre>`;
  }
  function countdown(due) { const s = (due - Date.now()) / 1000; return s <= 0.05 ? 'due now' : 'in ' + secs(s); }
  function dueSpan(updatedWall, inS) {
    const due = parseT(updatedWall) + Number(inS) * 1000;
    return isNaN(due) ? html`<span class="mono">in ${secs(inS)}</span>` : html`<span class="mono nowrap" data-due="${due}">${countdown(due)}</span>`;
  }

  // ═══ charts (inline SVG) ════════════════════════════════════════════════════
  const f1 = (x) => Math.round(x * 10) / 10;
  function barChart(entries, label, fmt = num) {
    if (!entries.length) return html`<p class="muted">No data yet.</p>`;
    const W = 560, HH = 180, L = 40, R = 10, T = 18, B = 26;
    const iw = W - L - R, ih = HH - T - B;
    const max = Math.max(1, ...entries.map((e) => e[1]));
    const step = iw / entries.length, bw = Math.max(2, Math.min(46, step * 0.68));
    const every = Math.max(1, Math.ceil(entries.length / 10));
    const ticks = [0, max / 2, max];
    return html`<svg class="chart" viewBox="0 0 ${W} ${HH}" role="img" aria-label="${label}"><title>${label}</title>
      ${ticks.map((tv) => { const y = f1(T + ih - (tv / max) * ih); return html`<line class="axis" x1="${L}" x2="${W - R}" y1="${y}" y2="${y}" ${tv ? raw('stroke-dasharray="2 3"') : ''}/><text x="${L - 5}" y="${y + 4}" text-anchor="end">${fmt(Math.round(tv))}</text>`; })}
      ${entries.map(([k, v], i) => {
        const h = (v / max) * ih, x = f1(L + i * step + (step - bw) / 2), y = f1(T + ih - h);
        return html`<g><rect class="bar" x="${x}" y="${y}" width="${f1(bw)}" height="${f1(Math.max(h, v ? 1 : 0))}" rx="2"><title>${k}: ${fmt(v)}</title></rect>
          ${entries.length <= 20 ? html`<text class="v" x="${f1(x + bw / 2)}" y="${f1(y - 4)}" text-anchor="middle">${fmt(v)}</text>` : ''}
          ${i % every === 0 ? html`<text x="${f1(x + bw / 2)}" y="${HH - 8}" text-anchor="middle">${String(k).slice(5) || k}</text>` : ''}</g>`;
      })}</svg>`;
  }
  function hbars(entries, label, fmt = num) {
    if (!entries.length) return html`<p class="muted">No data yet.</p>`;
    const W = 520, ROW = 22, L = 160, R = 64, HH = entries.length * ROW + 4;
    const max = Math.max(1e-9, ...entries.map((e) => e[1]));
    return html`<svg class="chart" viewBox="0 0 ${W} ${HH}" role="img" aria-label="${label}"><title>${label}</title>
      ${entries.map(([k, v, tone], i) => {
        const y = i * ROW + 3, w = f1((v / max) * (W - L - R));
        return html`<text x="${L - 6}" y="${y + 13}" text-anchor="end">${trunc(k, 26)}</text>
          <rect class="track" x="${L}" y="${y + 2}" width="${W - L - R}" height="14" rx="2"/>
          <rect class="bar ${tone || ''}" x="${L}" y="${y + 2}" width="${w}" height="14" rx="2"><title>${k}: ${fmt(v)}</title></rect>
          <text class="v" x="${f1(L + w + 5)}" y="${y + 13}">${fmt(v)}</text>`;
      })}</svg>`;
  }

  // ═══ API ════════════════════════════════════════════════════════════════════
  async function api(path, opts = {}) {
    const init = { method: opts.method || (opts.body !== undefined ? 'POST' : 'GET'), headers: {} };
    if (opts.body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(opts.body); }
    let res;
    try { res = await fetch(path, init); } catch (e) {
      throw new Error('the dashboard server did not answer (' + e.message + '); is `wd dashboard` still running?');
    }
    const text = await res.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (e) { data = undefined; }
    if (!res.ok) {
      let msg = data && data.error ? String(data.error) : `HTTP ${res.status} ${res.statusText}: ${trunc(text, 300)}`;
      if (/^'.*'$/.test(msg)) msg = msg.slice(1, -1); // KeyError messages arrive quoted
      const err = new Error(msg);
      err.status = res.status;
      err.traceback = data && data.traceback;
      throw err;
    }
    if (data === undefined) throw new Error('unexpected non-JSON answer from ' + path);
    return data;
  }

  // ═══ DOM patching that keeps open <details>, scroll positions and focus ═════
  function focusKey(el) {
    if (!el || el === document.body) return null;
    if (el.id) return '#' + CSS.escape(el.id);
    const d = el.dataset || {};
    if (d.act) return ['act', 'kind', 'what', 'id'].filter((k) => d[k] != null).map((k) => `[data-${k}="${CSS.escape(d[k])}"]`).join('');
    if (d.change && el.value != null) return `[data-change="${CSS.escape(d.change)}"][value="${CSS.escape(el.value)}"]`;
    return null;
  }
  function patch(el, content) {
    if (typeof el === 'string') el = $(el);
    if (!el) return;
    const open = {};
    $$('details[data-k]', el).forEach((d) => { open[d.dataset.k] = d.open; });
    const sc = {};
    $$('[data-sk]', el).forEach((s) => { sc[s.dataset.sk] = { top: s.scrollTop, left: s.scrollLeft, bottom: s.scrollHeight - s.scrollTop - s.clientHeight < 12 }; });
    const act = document.activeElement;
    const fk = act && el.contains(act) ? focusKey(act) : null;
    el.innerHTML = String(content);
    $$('details[data-k]', el).forEach((d) => { if (d.dataset.k in open) d.open = open[d.dataset.k]; });
    $$('[data-sk]', el).forEach((s) => {
      const o = sc[s.dataset.sk];
      if (s.dataset.follow && (!o || o.bottom)) s.scrollTop = s.scrollHeight;
      else if (o) { s.scrollTop = o.top; s.scrollLeft = o.left; }
    });
    if (fk) { const n = $(fk, el); if (n) n.focus({ preventScroll: true }); }
  }

  function toast(msg, bad) {
    const box = $('#toasts');
    const el = document.createElement('div');
    el.className = 'toast' + (bad ? ' bad' : '');
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => el.remove(), bad ? 9000 : 5000);
  }

  // Run an async action from a button: busy state, errors shown in `out` (or a toast).
  async function act(btn, out, fn) {
    if (btn && (btn.disabled || btn.getAttribute('aria-busy') === 'true')) return undefined;
    if (btn) { btn.disabled = true; btn.setAttribute('aria-busy', 'true'); }
    try { return await fn(); } catch (e) {
      if (out) patch(out, errBox(e)); else toast(e.message, true);
      return undefined;
    } finally {
      if (btn && btn.isConnected) { btn.disabled = false; btn.removeAttribute('aria-busy'); }
    }
  }

  // ═══ page context, polling, router ══════════════════════════════════════════
  let cur = null;
  const mainEl = () => $('#main');

  function newCtx() {
    const ctx = { alive: true, polls: [], actions: {}, submits: {}, changes: {}, inputs: {}, sigs: {} };
    ctx.render = (content) => { if (ctx.alive) mainEl().innerHTML = String(content); };
    ctx.patch = (sel, content, sig) => {
      if (!ctx.alive) return;
      if (sig !== undefined) { if (ctx.sigs[sel] === sig) return; ctx.sigs[sel] = sig; }
      patch($(sel), content);
    };
    // A poller runs `fn` every `ms` while on (never twice at once) and stops for good when the page is left.
    ctx.poll = (fn, ms = 2000) => {
      let timer = null, busy = false;
      const tick = async () => {
        if (busy || !ctx.alive) return;
        busy = true;
        try { await fn(); liveStatus(null); } catch (e) { liveStatus(e); } finally { busy = false; }
      };
      const p = {
        on() { if (!timer && ctx.alive) { timer = setInterval(tick, ms); liveStatus(null); } return p; },
        off() { if (timer) { clearInterval(timer); timer = null; liveStatus(null); } return p; },
        set(b) { return b ? p.on() : p.off(); },
        get active() { return !!timer; },
      };
      ctx.polls.push(p);
      return p;
    };
    ctx.destroy = () => { ctx.alive = false; ctx.polls.forEach((p) => p.off()); };
    return ctx;
  }

  function liveStatus(err) {
    const el = $('#live-ind');
    if (!el) return;
    const on = !!(cur && cur.alive && cur.polls.some((p) => p.active));
    el.classList.toggle('on', on && !err);
    el.classList.toggle('err', !!err);
    $('.txt', el).textContent = err ? 'update failed: ' + trunc(err.message, 60) : on ? 'live: updating every 2 s' : 'not polling';
    el.title = err ? err.message : on ? 'This page shows live things and refreshes every 2 seconds' : 'Nothing live on this page';
  }

  const ROUTES = [
    [/^\/$/, 'overview', pageOverview],
    [/^\/clones$/, 'clones', pageClones],
    [/^\/clone\/([^/]+)$/, 'clones', pageClone],
    [/^\/new$/, 'new', pageWizard],
    [/^\/tasks$/, 'tasks', pageTasksIndex],
    [/^\/tasks\/([^/]+)$/, 'tasks', pageTasks],
    [/^\/task\/([^/]+)\/([^/]+)$/, 'tasks', pageTask],
    [/^\/runs$/, 'runs', pageRuns],
    [/^\/run\/([^/]+)$/, 'runs', pageRun],
    [/^\/features$/, 'features', pageFeaturesIndex],
    [/^\/features\/([^/]+)$/, 'features', pageFeatures],
    [/^\/metrics(?:\/([a-z]+))?$/, 'metrics', pageMetrics],
    [/^\/jobs$/, 'jobs', pageJobs],
    [/^\/job\/([^/]+)$/, 'jobs', pageJob],
    [/^\/world-run\/([^/]+)$/, 'metrics', pageWorldRun],
  ];

  async function route(first) {
    const hash = location.hash.replace(/^#/, '') || '/';
    const qi = hash.indexOf('?');
    const path = qi >= 0 ? hash.slice(0, qi) : hash;
    if (cur) cur.destroy();
    const ctx = newCtx();
    ctx.params = new URLSearchParams(qi >= 0 ? hash.slice(qi + 1) : '');
    cur = ctx;
    let fn = pageNotFound, nav = null, args = [];
    for (const [re, n, f] of ROUTES) {
      const m = path.match(re);
      if (m) { fn = f; nav = n; args = m.slice(1).map((x) => (x == null ? x : safeDecode(x))); break; }
    }
    $$('.side nav a').forEach((a) => { if (a.dataset.nav === nav) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
    mainEl().innerHTML = '<p class="loading">Loading…</p>';
    if (!first) window.scrollTo(0, 0);
    liveStatus(null);
    try {
      await fn(ctx, ...args);
    } catch (e) {
      if (ctx.alive) {
        ctx.render(html`<div class="page-head"><h1>Could not load this page</h1></div>${errBox(e)}<p><button class="btn" data-act="retry">Try again</button></p>`);
        ctx.actions.retry = () => route(false);
      }
    }
    if (!first && ctx.alive) mainEl().focus({ preventScroll: true });
  }

  // delegated events: data-act (click), data-submit (form), data-change, data-input
  document.addEventListener('click', (ev) => {
    const el = ev.target.closest('[data-act]');
    if (!el || !cur || !mainEl().contains(el)) return;
    const fn = cur.actions[el.dataset.act];
    if (!fn) return;
    ev.preventDefault();
    fn(el, ev);
  });
  document.addEventListener('submit', (ev) => {
    const f = ev.target.closest('form[data-submit]');
    if (!f || !cur) return;
    ev.preventDefault();
    const fn = cur.submits[f.dataset.submit];
    if (fn) fn(f, ev);
  });
  document.addEventListener('change', (ev) => {
    const el = ev.target.closest('[data-change]');
    if (el && cur && cur.changes[el.dataset.change]) cur.changes[el.dataset.change](el, ev);
  });
  document.addEventListener('input', (ev) => {
    const el = ev.target.closest('[data-input]');
    if (el && cur && cur.inputs[el.dataset.input]) cur.inputs[el.dataset.input](el, ev);
  });
  // countdowns and "running for" clocks tick locally (no network)
  setInterval(() => {
    $$('[data-due]').forEach((el) => { el.textContent = countdown(Number(el.dataset.due)); });
    $$('[data-since]').forEach((el) => { el.textContent = secs((Date.now() - Number(el.dataset.since)) / 1000); });
  }, 1000);

  // ═══ shared pieces: jobs, live app, world form, run panel ═══════════════════
  function jobView(j) {
    const log = j.log && j.log.length ? j.log.join('\n') : '(no output yet)';
    return html`<div class="card flat">
      <div class="card-head"><h2>${j.title}</h2>${chip(j.status)}
        <span class="faint small">started ${fmtTime(j.started)}${j.finished ? ` · took ${secs(dur(j.started, j.finished))}` : ''}</span>
        <span class="grow"></span><a class="small" href="${H.job(j.id)}">Job page</a></div>
      ${j.log ? html`<pre class="log" data-sk="job-${j.id}" data-follow="1" tabindex="0" aria-label="Log of ${j.title}">${log}</pre>` : html`<p class="muted small">${j.last || ''}</p>`}
      ${j.status !== 'running' && j.result != null ? html`<details data-k="jres-${j.id}" class="section-gap"><summary>Result</summary>${codeLines(JSON.stringify(j.result, null, 1))}</details>` : ''}
    </div>`;
  }
  // Show a job (returned by a POST) in `container` and follow it until it ends.
  function mountJob(ctx, container, job, onDone) {
    if (!container) return;
    const box = document.createElement('div');
    container.prepend(box);
    patch(box, jobView(job));
    if (job.status !== 'running') { if (onDone) onDone(job); return; }
    const p = ctx.poll(async () => {
      const j = await api('/api/jobs/' + enc(job.id));
      patch(box, jobView(j));
      if (j.status !== 'running') {
        p.off();
        toast(`${j.title}: ${j.status}`, j.status === 'failed');
        if (onDone) onDone(j);
      }
    }).on();
  }

  // Open the clone through its live proxy (start it if needed). The window opens synchronously (pop-up blockers).
  async function openLive(clone, path, out) {
    let w = null;
    try { w = window.open('about:blank', '_blank'); } catch (e) { w = null; }
    try {
      const r = await api(API.clone(clone) + '/proxy/start', { body: {} });
      const base = safeUrl(r.url);
      if (!base) throw new Error('the proxy did not return a URL');
      const url = base.replace(/\/$/, '') + (path ? (path.startsWith('/') ? path : '/' + path) : '');
      if (w) { try { w.opener = null; w.location.href = url; } catch (e) { /* ignore */ } }
      if (out) patch(out, html`<p class="okmsg">Live app: <a href="${url}" target="_blank" rel="noopener">${url}</a>. Pages opened through this proxy update in place as the world changes.</p>`);
      return url;
    } catch (e) {
      if (w) w.close();
      if (out) patch(out, errBox(e)); else toast(e.message, true);
      return null;
    }
  }

  function worldForm(p) {
    return html`<form data-submit="world-start" id="${p}" aria-labelledby="${p}-h">
      <h3 id="${p}-h" style="margin-top:0">Start a live world</h3>
      <label class="check"><input type="checkbox" name="unprotected" checked> Fully dynamic (ignore protected.json, track impact)</label>
      <p class="hint">On: the world may change rows that grader tasks use, and how close it came to each task is recorded. Off: those rows are protected.</p>
      <label class="check"><input type="checkbox" name="llm_text" checked> LLM writes people's text (messages, reviews)</label>
      <p class="hint">On: new messages, reviews and comments are written by the LLM to fit where they land (the chat so far, the doctor and the rating). Off: text is reused from the app's own data. Needs an LLM key; system notices stay templated.</p>
      <div class="fields section-gap">
        <div class="field"><label for="${p}-busy">Busy</label><input id="${p}-busy" name="busy" type="number" min="0.1" step="any" value="1"></div>
        <div class="field"><label for="${p}-reply">Replies in (s)</label><input id="${p}-reply" name="reply_in" type="text" size="7" placeholder="3-8" pattern="[0-9.]+-[0-9.]+"></div>
        <div class="field"><label for="${p}-seed">Seed</label><input id="${p}-seed" name="seed" type="number" step="1" placeholder="random"></div>
        <button class="btn primary" type="submit">Start world</button>
      </div>
      <p class="hint">Busy multiplies every process's rate (1 = the pack's realistic pace). Replies in: MIN-MAX seconds before people answer the agent's messages. The same seed gives the same world.</p>
      <div class="out" aria-live="polite"></div>
    </form>`;
  }
  function worldBody(form) {
    const fd = new FormData(form);
    const body = { unprotected: form.elements.unprotected.checked, busy: Number(fd.get('busy')) || 1,
      llm_text: form.elements.llm_text ? form.elements.llm_text.checked : true };
    const r = String(fd.get('reply_in') || '').trim();
    if (r) body.reply_in = r;
    const s = String(fd.get('seed') || '').trim();
    if (s !== '') body.seed = Number(s);
    return body;
  }

  function runPanel(p, countText) {
    return html`<form class="card" data-submit="queue-runs" id="${p}" aria-labelledby="${p}-h">
      <div class="card-head"><h2 id="${p}-h">Run in the dynamic world</h2><span class="grow"></span><span class="muted" id="${p}-count" aria-live="polite">${countText}</span></div>
      <div class="fields">
        <fieldset><legend>Who does the task</legend>
          <label class="check"><input type="radio" name="doer" value="agent" checked data-change="rp-sync"> API agent</label>
          <label class="check"><input type="radio" name="doer" value="human" data-change="rp-sync"> By hand (you, in the browser)</label>
        </fieldset>
        <fieldset><legend>World</legend>
          <label class="check"><input type="checkbox" name="world" checked data-change="rp-sync"> On: other people and time change the data</label>
        </fieldset>
        <div class="field"><label for="${p}-aim">Aim</label>
          <select id="${p}-aim" name="aim" data-change="rp-sync">${['none', 'light', 'heavy', 'all'].map((a) => html`<option value="${a}" ${a === 'light' ? 'selected' : ''}>${a}</option>`)}</select></div>
        <div class="field"><label for="${p}-busy">Busy</label><input id="${p}-busy" name="busy" type="number" min="0.1" step="any" value="6"></div>
        <div class="field"><label for="${p}-seed">Seed</label><input id="${p}-seed" name="seed" type="number" step="1" placeholder="random"></div>
      </div>
      <p class="hint" id="${p}-aimhint">${AIM_HELP.light}</p>
      <div class="row section-gap">
        <label class="check"><input type="checkbox" name="static_baseline" checked> Static baseline (the same agent again with the world off)</label>
        <label class="check"><input type="checkbox" name="explain" checked> Explain the result (LLM)</label>
      </div>
      <p class="hint" id="${p}-hint">Busy multiplies the world's event rates (task runs default to 6). Each run grades before, runs the world and the doer, grades after, then undoes every change.</p>
      <div class="row section-gap"><button class="btn primary" type="submit">Queue run</button><span class="hint">Runs go one at a time per clone.</span></div>
      <div id="${p}-out" aria-live="polite"></div>
    </form>`;
  }
  function syncRunPanel(form) {
    if (!form) return;
    const p = form.id;
    const doer = form.elements.doer.value;
    const world = form.elements.world.checked;
    const sb = form.elements.static_baseline;
    sb.disabled = !(doer === 'agent' && world);
    form.elements.aim.disabled = !world;
    const aimHint = $('#' + p + '-aimhint');
    if (aimHint) aimHint.textContent = world ? AIM_HELP[form.elements.aim.value] : 'World off: nothing else changes the data while the task runs.';
    const hint = $('#' + p + '-hint');
    if (hint) {
      const parts = [];
      if (doer === 'human') parts.push('You do the task yourself through the live proxy; the run waits on its page until you press "I\'m done — grade it".');
      if (sb.disabled) parts.push('A static baseline needs the API agent with the world on.');
      if (!parts.length) parts.push('Busy multiplies the world\'s event rates (task runs default to 6). Each run grades before, runs the world and the doer, grades after, then undoes every change.');
      hint.textContent = parts.join(' ');
    }
  }
  function wireRunPanel(ctx, clone, getIds) {
    ctx.changes['rp-sync'] = (el) => syncRunPanel(el.form);
    ctx.submits['queue-runs'] = (form) => {
      const out = $('#' + form.id + '-out');
      act(form.querySelector('[type=submit]'), out, async () => {
        const ids = getIds();
        if (!ids.length) throw new Error('select at least one task');
        const fd = new FormData(form);
        const world = form.elements.world.checked;
        const body = {
          clone, task_ids: ids, doer: fd.get('doer') || 'agent', world, aim: world ? fd.get('aim') || 'light' : 'none',
          busy: Number(fd.get('busy')) || 6,
          static_baseline: form.elements.static_baseline.checked && !form.elements.static_baseline.disabled,
          explain: form.elements.explain.checked,
        };
        const seed = String(fd.get('seed') || '').trim();
        if (seed !== '') body.seed = Number(seed);
        const r = await api('/api/runs', { body });
        const ids2 = r.queued || [];
        patch(out, html`<div class="okmsg">Queued ${plural(ids2.length, 'run')}: ${join(ids2.map((id) => html`<a href="${H.run(id)}" class="mono">${id}</a>`), ', ')}</div>`);
        toast(`Queued ${plural(ids2.length, 'run')}`);
        if (ids2.length === 1) location.hash = H.run(ids2[0]);
      });
    };
  }

  // ═══ clones: shared views ═══════════════════════════════════════════════════
  function appState(c) {
    if (c.reachable && c.web && c.web.status === 'build-error') return chip('page build error', 'bad', 'The API answers but the web page fails to build: ' + (c.web.message || ''));
    if (c.reachable && c.web && c.web.status === 'error') return chip('page error ' + (c.web.http || ''), 'bad', c.web.message || '');
    if (c.reachable && c.web && c.web.status === 'compiling') return chip('up, page compiling', 'warn', c.web.message || '');
    if (c.reachable) return chip('up', 'ok', 'Answers on ' + c.url + (c.turbopack ? ' (next dev --turbopack)' : ''));
    if (c.sandbox && c.sandbox.alive) return chip('starting', 'warn', 'The sandbox process runs; the app does not answer yet');
    return chip('down', 'muted', 'Does not answer on ' + c.url);
  }
  function procChips(c) {
    const items = [['sandbox', c.sandbox], ['world', c.world_proc], ['proxy', c.proxy]].filter(([, p]) => p);
    if (!items.length) return html`<span class="faint">none</span>`;
    return html`<span class="chips">${items.map(([k, p]) => (p.alive ? chip(k, 'ok', `pid ${p.pid}, started ${p.started}`) : chip(k + ' exited', 'muted', `pid ${p.pid} is gone`)))}</span>`;
  }
  function worldCell(w) {
    if (!w || !w.initialised) return chip('not initialised', 'muted', 'No world.yaml yet: run Init');
    const procs = w.processes || [];
    const on = procs.filter((p) => p.enabled).length;
    return html`<span class="chips">${chip('initialised', 'ok')}${readinessChip(w.readiness)}</span><div class="sub">${on}/${procs.length} processes on${w.clock ? ` · clock ${w.clock}` : ''}${w.category ? ` · ${w.category}` : ''}</div>`;
  }
  function branchCell(b) {
    if (!b) return html`<span class="faint">–</span>`;
    if (b.error) return chip('error', 'bad', b.error);
    if (!b.present) return chip('none', 'muted', 'No atomic-feature-tasks branch in this repo');
    const synced = b.branches.filter((x) => x.synced).length;
    return html`${chip(plural(b.branches.length, 'branch', 'branches'), 'ok', b.branches.map((x) => shortRef(x.ref)).join('\n'))}<div class="sub">${synced}/${b.branches.length} synced</div>`;
  }
  function tasksCell(c) {
    const t = c.tasks || { total: 0, by_status: {} };
    if (!t.total) return html`<a class="faint" href="${H.tasks(c.name)}">0</a>`;
    return html`<a href="${H.tasks(c.name)}"><strong>${num(t.total)}</strong></a> <span class="chips">${Object.entries(t.by_status || {}).map(([k, v]) => chip(`${k} ${v}`, null, RUNNABLE_HELP[k]))}</span>`;
  }
  function engineCell(c) {
    if (c.engine) return html`<span class="chips">${chip('live', 'ok')}${protectChip(c.engine.protect)}</span><div class="sub">${num(sumObj(c.engine.fired))} events · ${secs(c.engine.elapsed_s)}</div>`;
    if (c.world_proc && c.world_proc.alive) return chip('starting', 'warn');
    return html`<span class="faint">–</span>`;
  }
  function clonesTable(clones) {
    if (!clones.length) return empty(html`No clones registered yet. <a href="#/new">Make an app dynamic</a>.`);
    return tbl(['Clone', 'App', 'Started here', 'World', 'Live world', 'Task branch', 'Tasks'], clones.map((c) => [
      html`<a href="${H.clone(c.name)}"><strong>${c.name}</strong></a>${c.sandbox_ref ? html`<div class="sub" title="${c.sandbox_ref}">data: ${shortRef(c.sandbox_ref)}</div>` : ''}${c.pack ? html`<div class="sub">pack ${c.pack}</div>` : ''}`,
      html`${appState(c)}<div class="sub mono nowrap" title="${c.url}">${String(c.url || '').replace(/^https?:\/\//, '')}</div>`,
      procChips(c), worldCell(c.world), engineCell(c), branchCell(c.branches), tasksCell(c),
    ]));
  }
  function byProcessTable(bp) {
    // status.json keys look like "process|status"
    const rows = {};
    const sts = new Set();
    for (const [k, n] of Object.entries(bp || {})) {
      const i = k.lastIndexOf('|');
      const proc = i >= 0 ? k.slice(0, i) : k, st = i >= 0 ? k.slice(i + 1) : 'ok';
      (rows[proc] = rows[proc] || {})[st] = n;
      sts.add(st);
    }
    const cols = ['ok', 'noop', 'failed', ...[...sts].filter((s) => !['ok', 'noop', 'failed'].includes(s))].filter((s) => sts.has(s));
    const list = Object.entries(rows).sort((a, b) => sumObj(b[1]) - sumObj(a[1]));
    if (!list.length) return html`<p class="faint small">No events yet.</p>`;
    return tbl(['Process', ...cols.map((s) => ({ t: s, c: 'num' }))], list.map(([p, o]) => [html`<code>${p}</code>`, ...cols.map((s) => num(o[s] || 0))]), 'compact');
  }
  function engineView(e, compact) {
    const total = e.scheduled_total || 0, left = e.scheduled_left || 0;
    const pct = total ? Math.round((100 * (total - left)) / total) : 0;
    const up = (e.upcoming || []).slice(0, compact ? 5 : 12);
    const talkAll = e.talk_queue || [];
    const talk = talkAll.slice(0, compact ? 3 : 30);
    return html`<div class="card flat">
      <div class="card-head"><h2><a href="${H.clone(e.clone)}">${e.clone}</a></h2><span class="chips">${e.done ? chip('done', 'muted') : chip('live', 'ok')}${protectChip(e.protect)}${e.mode && e.mode !== 'live' ? chip('mode ' + e.mode, 'outline') : ''}</span>
        <span class="grow"></span>${e.run_id ? html`<a class="small mono" href="${H.worldRun(e.run_id)}">${trunc(e.run_id, 48)}</a>` : ''}</div>
      <dl class="kv small">
        <dt>Running for</dt><dd>${secs(e.elapsed_s)} · virtual now <span class="mono">${vtime(e.virtual_now)}</span>${e.age_s != null ? html` · <span class="faint">status ${secs(e.age_s)} old</span>` : ''}</dd>
        <dt>Fired</dt><dd>${firedChips(e.fired)}</dd>
        <dt>Schedule</dt><dd><div class="row"><div class="progress grow" role="progressbar" aria-label="Scheduled world events fired" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}"><span style="width:${pct}%"></span></div>
          <span>${num(total - left)} of ${num(total)} fired · ${num(left)} left</span></div></dd>
        <dt>Settings</dt><dd>busy ×${e.busy} · seed ${e.seed == null ? '–' : e.seed}${e.reply_in ? ` · replies in ${e.reply_in.join('–')} s` : ''}${e.speed && e.speed !== 1 ? ` · speed ×${e.speed}` : ''}</dd>
        <dt>Impact on tasks</dt><dd>${impactCounts(e.impact)}</dd>
        ${e.paused && e.paused.length ? html`<dt>Paused</dt><dd><span class="chips">${e.paused.map((p) => chip(p, 'muted'))}</span></dd>` : ''}
      </dl>
      <h3>Coming up: world events (${num(left)} queued)</h3>
      ${up.length ? tbl(['When', 'Process', 'Event'], up.map((u) => [dueSpan(e.updated_wall, u.in_s), html`<code>${u.process}</code>`, html`<span class="mono small">${u.id}</span>`]), 'compact')
        : html`<p class="faint small">Nothing queued.</p>`}
      <h3>Replies people will send (${talkAll.length} queued${e.talk_waiting ? `, ${e.talk_waiting} waiting for a message to answer` : ''})</h3>
      ${talk.length ? tbl(['When', 'Person', 'Message'], talk.map((x) => [dueSpan(e.updated_wall, x.in_s), html`<strong>${x.person}</strong><div class="sub mono">${x.process}</div>`, html`<span class="pre-wrap">${x.message}</span>`]), 'compact')
        : html`<p class="faint small">No replies queued.</p>`}
      ${compact ? '' : html`<details data-k="bp-${e.run_id}" class="section-gap"><summary>Events by process</summary>${byProcessTable(e.by_process)}</details>`}
    </div>`;
  }
  function runsTable(runs, opts = {}) {
    if (!runs.length) return empty(opts.emptyMsg || 'No task runs yet. Queue one from a clone\'s Tasks page.');
    const heads = ['When', ...(opts.compact ? [] : ['Clone']), 'Task', 'Doer', 'Status', 'Verdict', 'Before → after', 'Static', 'Impact', ...(opts.compact ? [] : ['Changes', 'Took'])];
    return tbl(heads, runs.map((r) => {
      const active = ACTIVE.has(r.status);
      return [
        when(r.started_at || r.queued_at),
        ...(opts.compact ? [] : [html`<a href="${H.clone(r.clone)}">${r.clone}</a>`]),
        html`<a href="${H.run(r.id)}">${(r.task && r.task.feature) || (r.task && r.task.id) || r.id}</a>${opts.compact ? html`<div class="sub">${r.clone}</div>` : ''}${active && r.phase ? html`<div class="sub phase">${r.phase}</div>` : ''}${r.error ? html`<div class="sub" style="color:var(--bad)">${trunc(r.error, 120)}</div>` : ''}`,
        html`${r.doer}${r.world ? html`<div class="sub">world, aim ${r.aim}</div>` : html`<div class="sub">world off</div>`}`,
        chip(r.status),
        r.verdict ? verdictChip(r.verdict) : html`<span class="faint">–</span>`,
        html`<span class="mono nowrap">${rew(r.before)} → <strong style="color:var(--${r.after == null ? 'faint' : r.after >= 1 ? 'ok' : 'bad'})">${rew(r.after)}</strong></span>`,
        html`<span class="mono">${rew(r.static)}</span>`,
        impactChip(r.impact),
        ...(opts.compact ? [] : [r.changes ? html`<span class="small nowrap">agent ${num(r.changes.agent)} · world ${num(r.changes.world)}</span>` : '–',
          html`<span class="nowrap">${r.finished_at ? secs(dur(r.started_at, r.finished_at)) : active && r.started_at ? html`<span data-since="${parseT(r.started_at)}">…</span>` : '–'}</span>`]),
      ];
    }));
  }

  // ═══ page: overview ═════════════════════════════════════════════════════════
  async function pageOverview(ctx) {
    document.title = 'Overview · World Driver';
    ctx.render(html`<div class="page-head"><h1>Overview</h1><span class="grow"></span><a class="btn" href="#/new">Make an app dynamic</a></div><div id="ov"><p class="loading">Loading…</p></div>`);
    const poll = ctx.poll(load);
    async function load() {
      const [cl, runs, m] = await Promise.all([api('/api/clones'), api('/api/runs'), api('/api/metrics')]);
      if (!ctx.alive) return;
      const live = m.live || [];
      const activeRuns = runs.runs.filter((r) => ACTIVE.has(r.status));
      const queued = Object.values((runs.queue && runs.queue.queued) || {}).reduce((a, v) => a + v.length, 0);
      const starting = cl.clones.some((c) => c.sandbox && c.sandbox.alive && !c.reachable);
      const jobsRunning = (m.jobs || []).filter((j) => j.status === 'running');
      const llm = (m.llm && m.llm.total) || {};
      const st = (m.world && m.world.status) || {};
      const purpose = Object.entries((m.llm && m.llm.by_purpose) || {}).sort((a, b) => b[1].calls - a[1].calls);
      ctx.patch('#ov', html`
        <div class="tiles">
          ${tile('Clones', num(cl.clones.length), `${cl.clones.filter((c) => c.reachable).length} answering${starting ? ' · one starting' : ''}`)}
          ${tile('Live worlds', num(live.length), live.length ? live.map((e) => e.clone).join(', ') : 'none running')}
          ${tile('Task runs active', num(activeRuns.length), `${queued} queued · ${num(runs.runs.length)} in total`)}
          ${tile('World events', num(sumObj(st)), `${num(st.ok || 0)} ok · ${num(st.noop || 0)} no-op${st.failed ? ` · ${num(st.failed)} failed` : ''}`)}
          ${tile('LLM calls', num(llm.calls), `${num(llm.input)} in · ${num(llm.output)} out tokens`)}
          ${tile('LLM cost (estimate)', '≈ ' + money(llm.cost_usd_estimate), `${num(llm.errors || 0)} errors · p50 ${secs(llm.latency_p50)}`)}
        </div>
        ${jobsRunning.length ? html`<div class="card callout info">Jobs running: ${join(jobsRunning.map((j) => html`<a href="${H.job(j.id)}">${j.title}</a>`), ', ')}</div>` : ''}
        <section class="card" aria-labelledby="ov-cl"><div class="card-head"><h2 id="ov-cl">Clones</h2><span class="grow"></span><a href="#/clones" class="small">Clones and repos</a></div>${clonesTable(cl.clones)}</section>
        <div class="grid2">
          <section class="card" aria-labelledby="ov-live"><div class="card-head"><h2 id="ov-live">Live worlds and their queues</h2><span class="grow"></span><a class="small" href="#/metrics/queues">Queues</a></div>
            ${live.length ? html`<div class="stack">${live.map((e) => engineView(e, true))}</div>` : emptyInline('No live world is running. Start one from a clone\'s page (World actions).')}</section>
          <section class="card" aria-labelledby="ov-runs"><div class="card-head"><h2 id="ov-runs">Recent task runs</h2><span class="grow"></span><a class="small" href="#/runs">All runs</a></div>
            ${runsTable(runs.runs.slice(0, 10), { compact: true })}</section>
        </div>
        <section class="card" aria-labelledby="ov-llm"><div class="card-head"><h2 id="ov-llm">LLM usage</h2><span class="grow"></span><a class="small" href="#/metrics/llm">Details</a></div>
          ${purpose.length ? tbl(['Purpose', { t: 'Calls', c: 'num' }, { t: 'Errors', c: 'num' }, { t: 'Input tokens', c: 'num' }, { t: 'Output tokens', c: 'num' }, { t: 'Cost (estimate)', c: 'num' }],
            purpose.map(([k, v]) => [k, num(v.calls), num(v.errors), num(v.input), num(v.output), money(v.cost)]), 'compact') : emptyInline('No LLM calls yet.')}
        </section>`, JSON.stringify([cl, runs, m.live, m.world.status, m.llm.total, m.llm.by_purpose, m.jobs]));
      poll.set(live.length || activeRuns.length || queued || starting || jobsRunning.length);
    }
    await load();
  }

  // ═══ page: clones and repos ═════════════════════════════════════════════════
  async function pageClones(ctx) {
    document.title = 'Clones · World Driver';
    ctx.render(html`<div class="page-head"><h1>Clones</h1><span class="grow"></span><a class="btn primary" href="#/new">Make an app dynamic</a></div>
      <p class="lede">A clone is a registry entry for an RL clone repo; <code>repo@variant</code> names a second copy (for example a task sandbox that uses a task branch's data).</p>
      <div id="cl"><p class="loading">Loading…</p></div>`);
    const poll = ctx.poll(load);
    async function load() {
      const d = await api('/api/clones');
      if (!ctx.alive) return;
      const byRepo = {};
      d.clones.forEach((c) => { (byRepo[c.repo] = byRepo[c.repo] || []).push(c.name); });
      const repos = [...d.repos].sort((a, b) => Number(a.registered) - Number(b.registered) || a.repo.localeCompare(b.repo));
      ctx.patch('#cl', html`
        <section class="card" aria-labelledby="cl-h"><h2 id="cl-h">Registered clones (${d.clones.length})</h2>${clonesTable(d.clones)}</section>
        <section class="card" aria-labelledby="rp-h"><h2 id="rp-h">Repos in ../dynamic-rl (${repos.length})</h2>
          ${repos.length ? tbl(['Repo', 'Registered', 'Frontend', 'Clones', ''], repos.map((r) => [
            html`<strong>${r.repo}</strong>`,
            r.registered ? chip('registered', 'ok') : chip('not registered', 'warn'),
            r.has_frontend ? 'yes' : html`<span class="faint">no (API only)</span>`,
            byRepo[r.repo] ? join(byRepo[r.repo].map((n) => html`<a href="${H.clone(n)}">${n}</a>`), ', ') : html`<span class="faint">–</span>`,
            r.registered ? html`<a class="btn small" href="${H.wizard(r.repo)}">Add a variant…</a>` : html`<a class="btn small primary" href="${H.wizard(r.repo)}">Make dynamic…</a>`,
          ])) : emptyInline('No repos found.')}
        </section>`, JSON.stringify(d));
      poll.set(d.clones.some((c) => (c.sandbox && c.sandbox.alive && !c.reachable) || c.engine || (c.world_proc && c.world_proc.alive)));
    }
    await load();
  }

  // ═══ page: one clone ════════════════════════════════════════════════════════
  const cloneUi = {};
  async function pageClone(ctx, name) {
    const ui = cloneUi[name] || (cloneUi[name] = { showOff: false, logKind: null, apiOnly: false, checkUi: false });
    document.title = name + ' · World Driver';
    let c = null;
    let boostUntil = 0;
    ctx.render(html`
      <div class="crumbs"><a href="#/clones">Clones</a> / ${name}</div>
      <div id="c-head"><p class="loading">Loading…</p></div>
      <div class="grid2">
        <section class="card" aria-labelledby="h-procs">
          <div class="card-head"><h2 id="h-procs">Processes</h2></div>
          <div id="c-procs"></div>
          <p class="hint">Only processes started from this dashboard can be stopped here or show their log. A clone that answers but was started elsewhere is left alone.</p>
          <div id="c-log"></div>
        </section>
        <section class="card" aria-labelledby="h-actions">
          <h2 id="h-actions">World actions</h2>
          <div class="row">
            <button class="btn primary" data-act="open-live">Open live app</button>
            <button class="btn" data-act="job" data-what="init">Init</button>
            <button class="btn" data-act="job" data-what="check">Check</button>
            <button class="btn danger" data-act="job" data-what="reset">Reset world</button>
          </div>
          <label class="check small section-gap"><input type="checkbox" data-change="check-ui" ${ui.checkUi ? 'checked' : ''}> Check also drives the UI (slower)</label>
          <p class="hint">Init discovers the world (people, processes, clock). Check proves that each process changes the app. Reset undoes every world change. Open live app starts the live proxy: pages opened through it update in place.</p>
          <div id="c-live-url" aria-live="polite"></div>
          <div id="c-act-out" aria-live="polite"></div>
          <hr>
          ${worldForm('cw')}
        </section>
      </div>
      <div id="c-jobs" class="section-gap"></div>
      <div id="c-engine"></div>
      <section class="card" id="c-world" aria-label="World"></section>
      <div class="grid2"><section class="card" id="c-branches" aria-label="Task branches"></section><section class="card" id="c-tasks" aria-label="Tasks"></section></div>`);

    const poll = ctx.poll(load);
    async function load() {
      const d = await api('/api/clones');
      if (!ctx.alive) return;
      c = d.clones.find((x) => x.name === name);
      if (!c) { ctx.render(html`<div class="page-head"><h1>${name}</h1></div>${errBox(new Error(name + ' is not registered'))}<p><a href="#/clones">All clones</a></p>`); return; }
      ctx.patch('#c-head', headView(), JSON.stringify([c.reachable, c.engine && c.engine.protect, c.tasks, c.url, c.sandbox_ref, c.pack, c.sandbox && c.sandbox.alive]));
      ctx.patch('#c-procs', procsView(), JSON.stringify([c.reachable, c.sandbox, c.world_proc, c.proxy, !!c.engine, ui]));
      ctx.patch('#c-engine', c.engine ? html`<section class="card" aria-labelledby="h-eng"><h2 id="h-eng">Live world</h2>${engineView(c.engine, false)}</section>` : '', JSON.stringify(c.engine));
      ctx.patch('#c-world', worldView(), JSON.stringify([c.world, ui.showOff]));
      ctx.patch('#c-branches', branchesView(), JSON.stringify(c.branches));
      ctx.patch('#c-tasks', tasksView(), JSON.stringify(c.tasks));
      const form = $('#cw');
      const btn = form && form.querySelector('[type=submit]');
      const worldOn = !!c.engine || !!(c.world_proc && c.world_proc.alive);
      if (btn) {
        btn.disabled = !c.reachable || !c.world.initialised || worldOn;
        btn.title = !c.reachable ? 'Start the sandbox first' : !c.world.initialised ? 'Run Init first' : worldOn ? 'A world is already running' : '';
      }
      if (ui.logKind) await loadLog();
      const starting = c.sandbox && c.sandbox.alive && !c.reachable;
      const logLive = ui.logKind && procOf(ui.logKind) && procOf(ui.logKind).alive;
      poll.set(starting || worldOn || logLive || Date.now() < boostUntil);
    }
    const procOf = (kind) => (kind === 'sandbox' ? c.sandbox : kind === 'world' ? c.world_proc : c.proxy);
    async function loadLog() {
      const kind = ui.logKind;
      if (!kind || !procOf(kind)) { patch('#c-log', ''); return; }
      try {
        const r = await api(API.clone(name) + '/' + kind + '/log');
        if (!ctx.alive || ui.logKind !== kind) return;
        patch('#c-log', html`<div class="card-head section-gap"><h3 style="margin:0">Log: ${kind}</h3><span class="faint small mono">${r.process && r.process.log}</span><span class="grow"></span><button class="btn small" data-act="log-close">Close log</button></div>
          <pre class="log tall" data-sk="plog-${kind}" data-follow="1" tabindex="0" aria-label="${kind} log">${r.log && r.log.length ? r.log.join('\n') : '(empty log)'}</pre>`);
      } catch (e) { patch('#c-log', errBox(e, 'Log')); }
    }
    function headView() {
      const url = safeUrl(c.url);
      return html`<div class="page-head"><h1>${c.name}</h1><span class="chips">${appState(c)}${c.engine ? html`${chip('live world', 'ok')}${protectChip(c.engine.protect)}` : ''}</span><span class="grow"></span>
          <a class="btn" href="${H.tasks(c.name)}">Tasks (${num(c.tasks.total)})</a><a class="btn" href="${H.features(c.name)}">FEATURES.md</a></div>
        <dl class="kv card">
          <dt>Repo</dt><dd>${c.repo}</dd>
          <dt>URL</dt><dd>${url ? html`<a href="${url}" target="_blank" rel="noopener">${url}</a>` : c.url} <span class="faint small">(direct, not live; use Open live app for pages that follow the world)</span></dd>
          <dt>Ports</dt><dd>web ${c.web_port} · api ${c.api_port}</dd>
          <dt>Data</dt><dd>${c.sandbox_ref ? html`<span class="mono" title="${c.sandbox_ref}">${shortRef(c.sandbox_ref)}</span> <span class="faint small">(task sandbox: this branch's data)</span>` : 'the repo\'s own data'}</dd>
          <dt>Pack</dt><dd>${c.pack || html`<span class="faint">guessed by init</span>`}</dd>
        </dl>`;
    }
    function procsView() {
      const rows = [['sandbox', 'Sandbox', c.sandbox], ['world', 'World', c.world_proc], ['proxy', 'Live proxy', c.proxy]];
      return tbl(['Process', 'State', 'Details', 'Actions'], rows.map(([kind, label, p]) => {
        const alive = !!(p && p.alive);
        let state;
        let extra = '';
        const btns = [];
        if (kind === 'sandbox') {
          state = alive ? (c.reachable ? chip('running', 'ok') : chip('starting', 'warn', 'Waiting for the app to answer; the first start installs dependencies')) :
            c.reachable ? chip('running elsewhere', 'info', 'Answers on its port but was not started from this dashboard') : p ? chip('exited', 'muted') : chip('stopped', 'muted');
          if (!alive && !c.reachable) {
            btns.push(html`<button class="btn small primary" data-act="sandbox-start">Start</button>`);
            btns.push(html`<label class="check small"><input type="checkbox" data-change="api-only" ${ui.apiOnly ? 'checked' : ''}> API only</label>`);
          }
        } else if (kind === 'world') {
          state = alive ? (c.engine ? chip('live', 'ok') : chip('starting', 'warn')) : c.engine ? chip('running elsewhere', 'info', 'A live world (wd run) not started from this dashboard') : p ? chip('exited', 'muted') : chip('off', 'muted');
          if (!alive && !c.engine) btns.push(html`<button class="btn small" data-act="focus-world-form">Start…</button>`);
        } else {
          state = alive ? chip('running', 'ok') : p ? chip('exited', 'muted') : chip('off', 'muted');
          const url = alive && p.ports && p.ports.proxy ? `http://localhost:${p.ports.proxy}` : null;
          if (url) extra = html`<a href="${url}" target="_blank" rel="noopener">${url}</a>`;
          if (!alive) btns.push(html`<button class="btn small" data-act="open-live">Start and open</button>`);
        }
        const details = p ? html`${extra}<div class="sub mono">pid ${p.pid} · started ${fmtTime(p.started)}${p.ports && Object.keys(p.ports).length ? ' · ' + Object.entries(p.ports).map(([k, v]) => `${k} ${v}`).join(', ') : ''}</div>
          <div class="sub mono" title="${(p.cmd || []).join(' ')}">${trunc((p.cmd || []).join(' '), 64)}</div>` : html`<span class="faint">${kind === 'sandbox' && c.reachable ? 'started elsewhere' : '–'}</span>`;
        if (alive) btns.push(html`<button class="btn small danger" data-act="proc-stop" data-kind="${kind}">Stop</button>`);
        if (p) btns.push(html`<button class="btn small" data-act="proc-log" data-kind="${kind}" aria-pressed="${ui.logKind === kind ? 'true' : 'false'}">Log</button>`);
        return [html`<strong>${label}</strong>`, state, details, html`<div class="row">${btns}</div>`];
      }), 'compact');
    }
    function worldView() {
      const w = c.world || {};
      if (!w.initialised) return html`<h2>World</h2>${emptyInline(html`Not initialised: there is no world.yaml yet. Start the sandbox, then press <strong>Init</strong>.`)}`;
      const procs = w.processes || [];
      const on = procs.filter((p) => p.enabled), off = procs.filter((p) => !p.enabled);
      const shown = ui.showOff ? procs : on;
      const ov = w.overrides && Object.values(w.overrides).some((v) => v && (typeof v !== 'object' || Object.keys(v).length));
      const ag = w.agent;
      return html`<div class="card-head"><h2>World</h2>${chip('initialised', 'ok')}${readinessChip(w.readiness)}<span class="grow"></span><span class="faint small">generated ${when(w.generated_at)}</span></div>
        <dl class="kv">
          <dt>Category</dt><dd>${w.category || '–'}</dd>
          <dt>Clock</dt><dd>${w.clock || '–'}</dd>
          <dt>Agent user</dt><dd>${ag ? html`<code>${ag.table}.${ag.key} = ${String(ag.id)}</code> <span class="faint small">${ag.source || ''}</span>
            ${(ag.aliases || []).length ? html`<div class="small muted">also: ${join(ag.aliases.map((a) => html`<code>${a.table}</code> ${(a.ids || []).length} rows via ${a.via}`), '; ')}</div>` : ''}` : html`<span class="faint">not found (the world cannot tell the agent from other people)</span>`}</dd>
          <dt>Readiness</dt><dd>${w.readiness ? `${w.readiness.passed} of ${w.readiness.total} checks passed` : 'not checked yet (press Check)'}</dd>
          ${ov ? html`<dt>Overrides</dt><dd><code>${JSON.stringify(w.overrides)}</code></dd>` : ''}
        </dl>
        <div class="card-head section-gap"><h3 style="margin:0">Processes: ${on.length} on, ${off.length} off</h3><span class="grow"></span>
          ${off.length ? html`<label class="check small"><input type="checkbox" data-change="show-off" ${ui.showOff ? 'checked' : ''}> Show the ${off.length} processes that are off</label>` : ''}</div>
        <div class="row small section-gap"><label for="c-fire-where">Aim (optional SQL on the process's table)</label>
          <input id="c-fire-where" class="grow" placeholder="e.g. provider_id = 2710" autocomplete="off"></div>
        <p class="faint small">Fire now: one event of that process right away, fully dynamic. Without an aim it lands mostly
          on things tied to the person (their doctors, their chats), so it shows on their pages.</p>
        ${shown.length ? html`<div class="scroll short" data-sk="wprocs" tabindex="0">${tbl(['Process', 'Kind', 'State', 'Why', ''], shown.map((p) => [html`<code>${p.name}</code>`, p.kind, p.enabled ? chip('on', 'ok') : chip('off', 'muted'), html`<span class="muted">${p.reason || ''}</span>`,
          p.enabled && !['talk', 'cascade'].includes(p.kind) ? html`<button class="btn small" data-act="fire" data-what="${p.name}">Fire now</button>` : '']), 'compact')}</div>` : emptyInline('No processes are on.')}`;
    }
    function branchesView() {
      const b = c.branches || {};
      return html`<div class="card-head"><h2>Task branches</h2>${b.present ? chip('present', 'ok') : chip('none', 'muted')}<span class="grow"></span>
          ${b.present ? html`<button class="btn small" data-act="sync">Sync tasks from branches</button>` : ''}</div>
        ${b.error ? errBox(new Error(b.error)) : ''}
        ${b.present ? tbl(['Branch', 'Commit', 'Date', 'Synced'], b.branches.map((x) => [
          html`<span class="mono small" title="${x.ref}">${shortRef(x.ref)}</span><div class="sub">${x.subject}</div>`,
          html`<span class="mono">${(x.commit || '').slice(0, 10)}</span>`, html`<span class="nowrap">${fmtDate(x.date)}</span>`,
          x.synced ? chip('synced', 'ok') : chip('not synced', 'warn', 'Press Sync to mirror its grader tasks'),
        ]), 'compact') : emptyInline('No atomic-feature-tasks branch in this repo. Tasks can still be generated from an uploaded FEATURES.md.')}
        <div id="c-sync-out"></div>`;
    }
    function tasksView() {
      const t = c.tasks || { total: 0, by_status: {} };
      return html`<div class="card-head"><h2>Tasks</h2><span class="grow"></span><a class="small" href="${H.tasks(c.name)}">Open tasks</a> <a class="small" href="${H.features(c.name)}">FEATURES.md</a></div>
        ${t.total ? html`<p><span class="big-num">${num(t.total)}</span> tasks</p>
          ${tbl(['Runnable', { t: 'Tasks', c: 'num' }, 'Meaning'], Object.entries(t.by_status || {}).map(([k, v]) => [runnableChip(k), num(v), html`<span class="muted small">${RUNNABLE_HELP[k] || ''}</span>`]), 'compact')}`
          : emptyInline(html`No tasks yet. ${c.branches && c.branches.present ? 'Sync them from the task branch, or ' : ''}upload a FEATURES.md and generate some.`)}`;
    }

    const boost = () => { boostUntil = Date.now() + 30000; poll.on(); };
    ctx.actions['open-live'] = (btn) => act(btn, $('#c-live-url'), async () => { await openLive(name, '', $('#c-live-url')); boost(); load(); });
    ctx.actions['sandbox-start'] = (btn) => act(btn, $('#c-act-out'), async () => {
      const r = await api(API.clone(name) + '/sandbox/start', { body: { api_only: ui.apiOnly } });
      if (r.already_running) toast(r.note || 'Already running'); else toast('Sandbox starting: this page follows it until the app answers');
      boostUntil = Date.now() + 15 * 60000;
      poll.on();
      await load();
    });
    ctx.actions['proc-stop'] = (btn) => {
      const kind = btn.dataset.kind;
      if (!confirm(`Stop the ${kind} of ${name}?`)) return;
      act(btn, $('#c-act-out'), async () => { await api(API.clone(name) + '/' + kind + '/stop', { body: {} }); toast(`Stopped the ${kind}`); boost(); await load(); });
    };
    ctx.actions['proc-log'] = (btn) => { ui.logKind = ui.logKind === btn.dataset.kind ? null : btn.dataset.kind; ctx.sigs['#c-procs'] = null; load(); };
    ctx.actions['log-close'] = () => { ui.logKind = null; ctx.sigs['#c-procs'] = null; patch('#c-log', ''); load(); };
    ctx.actions['focus-world-form'] = () => { const f = $('#cw'); if (f) { f.scrollIntoView({ block: 'center' }); f.elements.unprotected.focus(); } };
    ctx.actions.job = (btn) => {
      const what = btn.dataset.what;
      if (what === 'reset' && !confirm(`Reset the world of ${name}? This undoes every change the world made to the app's data.`)) return;
      act(btn, $('#c-act-out'), async () => {
        const job = await api(API.clone(name) + '/do/' + what, { body: what === 'check' ? { ui: ui.checkUi } : {} });
        mountJob(ctx, $('#c-jobs'), job, () => load());
      });
    };
    ctx.actions.fire = (btn) => act(btn, $('#c-act-out'), async () => {
      const where = ($('#c-fire-where') || {}).value || '';
      const job = await api(API.clone(name) + '/fire', { body: { process: btn.dataset.what, where } });
      mountJob(ctx, $('#c-jobs'), job, () => load());
    });
    ctx.actions.sync = (btn) => act(btn, $('#c-sync-out'), async () => {
      const job = await api(API.clone(name) + '/tasks/sync', { body: {} });
      mountJob(ctx, $('#c-jobs'), job, () => load());
    });
    ctx.changes['check-ui'] = (el) => { ui.checkUi = el.checked; };
    ctx.changes['api-only'] = (el) => { ui.apiOnly = el.checked; };
    ctx.changes['show-off'] = (el) => { ui.showOff = el.checked; ctx.patch('#c-world', worldView(), JSON.stringify([c.world, ui.showOff])); };
    ctx.submits['world-start'] = (form) => {
      const out = form.querySelector('.out');
      act(form.querySelector('[type=submit]'), out, async () => {
        const body = worldBody(form);
        await api(API.clone(name) + '/world/start', { body });
        patch(out, html`<p class="okmsg">World starting (${body.unprotected ? 'fully dynamic' : 'protected'}, busy ×${body.busy}). Its live status appears below.</p>`);
        boost();
        await load();
      });
    };
    await load();
  }

  // ═══ page: make an app dynamic (wizard) ═════════════════════════════════════
  const wiz = { repo: '', variant: '', ref: '', pack: '' };
  async function pageWizard(ctx) {
    document.title = 'Make an app dynamic · World Driver';
    let data = await api('/api/clones');
    if (ctx.params.get('repo')) { wiz.repo = ctx.params.get('repo'); wiz.variant = ctx.params.get('variant') || ''; }
    if (!data.repos.some((r) => r.repo === wiz.repo)) wiz.repo = ((data.repos.find((r) => !r.registered) || data.repos[0]) || {}).repo || '';
    const nameOf = () => (wiz.variant.trim() ? `${wiz.repo}@${wiz.variant.trim()}` : wiz.repo);
    const cloneOf = () => data.clones.find((c) => c.name === nameOf());
    let waitUntil = 0;
    const unreg = data.repos.filter((r) => !r.registered), reg = data.repos.filter((r) => r.registered);
    const opt = (r) => html`<option value="${r.repo}" ${r.repo === wiz.repo ? 'selected' : ''}>${r.repo}${r.has_frontend ? '' : ' (no frontend)'}</option>`;
    const step = (n, title, hint, body) => html`<section class="card wstep" id="ws${n}" aria-labelledby="ws${n}-h"><div class="n" id="ws${n}-n" aria-hidden="true">${n}</div><div>
      <h2 id="ws${n}-h">${n}. ${title}</h2><p class="hint">${hint}</p><div id="ws${n}-state" class="section-gap"></div>${body}<div id="ws${n}-out" aria-live="polite"></div></div></section>`;
    ctx.render(html`
      <div class="page-head"><h1>Make an app dynamic</h1></div>
      <p class="lede">Six steps take a clone repo to a live, dynamic app: register it, start a sandbox copy, let the World Driver discover its world, prove the world changes the app, start the world, and open the app through the live proxy. Each step shows its result; steps already done are marked.</p>
      <div class="steps">
        ${step(1, 'Register', 'Adds the clone to clones.yaml with free ports.', html`<form data-submit="register" class="section-gap">
          <div class="fields">
            <div class="field"><label for="w-repo">Repo</label><select id="w-repo" name="repo" data-change="w-field">
              ${unreg.length ? html`<optgroup label="Not registered yet">${unreg.map(opt)}</optgroup>` : ''}
              ${reg.length ? html`<optgroup label="Registered (add a variant)">${reg.map(opt)}</optgroup>` : ''}</select></div>
            <div class="field"><label for="w-variant">Variant (optional)</label><input id="w-variant" name="variant" type="text" size="12" value="${wiz.variant}" placeholder="e.g. tasks" data-input="w-field"></div>
            <div class="field"><label for="w-ref">Data ref (optional)</label><input id="w-ref" name="ref" type="text" class="wide" list="w-refs" value="${wiz.ref}" placeholder="refs/remotes/origin/atomic-feature-tasks/…" data-input="w-field"><datalist id="w-refs"></datalist></div>
            <div class="field"><label for="w-pack">Pack (optional)</label><input id="w-pack" name="pack" type="text" size="10" value="${wiz.pack}" placeholder="guessed" data-input="w-field"></div>
          </div>
          <p class="hint">The clone will be named <code id="w-name"></code>. A variant registers a second copy of the same repo (for example <code>rl_zocdoc@tasks</code>). The data ref is a git ref whose data the sandbox uses, usually one of the repo's atomic-feature-tasks branches, so branch tasks run on the data they were written for; leave it empty for the repo's own data. <span id="w-refhint"></span></p>
          <div class="row section-gap"><button class="btn primary" type="submit" id="w-reg">Register</button></div>
        </form>`)}
        ${step(2, 'Start sandbox', 'A disposable running copy of the clone. The first start installs dependencies and can take a few minutes; this page follows it until the app answers.', html`<div class="row">
          <button class="btn primary" data-act="w-sandbox" id="w-sb">Start sandbox</button><label class="check small"><input type="checkbox" id="w-apionly"> API only (no frontend)</label></div><div id="ws2-log"></div>`)}
        ${step(3, 'Init', 'Discovers the world: who the agent is, which tables other people change, the clock.', html`<button class="btn primary" data-act="w-job" data-what="init" id="w-init">Run init</button>`)}
        ${step(4, 'Check', 'Proves each world process really changes the app (readiness).', html`<div class="row"><button class="btn primary" data-act="w-job" data-what="check" id="w-check">Run check</button><label class="check small"><input type="checkbox" id="w-checkui"> also drive the UI (slower)</label></div>`)}
        ${step(5, 'Start world', 'Simulated other people and time start changing the app\'s data.', worldForm('ww'))}
        ${step(6, 'Open live app', 'Starts the live proxy; pages opened through it update in place as the world changes.', html`<button class="btn primary" data-act="w-live" id="w-live">Open live app</button>`)}
      </div>`);

    const poll = ctx.poll(reload);
    async function reload() {
      data = await api('/api/clones');
      if (!ctx.alive) return;
      refresh();
      const c = cloneOf();
      if (c && c.sandbox && c.sandbox.alive && !c.reachable) await sandboxLog(c);
      const waiting = c && ((c.sandbox && c.sandbox.alive && !c.reachable) || (c.world_proc && c.world_proc.alive && !c.engine));
      poll.set(waiting || Date.now() < waitUntil);
    }
    async function sandboxLog(c) {
      try {
        const r = await api(API.clone(c.name) + '/sandbox/log');
        if (ctx.alive) patch('#ws2-log', html`<pre class="log section-gap" data-sk="wsb" data-follow="1" tabindex="0" aria-label="Sandbox log">${(r.log || []).slice(-40).join('\n') || '(no output yet)'}</pre>`);
      } catch (e) { /* the log is optional */ }
    }
    function refresh() {
      const c = cloneOf();
      const name = nameOf();
      $('#w-name').textContent = name || '(pick a repo)';
      const refs = [...new Set(data.clones.filter((x) => x.repo === wiz.repo).flatMap((x) => ((x.branches && x.branches.branches) || []).map((b) => b.ref)))];
      patch('#w-refs', html`${refs.map((r) => html`<option value="${r}"></option>`)}`);
      $('#w-refhint').textContent = refs.length ? `Known task branches of ${wiz.repo}: ${refs.map(shortRef).join(', ')} (pick one from the list).` : 'Branches are listed here once the repo is registered (its clone page shows them).';
      const regBtn = $('#w-reg');
      regBtn.disabled = !wiz.repo || !!c;
      regBtn.textContent = c ? 'Already registered' : 'Register';
      const up = !!(c && c.reachable);
      const starting = !!(c && c.sandbox && c.sandbox.alive && !c.reachable);
      const init = !!(c && c.world && c.world.initialised);
      const rd = init ? c.world.readiness : null;
      const worldOn = !!(c && (c.engine || (c.world_proc && c.world_proc.alive)));
      const proxyOn = !!(c && c.proxy && c.proxy.alive);
      const procs = init ? c.world.processes || [] : [];
      const states = [
        [!!c, c ? html`${chip('done', 'ok')} Registered as <a href="${H.clone(c.name)}">${c.name}</a> at <span class="mono">${c.url}</span>${c.sandbox_ref ? html`, data from <span class="mono">${shortRef(c.sandbox_ref)}</span>` : ''}.` : html`<span class="muted">Not registered yet.</span>`],
        [up, up ? html`${chip('done', 'ok')} The app answers at <span class="mono">${c.url}</span>${c.sandbox ? '' : ' (started elsewhere)'}.` : starting ? html`${chip('starting', 'warn')} Waiting for the app to answer… (started ${ago(c.sandbox.started)})` : html`<span class="muted">${c ? 'Not running.' : 'Register first.'}</span>`],
        [init, init ? html`${chip('done', 'ok')} World discovered ${ago(c.world.generated_at)}: ${procs.filter((p) => p.enabled).length} of ${procs.length} processes on, category ${c.world.category || '–'}, clock ${c.world.clock || '–'}.` : html`<span class="muted">${up ? 'Not initialised yet.' : 'Needs the sandbox running.'}</span>`],
        [!!rd, rd ? html`${readinessChip(rd)} ${rd.passed} of ${rd.total} processes proven to change the app.` : html`<span class="muted">${init ? 'Not checked yet.' : 'Needs init first.'}</span>`],
        [worldOn, worldOn ? (c.engine ? html`${chip('live', 'ok')} ${protectChip(c.engine.protect)} ${num(sumObj(c.engine.fired))} events fired so far. <a href="${H.clone(c.name)}">Follow it on the clone page</a>.` : html`${chip('starting', 'warn')} The world process is starting…`) : html`<span class="muted">${init ? 'Not running.' : 'Needs init first.'}</span>`],
        [proxyOn, proxyOn ? html`${chip('running', 'ok')} <a href="http://localhost:${c.proxy.ports.proxy}" target="_blank" rel="noopener">http://localhost:${c.proxy.ports.proxy}</a>` : html`<span class="muted">Not started.</span>`],
      ];
      const firstOpen = states.findIndex((s) => !s[0]);
      states.forEach(([done, text], i) => {
        const sec = $('#ws' + (i + 1));
        sec.classList.toggle('done', done);
        sec.classList.toggle('current', i === firstOpen);
        patch('#ws' + (i + 1) + '-state', text);
      });
      $('#w-sb').disabled = !c || up || starting;
      $('#w-init').disabled = !up;
      $('#w-check').disabled = !up || !init;
      const wb = $('#ww [type=submit]');
      wb.disabled = !up || !init || worldOn;
      $('#w-live').disabled = !c || !up;
    }

    ctx.changes['w-field'] = (el) => { wiz[el.name] = el.value; refresh(); };
    ctx.inputs['w-field'] = (el) => { wiz[el.name] = el.value; refresh(); };
    ctx.submits.register = (form) => act($('#w-reg'), $('#ws1-out'), async () => {
      const body = { repo: wiz.repo };
      if (wiz.variant.trim()) body.variant = wiz.variant.trim();
      if (wiz.ref.trim()) body.ref = wiz.ref.trim();
      if (wiz.pack.trim()) body.pack = wiz.pack.trim();
      const r = await api('/api/clones/register', { body });
      patch('#ws1-out', html`<p class="okmsg">Registered <strong>${r.registered}</strong> at <span class="mono">${r.url}</span>.</p>`);
      await reload();
    });
    ctx.actions['w-sandbox'] = (btn) => act(btn, $('#ws2-out'), async () => {
      const r = await api(API.clone(nameOf()) + '/sandbox/start', { body: { api_only: $('#w-apionly').checked } });
      patch('#ws2-out', r.already_running ? html`<p class="okmsg">${r.note || 'Already running.'}</p>` : html`<p class="okmsg">Sandbox process started (pid ${r.started && r.started.pid}). Waiting for the app to answer…</p>`);
      waitUntil = Date.now() + 15 * 60000;
      await reload();
    });
    ctx.actions['w-job'] = (btn) => {
      const what = btn.dataset.what;
      const n = what === 'init' ? 3 : 4;
      act(btn, $('#ws' + n + '-out'), async () => {
        const job = await api(API.clone(nameOf()) + '/do/' + what, { body: what === 'check' ? { ui: $('#w-checkui').checked } : {} });
        mountJob(ctx, $('#ws' + n + '-out'), job, () => reload());
      });
    };
    ctx.submits['world-start'] = (form) => act(form.querySelector('[type=submit]'), $('#ws5-out'), async () => {
      const body = worldBody(form);
      const r = await api(API.clone(nameOf()) + '/world/start', { body });
      patch('#ws5-out', html`<p class="okmsg">World process started (pid ${r.started && r.started.pid}).</p>`);
      waitUntil = Date.now() + 60000;
      await reload();
    });
    ctx.actions['w-live'] = (btn) => act(btn, $('#ws6-out'), async () => { await openLive(nameOf(), '', $('#ws6-out')); await reload(); });
    refresh();
    const c0 = cloneOf();
    poll.set(c0 && ((c0.sandbox && c0.sandbox.alive && !c0.reachable) || (c0.world_proc && c0.world_proc.alive && !c0.engine)));
  }

  // ═══ pages: tasks index, tasks of a clone, one task ═════════════════════════
  async function pageTasksIndex(ctx) {
    document.title = 'Tasks · World Driver';
    const d = await api('/api/clones');
    ctx.render(html`<div class="page-head"><h1>Tasks</h1></div>
      <p class="lede">Grader tasks per clone: mirrored from the repo's atomic-feature-tasks branches, or generated from a FEATURES.md. Pick a clone.</p>
      <section class="card">${d.clones.length ? tbl(['Clone', 'Tasks', 'Task branch', 'App', ''], d.clones.map((c) => [
        html`<a href="${H.tasks(c.name)}"><strong>${c.name}</strong></a>`, tasksCell(c), branchCell(c.branches), appState(c),
        html`<a class="small" href="${H.features(c.name)}">FEATURES.md</a>`])) : empty('No clones registered yet.')}</section>`);
  }

  const taskUi = {};
  async function pageTasks(ctx, clone) {
    const ui = taskUi[clone] || (taskUi[clone] = { q: '', source: '', status: '', verdict: '', sel: new Set() });
    document.title = 'Tasks: ' + clone + ' · World Driver';
    let data = await api(API.clone(clone) + '/tasks');
    const opts = (vals, curv, labelFn) => vals.map((v) => html`<option value="${v}" ${v === curv ? 'selected' : ''}>${labelFn ? labelFn(v) : v}</option>`);
    const uniq = (f) => [...new Set(data.tasks.map(f).filter((x) => x != null))].sort();
    ctx.render(html`
      <div class="crumbs"><a href="#/tasks">Tasks</a> / <a href="${H.clone(clone)}">${clone}</a></div>
      <div class="page-head"><h1>Tasks: ${clone}</h1><span class="grow"></span>
        <button class="btn" data-act="sync">Sync tasks from branches</button><a class="btn" href="${H.features(clone)}">FEATURES.md</a><a class="btn" href="${H.clone(clone)}">Clone</a></div>
      <div id="t-status"></div>
      <div id="t-branches"></div>
      <div id="t-jobs"></div>
      <div id="t-queue"></div>
      <section class="card" aria-labelledby="t-h">
        <div class="card-head"><h2 id="t-h">Tasks</h2><span class="muted" id="t-count" aria-live="polite"></span></div>
        <form class="filters" role="search" aria-label="Filter tasks" data-submit="noop">
          <div class="field"><label for="t-q">Search feature or instructions</label><input id="t-q" type="search" value="${ui.q}" data-input="t-filter" name="q" placeholder="e.g. booking"></div>
          <div class="field"><label for="t-src">Source</label><select id="t-src" name="source" data-change="t-filter"><option value="">all</option>${opts(uniq((t) => t.source), ui.source, shortSource)}</select></div>
          <div class="field"><label for="t-st">Runnable</label><select id="t-st" name="status" data-change="t-filter"><option value="">all</option>${opts(uniq((t) => t.runnable && t.runnable.status), ui.status)}</select></div>
          <div class="field"><label for="t-v">Last verdict</label><select id="t-v" name="verdict" data-change="t-filter"><option value="">any</option><option value="__never" ${ui.verdict === '__never' ? 'selected' : ''}>never run</option><option value="__failed" ${ui.verdict === '__failed' ? 'selected' : ''}>any failure</option>${opts(uniq((t) => t.last_run && t.last_run.verdict), ui.verdict)}</select></div>
          <button class="btn small" type="button" data-act="t-clear">Clear filters</button>
        </form>
        <div id="t-table"></div>
      </section>
      ${runPanel('rp', '')}`);

    function filtered() {
      const q = ui.q.trim().toLowerCase();
      return data.tasks.filter((t) => {
        if (ui.source && t.source !== ui.source) return false;
        if (ui.status && (t.runnable && t.runnable.status) !== ui.status) return false;
        if (ui.verdict === '__never' && t.last_run) return false;
        if (ui.verdict === '__failed' && !(t.last_run && String(t.last_run.verdict || '').startsWith('failed'))) return false;
        if (ui.verdict && !ui.verdict.startsWith('__') && !(t.last_run && t.last_run.verdict === ui.verdict)) return false;
        if (q && !`${t.feature} ${t.instructions} ${t.id}`.toLowerCase().includes(q)) return false;
        return true;
      });
    }
    function lastRunCell(lr) {
      if (!lr) return html`<span class="faint">never run</span>`;
      return html`<a href="${H.run(lr.id)}">${lr.verdict ? verdictChip(lr.verdict) : chip(lr.status)}</a>
        <div class="sub">after ${rew(lr.after)} · static ${rew(lr.static)}${lr.impact ? html` · ${impactChip(lr.impact)}` : ''}</div><div class="sub">${lr.finished_at ? ago(lr.finished_at) : lr.status}</div>`;
    }
    function renderTable() {
      const list = filtered();
      const known = new Set(data.tasks.map((t) => t.id));
      [...ui.sel].forEach((id) => { if (!known.has(id)) ui.sel.delete(id); });
      const allSel = list.length && list.every((t) => ui.sel.has(t.id));
      $('#t-count').textContent = `showing ${list.length} of ${data.tasks.length}`;
      patch('#t-table', list.length ? html`<div class="tw"><table class="t"><thead><tr>
          <th scope="col" class="check"><input type="checkbox" data-change="t-all" ${allSel ? 'checked' : ''} aria-label="Select all shown tasks"></th>
          <th scope="col">Feature and instructions</th><th scope="col">Runnable</th><th scope="col">Source</th><th scope="col">Tables</th><th scope="col">Last run</th></tr></thead><tbody>
          ${list.map((t) => { const rn = t.runnable || {}; return html`<tr>
            <td class="check"><input type="checkbox" data-change="t-sel" value="${t.id}" ${ui.sel.has(t.id) ? 'checked' : ''} aria-label="Select: ${t.feature || t.id}"></td>
            <td class="wrap"><a href="${H.task(clone, t.id)}"><strong>${t.feature || '(no feature)'}</strong></a>
              <div class="sub clamp2" title="${t.instructions || ''}">${t.instructions || ''}</div>
              <div class="sub mono faint">${t.id.slice(0, 8)} · ${t.kind || '–'} · ${t.category || '–'}${t.starting_url ? ' · ' + t.starting_url : ''}</div></td>
            <td>${runnableChip(rn.status)}${rn.status && rn.status !== 'ok' ? html`<div class="sub">${rn.why || RUNNABLE_HELP[rn.status] || ''}</div>${(rn.missing || []).length ? html`<div class="sub">missing: ${join(rn.missing.map((m) => html`<code>${String(m)}</code>`), ' ')}</div>` : ''}` : ''}</td>
            <td class="small nowrap" title="${t.source || ''}">${trunc(shortSource(t.source), 30)}</td>
            <td>${join((t.tables || []).map((x) => html`<code>${x}</code>`), ' ')}</td>
            <td>${lastRunCell(t.last_run)}</td></tr>`; })}
        </tbody></table></div>` : emptyInline(data.tasks.length ? 'No task matches these filters.' : html`No tasks for this clone yet. ${data.branches && data.branches.present ? 'Press "Sync tasks from branches", or ' : ''}<a href="${H.features(clone)}">upload a FEATURES.md and generate tasks</a>.`));
      updateCount();
    }
    function updateCount() {
      const n = ui.sel.size;
      const el = $('#rp-count');
      if (el) el.textContent = n ? `${plural(n, 'task')} selected` : 'Select tasks in the table';
      const btn = $('#rp [type=submit]');
      if (btn) btn.textContent = n > 1 ? `Queue ${n} runs` : 'Queue run';
    }
    function renderBranches() {
      const b = data.branches || {};
      patch('#t-branches', b.present ? html`<p class="small muted">Task branches: ${join(b.branches.map((x) => html`<span class="mono">${shortRef(x.ref)}</span> ${x.synced ? chip('synced', 'ok') : chip('not synced', 'warn', 'Press Sync tasks from branches')}`), ' · ')}</p>`
        : html`<p class="small muted">No atomic-feature-tasks branch in this repo: tasks come from a FEATURES.md.</p>`);
    }
    async function loadQueue() {
      const runs = await api('/api/runs');
      if (!ctx.alive) return false;
      const mine = runs.runs.filter((r) => r.clone === clone && ACTIVE.has(r.status));
      const queued = (runs.queue.queued && runs.queue.queued[clone]) || [];
      ctx.patch('#t-queue', mine.length || queued.length ? html`<div class="card callout info"><strong>Runs on this clone now:</strong>
        ${join(mine.map((r) => html`<a href="${H.run(r.id)}">${r.task.feature || r.id}</a> ${chip(r.status)} <span class="phase small">${r.phase || ''}</span>`), ' · ')}
        ${queued.length ? html` <span class="muted">(${plural(queued.length, 'run')} waiting in the queue)</span>` : ''}</div>` : '', JSON.stringify([mine.map((r) => [r.id, r.status, r.phase]), queued]));
      return mine.length > 0 || queued.length > 0;
    }
    let wasBusy = false;
    const poll = ctx.poll(async () => {
      const busy = await loadQueue();
      if (wasBusy && !busy) { data = await api(API.clone(clone) + '/tasks'); if (ctx.alive) renderTable(); }
      wasBusy = busy;
      poll.set(busy);
    });

    ctx.inputs['t-filter'] = (el) => { ui[el.name] = el.value; renderTable(); };
    ctx.changes['t-filter'] = (el) => { ui[el.name] = el.value; renderTable(); };
    ctx.submits.noop = () => {};
    ctx.actions['t-clear'] = () => { ui.q = ''; ui.source = ''; ui.status = ''; ui.verdict = ''; ['#t-q', '#t-src', '#t-st', '#t-v'].forEach((s) => { $(s).value = ''; }); renderTable(); };
    ctx.changes['t-sel'] = (el) => { if (el.checked) ui.sel.add(el.value); else ui.sel.delete(el.value); renderTable(); };
    ctx.changes['t-all'] = (el) => { filtered().forEach((t) => { if (el.checked) ui.sel.add(t.id); else ui.sel.delete(t.id); }); renderTable(); };
    ctx.actions.sync = (btn) => act(btn, $('#t-jobs'), async () => {
      const job = await api(API.clone(clone) + '/tasks/sync', { body: {} });
      mountJob(ctx, $('#t-jobs'), job, async () => { data = await api(API.clone(clone) + '/tasks'); if (ctx.alive) { renderBranches(); renderTable(); } });
    });
    wireRunPanel(ctx, clone, () => data.tasks.filter((t) => ui.sel.has(t.id)).map((t) => t.id));
    renderBranches();
    renderTable();
    syncRunPanel($('#rp'));
    api('/api/clones').then((cl) => {
      const c = cl.clones.find((x) => x.name === clone);
      if (!ctx.alive || !c) return;
      ctx.patch('#t-status', !c.reachable ? html`<div class="card callout bad"><strong>${clone} is not running</strong> at <span class="mono">${c.url}</span>: start its sandbox on the <a href="${H.clone(clone)}">clone page</a> before queueing runs.</div>`
        : c.world_proc && c.world_proc.alive ? html`<div class="card callout"><strong>A live world started from this dashboard runs on ${clone}.</strong> Task runs are refused until you stop it on the <a href="${H.clone(clone)}">clone page</a> (each run starts its own world).</div>` : '');
    }).catch(() => {});
    wasBusy = await loadQueue();
    poll.set(wasBusy);
  }

  async function pageTask(ctx, clone, id) {
    const d = await api(API.clone(clone) + '/tasks/' + enc(id));
    const t = d.task;
    document.title = (t.feature || id) + ' · World Driver';
    const rn = t.runnable || {};
    const rows = Object.entries(t.rows || {});
    const fileOrder = ['grader.py', 'task.json', 'auxiliary_data.json', 'check.json'];
    const files = Object.keys(d.files || {}).sort((a, b) => fileOrder.indexOf(a) - fileOrder.indexOf(b));
    ctx.render(html`
      <div class="crumbs"><a href="#/tasks">Tasks</a> / <a href="${H.tasks(clone)}">${clone}</a> / <span class="mono">${id.slice(0, 8)}</span></div>
      <div class="page-head"><h1>${t.feature || id}</h1><span class="chips">${runnableChip(rn.status)}${t.kind ? chip(t.kind, 'outline') : ''}${t.category ? chip(t.category, 'outline') : ''}</span></div>
      ${rn.status && rn.status !== 'ok' ? html`<div class="card callout${rn.status === 'partial' ? '' : ' bad'}"><strong>${rn.status}:</strong> ${rn.why || RUNNABLE_HELP[rn.status] || ''}${(rn.missing || []).length ? html` Missing: ${join(rn.missing.map((m) => html`<code>${String(m)}</code>`), ' ')}` : ''}</div>` : ''}
      <div class="grid2">
        <section class="card" aria-labelledby="ti-h"><h2 id="ti-h">Instructions</h2><p class="pre-wrap">${t.instructions || '(none)'}</p>
          <dl class="kv small section-gap"><dt>Starts at</dt><dd><code>${t.starting_url || '/'}</code></dd><dt>Source</dt><dd>${shortSource(t.source)}</dd><dt>Id</dt><dd class="mono">${t.id}</dd>
            ${(t.extra_features || []).length ? html`<dt>Also covers</dt><dd>${t.extra_features.join(', ')}</dd>` : ''}
            ${(t.also_in || []).length ? html`<dt>Also in</dt><dd>${t.also_in.map(String).join(', ')}</dd>` : ''}</dl>
          ${t.simplified ? html`<details class="section-gap"><summary>Simplified instructions</summary><p class="pre-wrap">${t.simplified}</p></details>` : ''}</section>
        <section class="card" aria-labelledby="tc-h"><h2 id="tc-h">Grader criteria</h2>
          ${(t.criteria || []).length ? html`<ol>${t.criteria.map((c) => html`<li>${c}</li>`)}</ol>` : html`<p class="muted">None listed.</p>`}
          <h3>Rows it names</h3>${rows.length ? tbl(['Table', 'Ids'], rows.map(([tb, ids]) => [html`<code>${tb}</code>`, join((ids || []).map((x) => html`<span class="mono">${String(x)}</span>`), ', ')]), 'compact') : html`<p class="muted small">None found.</p>`}
          <h3>Tables it checks</h3><p>${(t.tables || []).length ? join(t.tables.map((x) => html`<code>${x}</code>`), ' ') : html`<span class="muted small">none found</span>`}</p></section>
      </div>
      <section class="card" aria-labelledby="tr-h"><h2 id="tr-h">Runs of this task (${d.runs.length})</h2>
        ${d.runs.length ? tbl(['Run', 'Status', 'Verdict', 'Finished'], d.runs.map((r) => [html`<a class="mono" href="${H.run(r.id)}">${r.id}</a>`, chip(r.status), r.verdict ? verdictChip(r.verdict) : '–', when(r.finished_at)]), 'compact') : emptyInline('Never run.')}</section>
      ${runPanel('rp', '1 task')}
      <section class="card" aria-labelledby="tf-h"><h2 id="tf-h">Files</h2>
        ${files.length ? files.map((f) => html`<details data-k="f-${f}" ${f === 'grader.py' ? 'open' : ''} class="section-gap"><summary class="mono">${f}</summary>${codeLines(d.files[f])}</details>`) : emptyInline('No files.')}
        ${t.dir ? html`<p class="hint section-gap mono">${t.dir}</p>` : ''}</section>`);
    wireRunPanel(ctx, clone, () => [t.id]);
    syncRunPanel($('#rp'));
  }

  // ═══ page: one task run ═════════════════════════════════════════════════════
  const runUi = {};
  async function pageRun(ctx, id) {
    const ui = runUi[id] || (runUi[id] = { attempt: 'all', who: 'all', noops: false, limit: 300, hitsAll: false, liveUrl: null });
    ctx.render(html`<div id="r"><p class="loading">Loading…</p></div>`);
    let run = null, sig = '';
    const poll = ctx.poll(load);
    async function load() {
      run = await api('/api/runs/' + enc(id));
      if (!ctx.alive) return;
      document.title = `${run.verdict || run.status} · ${(run.task && run.task.feature) || id} · World Driver`;
      const s = JSON.stringify(run);
      if (s !== sig) { sig = s; draw(); }
      poll.set(ACTIVE.has(run.status));
    }
    const draw = () => patch('#r', runView(run, ui));
    ctx.actions.cancel = (btn) => {
      if (!confirm('Cancel this run? Its changes are undone.')) return;
      act(btn, null, async () => { await api('/api/runs/' + enc(id) + '/cancel', { body: {} }); toast('Cancel requested'); await load(); });
    };
    ctx.actions.grade = (btn) => act(btn, null, async () => { await api('/api/runs/' + enc(id) + '/grade', { body: {} }); toast('Grading now'); poll.on(); await load(); });
    ctx.actions['open-task'] = (btn) => act(btn, null, async () => {
      const url = await openLive(run.clone, (run.task && run.task.starting_url) || '/', null);
      if (url) { ui.liveUrl = url; draw(); }
    });
    ctx.changes['tl-attempt'] = (el) => { ui.attempt = el.value; draw(); };
    ctx.changes['tl-who'] = (el) => { ui.who = el.value; draw(); };
    ctx.changes['tl-noops'] = (el) => { ui.noops = el.checked; draw(); };
    ctx.actions['tl-more'] = () => { ui.limit += 500; draw(); };
    ctx.actions['hits-all'] = () => { ui.hitsAll = true; draw(); };
    await load();
  }

  function rewardBox(label, v) {
    return html`<div class="reward"><div class="v ${v == null ? 'muted' : v >= 1 ? 'ok' : 'bad'}">${rew(v)}</div><div class="k">${label}</div></div>`;
  }
  function runView(r, ui) {
    const active = ACTIVE.has(r.status);
    const t = r.task || {};
    const before = r.before && r.before.reward, after = r.after && r.after.reward;
    const stat = r.static && r.static.grade ? r.static.grade.reward : null;
    const human = r.doer === 'human';
    return html`
      <div class="crumbs"><a href="#/runs">Task runs</a> / <a href="${H.clone(r.clone)}">${r.clone}</a> / <span class="mono">${r.id}</span></div>
      <section class="card" aria-label="Run summary">
        <div class="run-head">
          <div>
            <h1>${t.feature || t.id || r.id}</h1>
            <div class="row section-gap">${r.verdict ? verdictChip(r.verdict, true) : ''}${chip(r.status)}${r.verdict ? html`<span class="muted small">${VERDICT_HELP[r.verdict] || ''}</span>` : ''}</div>
            ${r.phase && r.phase !== r.status ? html`<p class="phase">${r.phase}</p>` : ''}
            <p class="small muted">${human ? 'done by hand' : 'API agent'} · world ${r.world ? html`on, aim <strong>${r.aim}</strong>, busy ×${r.busy}` : 'off'} · seed ${r.seed == null ? '–' : r.seed} · static baseline ${r.static_baseline ? 'on' : 'off'}${r.aimed_events != null ? ` · ${num(r.aimed_events)} aimed events` : ''}
              · <a href="${H.task(r.clone, t.id)}">task</a>${r.world_run_id ? html` · <a href="${H.worldRun(r.world_run_id)}">world run</a>` : ''}</p>
            <p class="small faint">queued ${fmtTime(r.queued_at)}${r.started_at ? ` · started ${fmtTime(r.started_at)}` : ''}${r.finished_at ? ` · finished ${fmtTime(r.finished_at)} · took ${secs(dur(r.started_at, r.finished_at))}` : ''}${!r.finished_at && r.started_at ? html` · running for <span data-since="${parseT(r.started_at)}">${secs(dur(r.started_at))}</span>` : ''}</p>
          </div>
          <div class="stack">
            <div class="rewards" role="group" aria-label="Grader rewards">${rewardBox('Before', before)}<span class="arrow" aria-hidden="true">→</span>${rewardBox(r.world ? 'After (world on)' : 'After', after)}${r.static_baseline || stat != null ? rewardBox('Static baseline', stat) : ''}</div>
            ${active ? html`<div class="row end"><button class="btn danger" data-act="cancel">Cancel run</button></div>` : ''}
          </div>
        </div>
        ${r.error ? html`<div class="err" role="alert"><strong>Run failed:</strong> ${r.error}${r.traceback ? html`<details data-k="tb"><summary>Traceback</summary><pre>${r.traceback}</pre></details>` : ''}</div>` : ''}
        ${r.undo_error ? html`<div class="err" role="alert"><strong>Undo failed:</strong> ${r.undo_error}</div>` : ''}
      </section>
      ${human && r.status === 'waiting-for-person' ? html`<section class="card callout human" aria-labelledby="hum-h">
          <h2 id="hum-h">Your turn: do this task in the live app</h2>
          <p class="pre-wrap">${t.instructions || ''}</p>
          <p class="small muted">It starts at <code>${t.starting_url || '/'}</code>.${r.world ? ' The world is running: other people and time keep changing the data while you work.' : ''}</p>
          <div class="actions"><button class="btn" data-act="open-task">Open the task page (live)</button>${ui.liveUrl ? html`<a href="${ui.liveUrl}" target="_blank" rel="noopener" class="mono small">${ui.liveUrl}</a>` : ''}</div>
          <div class="actions"><button class="btn primary big" data-act="grade">I'm done — grade it</button></div>
        </section>` : human && active ? html`<div class="card callout info">This run is done by hand. When it reaches <strong>waiting-for-person</strong>, this page shows the task and a button to grade it.</div>` : ''}
      <div class="grid2">
        <section class="card" aria-label="Why">${explanationView(r)}</section>
        <section class="card" aria-label="Grader criteria">${criteriaView(r)}</section>
      </div>
      <section class="card" aria-label="World impact">${impactView(r, ui)}</section>
      <section class="card" aria-label="Timeline">${timelineView(r, ui)}</section>
      <section class="card" aria-label="FEATURES.md suggestion">${suggestionView(r)}</section>
      <div class="grid2">
        <section class="card" aria-label="Changes by table">${changesView(r)}</section>
        <section class="card" aria-label="Final answer">${answerView(r)}</section>
      </div>`;
  }
  function explanationView(r) {
    const e = r.explanation;
    if (!e) {
      return html`<h2>Why</h2><p class="muted">${ACTIVE.has(r.status) ? 'The explanation comes after grading.' : 'No explanation for this run (explain was off, the run stopped early, or there is no LLM key).'}</p>`;
    }
    return html`<div class="card-head"><h2>Why</h2>${e.verdict ? chip('LLM: ' + e.verdict, null, 'The explainer\'s reading. The computed verdict at the top compares the runs and is the reliable one.') : ''}</div>
      <p class="pre-wrap">${e.why || ''}</p>
      ${(e.evidence || []).length ? html`<h3>Evidence</h3><ul>${e.evidence.map((x) => html`<li>${typeof x === 'string' ? x : JSON.stringify(x)}</li>`)}</ul>` : ''}
      ${e.raw ? html`<details data-k="exraw"><summary>Raw LLM answer</summary><pre class="text">${e.raw}</pre></details>` : ''}`;
  }
  function criteriaView(r) {
    const cols = [['Before', r.before], [r.world ? 'After (world on)' : 'After', r.after]];
    if (r.static_baseline || r.static) cols.push(['Static', r.static && r.static.grade]);
    const names = [];
    (r.task && r.task.criteria ? r.task.criteria : []).forEach((n) => { if (!names.includes(n)) names.push(n); });
    cols.forEach(([, g]) => ((g && g.criteria) || []).forEach((c) => { if (!names.includes(c.name)) names.push(c.name); }));
    const evalOf = (n) => { for (const [, g] of cols) { const c = g && (g.criteria || []).find((x) => x.name === n); if (c && c.eval_function) return c.eval_function; } return ''; };
    const cell = (g, n) => {
      if (!g) return html`<span class="faint">–</span>`;
      const c = (g.criteria || []).find((x) => x.name === n);
      if (!c) return html`<span class="faint">–</span>`;
      if (c.error) return html`${chip('error', 'bad')}<div class="sub">${trunc(c.error, 200)}</div>`;
      return html`${chip(c.passed ? 'pass' : 'fail')} <span class="mono small">${c.score}</span>`;
    };
    if (!names.length) return html`<h2>Grader criteria</h2><p class="muted">Not graded yet.</p>`;
    return html`<h2>Grader criteria</h2>
      ${tbl(['Criterion', ...cols.map(([l, g]) => html`${l}${g && g.reward != null ? html` <span class="faint">(${rew(g.reward)})</span>` : ''}`)], names.map((n) => [html`${n}${evalOf(n) ? html`<div class="sub mono">${evalOf(n)}</div>` : ''}`, ...cols.map(([, g]) => cell(g, n))]), 'compact')}
      ${cols.filter(([, g]) => g && g.error).map(([l, g]) => html`<div class="err"><strong>${l}: grader error:</strong> ${g.error}</div>`)}
      <p class="small faint">${cols.filter(([, g]) => g && g.seconds != null).map(([l, g]) => `${l} graded in ${secs(g.seconds)}`).join(' · ')}</p>`;
  }
  function changedView(ch) {
    if (!ch || typeof ch !== 'object') return html`<span class="faint">–</span>`;
    const entries = Object.entries(ch);
    const line = ([k, v]) => html`<div class="small"><code>${k}</code> ${Array.isArray(v) && v.length === 2
      ? html`<span class="mono" title="${fmtv(v[0], 2000)}">${fmtv(v[0], 40)}</span> → <span class="mono" title="${fmtv(v[1], 2000)}">${fmtv(v[1], 40)}</span>`
      : html`<span class="mono" title="${fmtv(v, 2000)}">${fmtv(v, 60)}</span>`}</div>`;
    return html`${entries.slice(0, 4).map(line)}${entries.length > 4 ? html`<details class="plain"><summary>${entries.length - 4} more</summary>${entries.slice(4).map(line)}</details>` : ''}`;
  }
  function impactView(r, ui) {
    if (!r.world) return html`<h2>World impact</h2><p class="muted">World off: nothing else changed the data.</p>`;
    const imp = r.impact;
    if (!imp) return html`<h2>World impact</h2><p class="muted">${ACTIVE.has(r.status) ? 'Measured when the world attempt ends.' : 'No impact recorded.'}</p>`;
    const hits = imp.hits || [];
    const counts = countBy(hits, 'level');
    const shown = ui.hitsAll ? hits : hits.slice(0, 100);
    return html`<div class="card-head"><h2>World impact on this task</h2>${impactChip(imp.level)}
        <span class="muted small">${plural(imp.count || 0, 'world change')} came near it</span>
        <span class="chips">${['target', 'related', 'context'].filter((k) => counts[k]).map((k) => chip(`${k} ${counts[k]}`, null, IMPACT_HELP[k]))}</span></div>
      <p class="hint">target = changed a row the task names · related = changed a row pointing at one · context = changed a table the task reads · untouched = never came near.</p>
      ${hits.length ? html`<div class="scroll short section-gap" data-sk="hits" tabindex="0">${tbl(['Level', 'Table', 'Op', 'Key', 'Actor', 'Via', 'Changed (old → new)', 'When (virtual)'], shown.map((h) => [
        impactChip(h.level), html`<code>${h.table}</code>`, h.op, html`<span class="mono">${keyStr(h.key)}</span>`, html`<span class="nowrap">${h.actor || '–'}</span>`,
        h.via ? html`<span class="small mono">${h.via}</span>` : html`<span class="faint">direct</span>`, changedView(h.changed),
        html`<span class="mono small nowrap">${vtime(h.at)}</span><div class="sub mono">${h.event || ''}</div>`]), 'compact')}</div>
        ${hits.length > shown.length ? html`<p><button class="btn small" data-act="hits-all">Show all ${num(hits.length)}</button></p>` : ''}`
        : html`<p class="muted">The world did not touch this task.</p>`}`;
  }
  function timelineView(r, ui) {
    const items = [];
    (r.steps || []).forEach((s) => items.push({ t: parseT(s.at), k: 'step', a: s.attempt, s }));
    (r.events || []).forEach((e) => items.push({ t: parseT(e.wall), k: 'event', a: e.attempt, e }));
    items.sort((x, y) => x.t - y.t);
    const t0 = parseT(r.started_at) || (items[0] && items[0].t) || 0;
    const nSteps = (r.steps || []).length, nEv = (r.events || []).length;
    const noops = items.filter((i) => i.k === 'event' && i.e.status === 'noop').length;
    const all = items.filter((i) => (ui.attempt === 'all' || i.a === ui.attempt)
      && (ui.who === 'all' || (ui.who === 'agent') === (i.k === 'step'))
      && (ui.noops || i.k !== 'event' || i.e.status !== 'noop'));
    const shown = all.slice(0, ui.limit);
    const rel = (t) => (isNaN(t) ? '–' : '+' + ((t - t0) / 1000).toFixed(1) + ' s');
    const attemptChip = (a) => chip(a || '–', a === 'dynamic' ? 'info' : 'muted', a === 'dynamic' ? 'With the world on' : a === 'static' ? 'Static baseline, world off' : '');
    const row = (i) => {
      if (i.k === 'step') {
        const s = i.s;
        const what = s.tool === 'done'
          ? html`<strong>finished</strong><div class="pre-wrap small">${parseMaybe(s.detail)}</div>`
          : html`<span class="mono">${s.call || s.tool}</span> ${httpChip(s.status)}${s.detail && s.detail !== '""' ? html`<div class="sub mono">${s.detail}</div>` : ''}${s.result ? html`<details class="plain" data-k="res-${s.attempt}-${s.n}"><summary>response</summary><pre class="text">${s.result}</pre></details>` : ''}`;
        return html`<tr class="step"><td class="mono small" title="${s.at}">${rel(i.t)}</td><td>${attemptChip(s.attempt)}</td><td><strong>agent</strong><div class="sub">step ${s.n}</div></td><td class="what">${what}</td></tr>`;
      }
      const e = i.e;
      return html`<tr class="event ${e.status === 'noop' ? 'noop' : ''}"><td class="mono small" title="${e.wall}">${rel(i.t)}</td><td>${attemptChip(e.attempt)}</td>
        <td class="nowrap"><strong>world</strong>${e.actor ? html`<div class="sub">${e.actor}</div>` : ''}</td>
        <td class="what"><code>${e.process}</code> ${chip(e.status, statusTone(e.status))}${e.target ? html` → <span class="mono">${e.target.table} ${keyStr(e.target.key)}</span>` : ''}
          ${e.note ? html`<div class="sub">${e.note}</div>` : ''}<div class="sub mono">virtual ${vtime(e.at)}</div></td></tr>`;
    };
    const sel = (id, act, label, options, v) => html`<div class="field"><label for="${id}">${label}</label><select id="${id}" data-change="${act}">${options.map(([k, l]) => html`<option value="${k}" ${k === v ? 'selected' : ''}>${l}</option>`)}</select></div>`;
    return html`<div class="card-head"><h2>Timeline</h2><span class="muted small">${plural(nSteps, 'agent step')} · ${plural(nEv, 'world event')}</span><span class="grow"></span>
        <span class="legend" aria-hidden="true"><span><i style="background:var(--accent)"></i>agent step</span><span><i style="background:var(--warn)"></i>world event</span><span><i style="background:var(--border-strong)"></i>no-op</span></span></div>
      <div class="filters">
        ${sel('tl-attempt', 'tl-attempt', 'Attempt', [['all', 'both'], ['dynamic', 'dynamic (world on)'], ['static', 'static (world off)']], ui.attempt)}
        ${sel('tl-who', 'tl-who', 'Show', [['all', 'agent and world'], ['agent', 'agent steps'], ['world', 'world events']], ui.who)}
        <label class="check"><input type="checkbox" id="tl-noops" data-change="tl-noops" ${ui.noops ? 'checked' : ''}> Show no-op world events (${num(noops)})</label>
      </div>
      ${shown.length ? html`<div class="scroll" data-sk="tl" tabindex="0"><div class="tw"><table class="t compact tl"><thead><tr><th scope="col">Time</th><th scope="col">Attempt</th><th scope="col">Who</th><th scope="col">What</th></tr></thead><tbody>${shown.map(row)}</tbody></table></div></div>
        ${all.length > shown.length ? html`<p><button class="btn small" data-act="tl-more">Show more (${num(all.length - shown.length)} hidden)</button></p>` : ''}`
        : emptyInline(items.length ? 'Nothing matches these filters.' : ACTIVE.has(r.status) ? 'Nothing has happened yet.' : 'No steps or events were recorded.')}
      <p class="hint">Times are seconds since the run started (wall clock). World events also show the app's virtual time.</p>`;
  }
  function suggestionView(r) {
    const e = r.explanation;
    const fm = e && e.features_md;
    if (!fm) {
      return html`<h2>FEATURES.md suggestion</h2><p class="muted">${!e ? (ACTIVE.has(r.status) ? 'Comes with the explanation, after grading.' : 'None for this run.') : e.verdict === 'passed' ? 'The task passed: nothing to change.' : 'The explainer suggested no change.'}</p>`;
    }
    return html`<div class="card-head"><h2>FEATURES.md suggestion</h2>${fm.feature ? html`<span class="muted">for <strong>${fm.feature}</strong></span>` : ''}<span class="grow"></span>
        ${fm.diff ? html`<a class="btn small" href="/api/runs/${enc(r.id)}/features.md" download="FEATURES.suggested.md">Download suggested FEATURES.md</a>` : ''}</div>
      ${fm.source ? html`<p class="small faint">Current source: ${fm.source}</p>` : ''}
      <dl class="kv"><dt>Problem</dt><dd>${fm.problem || '–'}</dd><dt>Change</dt><dd>${fm.change || '–'}</dd></dl>
      ${fm.diff ? html`<h3>Diff</h3>${diffView(fm.diff)}` : html`<p class="muted small">No diff: the feature's section was not found in the current FEATURES.md${fm.new_section ? '; the proposed section is below' : ''}.</p>`}
      ${fm.new_section ? html`<details data-k="newsec" class="section-gap"><summary>Proposed section in full</summary><pre class="text">${fm.new_section}</pre></details>` : ''}
      <p class="small section-gap"><a href="${H.features(r.clone)}">All FEATURES.md suggestions for ${r.clone}</a></p>`;
  }
  function changesView(r) {
    const ch = r.changes, sc = r.static && r.static.changes;
    if (!ch && !sc) return html`<h2>Changes by table</h2><p class="muted">${ACTIVE.has(r.status) ? 'Collected after grading.' : 'None recorded.'}</p>`;
    const rows = [...((ch && ch.by_table) || []).map((x) => ['dynamic', x]), ...((sc && sc.by_table) || []).map((x) => ['static', x])];
    const undo = (u, label) => (u ? html`<div>${label}: undid ${plural(u.changes, 'change')}${(u.errors || []).length ? html` <span style="color:var(--bad)">with ${u.errors.length} errors: ${u.errors.map(String).join('; ')}</span>` : ''}</div>` : '');
    return html`<h2>Changes by table</h2>
      <p class="small">${ch ? html`With the world on: agent <strong>${num(ch.agent)}</strong>, world <strong>${num(ch.world)}</strong>.` : ''} ${sc ? html`Static: agent <strong>${num(sc.agent)}</strong>, world <strong>${num(sc.world)}</strong>.` : ''}</p>
      ${rows.length ? tbl(['Attempt', 'Who', 'Table', 'Op', { t: 'Rows', c: 'num' }], rows.map(([a, x]) => [chip(a, a === 'dynamic' ? 'info' : 'muted'), chip(x.who, x.who === 'agent' ? 'info' : 'warn'), html`<code>${x.table}</code>`, x.op, num(x.n)]), 'compact') : html`<p class="muted small">No rows changed.</p>`}
      <div class="small faint section-gap">${undo(r.undo_between, 'Between attempts')}${undo(r.undo, 'At the end')}</div>`;
  }
  function answerView(r) {
    if (r.doer === 'human') return html`<h2>Final answer</h2><p class="muted">Done by hand: there is no agent answer.</p>`;
    const a = r.agent, s = r.static && r.static.agent;
    if (!a && !s) return html`<h2>Agent's final answer</h2><p class="muted">${ACTIVE.has(r.status) ? 'The agent is not done yet.' : 'No answer recorded.'}</p>`;
    const block = (label, x) => html`<h3>${label}</h3><div class="row small muted">${chip(x.status)} ${plural(x.steps, 'step')} · ${secs(x.seconds)}</div><p class="pre-wrap">${x.answer || '(no answer)'}</p>`;
    return html`<h2>Agent's final answer</h2>${a ? block('With the world on', a) : ''}${s ? block('Static baseline (world off)', s) : ''}`;
  }

  // ═══ page: all runs ═════════════════════════════════════════════════════════
  const runsUi = { clone: '', status: '', verdict: '', doer: '', q: '' };
  async function pageRuns(ctx) {
    document.title = 'Task runs · World Driver';
    let d = await api('/api/runs');
    const uniq = (f) => [...new Set(d.runs.map(f).filter(Boolean))].sort();
    const sel = (id, name, label, vals) => html`<div class="field"><label for="${id}">${label}</label><select id="${id}" name="${name}" data-change="rf">
      <option value="">all</option>${vals.map((v) => html`<option value="${v}" ${runsUi[name] === v ? 'selected' : ''}>${v}</option>`)}</select></div>`;
    ctx.render(html`<div class="page-head"><h1>Task runs</h1></div>
      <div id="rq"></div>
      <section class="card" aria-labelledby="rl-h"><div class="card-head"><h2 id="rl-h">All runs</h2><span class="muted" id="rl-count"></span></div>
        <form class="filters" role="search" aria-label="Filter runs" data-submit="noop">
          <div class="field"><label for="rf-q">Search task</label><input id="rf-q" type="search" name="q" value="${runsUi.q}" data-input="rf"></div>
          ${sel('rf-clone', 'clone', 'Clone', uniq((r) => r.clone))}
          ${sel('rf-status', 'status', 'Status', uniq((r) => r.status))}
          ${sel('rf-verdict', 'verdict', 'Verdict', uniq((r) => r.verdict))}
          ${sel('rf-doer', 'doer', 'Doer', uniq((r) => r.doer))}
        </form>
        <div id="rl"></div></section>`);
    function draw() {
      const q = runsUi.q.trim().toLowerCase();
      const list = d.runs.filter((r) => (!runsUi.clone || r.clone === runsUi.clone) && (!runsUi.status || r.status === runsUi.status)
        && (!runsUi.verdict || r.verdict === runsUi.verdict) && (!runsUi.doer || r.doer === runsUi.doer)
        && (!q || `${r.task && r.task.feature} ${r.id}`.toLowerCase().includes(q)));
      $('#rl-count').textContent = `showing ${list.length} of ${d.runs.length}`;
      patch('#rl', runsTable(list, { emptyMsg: d.runs.length ? 'No run matches these filters.' : undefined }));
      const qd = d.queue || { current: {}, queued: {} };
      const clones = [...new Set([...Object.keys(qd.current || {}), ...Object.keys(qd.queued || {})])];
      const feat = (rid) => { const x = d.runs.find((r) => r.id === rid); return (x && x.task && x.task.feature) || rid; };
      ctx.patch('#rq', html`<section class="card" aria-labelledby="rq-h"><h2 id="rq-h">Queue</h2>
        ${clones.length ? tbl(['Clone', 'Running now', 'Waiting'], clones.map((c) => [html`<a href="${H.clone(c)}">${c}</a>`,
          qd.current[c] ? html`<a href="${H.run(qd.current[c])}">${feat(qd.current[c])}</a>` : html`<span class="faint">–</span>`,
          (qd.queued[c] || []).length ? join(qd.queued[c].map((rid) => html`<a href="${H.run(rid)}">${feat(rid)}</a>`), ', ') : html`<span class="faint">–</span>`]), 'compact')
          : html`<p class="muted">Nothing running or queued. Runs go one at a time per clone.</p>`}</section>`, JSON.stringify(qd));
    }
    const poll = ctx.poll(async () => { d = await api('/api/runs'); if (ctx.alive) { draw(); poll.set(isBusy()); } });
    const isBusy = () => d.runs.some((r) => ACTIVE.has(r.status)) || Object.keys(d.queue.current || {}).length || Object.values(d.queue.queued || {}).some((v) => v.length);
    ctx.changes.rf = (el) => { runsUi[el.name] = el.value; draw(); };
    ctx.inputs.rf = (el) => { runsUi[el.name] = el.value; draw(); };
    ctx.submits.noop = () => {};
    draw();
    poll.set(isBusy());
  }

  // ═══ pages: FEATURES.md ═════════════════════════════════════════════════════
  async function pageFeaturesIndex(ctx) {
    document.title = 'FEATURES.md · World Driver';
    const d = await api('/api/clones');
    ctx.render(html`<div class="page-head"><h1>FEATURES.md</h1></div>
      <p class="lede">A FEATURES.md lists an app's features (UI flow, APIs, tables); tasks and graders are generated from it. Failed task runs suggest changes to it. Pick a clone.</p>
      <section class="card">${d.clones.length ? tbl(['Clone', 'Task branch', 'Tasks', ''], d.clones.map((c) => [
        html`<a href="${H.features(c.name)}"><strong>${c.name}</strong></a>`, branchCell(c.branches), tasksCell(c), html`<a class="small" href="${H.features(c.name)}">Open</a>`])) : empty('No clones registered yet.')}</section>`);
  }

  const featUi = {};
  async function pageFeatures(ctx, clone) {
    const ui = featUi[clone] || (featUi[clone] = { sel: new Set() });
    document.title = 'FEATURES.md: ' + clone + ' · World Driver';
    let d = await api(API.clone(clone) + '/features');
    ctx.render(html`
      <div class="crumbs"><a href="#/features">FEATURES.md</a> / <a href="${H.clone(clone)}">${clone}</a></div>
      <div class="page-head"><h1>FEATURES.md: ${clone}</h1><span class="grow"></span><a class="btn" href="${H.tasks(clone)}">Tasks</a></div>
      <div id="f-top"></div>
      <section class="card" aria-labelledby="fu-h"><h2 id="fu-h">Upload a FEATURES.md</h2>
        <form data-submit="upload" class="row">
          <label for="f-file" class="muted">File</label><input id="f-file" type="file" accept=".md,.markdown,text/markdown,text/plain" required>
          <button class="btn primary" type="submit">Upload</button></form>
        <p class="hint">The upload becomes this clone's current FEATURES.md (feature sections start with <code>### </code>). Then generate tasks from it below.</p>
        <div id="f-up-out" aria-live="polite"></div></section>
      <div id="f-jobs"></div>
      <section class="card" id="f-list" aria-label="Features"></section>
      <section class="card" id="f-sugg" aria-label="Suggested FEATURES.md"></section>`);

    function draw() {
      patch('#f-top', html`<section class="card"><dl class="kv">
        <dt>Current source</dt><dd>${d.source ? html`<strong>${d.source}</strong>` : html`<span class="faint">none</span>`}</dd>
        <dt>Uploads</dt><dd>${(d.uploads || []).length ? join(d.uploads.map((u) => html`<code>${u}</code>`), ' ') : html`<span class="faint">none</span>`}</dd>
        <dt>Tasks not matched to a feature</dt><dd>${num(d.unmatched_tasks)}</dd></dl></section>`);
      const fs = d.features || [];
      if (!d.source) {
        patch('#f-list', html`<h2>Features</h2>${emptyInline('No FEATURES.md for this clone yet: upload one above, or sync a task branch that has one.')}`);
        return;
      }
      const titles = new Set(fs.map((f) => f.title));
      [...ui.sel].forEach((tt) => { if (!titles.has(tt)) ui.sel.delete(tt); });
      const groups = [];
      const gi = {};
      fs.forEach((f) => { const g = f.group || 'Ungrouped'; if (!(g in gi)) { gi[g] = groups.length; groups.push([g, []]); } groups[gi[g]][1].push(f); });
      const noTasks = fs.filter((f) => !(f.tasks || []).length);
      const nSugg = fs.reduce((a, f) => a + (f.suggestions || []).length, 0);
      patch('#f-list', html`<div class="card-head"><h2>Features (${fs.length})</h2>
          <span class="muted small">${fs.length - noTasks.length} with tasks · ${noTasks.length} without · ${plural(nSugg, 'suggestion')}</span><span class="grow"></span>
          <button class="btn" data-act="gen-sel" ${ui.sel.size ? '' : 'disabled'}>Generate tasks for ${plural(ui.sel.size, 'selected feature')}</button>
          <button class="btn" data-act="gen-missing" ${noTasks.length ? '' : 'disabled'}>Generate for all ${noTasks.length} without tasks</button></div>
        <p class="hint">Generation uses the LLM to write one task per feature; each is checked (compiles, does not already pass, targets exist). The clone must be running.</p>
        <div class="tw"><table class="t compact feat"><thead><tr><th scope="col" class="check"><span class="sr-only">Select</span></th><th scope="col">Feature</th><th scope="col">Tasks</th><th scope="col">Suggestions</th></tr></thead>
        ${groups.map(([g, list]) => html`<tbody><tr class="group-row"><th scope="colgroup" colspan="4"><span class="group-title">${g}</span> <span class="faint">(${list.length})</span></th></tr>
          ${list.map((f) => html`<tr>${[
            html`<input type="checkbox" data-change="f-sel" value="${f.title}" ${ui.sel.has(f.title) ? 'checked' : ''} aria-label="Select: ${f.title}">`,
            html`<strong>${f.title}</strong>
              ${(f.apis || []).length ? html`<div class="sub">${join(f.apis.map((a) => html`<code>${a}</code>`), ' ')}</div>` : ''}
              ${(f.tables || []).length ? html`<div class="sub">tables: ${f.tables.join(', ')}</div>` : ''}
              <details class="plain" data-k="ft-${f.uuid || f.title}"><summary>Section text${(f.suggestions || []).length ? ' and suggestions' : ''}</summary>
                <pre class="text">${f.text || ''}</pre>
                ${(f.suggestions || []).map((s) => html`<div class="sugg"><div class="row">${verdictChip(s.verdict)}<a href="${H.run(s.run_id)}" class="mono small">${s.run_id}</a><span class="faint small">${when(s.finished_at)}</span></div>
                  <dl class="kv small section-gap"><dt>Problem</dt><dd>${s.problem || '–'}</dd><dt>Change</dt><dd>${s.change || '–'}</dd></dl>
                  ${s.diff ? diffView(s.diff) : ''}${s.has_file ? html`<p class="small"><a href="/api/runs/${enc(s.run_id)}/features.md" download="FEATURES.suggested.md">Download this run's suggested FEATURES.md</a></p>` : ''}</div>`)}
              </details>`,
            (f.tasks || []).length ? html`<strong>${f.tasks.length}</strong> ${join(f.tasks.map((tid) => html`<a class="mono small" href="${H.task(clone, tid)}">${tid.slice(0, 8)}</a>`), ' ')}` : html`<span class="faint">none</span>`,
            (f.suggestions || []).length ? html`${chip(plural(f.suggestions.length, 'suggestion'), 'info')}<div class="sub">latest: ${f.suggestions[0].verdict || '–'}</div>` : html`<span class="faint">–</span>`,
          ].map((c, i) => html`<td class="${i === 0 ? 'check' : ''}">${c}</td>`)}</tr>`)}</tbody>`)}</table></div>`);
    }
    async function loadSuggested() {
      if (!d.source) { patch('#f-sugg', html`<h2>Suggested FEATURES.md</h2><p class="muted">Needs a FEATURES.md first.</p>`); return; }
      const anySugg = (d.features || []).some((f) => (f.suggestions || []).length);
      if (!anySugg) { patch('#f-sugg', html`<h2>Suggested FEATURES.md</h2><p class="muted">No suggestions yet. They come from explained task runs that did not pass (see a run's page).</p>`); return; }
      try {
        const s = await api(API.clone(clone) + '/features/suggested');
        if (!ctx.alive) return;
        patch('#f-sugg', html`<div class="card-head"><h2>Suggested FEATURES.md</h2><span class="grow"></span>
            <a class="btn small primary" href="${API.clone(clone)}/features/suggested?download=1" download="FEATURES.md">Download suggested FEATURES.md</a></div>
          <p class="small muted">The current FEATURES.md (${s.source || '–'}) with the newest suggestion applied to each feature that has one.</p>
          ${(s.applied || []).length ? html`<p class="small">Applied: ${join(s.applied.map((a) => html`<strong>${a.feature}</strong> (<a href="${H.run(a.run_id)}">from this run</a>)`), '; ')}</p>` : html`<p class="muted">No suggestion could be applied: the file is unchanged.</p>`}
          ${s.diff ? diffView(s.diff) : ''}`);
      } catch (e) { patch('#f-sugg', html`<h2>Suggested FEATURES.md</h2>${errBox(e)}`); }
    }
    async function reload() { d = await api(API.clone(clone) + '/features'); if (ctx.alive) { draw(); loadSuggested(); } }
    const generate = (btn, titles, label) => {
      if (!confirm(`Generate tasks with the LLM for ${label}? Each task costs a few LLM calls.`)) return;
      act(btn, $('#f-jobs'), async () => {
        const job = await api(API.clone(clone) + '/features/generate', { body: { titles } });
        mountJob(ctx, $('#f-jobs'), job, () => reload());
      });
    };
    ctx.changes['f-sel'] = (el) => { if (el.checked) ui.sel.add(el.value); else ui.sel.delete(el.value); draw(); };
    ctx.actions['gen-sel'] = (btn) => generate(btn, [...ui.sel], plural(ui.sel.size, 'selected feature'));
    ctx.actions['gen-missing'] = (btn) => { const t = (d.features || []).filter((f) => !(f.tasks || []).length).map((f) => f.title); generate(btn, t, `${plural(t.length, 'feature')} without tasks`); };
    ctx.submits.upload = (form) => act(form.querySelector('[type=submit]'), $('#f-up-out'), async () => {
      const file = $('#f-file').files[0];
      if (!file) throw new Error('choose a file first');
      const text = await new Promise((resolve, reject) => {
        const fr = new FileReader();
        fr.onload = () => resolve(String(fr.result || ''));
        fr.onerror = () => reject(new Error('could not read the file'));
        fr.readAsText(file);
      });
      const r = await api(API.clone(clone) + '/features', { body: { text, filename: file.name } });
      patch('#f-up-out', html`<p class="okmsg">Saved <strong>${r.saved}</strong>: ${plural(r.features, 'feature')}. It is now the current source.</p>`);
      form.reset();
      await reload();
    });
    draw();
    await loadSuggested();
  }

  // ═══ page: metrics ══════════════════════════════════════════════════════════
  const METRIC_TABS = [['world', 'World'], ['llm', 'LLM'], ['queues', 'Queues'], ['processes', 'Processes'], ['jobs', 'Jobs']];
  async function pageMetrics(ctx, tab) {
    tab = METRIC_TABS.some(([k]) => k === tab) ? tab : 'world';
    document.title = 'Metrics · World Driver';
    ctx.render(html`<div class="page-head"><h1>Metrics</h1></div>
      <nav class="tabs" aria-label="Metrics sections">${METRIC_TABS.map(([k, l]) => html`<a href="#/metrics/${k}" ${k === tab ? raw('aria-current="page"') : ''}>${l}</a>`)}</nav>
      <div id="m"><p class="loading">Loading…</p></div>`);
    const poll = ctx.poll(load);
    async function load() {
      const m = await api('/api/metrics');
      if (!ctx.alive) return;
      const view = tab === 'llm' ? mLlm(m) : tab === 'queues' ? mQueues(m) : tab === 'processes' ? mProcs(m) : tab === 'jobs' ? jobsTable(m.jobs || []) : mWorld(m);
      ctx.patch('#m', view, JSON.stringify(tab === 'llm' ? m.llm : tab === 'queues' ? [m.live, m.queue, m.tasks] : tab === 'processes' ? m.processes : tab === 'jobs' ? m.jobs : m.world));
      const live = (m.live || []).length || (m.queue && m.queue.active || []).length || (m.jobs || []).some((j) => j.status === 'running');
      poll.set(live);
    }
    await load();
  }
  function statusCols(objs) {
    const s = new Set();
    objs.forEach((o) => Object.keys(o || {}).forEach((k) => s.add(k)));
    return ['ok', 'noop', 'failed', ...[...s].filter((k) => !['ok', 'noop', 'failed'].includes(k)).sort()].filter((k) => s.has(k));
  }
  function mWorld(m) {
    const w = m.world || {};
    const st = w.status || {};
    const runs = [...(w.runs || [])].sort((a, b) => String(b.started || '').localeCompare(String(a.started || '')));
    const bp = Object.entries(w.by_process || {}).sort((a, b) => sumObj(b[1]) - sumObj(a[1]));
    const pc = statusCols(bp.map(([, v]) => v));
    const bc = Object.entries(w.by_clone || {});
    const cc = statusCols(bc.map(([, v]) => v));
    const kinds = Object.entries(w.by_kind || {}).sort((a, b) => b[1] - a[1]);
    const liveIds = new Set((m.live || []).map((e) => e.run_id));
    const runState = (r) => (r.ended ? chip('ended', 'muted') : liveIds.has(r.run_id) ? chip('running', 'ok')
      : chip('no summary', 'muted', 'Stopped without writing a summary (killed or crashed), or running somewhere this dashboard cannot see'));
    const noSummary = runs.filter((r) => !r.ended && !liveIds.has(r.run_id)).length;
    return html`
      <div class="tiles">${tile('World events', num(sumObj(st)), 'in recorded world runs')}${Object.entries(st).map(([k, v]) => tile(k === 'noop' ? 'No-op' : k, num(v), k === 'noop' ? 'nothing to change at that moment' : ''))}
        ${tile('World runs', num(runs.length), `${runs.filter((r) => r.ended).length} ended · ${noSummary} without a summary`)}${tile('Live now', num((m.live || []).length), (m.live || []).map((e) => e.clone).join(', '))}</div>
      <div class="grid2">
        <section class="card"><h2>Events by kind</h2>${hbars(kinds.map(([k, v]) => [k, v]), 'World events by process kind')}</section>
        <section class="card"><h2>Events by clone</h2>${bc.length ? tbl(['Clone', ...cc.map((c) => ({ t: c, c: 'num' })), { t: 'Total', c: 'num' }], bc.map(([k, v]) => [html`<a href="${H.clone(k)}">${k}</a>`, ...cc.map((c) => num(v[c] || 0)), html`<strong>${num(sumObj(v))}</strong>`]), 'compact') : emptyInline('No world events yet.')}</section>
      </div>
      <section class="card"><h2>Events by process</h2>${bp.length ? html`<div class="scroll short" data-sk="mbp" tabindex="0">${tbl(['Process', 'Kind', ...pc.map((c) => ({ t: c, c: 'num' })), { t: 'Total', c: 'num' }],
        bp.map(([k, v]) => [html`<code>${k}</code>`, k.split(':')[0], ...pc.map((c) => num(v[c] || 0)), html`<strong>${num(sumObj(v))}</strong>`]), 'compact')}</div>` : emptyInline('None yet.')}</section>
      <section class="card"><h2>World runs (${runs.length})</h2>${runs.length ? html`<div class="scroll" data-sk="mwr" tabindex="0">${tbl(['Started', 'Run', 'Clone', 'Mode', 'Protection', 'Seed', 'Busy', 'Events', { t: 'World changes', c: 'num' }, 'Impact on tasks', 'State'],
        runs.map((r) => [when(r.started), html`<a class="mono small" href="${H.worldRun(r.run_id)}">${trunc(r.run_id, 44)}</a>${r.task_run ? html`<div class="sub">task run</div>` : ''}`, html`<a href="${H.clone(r.clone)}">${r.clone}</a>`, r.mode || '–',
          protectChip(r.protect), r.seed == null ? '–' : String(r.seed), r.busy == null ? '–' : '×' + r.busy, firedChips(r.events), num(r.world_changes), impactCounts(r.impact), runState(r)]), 'compact')}</div>` : emptyInline('No world runs yet.')}</section>
      <section class="card"><h2>Recent world events</h2>${(w.recent || []).length ? html`<div class="scroll short" data-sk="mre" tabindex="0">${tbl(['When (virtual)', 'Clone', 'Process', 'Status', 'Actor', 'Target', 'Note'], (w.recent || []).map((e) => [
        html`<span class="mono small nowrap">${vtime(e.at)}</span>`, e.clone, html`<code>${e.process}</code>`, chip(e.status, statusTone(e.status)), e.actor || '–',
        e.target ? html`<span class="mono small">${e.target.table} ${keyStr(e.target.key)}</span>` : '–', html`<span class="muted small">${e.note || ''}</span>`]), 'compact')}</div>` : emptyInline('None yet.')}</section>`;
  }
  function mLlm(m) {
    const l = m.llm || {};
    const t = l.total || {};
    const days = Object.entries(l.by_day || {}).sort().map(([k, v]) => [k, typeof v === 'object' && v ? v.calls || 0 : Number(v) || 0]);
    const usage = (obj, label) => {
      const rows = Object.entries(obj || {}).sort((a, b) => (b[1].cost || 0) - (a[1].cost || 0) || b[1].calls - a[1].calls);
      return html`<section class="card"><h2>By ${label}</h2>${rows.length ? tbl([label[0].toUpperCase() + label.slice(1), { t: 'Calls', c: 'num' }, { t: 'Errors', c: 'num' }, { t: 'In', c: 'num' }, { t: 'Out', c: 'num' }, { t: 'Cost (est.)', c: 'num' }],
        rows.map(([k, v]) => [label === 'clone' ? html`<a href="${H.clone(k)}">${k}</a>` : k, num(v.calls), num(v.errors), num(v.input), num(v.output), money(v.cost)]), 'compact') : emptyInline('None yet.')}</section>`;
    };
    const runLink = (c) => (!c.run ? '–' : c.run_kind === 'task' ? html`<a class="mono small" href="${H.run(c.run)}">${trunc(c.run, 36)}</a>` : html`<a class="mono small" href="${H.worldRun(c.run)}">${trunc(c.run, 36)}</a>`);
    return html`
      <div class="tiles">
        ${tile('Calls', num(t.calls), `${num(t.errors || 0)} errors`)}
        ${tile('Input tokens', num(t.input), '')}${tile('Output tokens', num(t.output), '')}
        ${tile('Cost (estimate)', '≈ ' + money(t.cost_usd_estimate), 'tokens × the price list below')}
        ${tile('Latency', `${secs(t.latency_p50)}`, `p50 · p95 ${secs(t.latency_p95)}`)}
        ${tile('Estimated token counts', num(t.estimated_tokens), 'calls whose tokens were not reported')}
      </div>
      <p class="hint">Costs are estimates computed here from token counts and the per-model prices below; they are not a bill.</p>
      <div class="grid2">
        <section class="card"><h2>Calls per day</h2>${barChart(days, 'LLM calls per day')}</section>
        <section class="card"><h2>Estimated cost by purpose</h2>${hbars(Object.entries(l.by_purpose || {}).sort((a, b) => (b[1].cost || 0) - (a[1].cost || 0)).map(([k, v]) => [k, v.cost || 0]), 'Estimated LLM cost by purpose (USD)', money)}
          <p class="hint">Purposes: talk = people's replies in the world, text = generated world text, agent = the API agent doing tasks, explain = run explanations, taskgen = task generation.</p></section>
      </div>
      <div class="gridauto">${usage(l.by_purpose, 'purpose')}${usage(l.by_model, 'model')}${usage(l.by_clone, 'clone')}</div>
      <section class="card"><h2>Prices used for the estimate (USD per million tokens)</h2>${tbl(['Model', { t: 'Input', c: 'num' }, { t: 'Output', c: 'num' }], Object.entries(l.prices_per_mtok || {}).map(([k, v]) => [k, '$' + v[0], '$' + v[1]]), 'compact')}</section>
      <section class="card"><h2>Recent calls</h2>${(l.recent || []).length ? html`<div class="scroll" data-sk="mrc" tabindex="0">${tbl(['When', 'Purpose', 'Model', 'Clone', 'Run', { t: 'Latency', c: 'num' }, { t: 'In', c: 'num' }, { t: 'Out', c: 'num' }, { t: 'Cost (est.)', c: 'num' }, 'Error'],
        l.recent.map((c) => [when(c.at), c.purpose, c.model, c.clone || '–', runLink(c), secs(c.latency_s), html`${num(c.input)}${c.estimated ? html`<span class="faint" title="estimated"> ~</span>` : ''}`, num(c.output), money(c.cost), c.error ? html`<span style="color:var(--bad)">${trunc(c.error, 80)}</span>` : '']), 'compact')}</div>` : emptyInline('No calls yet.')}</section>`;
  }
  function mQueues(m) {
    const live = m.live || [];
    const q = m.queue || {};
    const snap = q.snapshot || { current: {}, queued: {} };
    const byClone = (m.tasks && m.tasks.by_clone) || {};
    const keys = new Set();
    Object.values(byClone).forEach((o) => Object.keys(o).forEach((k) => keys.add(k)));
    const cols = ['never-run', 'run-before', ...[...keys].filter((k) => k.startsWith('not-runnable')).sort()].filter((k) => keys.has(k));
    const qClones = Object.entries(snap.queued || {}).filter(([, v]) => v.length);
    return html`
      <section class="card"><h2>Live worlds: what is queued in each</h2>
        ${live.length ? html`<div class="stack">${live.map((e) => engineView(e, false))}</div>` : emptyInline('No live world is running, so no world events or replies are queued.')}</section>
      <section class="card"><h2>Task runs for agents</h2>
        ${(q.active || []).length ? tbl(['Run', 'Clone', 'Status', 'Phase', 'Task', 'Doer'], q.active.map((r) => [html`<a class="mono small" href="${H.run(r.id)}">${r.id}</a>`, r.clone, chip(r.status), html`<span class="phase">${r.phase || ''}</span>`, r.task || '–', r.doer]), 'compact') : html`<p class="muted">No task run is active.</p>`}
        <h3>Waiting in the queue</h3>${qClones.length ? html`<ul>${qClones.map(([c, ids]) => html`<li><strong>${c}</strong>: ${join(ids.map((id) => html`<a class="mono small" href="${H.run(id)}">${id}</a>`), ', ')}</li>`)}</ul>` : html`<p class="muted">Nothing waiting. Runs go one at a time per clone.</p>`}</section>
      <section class="card"><h2>Tasks not queued, and why</h2>
        ${Object.keys(byClone).length ? tbl(['Clone', ...cols.map((k) => ({ t: k, c: 'num' }))], Object.entries(byClone).map(([c, o]) => [html`<a href="${H.tasks(c)}">${c}</a>`, ...cols.map((k) => (o[k] ? html`<strong>${num(o[k])}</strong>` : html`<span class="faint">0</span>`))]), 'compact') : emptyInline('No clone has tasks yet.')}
        <ul class="small muted section-gap">
          <li><strong>never-run</strong>: runnable (ok or partial) and never run; ready to queue from the Tasks page.</li>
          <li><strong>run-before</strong>: has been run at least once (see its last verdict on the Tasks page).</li>
          ${cols.filter((k) => k.startsWith('not-runnable:')).map((k) => { const st = k.split(':')[1]; return html`<li><strong>${k}</strong>: ${RUNNABLE_HELP[st] || 'not runnable on this data'}</li>`; })}
        </ul>
        ${m.tasks && m.tasks.verdicts && Object.keys(m.tasks.verdicts).length ? html`<h3>Verdicts so far (${num(m.tasks.runs)} runs)</h3><span class="chips">${Object.entries(m.tasks.verdicts).map(([k, v]) => html`<span class="chip ${toneOf(k)}" title="${VERDICT_HELP[k] || ''}">${k} ${v}</span>`)}</span>` : ''}</section>`;
  }
  function mProcs(m) {
    const ps = m.processes || [];
    return html`<section class="card"><h2>Processes started from the dashboard (${ps.length})</h2>
      ${ps.length ? tbl(['Process', 'Clone', 'State', 'Pid', 'Started', 'Ports', 'Command', 'Log'], ps.map((p) => [html`<strong>${p.kind}</strong>`, html`<a href="${H.clone(p.clone)}">${p.clone}</a>`,
        p.alive ? chip('alive', 'ok') : chip('exited', 'muted'), html`<span class="mono">${p.pid}</span>`, when(p.started),
        Object.entries(p.ports || {}).map(([k, v]) => `${k} ${v}`).join(', ') || '–', html`<span class="mono small">${(p.cmd || []).join(' ')}</span>`, html`<span class="mono small faint">${p.log || ''}</span>`]), 'compact')
        : emptyInline('None. Sandboxes, worlds and proxies started from these pages appear here.')}
      <p class="hint">Processes started elsewhere (a terminal) are not listed and are never stopped from here.</p></section>`;
  }
  function jobsTable(jobs) {
    return html`<section class="card"><h2>Jobs (${jobs.length})</h2>${jobs.length ? tbl(['Started', 'Job', 'Clone', 'Status', 'Took', 'Last line'], jobs.map((j) => [when(j.started), html`<a href="${H.job(j.id)}">${j.title}</a>`,
      j.clone ? html`<a href="${H.clone(j.clone)}">${j.clone}</a>` : '–', chip(j.status), j.finished ? secs(dur(j.started, j.finished)) : html`<span data-since="${parseT(j.started)}">…</span>`, html`<span class="mono small">${trunc(j.last || '', 140)}</span>`]), 'compact')
      : emptyInline('No jobs since the dashboard started. Init, check, reset, task sync and task generation run as jobs.')}
      <p class="hint">Jobs live in the dashboard's memory: they are gone after a restart.</p></section>`;
  }

  // ═══ pages: jobs ════════════════════════════════════════════════════════════
  async function pageJobs(ctx) {
    document.title = 'Jobs · World Driver';
    ctx.render(html`<div class="page-head"><h1>Jobs</h1></div><div id="jl"><p class="loading">Loading…</p></div>`);
    const poll = ctx.poll(load);
    async function load() {
      const d = await api('/api/jobs');
      if (!ctx.alive) return;
      ctx.patch('#jl', jobsTable(d.jobs || []), JSON.stringify(d));
      poll.set((d.jobs || []).some((j) => j.status === 'running'));
    }
    await load();
  }
  async function pageJob(ctx, id) {
    document.title = 'Job · World Driver';
    ctx.render(html`<div class="crumbs"><a href="#/jobs">Jobs</a> / <span class="mono">${id}</span></div><div id="jj"><p class="loading">Loading…</p></div>`);
    const poll = ctx.poll(load);
    async function load() {
      const j = await api('/api/jobs/' + enc(id));
      if (!ctx.alive) return;
      document.title = j.title + ' · World Driver';
      ctx.patch('#jj', html`<div class="page-head"><h1>${j.title}</h1>${chip(j.status)}<span class="grow"></span>${j.clone ? html`<a class="btn" href="${H.clone(j.clone)}">${j.clone}</a>` : ''}</div>
        <p class="small muted">started ${fmtTime(j.started)}${j.finished ? ` · finished ${fmtTime(j.finished)} · took ${secs(dur(j.started, j.finished))}` : html` · running for <span data-since="${parseT(j.started)}">${secs(dur(j.started))}</span>`}</p>
        <section class="card"><h2>Log (${num((j.log || []).length)} lines, the last 800 are kept)</h2><pre class="log tall" data-sk="jlog" data-follow="1" tabindex="0" aria-label="Job log">${(j.log || []).join('\n') || '(no output yet)'}</pre></section>
        ${j.result != null ? html`<section class="card"><h2>Result</h2>${codeLines(JSON.stringify(j.result, null, 1))}</section>` : ''}`, JSON.stringify(j));
      poll.set(j.status === 'running');
    }
    await load();
  }

  // ═══ page: one world run ════════════════════════════════════════════════════
  async function pageWorldRun(ctx, id) {
    document.title = 'World run · World Driver';
    ctx.render(html`<div class="crumbs"><a href="#/metrics/world">Metrics</a> / world run</div><div id="wr"><p class="loading">Loading…</p></div>`);
    const poll = ctx.poll(load);
    async function load() {
      const d = await api('/api/world-runs/' + enc(id));
      if (!ctx.alive) return;
      const mt = d.meta || {}, st = d.status, imp = d.impact;
      const sum = mt.summary || {};
      const evs = [...(d.events || [])].reverse();
      const live = st && !st.done && (Date.now() - parseT(st.updated_wall)) / 1000 < 15;
      ctx.patch('#wr', html`<div class="page-head"><h1 class="mono" style="font-size:15px">${mt.run_id || id}</h1>${live ? chip('live', 'ok') : chip('ended', 'muted')}${protectChip(mt.protect)}<span class="grow"></span>${mt.clone ? html`<a class="btn" href="${H.clone(mt.clone)}">${mt.clone}</a>` : ''}</div>
        <div class="grid2">
          <section class="card"><h2>Settings</h2><dl class="kv small">
            <dt>Mode</dt><dd>${mt.mode || '–'}${mt.instant ? ' (instant)' : ''}</dd><dt>Seed</dt><dd>${mt.seed == null ? '–' : String(mt.seed)}</dd>
            <dt>Busy / speed</dt><dd>×${mt.busy == null ? 1 : mt.busy} / ×${mt.speed == null ? 1 : mt.speed}</dd>
            <dt>Virtual start</dt><dd class="mono">${vtime(mt.start)}</dd><dt>Clock</dt><dd>${mt.clock ? `${mt.clock.mode}${mt.clock.anchor ? ' · anchor ' + mt.clock.anchor : ''}` : '–'}</dd>
            <dt>Started</dt><dd>${when(mt.started_wall)}</dd>${mt.reply_in ? html`<dt>Replies in</dt><dd>${mt.reply_in.join('–')} s</dd>` : ''}
            ${mt.extra_events ? html`<dt>Aimed events</dt><dd>${num(mt.extra_events)}</dd>` : ''}
            ${sum.events ? html`<dt>Result</dt><dd>${firedChips(sum.events)} · ${num(sum.world_changes)} world changes${sum.other_changes != null ? `, ${num(sum.other_changes)} by others` : ''}</dd>` : ''}</dl></section>
          <section class="card"><h2>Process rates</h2>${Object.keys(mt.processes || {}).length ? tbl(['Process', { t: 'Events per virtual hour', c: 'num' }], Object.entries(mt.processes).sort((a, b) => b[1] - a[1]).map(([k, v]) => [html`<code>${k}</code>`, isNaN(Number(v)) ? String(v) : Number(Number(v).toPrecision(3)).toLocaleString()]), 'compact') : emptyInline('–')}
            <p class="hint">Busy is already applied. Aimed events for a task run come on top of these.</p></section>
        </div>
        ${st ? html`<section class="card"><h2>Status ${st.done ? '(done)' : ''}</h2>${engineView({ ...st, clone: st.clone || mt.clone }, false)}</section>` : ''}
        ${imp ? html`<section class="card"><h2>Impact on tasks</h2><p>${impactCounts(imp.counts)} <span class="muted small">${num(imp.world_changes)} world changes, ${num(imp.tasks_known)} tasks known</span></p>
          ${Object.keys(imp.tasks || {}).length ? tbl(['Task', 'Level', { t: 'Changes near it', c: 'num' }], Object.entries(imp.tasks).map(([tid, v]) => [mt.clone ? html`<a class="mono small" href="${H.task(mt.clone, tid)}">${tid}</a>` : tid, impactChip(v.level), num(v.count)]), 'compact') : ''}</section>` : ''}
        <section class="card"><h2>Events (last ${evs.length}, newest first)</h2>${evs.length ? html`<div class="scroll" data-sk="wrev" tabindex="0">${tbl(['When (virtual)', 'Process', 'Status', 'Actor', 'Target', 'Note'], evs.map((e) => [
          html`<span class="mono small nowrap">${vtime(e.at)}</span>`, html`<code>${e.process}</code>`, chip(e.status, statusTone(e.status)), e.actor || '–',
          e.target ? html`<span class="mono small">${e.target.table} ${keyStr(e.target.key)}</span>` : '–', html`<span class="small muted">${e.note || ''}</span>`]), 'compact')}</div>` : emptyInline('No events.')}</section>`, JSON.stringify(d));
      poll.set(live);
    }
    await load();
  }

  async function pageNotFound(ctx) {
    document.title = 'Not found · World Driver';
    ctx.render(html`<div class="page-head"><h1>Page not found</h1></div><p>There is no page at <code>${location.hash}</code>. <a href="#/">Go to the overview</a>.</p>`);
  }

  // ═══ start ══════════════════════════════════════════════════════════════════
  $('#skip').addEventListener('click', (ev) => { ev.preventDefault(); mainEl().focus(); });
  window.addEventListener('hashchange', () => route(false));
  route(true);
})();
