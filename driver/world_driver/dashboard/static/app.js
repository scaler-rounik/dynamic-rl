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

  // ═══ help (?) buttons: every key is explained in help.js ═══════════════════
  const HELP = window.WD_HELP || {};
  function help(key) {
    const h = HELP[key];
    if (!h) { if (window.console) console.warn('no help text for', key); return ''; }
    return html`<button type="button" class="help" data-help="${key}" aria-label="What is ${h[0]}?" aria-expanded="false">?</button>`;
  }
  const ICONS = {
    clones: '<rect x="3" y="4" width="18" height="6" rx="1.5"/><rect x="3" y="14" width="18" height="6" rx="1.5"/><path d="M7 7h.01M7 17h.01"/>',
    world: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.6 2.4 2.6 14.6 0 17M12 3.5c-2.6 2.4-2.6 14.6 0 17"/>',
    play: '<polygon points="6 4 20 12 6 20 6 4"/>',
    bolt: '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',
    chat: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>',
    coin: '<circle cx="12" cy="12" r="9"/><path d="M14.8 9.2A3 3 0 0 0 12 8c-1.7 0-3 .9-3 2s1.3 1.7 3 2 3 .9 3 2-1.3 2-3 2a3 3 0 0 1-2.8-1.2M12 6v2M12 16v2"/>',
    chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    check: '<path d="M20 6L9 17l-5-5"/>',
    shield: '<path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
    list: '<path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01"/>',
    token: '<path d="M4 7h16M4 12h10M4 17h7"/>',
    alert: '<path d="M12 3l9.5 17h-19z"/><path d="M12 10v4M12 17h.01"/>',
    layers: '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
    spark: '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/>',
  };
  const icon = (name) => raw(`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ICONS.layers}</svg>`);
  // page header: title + (?) + actions, then an optional one-line description
  const pageHead = (title, key, actions, lede) => html`<div class="page-head"><h1>${title}${key ? help(key) : ''}</h1><span class="grow"></span>${actions || ''}</div>${lede ? html`<p class="lede">${lede}</p>` : ''}`;
  // card heading with its (?)
  const h2 = (title, key, id) => html`<h2${id ? raw(` id="${esc(id)}"`) : ''}>${title}${key ? help(key) : ''}</h2>`;
  const h3 = (title, key) => html`<h3>${title}${key ? help(key) : ''}</h3>`;
  // a button followed by its (?)
  const bh = (btnHtml, key) => html`<span class="bh">${btnHtml}${help(key)}</span>`;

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
    changelog: (n) => '#/changelog' + (n ? '/' + henc(n) : ''),
    trial: (job, trial) => '#/harbor-trial/' + henc(job) + '/' + henc(trial),
    evalPage: (id) => '#/eval/' + henc(id),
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
    'agent-error': 'bad', 'task-impossible': 'bad', 'world-alone-passes': 'bad', 'world-solves-task': 'bad',
    'world-only': 'hot', easy: 'ok', medium: 'warn', hard: 'hot', unsolved: 'bad', valid: 'ok', broken: 'bad',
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
    'world-alone-passes': 'The world alone, with nobody doing the task, made the grader pass: the task is broken in a dynamic world.',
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
  // tile(label, value, sub, {help, icon, tone})
  const tile = (k, v, s, o = {}) => html`<div class="tile ${o.tone || ''}"><div class="top">${o.icon ? html`<span class="ic">${icon(o.icon)}</span>` : ''}<span class="k">${k}${o.help ? help(o.help) : ''}</span></div><div class="v">${v}</div>${s ? html`<div class="s">${s}</div>` : ''}</div>`;
  // heads: strings, Raw html, or {t: label, c: cell class, h: help key}
  function tbl(heads, rows, cls) {
    const spec = (h) => !!h && typeof h === 'object' && !(h instanceof Raw);
    const hc = (i) => (spec(heads[i]) ? heads[i].c || '' : '');
    return html`<div class="tw"><table class="t ${cls || ''}"><thead><tr>${heads.map((h, i) => html`<th scope="col" class="${hc(i)}">${spec(h) ? html`${h.t}${h.h ? help(h.h) : ''}` : h}</th>`)}</tr></thead>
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
    [/^\/evals$/, 'evals', pageEvals],
    [/^\/eval\/([^/]+)$/, 'evals', pageEval],
    [/^\/oracles$/, 'oracles', pageOracles],
    [/^\/oracle\/([^/]+)\/([^/]+)$/, 'oracles', pageOracle],
    [/^\/harbor$/, 'harbor', pageHarbor],
    [/^\/variants$/, 'variants', pageVariants],
    [/^\/review$/, 'review', pageReview],
    [/^\/review\/([^/]+)\/([^/]+)$/, 'review', pageReviewItem],
    [/^\/datasets$/, 'datasets', pageDatasets],
    [/^\/dataset\/([^/]+)$/, 'datasets', pageDataset],
    [/^\/dataset\/([^/]+)\/([^/]+)$/, 'datasets', pageDatasetVersion],
    [/^\/guide$/, 'guide', pageGuide],
    [/^\/run\/([^/]+)$/, 'runs', pageRun],
    [/^\/features$/, 'features', pageFeaturesIndex],
    [/^\/features\/([^/]+)$/, 'features', pageFeatures],
    [/^\/metrics(?:\/([a-z]+))?$/, 'metrics', pageMetrics],
    [/^\/jobs$/, 'jobs', pageJobs],
    [/^\/job\/([^/]+)$/, 'jobs', pageJob],
    [/^\/world-run\/([^/]+)$/, 'metrics', pageWorldRun],
    [/^\/changelog(?:\/([^/]+))?$/, 'changelog', pageChangelog],
    [/^\/harbor-trial\/([^/]+)\/([^/]+)$/, 'harbor', pageHarborTrial],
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
  // help popover: hover or focus shows it, click pins it, Esc or a click elsewhere closes it
  const pop = () => $('#help-pop');
  let helpPinned = null, helpShown = null, helpTimer = null;
  function showHelp(btn) {
    const h = HELP[btn.dataset.help];
    const el = pop();
    if (!h || !el) return;
    $('.t', el).textContent = h[0];
    const d = $('.d', el);
    d.textContent = '';
    String(h[1]).split(/\n\n+/).forEach((para) => { const p = document.createElement('p'); p.textContent = para; p.style.whiteSpace = 'pre-line'; d.appendChild(p); });
    const more = $('.more', el);
    more.textContent = '';
    if (h[2]) {
      more.append('In the guide: ');
      const a = document.createElement('a');
      a.href = '#/guide?q=' + encodeURIComponent(h[0]);
      a.textContent = h[2];
      more.appendChild(a);
    }
    el.hidden = false;
    if (helpShown && helpShown !== btn) helpShown.setAttribute('aria-expanded', 'false');
    helpShown = btn;
    btn.setAttribute('aria-expanded', 'true');
    btn.setAttribute('aria-describedby', 'help-pop');
    const r = btn.getBoundingClientRect();
    const w = el.offsetWidth, hh = el.offsetHeight;
    let left = Math.min(Math.max(8, r.left + r.width / 2 - 24), window.innerWidth - w - 8);
    let top = r.bottom + 9;
    const above = top + hh > window.innerHeight - 8 && r.top - hh - 9 > 8;
    if (above) top = r.top - hh - 9;
    el.classList.toggle('above', above);
    el.style.left = left + 'px';
    el.style.top = top + 'px';
    el.style.setProperty('--ax', Math.max(10, Math.min(w - 20, r.left + r.width / 2 - left - 5)) + 'px');
  }
  function hideHelp() {
    const el = pop();
    if (el) el.hidden = true;
    if (helpShown) { helpShown.setAttribute('aria-expanded', 'false'); helpShown.removeAttribute('aria-describedby'); }
    helpShown = null;
    helpPinned = null;
  }
  document.addEventListener('click', (ev) => {
    const b = ev.target.closest('.help');
    if (b) {
      ev.preventDefault();
      ev.stopPropagation();
      if (helpPinned === b) { hideHelp(); return; }
      showHelp(b);
      helpPinned = b;
      return;
    }
    if (helpPinned && !ev.target.closest('#help-pop')) hideHelp();
  }, true);
  document.addEventListener('mouseover', (ev) => {
    const b = ev.target.closest && ev.target.closest('.help');
    if (!b || helpPinned) return;
    clearTimeout(helpTimer);
    helpTimer = setTimeout(() => showHelp(b), 110);
  });
  document.addEventListener('mouseout', (ev) => {
    const b = ev.target.closest && ev.target.closest('.help');
    if (!b || helpPinned) return;
    clearTimeout(helpTimer);
    if (!(ev.relatedTarget && ev.relatedTarget.closest && ev.relatedTarget.closest('#help-pop'))) hideHelp();
  });
  document.addEventListener('focusin', (ev) => { const b = ev.target.closest && ev.target.closest('.help'); if (b && !helpPinned) showHelp(b); });
  document.addEventListener('focusout', (ev) => { const b = ev.target.closest && ev.target.closest('.help'); if (b && !helpPinned) hideHelp(); });
  document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape' && helpShown) { const b = helpShown; hideHelp(); b.focus(); } });
  window.addEventListener('scroll', () => { if (helpShown && !helpPinned) hideHelp(); else if (helpShown) showHelp(helpShown); }, true);
  window.addEventListener('hashchange', hideHelp);

  // sidebar badges: active task runs and running evaluations (every 5 s)
  async function navBadges() {
    try {
      const n = await api('/api/nav');
      const r = $('#nav-runs'), e = $('#nav-evals'), o = $('#nav-oracles'), h = $('#nav-harbor');
      if (o) { o.textContent = n.oracle_jobs ? String(n.oracle_jobs) : ''; o.title = n.oracle_jobs ? `${n.oracle_jobs} oracle jobs queued or running` : ''; }
      if (h) { h.textContent = n.harbor_ops ? String(n.harbor_ops) : ''; h.title = n.harbor_ops ? 'a Harbor operation is running' : ''; }
      const p4 = $('#nav-p4');
      if (p4) { p4.textContent = n.phase4_ops ? String(n.phase4_ops) : ''; p4.title = n.phase4_ops ? 'a variant, audit or dataset operation is running' : ''; }
      if (r) { r.textContent = n.active_runs ? String(n.active_runs) : ''; r.title = n.active_runs ? `${n.active_runs} runs queued or running` : ''; }
      if (e) { e.textContent = n.running_evals ? String(n.running_evals) : ''; e.title = n.running_evals ? `${n.running_evals} evaluations running` : ''; }
    } catch (err) { /* the badge is optional */ }
  }
  setInterval(navBadges, 5000);
  navBadges();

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
  async function openLive(clone, path, out, runsOn) {
    let w = null;
    try { w = window.open('about:blank', '_blank'); } catch (e) { w = null; }
    try {
      let r;
      if (runsOn === 'docker') {  // the Docker copy's own live proxy (a container)
        const d = await api(API.clone(clone) + '/docker');
        if (!d.proxy_url) throw new Error('the Docker copy has no live proxy running; start it on the clone\'s page');
        r = { url: d.proxy_url };
      } else {
        r = await api(API.clone(clone) + '/proxy/start', { body: {} });
      }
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
      <h3 id="${p}-h" style="margin-top:0">Start a live world${help('wf.start')}</h3>
      <label class="check"><input type="checkbox" name="unprotected" checked> Fully dynamic (ignore protected.json, track impact)${help('wf.unprotected')}</label>
      <p class="hint">On: the world may change rows that grader tasks use, and how close it came to each task is recorded. Off: those rows are protected.</p>
      <label class="check"><input type="checkbox" name="llm_text" checked> LLM writes people's text (messages, reviews)${help('wf.llmtext')}</label>
      <p class="hint">On: new messages, reviews and comments are written by the LLM to fit where they land (the chat so far, the doctor and the rating). Off: text is reused from the app's own data. Needs an LLM key; system notices stay templated.</p>
      <div class="fields section-gap">
        <div class="field"><label for="${p}-busy">Busy ${help('idea.busy')}</label><input id="${p}-busy" name="busy" type="number" min="0.1" step="any" value="1"></div>
        <div class="field"><label for="${p}-reply">Replies in (s) ${help('wf.replyin')}</label><input id="${p}-reply" name="reply_in" type="text" size="7" placeholder="3-8" pattern="[0-9.]+-[0-9.]+"></div>
        <div class="field"><label for="${p}-seed">Seed ${help('idea.seed')}</label><input id="${p}-seed" name="seed" type="number" step="1" placeholder="random"></div>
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
      <div class="card-head">${h2('Run once in the dynamic world', 'rp.panel', p + '-h')}<span class="grow"></span><span class="muted" id="${p}-count" aria-live="polite">${countText}</span></div>
      <div class="fields">
        <fieldset><legend>Who does the task ${help('rp.doer')}</legend>
          <label class="check"><input type="radio" name="doer" value="agent" checked data-change="rp-sync"> API agent</label>
          <label class="check"><input type="radio" name="doer" value="oracle" data-change="rp-sync"> Reference solution (oracle)</label>
          <label class="check"><input type="radio" name="doer" value="human" data-change="rp-sync"> By hand (you, in the browser)</label>
        </fieldset>
        <fieldset><legend>Where it runs ${help('rp.where')}</legend>
          <label class="check"><input type="radio" name="runs_on" value="mac" checked> Mac copy (the sandbox)</label>
          <label class="check"><input type="radio" name="runs_on" value="docker"> Docker copy (start it on the clone's page)</label>
        </fieldset>
        <fieldset><legend>World ${help('rp.world')}</legend>
          <label class="check"><input type="checkbox" name="world" checked data-change="rp-sync"> On: other people and time change the data</label>
        </fieldset>
        <div class="field"><label for="${p}-aim">Aim ${help('rp.aim')}</label>
          <select id="${p}-aim" name="aim" data-change="rp-sync">${['none', 'light', 'heavy', 'all'].map((a) => html`<option value="${a}" ${a === 'light' ? 'selected' : ''}>${a}</option>`)}</select></div>
        <div class="field"><label for="${p}-busy">Busy ${help('idea.busy')}</label><input id="${p}-busy" name="busy" type="number" min="0.1" step="any" value="6"></div>
        <div class="field"><label for="${p}-seed">Seed ${help('idea.seed')}</label><input id="${p}-seed" name="seed" type="number" step="1" placeholder="random"></div>
      </div>
      <p class="hint" id="${p}-aimhint">${AIM_HELP.light}</p>
      <div class="row section-gap">
        <label class="check"><input type="checkbox" name="static_baseline" checked> Static baseline (the same agent again with the world off) ${help('rp.static')}</label>
        <label class="check"><input type="checkbox" name="controls" data-change="rp-sync"> Negative controls (the world alone must not pass) ${help('rp.controls')}</label>
        <label class="check"><input type="checkbox" name="fair" checked> Fair grade (undo the world, grade the agent's own work) ${help('fg.on')}</label>
        <label class="check"><input type="checkbox" name="explain" checked> Explain the result (LLM) ${help('rp.explain')}</label>
      </div>
      ${timeFields(p)}
      <p class="hint" id="${p}-hint">Busy multiplies the world's event rates (task runs default to 6). Each run grades before, runs the world and the doer, grades after, then undoes every change.</p>
      <div class="row section-gap"><button class="btn primary" type="submit">${icon('play')} Queue run</button><span class="hint">Runs go one at a time per clone. For statistics over many runs, use Evaluate.</span></div>
      <div id="${p}-out" aria-live="polite"></div>
    </form>`;
  }
  // time policy fields, shared by the run and evaluate panels
  function timeFields(p) {
    return html`<div class="fields section-gap">
      <div class="field"><label for="${p}-tp">Time policy ${help('tp.policy')}</label><select id="${p}-tp" name="time_policy" data-change="tp-sync">
        ${[['wall', 'wall: real time'], ['paused', 'paused: waits while the model thinks'], ['step', 'step: fixed seconds per action (replayable)']].map(([k, l]) => html`<option value="${k}">${l}</option>`)}</select></div>
      <div class="field" data-tp="step"><label for="${p}-ss">Step seconds ${help('tp.step')}</label><input id="${p}-ss" name="step_seconds" type="number" min="0.5" step="any" value="10"></div>
      <div class="field" data-tp="paused"><label for="${p}-ts">Think seconds ${help('tp.think')}</label><input id="${p}-ts" name="think_seconds" type="number" min="0" step="any" value="5"></div>
    </div>`;
  }
  function syncTimeFields(form) {
    const v = form.elements.time_policy.value;
    $$('[data-tp]', form).forEach((el) => { el.hidden = el.dataset.tp !== v; });
  }
  const timeBody = (form) => ({ time_policy: form.elements.time_policy.disabled ? 'wall' : form.elements.time_policy.value,
    step_seconds: Number(form.elements.step_seconds.value) || 10, think_seconds: Number(form.elements.think_seconds.value) || 0 });

  function syncRunPanel(form) {
    if (!form) return;
    const p = form.id;
    const doer = form.elements.doer.value;
    const world = form.elements.world.checked;
    const sb = form.elements.static_baseline;
    sb.disabled = !((doer === 'agent' || doer === 'oracle') && world);
    form.elements.aim.disabled = !world;
    form.elements.controls.disabled = !world;
    form.elements.fair.disabled = !world;
    form.elements.time_policy.disabled = !world || doer === 'human';
    syncTimeFields(form);
    const aimHint = $('#' + p + '-aimhint');
    if (aimHint) aimHint.textContent = world ? AIM_HELP[form.elements.aim.value] : 'World off: nothing else changes the data while the task runs.';
    const hint = $('#' + p + '-hint');
    if (hint) {
      const parts = [];
      if (doer === 'human') parts.push('You do the task yourself through the live proxy; the run waits on its page until you press "I\'m done — grade it".');
      if (doer === 'oracle') parts.push('The task\'s validated reference solution does it (a program that reads the app through its API and reacts to what the world changed); it needs an oracle, written on the Oracles page.');
      if (sb.disabled) parts.push('A static baseline needs the API agent or the oracle, with the world on.');
      if (!parts.length) parts.push('Busy multiplies the world\'s event rates (task runs default to 6). Each run grades before, runs the world and the doer, grades after, then undoes every change.');
      hint.textContent = parts.join(' ');
    }
  }
  function wireRunPanel(ctx, clone, getIds) {
    ctx.changes['rp-sync'] = (el) => syncRunPanel(el.form);
    ctx.changes['tp-sync'] = (el) => syncTimeFields(el.form);
    ctx.submits['queue-runs'] = (form) => {
      const out = $('#' + form.id + '-out');
      act(form.querySelector('[type=submit]'), out, async () => {
        const ids = getIds();
        if (!ids.length) throw new Error('select at least one task');
        const fd = new FormData(form);
        const world = form.elements.world.checked;
        const body = {
          clone, task_ids: ids, doer: fd.get('doer') || 'agent', runs_on: fd.get('runs_on') || 'mac', world, aim: world ? fd.get('aim') || 'light' : 'none',
          busy: Number(fd.get('busy')) || 6,
          static_baseline: form.elements.static_baseline.checked && !form.elements.static_baseline.disabled,
          explain: form.elements.explain.checked,
          controls: form.elements.controls.checked && !form.elements.controls.disabled,
          fair: form.elements.fair.checked, ...timeBody(form),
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
  function appState(c) {  // the Mac copy's state, plus a chip for its Docker copy when that runs too
    const d = c.docker && c.docker.up ? (c.docker.ready ? chip('Docker copy up', 'info', 'Also runs as containers on ' + (c.docker.web_url || '')) : chip('Docker copy starting', 'warn')) : '';
    return html`${macState(c)}${d}`;
  }
  function macState(c) {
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
    return tbl([{ t: 'Clone', h: 'col.clone' }, { t: 'App', h: 'col.app' }, { t: 'Started here', h: 'col.started' }, { t: 'World', h: 'col.world' },
      { t: 'Live world', h: 'col.liveworld' }, { t: 'Task branch', h: 'col.branch' }, { t: 'Tasks', h: 'col.tasks' }], clones.map((c) => [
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
      <div class="card-head"><h2><a href="${H.clone(e.clone)}">${e.clone}</a></h2><span class="chips">${e.done ? chip('done', 'muted') : chip('live', 'ok')}${e.container ? chip('in Docker', 'info', 'Runs in the container ' + e.container) : ''}${protectChip(e.protect)}${e.mode && e.mode !== 'live' ? chip('mode ' + e.mode, 'outline') : ''}</span>
        <span class="grow"></span>${e.run_id ? html`<a class="small mono" href="${H.worldRun(e.run_id)}">${trunc(e.run_id, 48)}</a>` : ''}</div>
      <dl class="kv small">
        <dt>Running for</dt><dd>${secs(e.elapsed_s)} · virtual now <span class="mono">${vtime(e.virtual_now)}</span>${e.age_s != null ? html` · <span class="faint">status ${secs(e.age_s)} old</span>` : ''}</dd>
        <dt>Fired ${help('eng.fired')}</dt><dd>${firedChips(e.fired)}</dd>
        <dt>Schedule ${help('eng.schedule')}</dt><dd><div class="row"><div class="progress grow" role="progressbar" aria-label="Scheduled world events fired" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}"><span style="width:${pct}%"></span></div>
          <span>${num(total - left)} of ${num(total)} fired · ${num(left)} left</span></div></dd>
        <dt>Settings ${help('idea.busy')}</dt><dd>busy ×${e.busy} · seed ${e.seed == null ? '–' : e.seed}${e.reply_in ? ` · replies in ${e.reply_in.join('–')} s` : ''}${e.speed && e.speed !== 1 ? ` · speed ×${e.speed}` : ''}</dd>
        <dt>Impact on tasks ${help('eng.impact')}</dt><dd>${impactCounts(e.impact)}</dd>
        ${e.paused && e.paused.length ? html`<dt>Paused</dt><dd><span class="chips">${e.paused.map((p) => chip(p, 'muted'))}</span></dd>` : ''}
      </dl>
      ${h3(`Coming up: world events (${num(left)} queued)`, 'eng.upcoming')}
      ${up.length ? tbl(['When', 'Process', 'Event'], up.map((u) => [dueSpan(e.updated_wall, u.in_s), html`<code>${u.process}</code>`, html`<span class="mono small">${u.id}</span>`]), 'compact')
        : html`<p class="faint small">Nothing queued.</p>`}
      ${h3(`Replies people will send (${talkAll.length} queued${e.talk_waiting ? `, ${e.talk_waiting} waiting for a message to answer` : ''})`, 'eng.replies')}
      ${talk.length ? tbl(['When', 'Person', 'Message'], talk.map((x) => [dueSpan(e.updated_wall, x.in_s), html`<strong>${x.person}</strong><div class="sub mono">${x.process}</div>`, html`<span class="pre-wrap">${x.message}</span>`]), 'compact')
        : html`<p class="faint small">No replies queued.</p>`}
      ${compact ? '' : html`<details data-k="bp-${e.run_id}" class="section-gap"><summary>Events by process</summary>${byProcessTable(e.by_process)}</details>`}
    </div>`;
  }
  function runsTable(runs, opts = {}) {
    if (!runs.length) return empty(opts.emptyMsg || 'No task runs yet. Queue one from a clone\'s Tasks page.');
    const heads = ['When', ...(opts.compact ? [] : ['Clone']), 'Task', { t: 'Doer', h: 'rp.doer' }, 'Status', { t: 'Verdict', h: 'run.verdict' },
      { t: 'Before → after', h: 'run.after' }, { t: 'Static', h: 'idea.static' }, { t: 'Impact', h: 'run.impact' }, ...(opts.compact ? [] : [{ t: 'Changes', h: 'run.changes' }, 'Took'])];
    return tbl(heads, runs.map((r) => {
      const active = ACTIVE.has(r.status);
      return [
        when(r.started_at || r.queued_at),
        ...(opts.compact ? [] : [html`<a href="${H.clone(r.clone)}">${r.clone}</a>`]),
        html`<a href="${H.run(r.id)}">${(r.task && r.task.feature) || (r.task && r.task.id) || r.id}</a>${opts.compact ? html`<div class="sub">${r.clone}</div>` : ''}${r.eval_id ? html`<div class="sub"><a href="${H.evalPage(r.eval_id)}">evaluation</a> · trial ${r.trial} · seed ${r.seed}</div>` : ''}${r.reward && r.reward.controls_ok === 0 ? html`<div class="sub">${chip('control passed', 'bad', 'A negative control passed: the task is broken')}</div>` : ''}${active && r.phase ? html`<div class="sub phase">${r.phase}</div>` : ''}${r.error ? html`<div class="sub" style="color:var(--bad)">${trunc(r.error, 120)}</div>` : ''}`,
        html`${r.doer}${r.runs_on === 'docker' ? html` ${chip('Docker', 'info', 'Ran on the Docker copy')}` : ''}${r.world ? html`<div class="sub">world, aim ${r.aim}</div>` : html`<div class="sub">world off</div>`}`,
        chip(r.status),
        r.verdict ? verdictChip(r.verdict) : html`<span class="faint">–</span>`,
        html`<span class="mono nowrap">${rew(r.before)} → <strong style="color:var(--${r.after == null ? 'faint' : r.after >= 1 ? 'ok' : 'bad'})">${rew(r.after)}</strong></span>${r.reward && 'fair_reward' in r.reward ? html`<div class="sub nowrap">fair ${r.reward.void ? 'void' : rew(r.reward.fair_reward)}</div>` : ''}`,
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
    ctx.render(html`<section class="hero" aria-labelledby="hero-h">
        <h1 id="hero-h">World Driver ${help('page.overview')}</h1>
        <p>Makes RL clone apps dynamic from the outside: simulated people and time change the data while an agent works, pages update live, and tasks are graded, repeated and explained in that moving world. Everything stays on this machine.</p>
        <div class="row"><a class="btn primary" href="#/new">${icon('spark')} Make an app dynamic</a><a class="btn" href="#/tasks">${icon('list')} Run tasks</a><a class="btn" href="#/evals">${icon('chart')} Evaluate</a><a class="btn" href="#/guide">How it works</a></div>
      </section><div id="ov"><p class="loading">Loading…</p></div>`);
    const poll = ctx.poll(load);
    async function load() {
      const [cl, runs, m, ev] = await Promise.all([api('/api/clones'), api('/api/runs'), api('/api/metrics'), api('/api/evals')]);
      if (!ctx.alive) return;
      const live = m.live || [];
      const activeRuns = runs.runs.filter((r) => ACTIVE.has(r.status));
      const queued = Object.values((runs.queue && runs.queue.queued) || {}).reduce((a, v) => a + v.length, 0);
      const starting = cl.clones.some((c) => c.sandbox && c.sandbox.alive && !c.reachable);
      const jobsRunning = (m.jobs || []).filter((j) => j.status === 'running');
      const llm = (m.llm && m.llm.total) || {};
      const st = (m.world && m.world.status) || {};
      const purpose = Object.entries((m.llm && m.llm.by_purpose) || {}).sort((a, b) => b[1].calls - a[1].calls);
      const evs = ev.evals || [];
      const evRunning = evs.filter((x) => x.status === 'running');
      ctx.patch('#ov', html`
        <div class="tiles">
          ${tile('Clones', num(cl.clones.length), `${cl.clones.filter((c) => c.reachable).length} answering${starting ? ' · one starting' : ''}`, { help: 'ov.clones', icon: 'clones' })}
          ${tile('Live worlds', num(live.length), live.length ? live.map((e) => e.clone).join(', ') : 'none running', { help: 'ov.live', icon: 'world', tone: live.length ? 'ok' : '' })}
          ${tile('Task runs active', num(activeRuns.length), `${queued} queued · ${num(runs.runs.length)} in total`, { help: 'ov.active', icon: 'play', tone: activeRuns.length ? 'warn' : '' })}
          ${tile('Evaluations', num(evRunning.length), `running · ${num(evs.length)} in total`, { help: 'ov.evals', icon: 'chart', tone: evRunning.length ? 'warn' : '' })}
          ${tile('World events', num(sumObj(st)), `${num(st.ok || 0)} ok · ${num(st.noop || 0)} no-op${st.failed ? ` · ${num(st.failed)} failed` : ''}`, { help: 'ov.events', icon: 'bolt' })}
          ${tile('LLM calls', num(llm.calls), `${num(llm.input)} in · ${num(llm.output)} out tokens`, { help: 'ov.llm', icon: 'chat' })}
          ${tile('LLM cost (estimate)', '≈ ' + money(llm.cost_usd_estimate), `${num(llm.errors || 0)} errors · p50 ${secs(llm.latency_p50)}`, { help: 'ov.cost', icon: 'coin' })}
        </div>
        ${jobsRunning.length ? html`<div class="card callout info">Jobs running: ${join(jobsRunning.map((j) => html`<a href="${H.job(j.id)}">${j.title}</a>`), ', ')}</div>` : ''}
        <section class="card" aria-labelledby="ov-cl"><div class="card-head">${h2('Clones', 'ov.clonestable', 'ov-cl')}<span class="grow"></span><a href="#/clones" class="small">Clones and repos</a></div>${clonesTable(cl.clones)}</section>
        ${evs.length ? html`<section class="card" aria-labelledby="ov-ev"><div class="card-head">${h2('Recent evaluations', 'ov.recentevals', 'ov-ev')}<span class="grow"></span><a class="small" href="#/evals">All evaluations</a></div>${evalsTable(evs.slice(0, 5))}</section>` : ''}
        <div class="grid2">
          <section class="card" aria-labelledby="ov-live"><div class="card-head">${h2('Live worlds and their queues', 'ov.queues', 'ov-live')}<span class="grow"></span><a class="small" href="#/metrics/queues">Queues</a></div>
            ${live.length ? html`<div class="stack">${live.map((e) => engineView(e, true))}</div>` : emptyInline('No live world is running. Start one from a clone\'s page (World actions).')}</section>
          <section class="card" aria-labelledby="ov-runs"><div class="card-head">${h2('Recent task runs', 'ov.recentruns', 'ov-runs')}<span class="grow"></span><a class="small" href="#/runs">All runs</a></div>
            ${runsTable(runs.runs.slice(0, 10), { compact: true })}</section>
        </div>
        <section class="card" aria-labelledby="ov-llm"><div class="card-head">${h2('LLM usage', 'ov.llmtable', 'ov-llm')}<span class="grow"></span><a class="small" href="#/metrics/llm">Details</a></div>
          ${purpose.length ? tbl(['Purpose', { t: 'Calls', c: 'num' }, { t: 'Errors', c: 'num' }, { t: 'Input tokens', c: 'num' }, { t: 'Output tokens', c: 'num' }, { t: 'Cost (estimate)', c: 'num' }],
            purpose.map(([k, v]) => [k, num(v.calls), num(v.errors), num(v.input), num(v.output), money(v.cost)]), 'compact') : emptyInline('No LLM calls yet.')}
        </section>`, JSON.stringify([cl, runs, m.live, m.world.status, m.llm.total, m.llm.by_purpose, m.jobs, evs]));
      poll.set(live.length || activeRuns.length || queued || starting || jobsRunning.length || evRunning.length);
    }
    await load();
  }

  // ═══ page: clones and repos ═════════════════════════════════════════════════
  async function pageClones(ctx) {
    document.title = 'Clones · World Driver';
    ctx.render(html`${pageHead('Clones', 'page.clones', html`<a class="btn primary" href="#/new">${icon('spark')} Make an app dynamic</a>`,
      'A clone is an RL app repo registered here; repo@variant names a second copy (for example a task sandbox on a task branch\'s data). Repos are never changed: each clone runs from a sandbox copy.')}
      <div id="cl"><p class="loading">Loading…</p></div>`);
    const poll = ctx.poll(load);
    async function load() {
      const d = await api('/api/clones');
      if (!ctx.alive) return;
      const byRepo = {};
      d.clones.forEach((c) => { (byRepo[c.repo] = byRepo[c.repo] || []).push(c.name); });
      const repos = [...d.repos].sort((a, b) => Number(a.registered) - Number(b.registered) || a.repo.localeCompare(b.repo));
      ctx.patch('#cl', html`
        <section class="card" aria-labelledby="cl-h">${h2(`Registered clones (${d.clones.length})`, 'ov.clonestable', 'cl-h')}${clonesTable(d.clones)}</section>
        <section class="card" aria-labelledby="rp-h">${h2(`Repos in ../dynamic-rl (${repos.length})`, 'col.repo', 'rp-h')}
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
          <div class="card-head">${h2('Processes', 'clone.procs', 'h-procs')}</div>
          <div id="c-procs"></div>
          <p class="hint">Only processes started from this dashboard can be stopped here or show their log. A clone that answers but was started elsewhere is left alone.</p>
          <div id="c-log"></div>
        </section>
        <section class="card" aria-labelledby="h-actions">
          ${h2('World actions', 'clone.actions', 'h-actions')}
          <div class="row">
            ${bh(html`<button class="btn primary" data-act="open-live">${icon('world')} Open live app</button>`, 'btn.openlive')}
            ${bh(html`<a class="btn" href="${H.changelog(name)}">${icon('list')} Change log</a>`, 'page.changelog')}
            ${bh(html`<button class="btn" data-act="job" data-what="init">Init</button>`, 'btn.init')}
            ${bh(html`<button class="btn" data-act="job" data-what="check">Check</button>`, 'btn.check')}
            ${bh(html`<button class="btn danger" data-act="job" data-what="reset">Reset world</button>`, 'btn.reset')}
            ${bh(html`<button class="btn danger" data-act="job" data-what="reset-all">Reset everything</button>`, 'btn.resetall')}
          </div>
          <label class="check small section-gap"><input type="checkbox" data-change="check-ui" ${ui.checkUi ? 'checked' : ''}> Check also drives the UI (slower) ${help('btn.checkui')}</label>
          <p class="hint">Init discovers the world (people, processes, clock). Check proves that each process changes the app. Reset undoes every world change. Open live app starts the live proxy: pages opened through it update in place.</p>
          <div id="c-live-url" aria-live="polite"></div>
          <div id="c-act-out" aria-live="polite"></div>
          <hr>
          ${worldForm('cw')}
        </section>
      </div>
      <section class="card section-gap" id="c-docker" aria-label="Docker"></section>
      <div id="c-dk-log"></div>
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
      ctx.patch('#c-docker', dockerView(), JSON.stringify([c.docker, c.reachable, c.world && c.world.initialised, ui.dkLog, ui.dkBusy]));
      if (ui.dkLog) await loadDockerLog(); else patch('#c-dk-log', '');
      ctx.patch('#c-engine', c.engine ? html`<section class="card" aria-labelledby="h-eng">${h2('Live world', 'col.liveworld', 'h-eng')}${engineView(c.engine, false)}</section>` : '', JSON.stringify(c.engine));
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
      const dk = c.docker || {};
      const dkBusy = (dk.up && !dk.ready) || dk.world_running || !!ui.dkLog;
      poll.set(starting || worldOn || logLive || dkBusy || Date.now() < boostUntil);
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
      return html`<div class="page-head"><h1>${c.name}${help('page.clone')}</h1><span class="chips">${appState(c)}${c.engine ? html`${chip('live world', 'ok')}${protectChip(c.engine.protect)}` : ''}</span><span class="grow"></span>
          <a class="btn" href="${H.tasks(c.name)}">${icon('list')} Tasks (${num(c.tasks.total)})</a><a class="btn" href="${H.features(c.name)}">FEATURES.md</a></div>
        <dl class="kv card">
          <dt>Repo</dt><dd>${c.repo}</dd>
          <dt>URL ${help('clone.url')}</dt><dd>${url ? html`<a href="${url}" target="_blank" rel="noopener">${url}</a>` : c.url} <span class="faint small">(direct, not live; use Open live app for pages that follow the world)</span></dd>
          <dt>Ports</dt><dd>web ${c.web_port} · api ${c.api_port}</dd>
          <dt>Data ${help('clone.data')}</dt><dd>${c.sandbox_ref ? html`<span class="mono" title="${c.sandbox_ref}">${shortRef(c.sandbox_ref)}</span> <span class="faint small">(task sandbox: this branch's data)</span>` : c.seed_db ? html`<span class="mono">${c.seed_db}</span> <span class="faint small">(the repo's local data.db, copied read-only)</span>` : 'the repo\'s own data'}</dd>
          <dt>Pack ${help('clone.pack')}</dt><dd>${c.pack || html`<span class="faint">guessed by init</span>`}</dd>
        </dl>`;
    }
    function procsView() {
      const rows = [['sandbox', 'Sandbox', c.sandbox], ['world', 'World', c.world_proc], ['proxy', 'Live proxy', c.proxy]];
      const procHelp = { sandbox: 'idea.sandbox', world: 'idea.world', proxy: 'idea.proxy' };
      return tbl(['Process', 'State', 'Details', 'Actions'], rows.map(([kind, label, p]) => {
        const alive = !!(p && p.alive);
        let state;
        let extra = '';
        const btns = [];
        if (kind === 'sandbox') {
          state = alive ? (c.reachable ? chip('running', 'ok') : chip('starting', 'warn', 'Waiting for the app to answer; the first start installs dependencies')) :
            c.reachable ? chip('running elsewhere', 'info', 'Answers on its port but was not started from this dashboard') : p ? chip('exited', 'muted') : chip('stopped', 'muted');
          if (!alive && !c.reachable) {
            btns.push(bh(html`<button class="btn small primary" data-act="sandbox-start">Start</button>`, 'btn.start'));
            btns.push(html`<label class="check small"><input type="checkbox" data-change="api-only" ${ui.apiOnly ? 'checked' : ''}> API only ${help('btn.apionly')}</label>`);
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
        if (alive) btns.push(bh(html`<button class="btn small danger" data-act="proc-stop" data-kind="${kind}">Stop</button>`, 'btn.stop'));
        if (p) btns.push(bh(html`<button class="btn small" data-act="proc-log" data-kind="${kind}" aria-pressed="${ui.logKind === kind ? 'true' : 'false'}">Log</button>`, 'btn.log'));
        return [html`<span class="bh"><strong>${label}</strong>${help(procHelp[kind])}</span>`, state, details, html`<div class="row">${btns}</div>`];
      }), 'compact');
    }
    function dockerView() {
      const d = c.docker || {};
      const s = d.services || {};
      const up = !!d.up;
      const stateChip = (x, role) => {
        if (!x) return chip(role === 'world' ? 'off' : 'not created', 'muted');
        if (!x.running) return chip(x.state || 'stopped', 'muted', x.status || '');
        if (x.health === 'starting') return chip('starting', 'warn', 'Starting: the website and API do not answer yet');
        if (x.health === 'unhealthy') return chip('unhealthy', 'bad', x.status || '');
        return chip('running', 'ok', x.status || '');
      };
      const roles = [['app', 'App (website + API)', 'dk.app'], ['proxy', 'Live proxy', 'dk.proxy'], ['world', 'World', 'dk.world']];
      const rows = roles.map(([role, label, h]) => {
        const x = s[role];
        let link = '';
        if (role === 'app' && x && x.running) link = html`<a href="${d.web_url}" target="_blank" rel="noopener">${d.web_url}</a> <span class="faint small">(direct)</span>`;
        if (role === 'proxy' && d.proxy_url) link = html`<a href="${d.proxy_url}" target="_blank" rel="noopener">${d.proxy_url}</a> <span class="faint small">(live: pages update in place)</span>`;
        if (role === 'world' && x && x.running) link = html`<span class="small">acts on the app now; each event is a line in its log</span>`;
        const details = x ? html`${link}<div class="sub mono">${x.name} · ${trunc(x.image || '', 56)}</div><div class="sub">${x.status || ''}</div>` : html`<span class="faint">${role === 'world' ? 'starts when you press Start world in Docker' : '–'}</span>`;
        const btns = x ? [bh(html`<button class="btn small" data-act="dk-log" data-what="${role}" aria-pressed="${ui.dkLog === role ? 'true' : 'false'}">Log</button>`, 'btn.dklog')] : [];
        return [html`<span class="bh"><strong>${label}</strong>${help(h)}</span>`, stateChip(x, role), details, html`<div class="row">${btns}</div>`];
      });
      const top = [];
      if (!up) top.push(bh(html`<button class="btn primary" data-act="dk-up">${icon('play')} Start in Docker</button>`, 'btn.dkup'));
      else top.push(bh(html`<button class="btn danger" data-act="dk-down">Stop Docker</button>`, 'btn.dkdown'));
      if (d.proxy_url) top.push(html`<a class="btn" href="${d.proxy_url}" target="_blank" rel="noopener">${icon('world')} Open live app</a>`);
      if (up && d.ready && !d.world_running) {
        top.push(bh(html`<button class="btn" data-act="dk-world-up" ${c.world && c.world.initialised ? '' : 'disabled title="Run Init first"'}>${icon('bolt')} Start world in Docker</button>`, 'btn.dkworld'));
        top.push(html`<label class="small">busy <input type="number" min="0.1" max="50" step="0.5" value="${ui.dkBusy || 3}" data-change="dk-busy" style="width:4.5em" aria-label="World busy factor"></label>${help('dk.busy')}`);
      }
      if (d.world_running) top.push(html`<button class="btn danger" data-act="dk-world-down">Stop world</button>`);
      const head = up ? (d.ready ? chip('up in Docker', 'ok') : chip('starting in Docker', 'warn')) : chip('not in Docker', 'muted');
      return html`<div class="card-head">${h2('Docker', 'clone.docker')}${head}<span class="grow"></span><span class="faint small mono">${d.project || ''}</span></div>
        <p class="hint">A second copy of this clone, as containers you can see in Docker Desktop: the clone's own image (website and API, with the data its tasks were written for), the live proxy, and a live world. It has its own address${d.web_url ? html` (<a href="${d.web_url}" target="_blank" rel="noopener">${d.web_url}</a>)` : ''}, so the Mac copy on ${c.url} keeps running unchanged. To run a task or an evaluation on it, choose <strong>Where it runs: Docker copy</strong>. Stop removes the containers and their data: the next start is fresh.</p>
        <div class="row">${top}</div>
        <div id="c-dk-out" aria-live="polite"></div>
        ${tbl(['Container', 'State', 'Details', 'Actions'], rows, 'compact')}
        ${d.engine ? html`<div class="section-gap">${h2('Live world in Docker', 'dk.world')}${engineView(d.engine, false)}</div>` : ''}`;
    }
    async function loadDockerLog() {
      const svc = ui.dkLog;
      try {
        const r = await api(API.clone(name) + '/docker/logs/' + svc);
        if (!ctx.alive || ui.dkLog !== svc) return;
        patch('#c-dk-log', html`<section class="card section-gap"><div class="card-head"><h3 style="margin:0">Docker log: ${svc}</h3><span class="faint small">last 300 lines, newest at the bottom</span><span class="grow"></span><button class="btn small" data-act="dk-log" data-what="${svc}">Close log</button></div>
          <pre class="log tall" data-sk="dklog-${svc}" data-follow="1" tabindex="0" aria-label="Docker ${svc} log">${r.log && r.log.length ? r.log.join('\n') : '(empty log)'}</pre></section>`);
      } catch (e) { patch('#c-dk-log', errBox(e, 'Docker log')); }
    }
    function worldView() {
      const w = c.world || {};
      if (!w.initialised) return html`${h2('World', 'clone.world')}${emptyInline(html`Not initialised: there is no world.yaml yet. Start the sandbox, then press <strong>Init</strong>.`)}`;
      const procs = w.processes || [];
      const on = procs.filter((p) => p.enabled), off = procs.filter((p) => !p.enabled);
      const shown = ui.showOff ? procs : on;
      const ov = w.overrides && Object.values(w.overrides).some((v) => v && (typeof v !== 'object' || Object.keys(v).length));
      const ag = w.agent;
      return html`<div class="card-head">${h2('World', 'clone.world')}${chip('initialised', 'ok')}${readinessChip(w.readiness)}<span class="grow"></span><span class="faint small">generated ${when(w.generated_at)}</span></div>
        <dl class="kv">
          <dt>Category ${help('clone.pack')}</dt><dd>${w.category || '–'}</dd>
          <dt>Clock ${help('clone.clock')}</dt><dd>${w.clock || '–'}</dd>
          <dt>Agent user ${help('clone.agentuser')}</dt><dd>${ag ? html`<code>${ag.table}.${ag.key} = ${String(ag.id)}</code> <span class="faint small">${ag.source || ''}</span>
            ${(ag.aliases || []).length ? html`<div class="small muted">also: ${join(ag.aliases.map((a) => html`<code>${a.table}</code> ${(a.ids || []).length} rows via ${a.via}`), '; ')}</div>` : ''}` : html`<span class="faint">not found (the world cannot tell the agent from other people)</span>`}</dd>
          <dt>Readiness ${help('clone.readiness')}</dt><dd>${w.readiness ? `${w.readiness.passed} of ${w.readiness.total} checks passed` : 'not checked yet (press Check)'}</dd>
          <dt>Learned from the website ${help('clone.learned')}</dt><dd>${(w.learned || {}).reads || 0} reads (Check replays them) · ${(w.learned || {}).writes || 0} example writes (oracle drafting copies them) <span class="faint small">: use the site through Open live app to add more</span></dd>
          ${ov ? html`<dt>Overrides</dt><dd><code>${JSON.stringify(w.overrides)}</code></dd>` : ''}
        </dl>
        <div class="card-head section-gap"><h3 style="margin:0">Processes: ${on.length} on, ${off.length} off ${help('clone.processes')}</h3><span class="grow"></span>
          ${off.length ? html`<label class="check small"><input type="checkbox" data-change="show-off" ${ui.showOff ? 'checked' : ''}> Show the ${off.length} processes that are off</label>` : ''}</div>
        <div class="row small section-gap"><label for="c-fire-where">Aim (optional SQL on the process's table)</label>${help('clone.fire_where')}
          <input id="c-fire-where" class="grow" placeholder="e.g. provider_id = 2710" autocomplete="off"></div>
        <p class="faint small">Fire now: one event of that process right away, fully dynamic. Without an aim it lands mostly
          on things tied to the person (their doctors, their chats), so it shows on their pages.</p>
        ${shown.length ? html`<div class="scroll short" data-sk="wprocs" tabindex="0">${tbl([{ t: 'Process', h: 'idea.process' }, 'Kind', 'State', 'Why', { t: 'Switch', h: 'btn.procswitch' }, { t: 'Fire', h: 'btn.fire' }], shown.map((p) => [html`<code>${p.name}</code>`, p.kind, html`${p.enabled ? chip('on', 'ok') : chip('off', 'muted')}${p.switched ? html` <span class="faint small" title="Set by a person in world.yaml overrides">(yours)</span>` : ''}`, html`<span class="muted">${p.reason || ''}</span>`,
          html`<button class="btn small" data-act="proc-switch" data-what="${p.name}" data-on="${p.enabled ? '0' : '1'}">${p.enabled ? 'Turn off' : 'Turn on'}</button>`,
          p.enabled && !['talk', 'cascade'].includes(p.kind) ? html`<button class="btn small" data-act="fire" data-what="${p.name}">${icon('bolt')} Fire now</button>` : '']), 'compact')}</div>` : emptyInline('No processes are on.')}`;
    }
    function branchesView() {
      const b = c.branches || {};
      return html`<div class="card-head">${h2('Task branches', 'clone.branches')}${b.present ? chip('present', 'ok') : chip('none', 'muted')}<span class="grow"></span>
          ${b.present ? bh(html`<button class="btn small" data-act="sync">Sync tasks from branches</button>`, 'btn.sync') : ''}</div>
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
      return html`<div class="card-head">${h2('Tasks', 'clone.tasks')}<span class="grow"></span><a class="small" href="${H.tasks(c.name)}">Open tasks</a> <a class="small" href="#/evals">Evaluate</a> <a class="small" href="${H.features(c.name)}">FEATURES.md</a></div>
        ${t.total ? html`<p><span class="big-num">${num(t.total)}</span> tasks</p>
          ${tbl([{ t: 'Runnable', h: 'task.col.runnable' }, { t: 'Tasks', c: 'num' }, 'Meaning'], Object.entries(t.by_status || {}).map(([k, v]) => [runnableChip(k), num(v), html`<span class="muted small">${RUNNABLE_HELP[k] || ''}</span>`]), 'compact')}`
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
      if (what === 'reset-all' && !confirm(`Reset everything in ${name}? This undoes every change in its change log: the world's AND people's own (bookings, carts made by hand).`)) return;
      act(btn, $('#c-act-out'), async () => {
        const job = await api(API.clone(name) + '/do/' + what, { body: what === 'check' ? { ui: ui.checkUi } : {} });
        mountJob(ctx, $('#c-jobs'), job, () => load());
      });
    };
    ctx.actions['proc-switch'] = (btn) => act(btn, $('#c-act-out'), async () => {
      const on = btn.dataset.on === '1';
      await api(API.clone(name) + '/world/process', { body: { process: btn.dataset.what, enabled: on } });
      toast(`${btn.dataset.what} turned ${on ? 'on' : 'off'}${on ? ': press Check to prove it shows in the app' : ''}`);
      ctx.sigs['#c-world'] = null;
      await load();
    });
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
    ctx.changes['dk-busy'] = (el) => { const v = parseFloat(el.value); if (v > 0) ui.dkBusy = v; };
    ctx.actions['dk-up'] = (btn) => act(btn, $('#c-dk-out'), async () => {
      const job = await api(API.clone(name) + '/docker/up', { body: {} });
      mountJob(ctx, $('#c-jobs'), job, () => load());
      toast('Starting in Docker. The first start builds the images (several minutes): follow it in the job log below');
      boostUntil = Date.now() + 30 * 60000;
      poll.on();
    });
    ctx.actions['dk-down'] = (btn) => {
      if (!confirm(`Stop ${name} in Docker? Its containers and their data are removed; the next start begins from fresh data.`)) return;
      act(btn, $('#c-dk-out'), async () => {
        const job = await api(API.clone(name) + '/docker/down', { body: {} });
        mountJob(ctx, $('#c-jobs'), job, () => load());
        boost();
      });
    };
    ctx.actions['dk-world-up'] = (btn) => act(btn, $('#c-dk-out'), async () => {
      await api(API.clone(name) + '/docker/world-up', { body: { busy: ui.dkBusy || 3 } });
      toast('The world runs in Docker: open the live app to watch it change');
      ui.dkLog = 'world';
      boost();
      await load();
    });
    ctx.actions['dk-world-down'] = (btn) => act(btn, $('#c-dk-out'), async () => {
      await api(API.clone(name) + '/docker/world-down', { body: {} });
      toast('Stopped the world in Docker');
      boost();
      await load();
    });
    ctx.actions['dk-log'] = (btn) => { ui.dkLog = ui.dkLog === btn.dataset.what ? null : btn.dataset.what; ctx.sigs['#c-docker'] = null; load(); };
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
  const wiz = { repo: '', variant: '', ref: '', pack: '', seedDb: false };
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
    const STEP_HELP = { 1: 'wz.register', 2: 'wz.sandbox', 3: 'wz.init', 4: 'wz.check', 5: 'wz.world', 6: 'wz.live' };
    const step = (n, title, hint, body) => html`<section class="card wstep" id="ws${n}" aria-labelledby="ws${n}-h"><div class="n" id="ws${n}-n" aria-hidden="true">${n}</div><div>
      <h2 id="ws${n}-h">${n}. ${title}${help(STEP_HELP[n])}</h2><p class="hint">${hint}</p><div id="ws${n}-state" class="section-gap"></div>${body}<div id="ws${n}-out" aria-live="polite"></div></div></section>`;
    ctx.render(html`
      ${pageHead('Make an app dynamic', 'page.wizard', '', 'Six steps take a clone repo to a live, dynamic app: register it, start a sandbox copy, let the World Driver discover its world, prove the world changes the app, start the world, and open the app through the live proxy. Each step shows its result; steps already done are ticked.')}
      <div class="steps">
        ${step(1, 'Register', 'Adds the clone to clones.yaml with free ports.', html`<form data-submit="register" class="section-gap">
          <div class="fields">
            <div class="field"><label for="w-repo">Repo</label><select id="w-repo" name="repo" data-change="w-field">
              ${unreg.length ? html`<optgroup label="Not registered yet">${unreg.map(opt)}</optgroup>` : ''}
              ${reg.length ? html`<optgroup label="Registered (add a variant)">${reg.map(opt)}</optgroup>` : ''}</select></div>
            <div class="field"><label for="w-variant">Variant (optional) ${help('wz.variant')}</label><input id="w-variant" name="variant" type="text" size="12" value="${wiz.variant}" placeholder="e.g. tasks" data-input="w-field"></div>
            <div class="field"><label for="w-ref">Data ref (optional) ${help('wz.ref')}</label><input id="w-ref" name="ref" type="text" class="wide" list="w-refs" value="${wiz.ref}" placeholder="refs/remotes/origin/atomic-feature-tasks/…" data-input="w-field"><datalist id="w-refs"></datalist></div>
            <div class="field"><label for="w-pack">Pack (optional) ${help('wz.pack')}</label><input id="w-pack" name="pack" type="text" size="10" value="${wiz.pack}" placeholder="guessed" data-input="w-field"></div>
          </div>
          <label class="check small section-gap"><input type="checkbox" id="w-seeddb" data-change="w-seed" ${wiz.seedDb ? 'checked' : ''}> Use the repo's local <code>backend/data/data.db</code> (for a repo whose data is not in git) ${help('wz.seeddb')}</label>
          <p class="hint" id="w-datahint"></p>
          <p class="hint">The clone will be named <code id="w-name"></code>. A variant registers a second copy of the same repo (for example <code>rl_zocdoc@tasks</code>). The data ref is a git ref whose data the sandbox uses, usually one of the repo's atomic-feature-tasks branches, so branch tasks run on the data they were written for; leave it empty for the repo's own data. <span id="w-refhint"></span></p>
          <div class="row section-gap"><button class="btn primary" type="submit" id="w-reg">Register</button></div>
        </form>`)}
        ${step(2, 'Start sandbox', 'A disposable running copy of the clone. The first start installs dependencies and can take a few minutes; this page follows it until the app answers.', html`<div class="row">
          <button class="btn primary" data-act="w-sandbox" id="w-sb">Start sandbox</button><label class="check small"><input type="checkbox" id="w-apionly"> API only (no frontend) ${help('btn.apionly')}</label></div><div id="ws2-log"></div>`)}
        ${step(3, 'Init', 'Discovers the world: who the agent is, which tables other people change, the clock.', html`<button class="btn primary" data-act="w-job" data-what="init" id="w-init">Run init</button>`)}
        ${step(4, 'Check', 'Proves each world process really changes the app (readiness).', html`<div class="row"><button class="btn primary" data-act="w-job" data-what="check" id="w-check">Run check</button><label class="check small"><input type="checkbox" id="w-checkui"> also drive the UI (slower) ${help('btn.checkui')}</label></div>`)}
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
      const repoInfo = data.repos.find((r) => r.repo === wiz.repo) || {};
      $('#w-datahint').textContent = !wiz.repo ? '' : repoInfo.data_in_git ? `${wiz.repo} keeps its data in git: no local file needed.`
        : repoInfo.local_db_mb != null ? `${wiz.repo} does not keep its data in git; its local data.db is there (${repoInfo.local_db_mb} MB): tick the box above.`
        : `${wiz.repo} does not keep its data in git and has no local data.db: run pnpm reset in ../dynamic-rl/${wiz.repo} first, or let the sandbox seed one.`;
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
        [!!c, c ? html`${chip('done', 'ok')} Registered as <a href="${H.clone(c.name)}">${c.name}</a> at <span class="mono">${c.url}</span>${c.sandbox_ref ? html`, data from <span class="mono">${shortRef(c.sandbox_ref)}</span>` : c.seed_db ? html`, data from the repo's local <span class="mono">data.db</span>` : ''}.` : html`<span class="muted">Not registered yet.</span>`],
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
    ctx.changes['w-seed'] = (el) => { wiz.seedDb = el.checked; refresh(); };
    ctx.inputs['w-field'] = (el) => { wiz[el.name] = el.value; refresh(); };
    ctx.submits.register = (form) => act($('#w-reg'), $('#ws1-out'), async () => {
      const body = { repo: wiz.repo };
      if (wiz.variant.trim()) body.variant = wiz.variant.trim();
      if (wiz.ref.trim()) body.ref = wiz.ref.trim();
      if (wiz.pack.trim()) body.pack = wiz.pack.trim();
      if (wiz.seedDb) body.seed_db = true;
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
    ctx.render(html`${pageHead('Tasks', 'page.tasks', html`<a class="btn" href="#/evals">${icon('chart')} Evaluations</a>`, 'Grader tasks per clone: mirrored from the repo\'s atomic-feature-tasks branches, or generated from a FEATURES.md. Pick a clone to run tasks once or evaluate them many times.')}
      <section class="card">${d.clones.length ? tbl([{ t: 'Clone', h: 'col.clone' }, { t: 'Tasks', h: 'col.tasks' }, { t: 'Task branch', h: 'col.branch' }, { t: 'App', h: 'col.app' }, ''], d.clones.map((c) => [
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
      ${pageHead(`Tasks: ${clone}`, 'page.tasks', html`${bh(html`<button class="btn" data-act="sync">Sync tasks from branches</button>`, 'btn.sync')}<a class="btn" href="${H.features(clone)}">FEATURES.md</a><a class="btn" href="${H.clone(clone)}">Clone</a>`, 'Select tasks in the table, then run them once (each run tells one story) or evaluate them k times (statistics: pass@1 ± SE, pass@k, pass^k).')}
      <div id="t-status"></div>
      <div id="t-branches"></div>
      <div id="t-jobs"></div>
      <div id="t-queue"></div>
      <section class="card" aria-labelledby="t-h">
        <div class="card-head">${h2('Tasks', 'page.tasks', 't-h')}<span class="muted" id="t-count" aria-live="polite"></span>${help('task.filters')}</div>
        <form class="filters" role="search" aria-label="Filter tasks" data-submit="noop">
          <div class="field"><label for="t-q">Search feature or instructions</label><input id="t-q" type="search" value="${ui.q}" data-input="t-filter" name="q" placeholder="e.g. booking"></div>
          <div class="field"><label for="t-src">Source</label><select id="t-src" name="source" data-change="t-filter"><option value="">all</option>${opts(uniq((t) => t.source), ui.source, shortSource)}</select></div>
          <div class="field"><label for="t-st">Runnable</label><select id="t-st" name="status" data-change="t-filter"><option value="">all</option>${opts(uniq((t) => t.runnable && t.runnable.status), ui.status)}</select></div>
          <div class="field"><label for="t-v">Last verdict</label><select id="t-v" name="verdict" data-change="t-filter"><option value="">any</option><option value="__never" ${ui.verdict === '__never' ? 'selected' : ''}>never run</option><option value="__failed" ${ui.verdict === '__failed' ? 'selected' : ''}>any failure</option>${opts(uniq((t) => t.last_run && t.last_run.verdict), ui.verdict)}</select></div>
          <button class="btn small" type="button" data-act="t-clear">Clear filters</button>
        </form>
        <div id="t-table"></div>
      </section>
      <div class="grid2">${runPanel('rp', '')}${evalPanel('ep', clone)}</div>`);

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
          <th scope="col">Feature and instructions${help('task.col.feature')}</th><th scope="col">Runnable${help('task.col.runnable')}</th><th scope="col">Source${help('task.col.source')}</th><th scope="col">Tables${help('task.col.tables')}</th><th scope="col">Last run${help('task.col.last')}</th></tr></thead><tbody>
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
      if (btn) patch(btn, html`${icon('play')} ${n > 1 ? `Queue ${n} runs` : 'Queue run'}`);
      syncEvalPanel($('#ep'), n);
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
    wireEvalPanel(ctx, clone, () => data.tasks.filter((t) => ui.sel.has(t.id)).map((t) => t.id));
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
      <div class="page-head"><h1>${t.feature || id}${help('page.task')}</h1><span class="chips">${runnableChip(rn.status)}${t.kind ? chip(t.kind, 'outline') : ''}${t.category ? chip(t.category, 'outline') : ''}</span></div>
      ${rn.status && rn.status !== 'ok' ? html`<div class="card callout${rn.status === 'partial' ? '' : ' bad'}"><strong>${rn.status}:</strong> ${rn.why || RUNNABLE_HELP[rn.status] || ''}${(rn.missing || []).length ? html` Missing: ${join(rn.missing.map((m) => html`<code>${String(m)}</code>`), ' ')}` : ''}</div>` : ''}
      <div class="grid2">
        <section class="card" aria-labelledby="ti-h">${h2('Instructions', 'task.instructions', 'ti-h')}<p class="pre-wrap">${t.instructions || '(none)'}</p>
          <dl class="kv small section-gap"><dt>Starts at</dt><dd><code>${t.starting_url || '/'}</code></dd><dt>Source</dt><dd>${shortSource(t.source)}</dd><dt>Id</dt><dd class="mono">${t.id}</dd>
            ${(t.extra_features || []).length ? html`<dt>Also covers</dt><dd>${t.extra_features.join(', ')}</dd>` : ''}
            ${(t.also_in || []).length ? html`<dt>Also in</dt><dd>${t.also_in.map(String).join(', ')}</dd>` : ''}</dl>
          ${t.simplified ? html`<details class="section-gap"><summary>Simplified instructions</summary><p class="pre-wrap">${t.simplified}</p></details>` : ''}</section>
        <section class="card" aria-labelledby="tc-h">${h2('Grader criteria', 'task.criteria', 'tc-h')}
          ${(t.criteria || []).length ? html`<ol>${t.criteria.map((c) => html`<li>${c}</li>`)}</ol>` : html`<p class="muted">None listed.</p>`}
          ${h3('Rows it names', 'task.rows')}${rows.length ? tbl(['Table', 'Ids'], rows.map(([tb, ids]) => [html`<code>${tb}</code>`, join((ids || []).map((x) => html`<span class="mono">${String(x)}</span>`), ', ')]), 'compact') : html`<p class="muted small">None found.</p>`}
          ${h3('Tables it checks', 'task.tablesit')}<p>${(t.tables || []).length ? join(t.tables.map((x) => html`<code>${x}</code>`), ' ') : html`<span class="muted small">none found</span>`}</p></section>
      </div>
      <section class="card" aria-labelledby="tr-h">${h2(`Runs of this task (${d.runs.length})`, 'task.runs', 'tr-h')}
        ${d.runs.length ? tbl(['Run', 'Status', 'Verdict', 'Finished'], d.runs.map((r) => [html`<a class="mono" href="${H.run(r.id)}">${r.id}</a>`, chip(r.status), r.verdict ? verdictChip(r.verdict) : '–', when(r.finished_at)]), 'compact') : emptyInline('Never run.')}</section>
      <div class="grid2">${runPanel('rp', '1 task')}${evalPanel('ep', clone)}</div>
      <section class="card" aria-labelledby="tf-h">${h2('Files', 'task.files', 'tf-h')}
        ${files.length ? files.map((f) => html`<details data-k="f-${f}" ${f === 'grader.py' ? 'open' : ''} class="section-gap"><summary class="mono">${f}</summary>${codeLines(d.files[f])}</details>`) : emptyInline('No files.')}
        ${t.dir ? html`<p class="hint section-gap mono">${t.dir}</p>` : ''}</section>`);
    wireRunPanel(ctx, clone, () => [t.id]);
    wireEvalPanel(ctx, clone, () => [t.id]);
    syncRunPanel($('#rp'));
    syncEvalPanel($('#ep'), 1);
  }

  // ═══ page: one task run ═════════════════════════════════════════════════════
  const runUi = {};
  async function pageRun(ctx, id) {
    const ui = runUi[id] || (runUi[id] = { attempt: 'all', who: 'all', noops: false, limit: 300, hitsAll: false, liveUrl: null, clf: newClf({ attempt: 'dynamic' }) });
    ui.cl = null; ui.clErr = null; ui.files = null;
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
      await loadExtras();
    }
    // the change log and the files: read again when the run's status changes (they are written while grading)
    let extrasKey = '';
    async function loadExtras(force) {
      const key = `${run.status}|${run.phase}|${ui.clf.attempt}`;
      if (key === extrasKey && !force) return;
      extrasKey = key;
      try { ui.cl = await api('/api/runs/' + enc(id) + '/changes?attempt=' + enc(ui.clf.attempt)); ui.clErr = null; } catch (e) { ui.cl = null; ui.clErr = e; }
      try { ui.files = await api('/api/runs/' + enc(id) + '/files'); } catch (e) { ui.files = { files: [], error: e }; }
      if (ctx.alive) draw();
    }
    const draw = () => patch('#r', runView(run, ui));
    ctx.changes['cl-f'] = (el) => {
      ui.clf[el.name] = el.value; ui.clf.limit = 200;
      if (el.name === 'attempt') { ui.clf.neutral = ''; ui.cl = null; draw(); loadExtras(true); } else draw();
    };
    ctx.inputs['cl-q'] = (el) => { ui.clf.q = el.value; draw(); };
    ctx.actions['cl-more'] = () => { ui.clf.limit += 500; draw(); };
    ctx.actions['to-cl'] = () => { ui.clf.neutral = ''; ui.clf.who = 'world'; draw(); const el = $('#cl-card'); if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' }); };
    ctx.actions.cancel = (btn) => {
      if (!confirm('Cancel this run? Its changes are undone.')) return;
      act(btn, null, async () => { await api('/api/runs/' + enc(id) + '/cancel', { body: {} }); toast('Cancel requested'); await load(); });
    };
    ctx.actions.grade = (btn) => act(btn, null, async () => { await api('/api/runs/' + enc(id) + '/grade', { body: {} }); toast('Grading now'); poll.on(); await load(); });
    ctx.actions['open-task'] = (btn) => act(btn, null, async () => {
      const url = await openLive(run.clone, (run.task && run.task.starting_url) || '/', null, run.runs_on);
      if (url) { ui.liveUrl = url; draw(); }
    });
    ctx.changes['tl-attempt'] = (el) => { ui.attempt = el.value; draw(); };
    ctx.changes['tl-who'] = (el) => { ui.who = el.value; draw(); };
    ctx.changes['tl-noops'] = (el) => { ui.noops = el.checked; draw(); };
    ctx.actions['tl-more'] = () => { ui.limit += 500; draw(); };
    ctx.actions['hits-all'] = () => { ui.hitsAll = true; draw(); };
    await load();
  }

  // a grade box; controls (nop, world-only) are good when they stay below 1
  function rewardBox(label, v, key, control) {
    const tone = v == null ? 'muted' : control ? (v >= 1 ? 'bad' : 'ok') : v >= 1 ? 'ok' : 'bad';
    return html`<div class="reward${control ? ' ctl' : ''}"><div class="v ${tone}">${rew(v)}</div><div class="k">${label}${key ? help(key) : ''}</div></div>`;
  }
  function runView(r, ui) {
    const active = ACTIVE.has(r.status);
    const t = r.task || {};
    const before = r.before && r.before.reward, after = r.after && r.after.reward;
    const stat = r.static && r.static.grade ? r.static.grade.reward : null;
    const wo = r.controls && r.controls.world_only && r.controls.world_only.grade ? r.controls.world_only.grade.reward : null;
    const human = r.doer === 'human';
    return html`
      <div class="crumbs"><a href="#/runs">Task runs</a> / <a href="${H.clone(r.clone)}">${r.clone}</a> / <span class="mono">${r.id}</span></div>
      <section class="card" aria-label="Run summary">
        <div class="run-head">
          <div>
            <h1>${t.feature || t.id || r.id}${help('page.run')}</h1>
            <div class="row section-gap">${r.verdict ? verdictChip(r.verdict, true) : ''}${r.verdict ? help('v.' + r.verdict) : ''}${chip(r.status)}${r.verdict ? html`<span class="muted small">${VERDICT_HELP[r.verdict] || ''}</span>` : ''}</div>
            ${r.phase && r.phase !== r.status ? html`<p class="phase">${r.phase}</p>` : ''}
            <p class="small muted">${r.runs_on === 'docker' ? html`on the <strong>Docker copy</strong> (<span class="mono">${r.app_url}</span>) · ` : ''}${human ? 'done by hand' : 'API agent'} · world ${r.world ? html`on, aim <strong>${r.aim}</strong>, busy ×${r.busy}` : 'off'} · seed ${r.seed == null ? '–' : r.seed} · static baseline ${r.static_baseline ? 'on' : 'off'}${r.aimed_events != null ? ` · ${num(r.aimed_events)} aimed events` : ''}
              · <a href="${H.task(r.clone, t.id)}">task</a>${r.world_run_id ? html` · <a href="${H.worldRun(r.world_run_id)}">world run</a>` : ''}${r.eval_id ? html` · <a href="${H.evalPage(r.eval_id)}">evaluation</a> (trial ${r.trial})` : ''}${r.controls_on ? ' · controls on' : ''}${r.world && r.time_policy ? html` · time <strong>${r.time_policy}</strong>${r.time_policy === 'step' ? ` (${r.step_seconds} s per action)` : r.time_policy === 'paused' ? ` (+${r.think_seconds} s per action)` : ''}` : ''}</p>
            <p class="small faint">queued ${fmtTime(r.queued_at)}${r.started_at ? ` · started ${fmtTime(r.started_at)}` : ''}${r.finished_at ? ` · finished ${fmtTime(r.finished_at)} · took ${secs(dur(r.started_at, r.finished_at))}` : ''}${!r.finished_at && r.started_at ? html` · running for <span data-since="${parseT(r.started_at)}">${secs(dur(r.started_at))}</span>` : ''}</p>
          </div>
          <div class="stack">
            <div class="rewards" role="group" aria-label="Grader rewards">${rewardBox('Before', before, 'run.before')}<span class="arrow" aria-hidden="true">→</span>${rewardBox(r.world ? 'After (world on)' : 'After', after, 'run.after')}${r.static_baseline || stat != null ? rewardBox('Static baseline', stat, 'run.staticbox') : ''}${r.controls_on || wo != null ? rewardBox('World only', wo, 'run.worldonly', true) : ''}${r.fair ? rewardBox(r.fair.void ? 'Fair (void)' : 'Fair', r.fair.reward, 'fg.card') : ''}</div>
            ${active ? html`<div class="row end">${bh(html`<button class="btn danger" data-act="cancel">Cancel run</button>`, 'btn.cancel')}</div>` : ''}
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
          <div class="actions">${bh(html`<button class="btn primary big" data-act="grade">I'm done — grade it</button>`, 'btn.grade')}</div>
        </section>` : human && active ? html`<div class="card callout info">This run is done by hand. When it reaches <strong>waiting-for-person</strong>, this page shows the task and a button to grade it.</div>` : ''}
      ${r.fair || (r.world && r.fair_on) ? html`<section class="card" aria-label="Fair grade">${fairView(r)}</section>` : ''}
      <div class="grid2">
        <section class="card" aria-label="Reward breakdown">${rewardView(r)}</section>
        <section class="card" aria-label="Negative controls">${controlsView(r)}</section>
      </div>
      <div class="grid2">
        <section class="card" aria-label="Why">${explanationView(r)}</section>
        <section class="card" aria-label="Grader criteria">${criteriaView(r)}</section>
      </div>
      <section class="card" aria-label="World impact">${impactView(r, ui)}</section>
      <section class="card" aria-label="Timeline">${timelineView(r, ui)}</section>
      <section class="card" aria-label="Change log">${changelogCard(r, ui)}</section>
      <section class="card" aria-label="FEATURES.md suggestion">${suggestionView(r)}</section>
      <div class="grid2">
        <section class="card" aria-label="Changes by table">${changesView(r)}</section>
        <section class="card" aria-label="Final answer">${answerView(r)}</section>
      </div>
      <section class="card" aria-label="Files behind this run">${filesCard(ui)}</section>`;
  }
  // the labelled rewards (reward.json)
  const RW_ORDER = [['Primary', ['reward', 'success', 'criteria']], ['Compared with the world off', ['goal_static', 'adapted']],
    ['Controls (must stay below 1)', ['nop', 'world_only', 'controls_ok']], ['Gated', ['gated_reward']],
    ['Fair (the agent\'s own work)', ['neutral', 'fair_reward', 'void', 'no_collateral', 'met_world', 'adapted_to_change']]];
  const RW_BAD_WHEN_HIGH_FAIR = new Set(['void']);
  const RW_BAD_WHEN_HIGH = new Set(['nop', 'world_only']);
  function rewardView(r) {
    const rw = r.reward;
    if (!rw) return html`${h2('Reward breakdown', 'run.reward')}<p class="muted">${ACTIVE.has(r.status) ? 'Written when the run is graded.' : 'This run has no reward breakdown (it ran before phase 1, or it failed early).'}</p>`;
    const rows = [];
    RW_ORDER.forEach(([g, keys]) => {
      if (!keys.some((k) => k in rw)) return;
      rows.push(html`<div class="grp">${g}</div>`);
      keys.forEach((k) => {
        const v = rw[k];
        const bad = v == null ? '' : RW_BAD_WHEN_HIGH.has(k) || RW_BAD_WHEN_HIGH_FAIR.has(k) ? (v >= 1 ? 'bad' : 'ok') : (v >= 1 ? 'ok' : v > 0 ? 'warn' : 'bad');
        rows.push(html`<span class="lab"><code>${k}</code>${help('rw.' + k)}</span>
          <div class="bar ${bad}" role="img" aria-label="${k} ${v == null ? 'not measured' : rew(v)}"><span style="width:${v == null ? 0 : Math.round(Math.max(0, Math.min(1, v)) * 100)}%"></span></div>
          <span class="val">${v == null ? html`<span class="faint">–</span>` : rew(v)}</span>`);
      });
    });
    return html`<div class="card-head">${h2('Reward breakdown', 'run.reward')}<span class="grow"></span><span class="faint small mono">reward.json</span></div><div class="rb">${rows}</div>`;
  }
  function fairView(r) {
    const f = r.fair;
    if (!f) return html`${h2('Fair grade', 'fg.card')}<p class="muted">${ACTIVE.has(r.status) ? 'Computed after the world-on attempt is graded.' : 'Not computed for this run (it ran before phase 2, or the world changed nothing).'}</p>`;
    const n = r.neutral || {};
    const m = f.met_world || {};
    const col = f.collateral || {};
    const fv = f.void ? 'void' : f.reward == null ? null : f.reward;
    return html`<div class="card-head">${h2('Fair grade', 'fg.card')}${chip(f.verdict, f.void ? 'warn' : String(f.verdict).startsWith('pass') ? 'ok' : 'bad')}${help('fg.verdict')}<span class="grow"></span>
        <span class="small muted">time policy <strong>${f.policy || r.time_policy || 'wall'}</strong> ${help('tp.policy')}</span></div>
      <p>${f.why}</p>
      <div class="rewards section-gap">${rewardBox('Raw', f.raw, 'fg.raw')}<span class="arrow" aria-hidden="true">→</span>${rewardBox('Neutral', f.neutral, 'fg.neutral')}${rewardBox('Static', f.static, 'run.staticbox')}
        <div class="reward"><div class="v ${fv === 'void' ? 'muted' : fv == null ? 'muted' : fv >= 1 ? 'ok' : 'bad'}">${fv === 'void' ? 'void' : rew(fv)}</div><div class="k">Fair reward${help('fg.void')}</div></div></div>
      <dl class="kv small section-gap">
        <dt>World changes undone ${help('fg.undone')}</dt><dd>${n.grade ? html`${num(n.undone)} undone, ${num(n.kept)} kept (the agent built on them)${(n.errors || []).length ? html` · <span style="color:var(--bad)">${n.errors.length} could not be undone: ${trunc(n.errors.join('; '), 200)}</span>` : ''}` : html`<span class="faint">${n.error || n.note || 'nothing to undo'}</span>`} <button class="btn small" data-act="to-cl">See each row</button></dd>
        <dt>Met a changed world ${help('fg.met')}</dt><dd>${m.met ? chip('yes', 'warn') : chip('no', 'muted')} ${m.hits ? `${m.hits} world changes on the task's rows${m.before_first_write != null ? `, ${m.before_first_write} before the agent's first write` : ''}` : 'the world did not touch the task\'s rows'}${m.first_agent_write ? html` <span class="faint">(first write ${fmtTime(m.first_agent_write)})</span>` : ''}</dd>
        <dt>Options used up ${help('fg.void')}</dt><dd>${(f.exhausted || []).length ? html`<span class="chips">${f.exhausted.map((x) => chip(x, 'warn'))}</span> found nothing left to take` : html`<span class="faint">none: the task stayed possible</span>`}
          ${(f.ran_out || []).filter((x) => !(f.exhausted || []).includes(x)).length ? html`<div class="sub faint">also ran out (cannot make the task impossible): ${(f.ran_out || []).filter((x) => !(f.exhausted || []).includes(x)).join(', ')}</div>` : ''}</dd>
        <dt>Collateral ${help('fg.collateral')}</dt><dd>${col.ok ? chip('none', 'ok') : html`<span class="chips">${(col.unexpected || []).map((u) => chip(`${u.op} ${u.table} ×${u.n}`, 'bad'))}</span>`}
          <div class="sub faint">expected: ${(col.expected_tables || []).join(', ') || '–'}${(col.side_effect_tables || []).length ? ` · side effects: ${col.side_effect_tables.join(', ')}` : ''}</div></dd>
      </dl>
      <div class="section-gap">${verdictRuleView({ raw: f.raw, neutral: f.neutral, static: f.static, exhausted: f.exhausted, verdict: f.verdict })}</div>`;
  }
  function controlsView(r) {
    const c = r.controls || {};
    const nop = c.nop && c.nop.grade ? c.nop.grade.reward : (r.before ? r.before.reward : null);
    const wo = c.world_only;
    const verdict = (v) => (v == null ? chip('not run', 'muted') : v >= 1 ? chip('passes: broken', 'bad') : chip('stays below 1', 'ok'));
    return html`${h2('Negative controls', 'run.controls')}
      ${tbl([{ t: 'Control', h: 'run.controls' }, { t: 'Grade', c: 'num' }, 'Result', 'What it did'], [
        [html`<strong>nop</strong>${help('rw.nop')}`, html`<span class="mono">${rew(nop)}</span>`, verdict(nop), html`<span class="small muted">Graded the untouched start: nobody acted, world off.</span>`],
        [html`<strong>world-only</strong>${help('rw.world_only')}`, html`<span class="mono">${rew(wo && wo.grade ? wo.grade.reward : null)}</span>`, verdict(wo && wo.grade ? wo.grade.reward : null),
          wo ? html`<span class="small muted">The world ran alone for ${secs(wo.seconds)} (same seed ${r.seed}, aim ${r.aim}): ${num((wo.changes || {}).world)} world changes, impact ${impactChip((wo.impact || {}).level)}${wo.world_run_id ? html` · <a href="${H.worldRun(wo.world_run_id)}">world run</a>` : ''}.</span>`
            : html`<span class="small faint">${r.controls_on ? (ACTIVE.has(r.status) ? 'Runs after the agent\'s attempts.' : 'Did not run (the run stopped early).') : 'Off for this run. Tick "Negative controls" when queueing, or use an evaluation.'}</span>`],
      ], 'compact')}
      <p class="hint">A task whose control passes is broken: a pass would not show the agent did anything (Harbor's "nop" agent must score 0).</p>`;
  }
  function explanationView(r) {
    const e = r.explanation;
    if (!e) {
      return html`${h2('Why', 'run.why')}<p class="muted">${ACTIVE.has(r.status) ? 'The explanation comes after grading.' : 'No explanation for this run (explain was off, the run stopped early, or there is no LLM key).'}</p>`;
    }
    return html`<div class="card-head">${h2('Why', 'run.why')}${e.verdict ? chip('LLM: ' + e.verdict, null, 'The explainer\'s reading. The computed verdict at the top compares the runs and is the reliable one.') : ''}</div>
      <p class="pre-wrap">${e.why || ''}</p>
      ${(e.evidence || []).length ? html`<h3>Evidence</h3><ul>${e.evidence.map((x) => html`<li>${typeof x === 'string' ? x : JSON.stringify(x)}</li>`)}</ul>` : ''}
      ${e.raw ? html`<details data-k="exraw"><summary>Raw LLM answer</summary><pre class="text">${e.raw}</pre></details>` : ''}`;
  }
  function criteriaView(r) {
    const cols = [['Before', r.before], [r.world ? 'After (world on)' : 'After', r.after]];
    if (r.static_baseline || r.static) cols.push(['Static', r.static && r.static.grade]);
    if (r.controls && r.controls.world_only) cols.push(['World only', r.controls.world_only.grade]);
    if (r.neutral && r.neutral.grade) cols.splice(2, 0, ['Neutral', r.neutral.grade]);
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
    if (!names.length) return html`${h2('Grader criteria', 'run.criteria')}<p class="muted">Not graded yet.</p>`;
    return html`${h2('Grader criteria', 'run.criteria')}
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
    if (!r.world) return html`${h2('World impact', 'run.impact')}<p class="muted">World off: nothing else changed the data.</p>`;
    const imp = r.impact;
    if (!imp) return html`${h2('World impact', 'run.impact')}<p class="muted">${ACTIVE.has(r.status) ? 'Measured when the world attempt ends.' : 'No impact recorded.'}</p>`;
    const hits = imp.hits || [];
    const counts = countBy(hits, 'level');
    const shown = ui.hitsAll ? hits : hits.slice(0, 100);
    return html`<div class="card-head">${h2('World impact on this task', 'run.impact')}${impactChip(imp.level)}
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
    const attemptChip = (a) => chip(a || '–', a === 'dynamic' ? 'info' : a === 'world-only' ? 'hot' : 'muted', a === 'dynamic' ? 'With the world on' : a === 'static' ? 'Static baseline, world off' : a === 'world-only' ? 'Control: the world alone, nobody acting' : '');
    const row = (i) => {
      if (i.k === 'step') {
        const s = i.s;
        const what = s.tool === 'done'
          ? html`<strong>finished</strong><div class="pre-wrap small">${parseMaybe(s.detail)}</div>`
          : html`<span class="mono">${s.call || s.tool}</span> ${httpChip(s.status)}${s.detail && s.detail !== '""' ? html`<div class="sub mono">${s.detail}</div>` : ''}${s.result ? html`<details class="plain" data-k="res-${s.attempt}-${s.n}"><summary>response</summary><pre class="text">${s.result}</pre></details>` : ''}`;
        return html`<tr class="step"><td class="mono small" title="${s.at}">${rel(i.t)}${s.world_s != null ? html`<div class="sub" title="world clock (virtual seconds) after this action">w ${s.world_s} s</div>` : ''}</td><td>${attemptChip(s.attempt)}</td><td><strong>agent</strong><div class="sub">step ${s.n}</div></td><td class="what">${what}</td></tr>`;
      }
      const e = i.e;
      return html`<tr class="event ${e.status === 'noop' ? 'noop' : ''} ${e.attempt === 'world-only' ? 'ctl' : ''}"><td class="mono small" title="${e.wall}">${rel(i.t)}</td><td>${attemptChip(e.attempt)}</td>
        <td class="nowrap"><strong>world</strong>${e.actor ? html`<div class="sub">${e.actor}</div>` : ''}</td>
        <td class="what"><code>${e.process}</code> ${chip(e.status, statusTone(e.status))}${e.target ? html` → <span class="mono">${e.target.table} ${keyStr(e.target.key)}</span>` : ''}
          ${e.note ? html`<div class="sub">${e.note}</div>` : ''}<div class="sub mono">virtual ${vtime(e.at)}</div></td></tr>`;
    };
    const sel = (id, act, label, options, v) => html`<div class="field"><label for="${id}">${label}</label><select id="${id}" data-change="${act}">${options.map(([k, l]) => html`<option value="${k}" ${k === v ? 'selected' : ''}>${l}</option>`)}</select></div>`;
    return html`<div class="card-head">${h2('Timeline', 'run.timeline')}<span class="muted small">${plural(nSteps, 'agent step')} · ${plural(nEv, 'world event')}</span><span class="grow"></span>
        <span class="legend" aria-hidden="true"><span><i style="background:var(--accent)"></i>agent step</span><span><i style="background:var(--warn)"></i>world event</span><span><i style="background:var(--hot)"></i>world-only control</span><span><i style="background:var(--border-strong)"></i>no-op</span></span></div>
      <div class="filters">
        ${sel('tl-attempt', 'tl-attempt', 'Attempt', [['all', 'all attempts'], ['dynamic', 'dynamic (world on)'], ['static', 'static (world off)'], ['world-only', 'world-only (control)']], ui.attempt)}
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
      return html`${h2('FEATURES.md suggestion', 'run.suggestion')}<p class="muted">${!e ? (ACTIVE.has(r.status) ? 'Comes with the explanation, after grading.' : 'None for this run.') : e.verdict === 'passed' ? 'The task passed: nothing to change.' : 'The explainer suggested no change.'}</p>`;
    }
    return html`<div class="card-head">${h2('FEATURES.md suggestion', 'run.suggestion')}${fm.feature ? html`<span class="muted">for <strong>${fm.feature}</strong></span>` : ''}<span class="grow"></span>
        ${fm.diff ? html`<a class="btn small" href="/api/runs/${enc(r.id)}/features.md" download="FEATURES.suggested.md">Download suggested FEATURES.md</a>` : ''}</div>
      ${fm.source ? html`<p class="small faint">Current source: ${fm.source}</p>` : ''}
      <dl class="kv"><dt>Problem</dt><dd>${fm.problem || '–'}</dd><dt>Change</dt><dd>${fm.change || '–'}</dd></dl>
      ${fm.diff ? html`<h3>Diff</h3>${diffView(fm.diff)}` : html`<p class="muted small">No diff: the feature's section was not found in the current FEATURES.md${fm.new_section ? '; the proposed section is below' : ''}.</p>`}
      ${fm.new_section ? html`<details data-k="newsec" class="section-gap"><summary>Proposed section in full</summary><pre class="text">${fm.new_section}</pre></details>` : ''}
      <p class="small section-gap"><a href="${H.features(r.clone)}">All FEATURES.md suggestions for ${r.clone}</a></p>`;
  }
  function changesView(r) {
    const ch = r.changes, sc = r.static && r.static.changes;
    if (!ch && !sc) return html`${h2('Changes by table', 'run.changes')}<p class="muted">${ACTIVE.has(r.status) ? 'Collected after grading.' : 'None recorded.'}</p>`;
    const rows = [...((ch && ch.by_table) || []).map((x) => ['dynamic', x]), ...((sc && sc.by_table) || []).map((x) => ['static', x])];
    const undo = (u, label) => (u ? html`<div>${label}: undid ${plural(u.changes, 'change')}${(u.errors || []).length ? html` <span style="color:var(--bad)">with ${u.errors.length} errors: ${u.errors.map(String).join('; ')}</span>` : ''}</div>` : '');
    return html`${h2('Changes by table', 'run.changes')}
      <p class="small">${ch ? html`With the world on: agent <strong>${num(ch.agent)}</strong>, world <strong>${num(ch.world)}</strong>.` : ''} ${sc ? html`Static: agent <strong>${num(sc.agent)}</strong>, world <strong>${num(sc.world)}</strong>.` : ''}</p>
      ${rows.length ? tbl(['Attempt', 'Who', 'Table', 'Op', { t: 'Rows', c: 'num' }], rows.map(([a, x]) => [chip(a, a === 'dynamic' ? 'info' : 'muted'), chip(x.who, x.who === 'agent' ? 'info' : 'warn'), html`<code>${x.table}</code>`, x.op, num(x.n)]), 'compact') : html`<p class="muted small">No rows changed.</p>`}
      <div class="small faint section-gap">${undo(r.undo_between, 'Between attempts')}${undo(r.undo, 'At the end')}</div>`;
  }
  function answerView(r) {
    if (r.doer === 'human') return html`${h2('Final answer', 'run.answer')}<p class="muted">Done by hand: there is no agent answer.</p>`;
    const a = r.agent, s = r.static && r.static.agent;
    if (!a && !s) return html`${h2('Agent\'s final answer', 'run.answer')}<p class="muted">${ACTIVE.has(r.status) ? 'The agent is not done yet.' : 'No answer recorded.'}</p>`;
    const block = (label, x) => html`<h3>${label}</h3><div class="row small muted">${chip(x.status)} ${plural(x.steps, 'step')} · ${secs(x.seconds)}</div><p class="pre-wrap">${x.answer || '(no answer)'}</p>`;
    return html`${h2('Agent\'s final answer', 'run.answer')}${a ? block('With the world on', a) : ''}${s ? block('Static baseline (world off)', s) : ''}`;
  }

  // ═══ transparency: the verdict rule, change logs, the files behind every grade ═══
  // the rules of fairgrade.verdict, in the order the code checks them
  const VERDICT_RULES = [
    ['void-world-used-up-options', 'An aimed "take" process found nothing left while the agent worked, raw and neutral both fail, and the same agent passes with the world off (or there is no world-off run).', 'none: the run is void and left out of fair pass rates'],
    ['pass', 'The neutral grade passes, and the raw grade passes too (or the world changed nothing that needed undoing).', 'neutral (raw when nothing was undone)'],
    ['pass-world-broke-raw-check', 'The neutral grade passes but the raw grade fails: the agent did its part and a later world change broke the raw check.', 'neutral'],
    ['fail-relied-on-world', 'The raw grade passes but the neutral grade fails: only the world\'s changes made the check pass.', 'neutral'],
    ['fail', 'Both fail (or only raw exists and it fails): the agent\'s own changes do not satisfy the grader.', 'neutral (raw when nothing was undone)'],
  ];
  const vTone = (v) => (String(v).startsWith('pass') ? 'ok' : String(v).startsWith('void') ? 'warn' : 'bad');
  // f: {raw, neutral, static, exhausted, verdict}
  function verdictRuleView(f) {
    if (!f) return '';
    const pf = (v) => (v == null ? html`<span class="faint">not computed</span>` : html`${chip(v >= 1 ? 'pass' : 'fail', v >= 1 ? 'ok' : 'bad')} <span class="mono">${rew(v)}</span>`);
    return html`${h3('How the verdict was decided', 'fg.rule')}
      <dl class="kv small">
        <dt>Raw grade</dt><dd>${pf(f.raw)} <span class="faint">the task's own grader on the end state, as it is</span></dd>
        <dt>Neutral grade</dt><dd>${pf(f.neutral)} <span class="faint">${f.neutral == null ? 'nothing was undone, so the raw grade counts' : 'the same grader again, after the world\'s changes were undone'}</span></dd>
        <dt>Options used up</dt><dd>${(f.exhausted || []).length ? html`<span class="chips">${f.exhausted.map((x) => chip(x, 'warn'))}</span>` : html`<span class="faint">none</span>`}</dd>
        <dt>World off (static)</dt><dd>${f.static == null ? html`<span class="faint">not run</span>` : pf(f.static)}</dd>
      </dl>
      <div class="tw section-gap"><table class="t compact"><thead><tr><th scope="col">Rule, checked top to bottom</th><th scope="col">Verdict</th><th scope="col">Fair reward</th><th scope="col">This run</th></tr></thead>
        <tbody>${VERDICT_RULES.map(([v, rule, rw]) => html`<tr class="${v === f.verdict ? 'hl' : ''}"><td>${rule}</td><td>${chip(v, vTone(v))}</td><td class="small">${rw}</td><td>${v === f.verdict ? chip('this run', 'info') : ''}</td></tr>`)}</tbody></table></div>
      <p class="hint">A grade passes at 1.0. These are the rules in fairgrade.py, in the same order; the first that matches decides.</p>`;
  }

  const WHO_TONE = { world: 'warn', agent: 'info', event: 'hot' };
  const ATTEMPT_LABEL = { dynamic: 'main attempt (world on, or the only one)', static: 'static baseline (world off)', 'world-only': 'world-only control' };
  const fsize = (n) => (n == null ? '–' : n < 1024 ? n + ' B' : n < 1048576 ? (n / 1024).toFixed(1) + ' KB' : (n / 1048576).toFixed(1) + ' MB');
  const parseJ = (s) => { try { return JSON.parse(s); } catch (e) { return s; } };
  function fsel(id, act, name, label, options, v) {
    return html`<div class="field"><label for="${id}">${label}</label><select id="${id}" name="${name}" data-change="${act}">${options.map(([k, l]) => html`<option value="${k}" ${k === v ? 'selected' : ''}>${l}</option>`)}</select></div>`;
  }
  function clChanged(op, ch) {
    const entries = Object.entries(ch || {});
    if (!entries.length) return html`<span class="faint">no column changed</span>`;
    const line = ([k, v]) => html`<div class="small"><code>${k}</code> ${op === 'UPDATE' && Array.isArray(v) && v.length === 2
      ? html`<span class="mono" title="${fmtv(v[0], 2000)}">${fmtv(v[0], 40)}</span> → <span class="mono" title="${fmtv(v[1], 2000)}">${fmtv(v[1], 40)}</span>`
      : html`= <span class="mono" title="${fmtv(v, 2000)}">${fmtv(v, 60)}</span>`}</div>`;
    return html`${entries.slice(0, 4).map(line)}${entries.length > 4 ? html`<details class="plain"><summary>${entries.length - 4} more columns</summary>${entries.slice(4).map(line)}</details>` : ''}`;
  }
  function neutralCell(x) {
    if (x.who === 'event') return html`<span class="faint small">never undone (part of the task)</span>`;
    if (x.who !== 'world') return html`<span class="faint">–</span>`;
    if (!x.neutral) return html`<span class="faint small">no neutral grade</span>`;
    if (x.neutral === 'kept') return html`${chip('kept', 'info')}<div class="sub">change #${x.kept_by} changed this row later, so undoing it would undo that work too</div>`;
    return x.neutral === 'undone' ? chip('undone', 'warn', 'Put back to its old values before the neutral grade') : chip(x.neutral, 'muted');
  }
  // rows: [{id, who, author, table, op, rowid, changed, event?, neutral?, at?, details? | old/new}]
  function changeRowsTable(rows, opts = {}) {
    const sk = opts.sk || 'cl';
    const json = (x) => JSON.stringify(x.details != null ? parseJ(x.details) : { operation: x.op, table: x.table, rowid: x.rowid, old_values: x.old, new_values: x.new }, null, 1);
    return html`<div class="scroll" data-sk="${sk}" tabindex="0"><div class="tw"><table class="t compact cl"><thead><tr>
        <th scope="col">#</th>${opts.time ? html`<th scope="col">When (app clock)</th>` : ''}<th scope="col">Who${help('cl.who')}</th><th scope="col">Table</th><th scope="col">Op</th><th scope="col">Row</th><th scope="col">What changed (old → new)</th>
        ${opts.events ? html`<th scope="col">World event${help('cl.event')}</th>` : ''}${opts.neutral ? html`<th scope="col">Neutral grade${help('cl.neutral')}</th>` : ''}<th scope="col">details</th></tr></thead>
      <tbody>${rows.map((x) => html`<tr class="w-${x.who}"><td class="mono small">${x.id}</td>${opts.time ? html`<td class="mono small nowrap">${vtime(x.at)}</td>` : ''}
        <td class="nowrap">${chip(x.who, WHO_TONE[x.who])}<div class="sub mono">${x.author}</div></td><td><code>${x.table}</code></td><td>${x.op}</td><td class="mono small">${x.rowid == null ? '–' : x.rowid}</td>
        <td>${clChanged(x.op, x.changed)}</td>
        ${opts.events ? html`<td>${x.event ? html`<code>${x.event.process}</code><div class="sub mono">${x.event.event || ''}</div><div class="sub mono">virtual ${vtime(x.event.at)}</div>${x.event.match === 'row' ? html`<div class="sub faint">matched by actor and row</div>` : ''}` : html`<span class="faint">${x.who === 'world' ? 'not in the world log' : '–'}</span>`}</td>` : ''}
        ${opts.neutral ? html`<td>${neutralCell(x)}</td>` : ''}
        <td><details class="plain" data-k="cld-${sk}-${x.id}"><summary>JSON</summary><pre class="json">${json(x)}</pre></details></td></tr>`)}</tbody></table></div></div>`;
  }
  // the filter bar and filtering shared by the run, trial and live change logs; f: {who, table, neutral, q, limit}
  function clFilters(f, prefix, tables, opts = {}) {
    return html`<div class="filters">
      ${opts.attempts ? fsel(prefix + '-attempt', prefix + '-f', 'attempt', 'Attempt', opts.attempts.map((a) => [a, ATTEMPT_LABEL[a] || a]), f.attempt) : ''}
      ${fsel(prefix + '-who', prefix + '-f', 'who', 'Who', [['', 'everyone'], ['world', 'world'], ['agent', 'agent / person'], ['event', 'task events']], f.who)}
      ${fsel(prefix + '-table', prefix + '-f', 'table', 'Table', [['', 'all tables'], ...tables.map((t) => [t, t])], f.table)}
      ${opts.neutral ? fsel(prefix + '-neutral', prefix + '-f', 'neutral', 'Neutral grade', [['', 'any'], ['undone', 'undone'], ['kept', 'kept']], f.neutral) : ''}
      <div class="field"><label for="${prefix}-q">Search</label><input id="${prefix}-q" type="search" data-input="${prefix}-q" value="${f.q || ''}" placeholder="value, author, column…"></div>
    </div>`;
  }
  function clApply(rows, f) {
    const q = (f.q || '').toLowerCase();
    return rows.filter((x) => (!f.who || x.who === f.who) && (!f.table || x.table === f.table) && (!f.neutral || x.neutral === f.neutral)
      && (!q || JSON.stringify(x).toLowerCase().includes(q)));
  }
  const newClf = (extra) => ({ who: '', table: '', neutral: '', q: '', limit: 200, ...(extra || {}) });

  function changelogCard(r, ui) {
    const d = ui.cl, f = ui.clf;
    const head = html`<div class="card-head" id="cl-card">${h2('Change log', 'cl.card')}${d ? html`<span class="chips">${['agent', 'world', 'event'].filter((k) => k !== 'event' || d.counts.event).map((k) => chip(`${k} ${num(d.counts[k])}`, WHO_TONE[k]))}</span>` : ''}<span class="grow"></span><span class="faint small mono">changes-${f.attempt}.jsonl</span></div>`;
    if (ui.clErr) return html`${head}${errBox(ui.clErr)}`;
    if (!d) return html`${head}<p class="muted">${ACTIVE.has(r.status) ? 'Saved when the attempt is graded.' : 'Loading…'}</p>`;
    if (!d.available.length) return html`${head}<p class="muted">${ACTIVE.has(r.status) ? 'Saved when the attempt is graded.' : 'This run saved no change-log rows (it stopped before grading).'}</p>`;
    const neutral = f.attempt === 'dynamic' && !!d.neutral_source;
    const rows = clApply(d.rows, neutral ? f : { ...f, neutral: '' });
    const shown = rows.slice(0, f.limit);
    return html`${head}
      <p class="small muted">Every row the app's own <code>dbchangelog</code> table recorded during this attempt, oldest first. Rows by <strong>world:&lt;person&gt;</strong> were written by the world, acting as another user; rows by <strong>System Trigger</strong> are the doer's (the agent, the oracle or you).${neutral ? html` For the neutral grade, <strong>${num(d.undone)}</strong> world rows were undone and <strong>${num(d.kept)}</strong> kept${d.neutral_source === 'recomputed' ? ' (this run is older than saving the row ids, so these marks are recomputed with the same rule from the same rows)' : ''}.` : ''}</p>
      ${clFilters(f, 'cl', d.tables, { attempts: d.available.length > 1 ? d.available : null, neutral })}
      ${shown.length ? changeRowsTable(shown, { events: true, neutral, sk: 'cl' }) : emptyInline(d.rows.length ? 'Nothing matches these filters.' : 'No rows changed in this attempt.')}
      ${rows.length > shown.length ? html`<p><button class="btn small" data-act="cl-more">Show more (${num(rows.length - shown.length)} hidden)</button></p>` : ''}`;
  }

  const FILE_HELP = {
    'run.json': 'Everything about this run: settings, steps, events, every grade, the fair verdict, the undo.',
    'reward.json': 'The labelled rewards, flat numbers in Harbor\'s format.',
    'changes-*.jsonl': 'The change-log rows of one attempt (the app\'s dbchangelog): author, table, row, old and new values.',
    'llm.jsonl': 'Every LLM call of this run (prompts, answers, tokens).',
    'FEATURES.suggested.md': 'The explainer\'s suggested FEATURES.md change.',
    'events.jsonl': 'Every world event: process, person, virtual time, the SQL it ran and the rows it changed (with change-log ids).',
    'schedule.jsonl': 'The events planned from the seed, before they fired.',
    'meta.json': 'The world run\'s settings: seed, busy, clock, process rates.',
    'status.json': 'The world run\'s last status: events fired, queues, clock.',
    'impact.json': 'How close the world came to each task.',
    'checksums.json': 'Checksums of the tables the world wrote (same seed + same actions = same checksums).',
  };
  function filesCard(ui) {
    const d = ui.files;
    const head = html`<div class="card-head">${h2('Files behind this run', 'run.files')}<span class="grow"></span>${d && d.dir ? html`<span class="faint small mono">${d.dir}</span>` : ''}</div>`;
    if (!d) return html`${head}<p class="muted">Loading…</p>`;
    if (d.error) return html`${head}${errBox(d.error)}`;
    if (!d.files.length) return html`${head}<p class="muted">No files yet.</p>`;
    return html`${head}${tbl(['Where', 'File', 'What it holds', { t: 'Size', c: 'num' }, ''], d.files.map((x) => [
      html`<span class="small">${x.group}</span>`, html`<code>${x.name}</code>`, html`<span class="small muted">${FILE_HELP[x.name.replace(/^changes-.*\.jsonl$/, 'changes-*.jsonl')] || ''}</span>`, fsize(x.size),
      html`<span class="nowrap">${x.inline ? html`<a href="${x.url}" target="_blank" rel="noopener">Open</a> · ` : ''}<a href="${x.url}?download=1">Download</a></span>`]), 'compact')}
      <p class="hint">These are the files on disk, served read-only. Open shows them as text in a new tab.</p>`;
  }

  // ═══ page: the live change log of a running app ══════════════════════════════
  const liveClUi = {};
  async function pageChangelog(ctx, clone) {
    document.title = 'Change log · World Driver';
    const all = await api('/api/clones');
    const clones = all.clones || [];
    if (!clone) {
      const up = clones.find((c) => c.reachable) || clones[0];
      if (!up) { ctx.render(html`${pageHead('Change log', 'page.changelog')}${empty('No clones registered yet.')}`); return; }
      clone = up.name;
    }
    const ui = liveClUi[clone] || (liveClUi[clone] = { f: newClf(), runs_on: 'mac', auto: true, after: null, older: [], olderMore: false, d: null, err: null });
    document.title = clone + ' change log · World Driver';
    ctx.render(html`${pageHead('Change log', 'page.changelog', '', 'The running app\'s own dbchangelog table, read live through its SQL endpoint: every insert, update and delete, who made it (the world as another person, or the agent / you) and the old and new values. Newest first.')}
      <div id="lc"><p class="loading">Loading…</p></div>`);
    const query = (extra) => {
      const p = new URLSearchParams();
      const f = ui.f;
      if (f.who) p.set('who', f.who);
      if (f.table) p.set('table', f.table);
      if (f.q) p.set('q', f.q);
      if (ui.runs_on !== 'mac') p.set('runs_on', ui.runs_on);
      if (ui.after != null) p.set('after', ui.after);
      p.set('limit', '200');
      Object.entries(extra || {}).forEach(([k, v]) => p.set(k, v));
      return API.clone(clone) + '/changelog?' + p.toString();
    };
    const poll = ctx.poll(load, 3000);
    async function load() {
      try { ui.d = await api(query()); ui.err = null; } catch (e) { ui.d = null; ui.err = e; }
      if (!ctx.alive) return;
      draw();
      poll.set(ui.auto && !ui.err);
    }
    function draw() {
      const d = ui.d, f = ui.f;
      const rows = d ? [...d.rows, ...ui.older] : [];
      ctx.patch('#lc', html`<section class="card">
          <div class="filters">
            ${fsel('lc-clone', 'lc-clone', 'clone', 'Clone', clones.map((c) => [c.name, c.name + (c.reachable ? '' : ' (not running)')]), clone)}
            ${fsel('lc-copy', 'lc-copy', 'runs_on', 'Copy', [['mac', 'Mac sandbox'], ['docker', 'Docker copy']], ui.runs_on)}
            <label class="check"><input type="checkbox" data-change="lc-auto" ${ui.auto ? 'checked' : ''}> Refresh every 3 s</label>
            ${bh(html`<button class="btn small" data-act="lc-mark" ${d ? '' : 'disabled'}>${ui.after != null ? 'Show all again' : 'Only show new rows from now'}</button>`, 'cl.mark')}
            <span class="grow"></span><a class="btn small" href="${H.clone(clone)}">Clone page</a>
          </div>
          ${d ? html`<dl class="kv small"><dt>Reads from</dt><dd><span class="mono">${d.url}</span>/api/sql${d.db ? html` · file <span class="mono">${d.db}</span>` : ''} · table <code>dbchangelog</code></dd>
            <dt>Rows in the log</dt><dd>${num(d.total)} · <span class="chips">${['agent', 'world', 'event'].filter((k) => k !== 'event' || d.counts.event).map((k) => chip(`${k} ${num(d.counts[k])}`, WHO_TONE[k]))}</span> <span class="faint">newest id ${num(d.max_id)}</span>${ui.after != null ? html` · <strong>showing only rows after #${ui.after}</strong>` : ''}</dd></dl>` : ''}
        </section>
        ${ui.err ? errBox(ui.err, 'Could not read the change log') : ''}
        ${d ? html`<section class="card">${clFilters(f, 'lc', d.tables)}
          ${rows.length ? changeRowsTable(rows, { time: true, sk: 'lc' }) : emptyInline(ui.after != null ? 'No new rows since you marked.' : 'No rows match.')}
          ${d.more || ui.olderMore ? html`<p><button class="btn small" data-act="lc-older">Load older rows</button></p>` : ''}
          <p class="hint">The log is cleared when the world is reset; undoing a run also removes its rows. Times are the app's clock (date_executed).</p></section>` : ''}`);
    }
    const refilter = () => { ui.older = []; ui.olderMore = false; load(); };
    ctx.changes['lc-f'] = (el) => { ui.f[el.name] = el.value; refilter(); };
    let qTimer = null;
    ctx.inputs['lc-q'] = (el) => { ui.f.q = el.value; clearTimeout(qTimer); qTimer = setTimeout(refilter, 350); };
    ctx.changes['lc-clone'] = (el) => { location.hash = '#/changelog/' + henc(el.value); };
    ctx.changes['lc-copy'] = (el) => { ui.runs_on = el.value; refilter(); };
    ctx.changes['lc-auto'] = (el) => { ui.auto = el.checked; poll.set(ui.auto); };
    ctx.actions['lc-mark'] = () => { ui.after = ui.after != null ? null : (ui.d ? ui.d.max_id : null); refilter(); };
    ctx.actions['lc-older'] = (btn) => act(btn, null, async () => {
      const rows = [...(ui.d ? ui.d.rows : []), ...ui.older];
      if (!rows.length) return;
      const more = await api(query({ before: Math.min(...rows.map((x) => x.id)) }));
      ui.older = [...ui.older, ...more.rows];
      ui.olderMore = more.more;
      draw();
    });
    await load();
  }

  // ═══ page: one Harbor trial, with its evidence ═══════════════════════════════
  async function pageHarborTrial(ctx, job, trial) {
    document.title = 'Harbor trial · World Driver';
    ctx.render(html`<div class="crumbs"><a href="#/harbor">Harbor export</a> / <span class="mono">${job}</span> / <span class="mono">${trial}</span></div><div id="ht"><p class="loading">Loading…</p></div>`);
    const d = await api('/api/harbor/jobs/' + enc(job) + '/trials/' + enc(trial));
    const ui = { f: newClf() };
    const draw = () => ctx.patch('#ht', trialView(d, ui));
    ctx.changes['tc-f'] = (el) => { ui.f[el.name] = el.value; ui.f.limit = 200; draw(); };
    ctx.inputs['tc-q'] = (el) => { ui.f.q = el.value; draw(); };
    ctx.actions['tc-more'] = () => { ui.f.limit += 500; draw(); };
    draw();
  }
  function trialView(d, ui) {
    const g = d.grading || {}, v = g.verdict || {}, rw = d.reward || g.rewards || {}, res = d.result || {}, w = g.world || {};
    const raw = (g.raw || {}).reward, neu = g.neutral ? g.neutral.reward : null, n = d.neutral || g.undo_world || {};
    const hasNeutral = n.undone != null;
    const m = v.met_world || {}, col = v.collateral || {};
    const names = [];
    [g.raw, g.neutral].forEach((x) => ((x && x.criteria) || []).forEach((c) => { if (!names.includes(c.name)) names.push(c.name); }));
    const cell = (x, nm) => { const c = x && (x.criteria || []).find((y) => y.name === nm); return c ? html`${chip(c.passed ? 'pass' : 'fail')} <span class="mono small">${c.score}</span>` : html`<span class="faint">–</span>`; };
    const items = [...(d.steps || []).map((s) => ({ t: parseT(s.at), s })), ...(d.events || []).map((e) => ({ t: parseT(e.wall), e }))].sort((a, b) => a.t - b.t);
    const t0 = items.length ? items[0].t : 0;
    const rel = (t) => (isNaN(t) ? '–' : '+' + ((t - t0) / 1000).toFixed(1) + ' s');
    const rows = d.changes ? clApply(d.changes, ui.f) : [];
    const shown = rows.slice(0, ui.f.limit);
    const byTable = ((d.report || {}).changes || {}).by_table || [];
    return html`
      <section class="card"><div class="run-head"><div>
          <h1>${trunc(String(res.task_name || '').replace(/^scaler-worlds\//, ''), 80) || d.trial}${help('page.trial')}</h1>
          <div class="row section-gap">${v.verdict ? chip(v.verdict, vTone(v.verdict)) : chip('no verdict', 'muted')}<span class="muted small">${v.why || g.error || ''}</span></div>
          <p class="small muted">agent <strong>${(res.agent_info || {}).name || '–'}</strong> · world seed ${w.seed == null ? '–' : w.seed}, aim <strong>${w.aim || '–'}</strong>, busy ×${w.busy == null ? '–' : w.busy}, time <strong>${w.time_policy || '–'}</strong> · ${when(res.started_at)} → ${when(res.finished_at)}</p>
          ${res.exception_info ? html`<div class="err"><strong>${res.exception_info.exception_type || 'Error'}:</strong> ${res.exception_info.exception_message || ''}</div>` : ''}
        </div>
        <div class="rewards">${rewardBox('Raw', raw, 'fg.raw')}<span class="arrow" aria-hidden="true">→</span>${rewardBox('Neutral', neu, 'fg.neutral')}<div class="reward"><div class="v ${rw.void ? 'muted' : rw.reward >= 1 ? 'ok' : 'bad'}">${rw.void ? 'void' : rew(rw.reward)}</div><div class="k">Fair reward${help('fg.void')}</div></div></div>
      </div></section>
      <div class="grid2">
        <section class="card">${h2('Fair grade', 'fg.card')}
          <dl class="kv small">
            <dt>World changes undone ${help('fg.undone')}</dt><dd>${hasNeutral ? html`${num(n.undone)} undone, ${num(n.kept)} kept${(n.errors || []).length ? html` · <span style="color:var(--bad)">${n.errors.length} errors</span>` : ''}` : html`<span class="faint">${n.note || 'the world changed nothing'}</span>`}</dd>
            <dt>Met a changed world ${help('fg.met')}</dt><dd>${m.met ? chip('yes', 'warn') : chip('no', 'muted')} ${m.hits ? `${m.hits} world changes on the task's rows, ${m.before_first_write == null ? '–' : m.before_first_write} before the agent's first write` : ''}</dd>
            <dt>Options used up ${help('fg.void')}</dt><dd>${(v.exhausted || []).length ? v.exhausted.join(', ') : html`<span class="faint">none</span>`}${(v.ran_out || []).filter((x) => !(v.exhausted || []).includes(x)).length ? html`<div class="sub faint">also ran out (cannot make the task impossible): ${v.ran_out.filter((x) => !(v.exhausted || []).includes(x)).join(', ')}</div>` : ''}</dd>
            <dt>Collateral ${help('fg.collateral')}</dt><dd>${col.ok ? chip('none', 'ok') : html`<span class="chips">${(col.unexpected || []).map((u) => chip(`${u.op} ${u.table} ×${u.n}`, 'bad'))}</span>`}<div class="sub faint">expected: ${(col.expected_tables || []).join(', ') || '–'}</div></dd>
          </dl>
        </section>
        <section class="card">${h2('Grader criteria', 'run.criteria')}
          ${names.length ? tbl(['Criterion', html`Raw <span class="faint">(${rew(raw)})</span>`, html`Neutral <span class="faint">(${rew(neu)})</span>`], names.map((nm) => [nm, cell(g.raw, nm), cell(g.neutral, nm)]), 'compact') : emptyInline('No criteria recorded.')}
          <h3>reward.json ${help('run.reward')}</h3>
          <dl class="kv small">${Object.entries(rw).map(([k, x]) => html`<dt><code>${k}</code></dt><dd class="mono">${x == null ? '–' : String(x)}</dd>`)}</dl>
          ${d.test_stdout ? html`<details data-k="tstdout"><summary>Verifier output (test-stdout.txt)</summary><pre class="json">${d.test_stdout}</pre></details>` : ''}
        </section>
      </div>
      <section class="card">${verdictRuleView({ raw, neutral: g.neutral ? neu : null, static: null, exhausted: v.exhausted, verdict: v.verdict })}</section>
      <section class="card">${h2('Timeline', 'run.timeline')}
        ${items.length ? html`<div class="scroll short" data-sk="ttl" tabindex="0">${tbl(['Time', 'Who', 'What'], items.map((i) => (i.s
          ? [html`<span class="mono small">${rel(i.t)}</span>`, html`<strong>agent</strong><div class="sub">step ${i.s.n}</div>`, html`<span class="mono">${i.s.call || i.s.tool}</span> ${httpChip(i.s.status)}${i.s.detail && i.s.detail !== '""' ? html`<div class="sub mono">${trunc(i.s.detail, 300)}</div>` : ''}`]
          : [html`<span class="mono small">${rel(i.t)}</span>`, html`<strong>world</strong>${i.e.actor ? html`<div class="sub">${i.e.actor}</div>` : ''}`, html`<code>${i.e.process}</code> ${chip(i.e.status, statusTone(i.e.status))}${i.e.note ? html`<div class="sub">${i.e.note}</div>` : ''}<div class="sub mono">virtual ${vtime(i.e.at)}</div>`])), 'compact')}</div>` : emptyInline('No steps or events recorded.')}
      </section>
      <section class="card"><div class="card-head">${h2('Change log', 'cl.card')}${d.changes ? html`<span class="chips">${['agent', 'world', 'event'].map((k) => chip(`${k} ${num(d.changes.filter((x) => x.who === k).length)}`, WHO_TONE[k]))}</span>` : ''}<span class="grow"></span><span class="faint small mono">artifacts/evidence/changes.jsonl</span></div>
        ${d.changes ? html`${clFilters(ui.f, 'tc', [...new Set(d.changes.map((x) => x.table))].sort(), { neutral: hasNeutral })}
          ${shown.length ? changeRowsTable(shown, { events: true, neutral: hasNeutral, sk: 'tc' }) : emptyInline(d.changes.length ? 'Nothing matches these filters.' : 'No rows changed.')}
          ${rows.length > shown.length ? html`<p><button class="btn small" data-act="tc-more">Show more (${num(rows.length - shown.length)} hidden)</button></p>` : ''}`
        : html`<p class="muted">This trial ran on a world image built before the row-level change log was collected, so only the counts below exist. Rebuild the images (Harbor export, Build images), export and run again to get every row.</p>`}
        ${byTable.length ? html`<h3>Changes by table</h3>${tbl(['Who', 'Table', 'Op', { t: 'Rows', c: 'num' }], byTable.map((x) => [chip(x.who, WHO_TONE[x.who]), html`<code>${x.table}</code>`, x.op, num(x.n)]), 'compact')}` : ''}
      </section>
      <section class="card">${h2('Files of this trial', 'run.files')}
        ${tbl(['File', { t: 'Size', c: 'num' }, ''], d.files.map((x) => [html`<code>${x.path}</code>`, fsize(x.size), html`<span class="nowrap">${x.inline ? html`<a href="${x.url}" target="_blank" rel="noopener">Open</a> · ` : ''}<a href="${x.url}?download=1">Download</a></span>`]), 'compact')}
        <p class="hint">verifier/ is what Harbor's verifier wrote (grading.json holds every grade). artifacts/evidence/ is what the world sidecar collected for it: the end state, the state with the world undone, the world log and the agent's calls.</p>
      </section>`;
  }

  // ═══ page: all runs ═════════════════════════════════════════════════════════
  const runsUi = { clone: '', status: '', verdict: '', doer: '', q: '', from: '', limit: 200 };
  async function pageRuns(ctx) {
    document.title = 'Task runs · World Driver';
    let d = await api('/api/runs');
    const uniq = (f) => [...new Set(d.runs.map(f).filter(Boolean))].sort();
    const sel = (id, name, label, vals) => html`<div class="field"><label for="${id}">${label}</label><select id="${id}" name="${name}" data-change="rf">
      <option value="">all</option>${vals.map((v) => html`<option value="${v}" ${runsUi[name] === v ? 'selected' : ''}>${v}</option>`)}</select></div>`;
    ctx.render(html`${pageHead('Task runs', 'page.runs', html`<a class="btn" href="#/evals">${icon('chart')} Evaluations</a>`, 'Every single run of a task. Runs from an evaluation link back to it. Runs go one at a time per clone.')}
      <div id="rq"></div>
      <section class="card" aria-labelledby="rl-h"><div class="card-head">${h2('All runs', 'page.runs', 'rl-h')}<span class="muted" id="rl-count"></span></div>
        <form class="filters" role="search" aria-label="Filter runs" data-submit="noop">
          <div class="field"><label for="rf-q">Search task</label><input id="rf-q" type="search" name="q" value="${runsUi.q}" data-input="rf"></div>
          ${sel('rf-clone', 'clone', 'Clone', uniq((r) => r.clone))}
          ${sel('rf-status', 'status', 'Status', uniq((r) => r.status))}
          ${sel('rf-verdict', 'verdict', 'Verdict', uniq((r) => r.verdict))}
          ${sel('rf-doer', 'doer', 'Doer', uniq((r) => r.doer))}
          <div class="field"><label for="rf-ev">From</label><select id="rf-ev" name="from" data-change="rf"><option value="">all</option><option value="single" ${runsUi.from === 'single' ? 'selected' : ''}>single runs</option><option value="eval" ${runsUi.from === 'eval' ? 'selected' : ''}>evaluations</option></select></div>
        </form>
        <div id="rl"></div></section>`);
    function draw() {
      const q = runsUi.q.trim().toLowerCase();
      const list = d.runs.filter((r) => (!runsUi.clone || r.clone === runsUi.clone) && (!runsUi.status || r.status === runsUi.status)
        && (!runsUi.verdict || r.verdict === runsUi.verdict) && (!runsUi.doer || r.doer === runsUi.doer)
        && (!runsUi.from || (runsUi.from === 'eval') === !!r.eval_id)
        && (!q || `${r.task && r.task.feature} ${r.id}`.toLowerCase().includes(q)));
      const shown = list.slice(0, runsUi.limit || 200);
      $('#rl-count').textContent = `showing ${shown.length} of ${list.length} matching (${d.runs.length} in all)`;
      patch('#rl', html`${runsTable(shown, { emptyMsg: d.runs.length ? 'No run matches these filters.' : undefined })}${list.length > shown.length ? html`<p class="section-gap"><button class="btn small" data-act="rl-more">Show ${num(Math.min(200, list.length - shown.length))} more</button></p>` : ''}`);
      const qd = d.queue || { current: {}, queued: {} };
      const clones = [...new Set([...Object.keys(qd.current || {}), ...Object.keys(qd.queued || {})])];
      const feat = (rid) => { const x = d.runs.find((r) => r.id === rid); return (x && x.task && x.task.feature) || rid; };
      ctx.patch('#rq', html`<section class="card" aria-labelledby="rq-h">${h2('Queue', 'ov.active', 'rq-h')}
        ${clones.length ? tbl(['Clone', 'Running now', 'Waiting'], clones.map((c) => [html`<a href="${H.clone(c)}">${c}</a>`,
          qd.current[c] ? html`<a href="${H.run(qd.current[c])}">${feat(qd.current[c])}</a>` : html`<span class="faint">–</span>`,
          (qd.queued[c] || []).length ? html`<strong>${num(qd.queued[c].length)}</strong> waiting: ${join(qd.queued[c].slice(0, 8).map((rid) => html`<a href="${H.run(rid)}">${feat(rid)}</a>`), ', ')}${qd.queued[c].length > 8 ? ' …' : ''}` : html`<span class="faint">–</span>`]), 'compact')
          : html`<p class="muted">Nothing running or queued. Runs go one at a time per clone.</p>`}</section>`, JSON.stringify(qd));
    }
    const poll = ctx.poll(async () => { d = await api('/api/runs'); if (ctx.alive) { draw(); poll.set(isBusy()); } });
    const isBusy = () => d.runs.some((r) => ACTIVE.has(r.status)) || Object.keys(d.queue.current || {}).length || Object.values(d.queue.queued || {}).some((v) => v.length);
    ctx.changes.rf = (el) => { runsUi[el.name] = el.value; runsUi.limit = 200; draw(); };
    ctx.actions['rl-more'] = () => { runsUi.limit += 200; draw(); };
    ctx.inputs.rf = (el) => { runsUi[el.name] = el.value; draw(); };
    ctx.submits.noop = () => {};
    draw();
    poll.set(isBusy());
  }

  // ═══ pages: FEATURES.md ═════════════════════════════════════════════════════
  async function pageFeaturesIndex(ctx) {
    document.title = 'FEATURES.md · World Driver';
    const d = await api('/api/clones');
    ctx.render(html`${pageHead('FEATURES.md', 'page.features', '', 'A FEATURES.md lists an app\'s features (UI flow, APIs, tables); tasks and graders are generated from it. Failed task runs suggest changes to it. Pick a clone.')}
      <section class="card">${d.clones.length ? tbl([{ t: 'Clone', h: 'col.clone' }, { t: 'Task branch', h: 'col.branch' }, { t: 'Tasks', h: 'col.tasks' }, ''], d.clones.map((c) => [
        html`<a href="${H.features(c.name)}"><strong>${c.name}</strong></a>`, branchCell(c.branches), tasksCell(c), html`<a class="small" href="${H.features(c.name)}">Open</a>`])) : empty('No clones registered yet.')}</section>`);
  }

  const featUi = {};
  async function pageFeatures(ctx, clone) {
    const ui = featUi[clone] || (featUi[clone] = { sel: new Set() });
    document.title = 'FEATURES.md: ' + clone + ' · World Driver';
    let d = await api(API.clone(clone) + '/features');
    ctx.render(html`
      <div class="crumbs"><a href="#/features">FEATURES.md</a> / <a href="${H.clone(clone)}">${clone}</a></div>
      ${pageHead(`FEATURES.md: ${clone}`, 'page.features', html`<a class="btn" href="${H.tasks(clone)}">${icon('list')} Tasks</a>`)}
      <div id="f-top"></div>
      <section class="card" aria-labelledby="fu-h">${h2('Upload a FEATURES.md', 'ft.upload', 'fu-h')}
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
        <dt>Current source ${help('ft.source')}</dt><dd>${d.source ? html`<strong>${d.source}</strong>` : html`<span class="faint">none</span>`}</dd>
        <dt>Uploads</dt><dd>${(d.uploads || []).length ? join(d.uploads.map((u) => html`<code>${u}</code>`), ' ') : html`<span class="faint">none</span>`}</dd>
        <dt>Tasks not matched to a feature ${help('ft.unmatched')}</dt><dd>${num(d.unmatched_tasks)}</dd></dl></section>`);
      const fs = d.features || [];
      if (!d.source) {
        patch('#f-list', html`${h2('Features', 'ft.list')}${emptyInline('No FEATURES.md for this clone yet: upload one above, or sync a task branch that has one.')}`);
        return;
      }
      const titles = new Set(fs.map((f) => f.title));
      [...ui.sel].forEach((tt) => { if (!titles.has(tt)) ui.sel.delete(tt); });
      const groups = [];
      const gi = {};
      fs.forEach((f) => { const g = f.group || 'Ungrouped'; if (!(g in gi)) { gi[g] = groups.length; groups.push([g, []]); } groups[gi[g]][1].push(f); });
      const noTasks = fs.filter((f) => !(f.tasks || []).length);
      const nSugg = fs.reduce((a, f) => a + (f.suggestions || []).length, 0);
      patch('#f-list', html`<div class="card-head">${h2(`Features (${fs.length})`, 'ft.list')}
          <span class="muted small">${fs.length - noTasks.length} with tasks · ${noTasks.length} without · ${plural(nSugg, 'suggestion')}</span><span class="grow"></span>
          <button class="btn" data-act="gen-sel" ${ui.sel.size ? '' : 'disabled'}>Generate tasks for ${plural(ui.sel.size, 'selected feature')}</button>
          <button class="btn" data-act="gen-missing" ${noTasks.length ? '' : 'disabled'}>Generate for all ${noTasks.length} without tasks</button>${help('ft.generate')}</div>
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
      if (!d.source) { patch('#f-sugg', html`${h2('Suggested FEATURES.md', 'ft.suggested')}<p class="muted">Needs a FEATURES.md first.</p>`); return; }
      const anySugg = (d.features || []).some((f) => (f.suggestions || []).length);
      if (!anySugg) { patch('#f-sugg', html`${h2('Suggested FEATURES.md', 'ft.suggested')}<p class="muted">No suggestions yet. They come from explained task runs that did not pass (see a run's page).</p>`); return; }
      try {
        const s = await api(API.clone(clone) + '/features/suggested');
        if (!ctx.alive) return;
        patch('#f-sugg', html`<div class="card-head">${h2('Suggested FEATURES.md', 'ft.suggested')}<span class="grow"></span>
            <a class="btn small primary" href="${API.clone(clone)}/features/suggested?download=1" download="FEATURES.md">Download suggested FEATURES.md</a></div>
          <p class="small muted">The current FEATURES.md (${s.source || '–'}) with the newest suggestion applied to each feature that has one.</p>
          ${(s.applied || []).length ? html`<p class="small">Applied: ${join(s.applied.map((a) => html`<strong>${a.feature}</strong> (<a href="${H.run(a.run_id)}">from this run</a>)`), '; ')}</p>` : html`<p class="muted">No suggestion could be applied: the file is unchanged.</p>`}
          ${s.diff ? diffView(s.diff) : ''}`);
      } catch (e) { patch('#f-sugg', html`${h2('Suggested FEATURES.md', 'ft.suggested')}${errBox(e)}`); }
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
    ctx.render(html`${pageHead('Metrics', 'page.metrics', '', 'What the World Driver did, read from the local run records. Nothing leaves this machine.')}
      <nav class="tabs" aria-label="Metrics sections">${METRIC_TABS.map(([k, l]) => html`<a href="#/metrics/${k}" ${k === tab ? raw('aria-current="page"') : ''}>${l}</a>`)}${help('mt.' + tab)}</nav>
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
      <div class="tiles">${tile('World events', num(sumObj(st)), 'in recorded world runs', { help: 'ov.events', icon: 'bolt' })}${Object.entries(st).map(([k, v]) => tile(k === 'noop' ? 'No-op' : k, num(v), k === 'noop' ? 'nothing to change at that moment' : ''))}
        ${tile('World runs', num(runs.length), `${runs.filter((r) => r.ended).length} ended · ${noSummary} without a summary`)}${tile('Live now', num((m.live || []).length), (m.live || []).map((e) => e.clone).join(', '))}</div>
      <div class="grid2">
        <section class="card">${h2('Events by kind', 'idea.process')}${hbars(kinds.map(([k, v]) => [k, v]), 'World events by process kind')}</section>
        <section class="card"><h2>Events by clone</h2>${bc.length ? tbl(['Clone', ...cc.map((c) => ({ t: c, c: 'num' })), { t: 'Total', c: 'num' }], bc.map(([k, v]) => [html`<a href="${H.clone(k)}">${k}</a>`, ...cc.map((c) => num(v[c] || 0)), html`<strong>${num(sumObj(v))}</strong>`]), 'compact') : emptyInline('No world events yet.')}</section>
      </div>
      <section class="card">${h2('Events by process', 'mt.byprocess')}${bp.length ? html`<div class="scroll short" data-sk="mbp" tabindex="0">${tbl(['Process', 'Kind', ...pc.map((c) => ({ t: c, c: 'num' })), { t: 'Total', c: 'num' }],
        bp.map(([k, v]) => [html`<code>${k}</code>`, k.split(':')[0], ...pc.map((c) => num(v[c] || 0)), html`<strong>${num(sumObj(v))}</strong>`]), 'compact')}</div>` : emptyInline('None yet.')}</section>
      <section class="card">${h2(`World runs (${runs.length})`, 'mt.worldruns')}${runs.length ? html`<div class="scroll" data-sk="mwr" tabindex="0">${tbl(['Started', 'Run', 'Clone', 'Mode', 'Protection', 'Seed', 'Busy', 'Events', { t: 'World changes', c: 'num' }, 'Impact on tasks', 'State'],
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
        ${tile('Calls', num(t.calls), `${num(t.errors || 0)} errors`, { help: 'ov.llm', icon: 'chat' })}
        ${tile('Input tokens', num(t.input), '', { icon: 'token' })}${tile('Output tokens', num(t.output), '', { icon: 'token' })}
        ${tile('Cost (estimate)', '≈ ' + money(t.cost_usd_estimate), 'tokens × the price list below', { help: 'ov.cost', icon: 'coin' })}
        ${tile('Latency', `${secs(t.latency_p50)}`, `p50 · p95 ${secs(t.latency_p95)}`)}
        ${tile('Estimated token counts', num(t.estimated_tokens), 'calls whose tokens were not reported')}
      </div>
      <p class="hint">Costs are estimates computed here from token counts and the per-model prices below; they are not a bill.</p>
      <div class="grid2">
        <section class="card"><h2>Calls per day</h2>${barChart(days, 'LLM calls per day')}</section>
        <section class="card">${h2('Estimated cost by purpose', 'ov.llmtable')}${hbars(Object.entries(l.by_purpose || {}).sort((a, b) => (b[1].cost || 0) - (a[1].cost || 0)).map(([k, v]) => [k, v.cost || 0]), 'Estimated LLM cost by purpose (USD)', money)}
          <p class="hint">Purposes: talk = people's replies in the world, text = generated world text, agent = the API agent doing tasks, explain = run explanations, taskgen = task generation.</p></section>
      </div>
      <div class="gridauto">${usage(l.by_purpose, 'purpose')}${usage(l.by_model, 'model')}${usage(l.by_clone, 'clone')}</div>
      <section class="card">${h2('Prices used for the estimate (USD per million tokens)', 'mt.prices')}${tbl(['Model', { t: 'Input', c: 'num' }, { t: 'Output', c: 'num' }], Object.entries(l.prices_per_mtok || {}).map(([k, v]) => [k, '$' + v[0], '$' + v[1]]), 'compact')}</section>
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
      <section class="card">${h2('Live worlds: what is queued in each', 'ov.queues')}
        ${live.length ? html`<div class="stack">${live.map((e) => engineView(e, false))}</div>` : emptyInline('No live world is running, so no world events or replies are queued.')}</section>
      <section class="card">${h2('Task runs for agents', 'ov.active')}
        ${(q.active || []).length ? tbl(['Run', 'Clone', 'Status', 'Phase', 'Task', 'Doer'], q.active.map((r) => [html`<a class="mono small" href="${H.run(r.id)}">${r.id}</a>`, r.clone, chip(r.status), html`<span class="phase">${r.phase || ''}</span>`, r.task || '–', r.doer]), 'compact') : html`<p class="muted">No task run is active.</p>`}
        <h3>Waiting in the queue</h3>${qClones.length ? html`<ul>${qClones.map(([c, ids]) => html`<li><strong>${c}</strong>: ${join(ids.map((id) => html`<a class="mono small" href="${H.run(id)}">${id}</a>`), ', ')}</li>`)}</ul>` : html`<p class="muted">Nothing waiting. Runs go one at a time per clone.</p>`}</section>
      <section class="card">${h2('Tasks not queued, and why', 'mt.notqueued')}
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
    return html`<section class="card">${h2(`Processes started from the dashboard (${ps.length})`, 'mt.processes')}
      ${ps.length ? tbl(['Process', 'Clone', 'State', 'Pid', 'Started', 'Ports', 'Command', 'Log'], ps.map((p) => [html`<strong>${p.kind}</strong>`, html`<a href="${H.clone(p.clone)}">${p.clone}</a>`,
        p.alive ? chip('alive', 'ok') : chip('exited', 'muted'), html`<span class="mono">${p.pid}</span>`, when(p.started),
        Object.entries(p.ports || {}).map(([k, v]) => `${k} ${v}`).join(', ') || '–', html`<span class="mono small">${(p.cmd || []).join(' ')}</span>`, html`<span class="mono small faint">${p.log || ''}</span>`]), 'compact')
        : emptyInline('None. Sandboxes, worlds and proxies started from these pages appear here.')}
      <p class="hint">Processes started elsewhere (a terminal) are not listed and are never stopped from here.</p></section>`;
  }
  function jobsTable(jobs) {
    return html`<section class="card">${h2(`Jobs (${jobs.length})`, 'mt.jobs')}${jobs.length ? tbl(['Started', 'Job', 'Clone', 'Status', 'Took', 'Last line'], jobs.map((j) => [when(j.started), html`<a href="${H.job(j.id)}">${j.title}</a>`,
      j.clone ? html`<a href="${H.clone(j.clone)}">${j.clone}</a>` : '–', chip(j.status), j.finished ? secs(dur(j.started, j.finished)) : html`<span data-since="${parseT(j.started)}">…</span>`, html`<span class="mono small">${trunc(j.last || '', 140)}</span>`]), 'compact')
      : emptyInline('No jobs since the dashboard started. Init, check, reset, task sync and task generation run as jobs.')}
      <p class="hint">Jobs live in the dashboard's memory: they are gone after a restart.</p></section>`;
  }

  // ═══ pages: jobs ════════════════════════════════════════════════════════════
  async function pageJobs(ctx) {
    document.title = 'Jobs · World Driver';
    ctx.render(html`${pageHead('Jobs', 'page.jobs', '', 'Background commands started here (init, check, reset, task sync, task generation, fire), with live logs.')}<div id="jl"><p class="loading">Loading…</p></div>`);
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
      ctx.patch('#jj', html`<div class="page-head"><h1>${j.title}${help('page.job')}</h1>${chip(j.status)}<span class="grow"></span>${j.clone ? html`<a class="btn" href="${H.clone(j.clone)}">${j.clone}</a>` : ''}</div>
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
      ctx.patch('#wr', html`<div class="page-head"><h1 class="mono" style="font-size:15px">${mt.run_id || id}${help('page.worldrun')}</h1>${live ? chip('live', 'ok') : chip('ended', 'muted')}${protectChip(mt.protect)}<span class="grow"></span>${mt.clone ? html`<a class="btn" href="${H.clone(mt.clone)}">${mt.clone}</a>` : ''}</div>
        <div class="grid2">
          <section class="card"><h2>Settings</h2><dl class="kv small">
            <dt>Mode</dt><dd>${mt.mode || '–'}${mt.instant ? ' (instant)' : ''}</dd><dt>Seed ${help('idea.seed')}</dt><dd>${mt.seed == null ? '–' : String(mt.seed)}</dd>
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

  // ═══ evaluations: the evaluate panel, list, one evaluation ══════════════════
  const pct = (p) => (p == null ? '–' : Math.round(p * 1000) / 10 + '%');
  const pm = (se) => (se == null ? '' : html`<span class="pm">± ${Math.round(se * 1000) / 10}</span>`);
  const AIMS = [['none', 'normal schedule only'], ['light', '~3 aimed events per process'], ['heavy', '~60 aimed per process'], ['all', 'drains every related row']];

  function evalPanel(p, clone) {
    return html`<form class="card" data-submit="queue-eval" id="${p}" aria-labelledby="${p}-h">
      <div class="card-head">${h2('Evaluate: k runs per task', 'page.evals', p + '-h')}<span class="grow"></span><span class="muted" id="${p}-count" aria-live="polite"></span></div>
      <div class="fields">
        <div class="field"><label for="${p}-k">k runs per task ${help('ev.k')}</label><input id="${p}-k" name="k" type="number" min="1" max="20" step="1" value="5" data-input="ep-sync"></div>
        <div class="field"><label for="${p}-busy">Busy ${help('idea.busy')}</label><input id="${p}-busy" name="busy" type="number" min="0.1" step="any" value="6"></div>
        <div class="field"><label for="${p}-seed">Base seed ${help('ev.baseseed')}</label><input id="${p}-seed" name="base_seed" type="number" step="1" placeholder="random"></div>
        <div class="field"><label for="${p}-name">Name ${help('ev.name')}</label><input id="${p}-name" name="name" type="text" placeholder="optional"></div>
      </div>
      <fieldset class="section-gap"><legend>Where it runs ${help('rp.where')}</legend>
        <label class="check"><input type="radio" name="runs_on" value="mac" checked> Mac copy (the sandbox)</label>
        <label class="check"><input type="radio" name="runs_on" value="docker"> Docker copy (start it on the clone's page)</label>
      </fieldset>
      <fieldset class="section-gap"><legend>Aim levels ${help('ev.aims')}</legend><div class="aimgrid">
        ${AIMS.map(([a, d]) => html`<label class="opt"><input type="checkbox" name="aims" value="${a}" ${a === 'light' ? 'checked' : ''} data-change="ep-sync"><span><span class="t">${a}</span><br><span class="d">${d}</span></span></label>`)}
      </div></fieldset>
      <div class="row section-gap">
        <label class="check"><input type="checkbox" name="static_baseline" checked data-change="ep-sync"> Static baseline ${help('ev.static')}</label>
        <label class="check"><input type="checkbox" name="controls" checked> Negative controls ${help('ev.controls')}</label>
        <label class="check"><input type="number" name="control_seconds" min="5" max="300" step="1" value="20" aria-label="Control seconds" style="width:70px"> s alone ${help('rp.control_seconds')}</label>
        <label class="check"><input type="checkbox" name="explain"> Explain failures (LLM) ${help('ev.explain')}</label>
      </div>
      ${timeFields(p)}
      <p class="hint" id="${p}-est"></p>
      <div class="row section-gap"><button class="btn primary" type="submit">${icon('chart')} Start evaluation</button>${help('ev.cost')}</div>
      <div id="${p}-out" aria-live="polite"></div>
    </form>`;
  }
  function syncEvalPanel(form, nTasks) {
    if (!form) return;
    if (nTasks != null) form.dataset.n = String(nTasks);
    const n = Number(form.dataset.n || 0);
    const k = Math.max(1, Math.min(20, Number(form.elements.k.value) || 5));
    const aims = $$('input[name=aims]:checked', form).length;
    const runs = n * aims * k;
    const sb = form.elements.static_baseline.checked;
    const c = $('#' + form.id + '-count');
    if (c) c.textContent = n ? `${plural(n, 'task')} selected` : 'Select tasks in the table';
    const est = $('#' + form.id + '-est');
    if (est) est.textContent = n && aims ? `${n} tasks × ${aims} aim level${aims > 1 ? 's' : ''} × k ${k} = ${runs} runs${sb ? ` (each also runs the agent with the world off: ${runs * 2} agent attempts)` : ''}. At about 40 s per run that is roughly ${secs(runs * (sb ? 50 : 35))}.` : 'Pick at least one task and one aim level.';
    const btn = form.querySelector('[type=submit]');
    if (btn) btn.disabled = !n || !aims;
    syncTimeFields(form);
  }
  function wireEvalPanel(ctx, clone, getIds) {
    ctx.changes['ep-sync'] = (el) => syncEvalPanel(el.form);
    ctx.changes['tp-sync'] = (el) => syncTimeFields(el.form);
    ctx.inputs['ep-sync'] = (el) => syncEvalPanel(el.form);
    ctx.submits['queue-eval'] = (form) => {
      const out = $('#' + form.id + '-out');
      act(form.querySelector('[type=submit]'), out, async () => {
        const ids = getIds();
        if (!ids.length) throw new Error('select at least one task');
        const fd = new FormData(form);
        const body = {
          clone, task_ids: ids, runs_on: fd.get('runs_on') || 'mac', k: Number(fd.get('k')) || 5, aims: fd.getAll('aims'), busy: Number(fd.get('busy')) || 6,
          static_baseline: form.elements.static_baseline.checked, controls: form.elements.controls.checked,
          control_seconds: Number(fd.get('control_seconds')) || 20, explain: form.elements.explain.checked, name: String(fd.get('name') || ''),
          ...timeBody(form),
        };
        const seed = String(fd.get('base_seed') || '').trim();
        if (seed !== '') body.base_seed = Number(seed);
        const r = await api('/api/evals', { body });
        toast(`Evaluation queued: ${plural(r.runs, 'run')}`);
        location.hash = H.evalPage(r.eval);
      });
    };
  }

  function progressBar(pr) {
    const done = pr.done + pr.no_result;
    const v = pr.total ? Math.round((100 * done) / pr.total) : 0;
    return html`<div class="row"><div class="progress grow" role="progressbar" aria-label="Runs finished" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${v}"><span style="width:${v}%"></span></div><span class="small nowrap">${num(done)} / ${num(pr.total)}${pr.no_result ? html` <span class="faint">(${pr.no_result} without result)</span>` : ''}</span></div>`;
  }
  function evalsTable(evs) {
    if (!evs.length) return emptyInline('No evaluation yet. Start one above or from a clone\'s Tasks page (select tasks, then Evaluate).');
    return tbl(['Created', 'Evaluation', 'Clone', { t: 'Progress', h: 'ev.progress' }, { t: 'pass@1 ± SE', h: 'st.pass1' }, { t: 'pass^k', h: 'st.passhatk' }, { t: 'Static pass@1', h: 'st.static' }, { t: 'Valid tasks', h: 'ev.valid' }, { t: 'Cost', h: 'ov.cost' }], evs.map((e) => {
      const aims = Object.entries(e.headline || {});
      const per = (f) => html`${aims.map(([a, v]) => html`<div class="nowrap">${aims.length > 1 ? html`<span class="faint small">${a}: </span>` : ''}${f(v)}</div>`)}`;
      return [when(e.created_at),
        html`<a href="${H.evalPage(e.id)}"><strong>${e.name || `${e.tasks} tasks × k ${e.k}`}</strong></a><div class="sub">${chip(e.status)} aims ${(e.aims || []).join(', ')} · seed ${e.base_seed}${e.static_baseline ? ' · static' : ''}${e.controls ? ' · controls' : ''}</div>`,
        html`<a href="${H.clone(e.clone)}">${e.clone}</a>`, progressBar(e.progress),
        per((v) => html`<span class="pct">${pct(v.pass1)}</span> <span class="faint small">${v.se == null ? '' : '± ' + pct(v.se)}</span>`),
        per((v) => html`<span class="pct">${pct(v.pass_hat_k)}</span>`),
        per((v) => html`<span class="pct">${pct(v.static_pass1)}</span>`),
        per((v) => (v.checked ? html`${num(v.valid)} / ${num(v.checked)}` : html`<span class="faint">–</span>`)),
        html`<span class="mono">${money(e.cost)}</span>`];
    }));
  }

  async function pageEvals(ctx) {
    document.title = 'Evaluations · World Driver';
    const cl = await api('/api/clones');
    const withTasks = cl.clones.filter((c) => c.tasks && c.tasks.total);
    const ui = pageEvals.ui || (pageEvals.ui = { clone: (withTasks.find((c) => c.reachable) || withTasks[0] || {}).name || '', sel: new Set(), q: '' });
    ctx.render(html`${pageHead('Evaluations', 'page.evals', '', 'Run each task k times over seeds and aim levels, with negative controls and a static baseline, and read the statistics industry benchmarks report: pass@1 ± SE, pass@k, pass^k, the world effect and difficulty bands.')}
      <section class="card" aria-labelledby="ne-h">
        <div class="card-head">${h2('New evaluation', 'ev.new', 'ne-h')}<span class="grow"></span>
          <div class="field"><label for="ne-clone">Clone ${help('col.clone')}</label><select id="ne-clone" data-change="ne-clone">${withTasks.map((c) => html`<option value="${c.name}" ${c.name === ui.clone ? 'selected' : ''}>${c.name} (${c.tasks.total} tasks${c.reachable ? '' : ', down'})</option>`)}</select></div></div>
        <div id="ne-tasks"><p class="loading">Loading tasks…</p></div>
      </section>
      <div id="ne-panel"></div>
      <section class="card" aria-labelledby="el-h"><div class="card-head">${h2('All evaluations', 'ev.list', 'el-h')}</div><div id="el"><p class="loading">Loading…</p></div></section>`);
    let tasks = [];
    async function loadTasks() {
      if (!ui.clone) { patch('#ne-tasks', emptyInline('No clone has tasks yet: sync a task branch or generate tasks first.')); patch('#ne-panel', ''); return; }
      const d = await api(API.clone(ui.clone) + '/tasks');
      if (!ctx.alive) return;
      tasks = d.tasks.filter((t) => ['ok', 'partial'].includes((t.runnable || {}).status));
      const c = cl.clones.find((x) => x.name === ui.clone);
      patch('#ne-panel', html`${c && !c.reachable ? html`<div class="card callout bad"><strong>${ui.clone} is not running.</strong> Start its sandbox on the <a href="${H.clone(ui.clone)}">clone page</a> first.</div>` : ''}${evalPanel('ep', ui.clone)}`);
      wireEvalPanel(ctx, ui.clone, () => tasks.filter((t) => ui.sel.has(t.id)).map((t) => t.id));
      drawTasks();
    }
    function drawTasks() {
      const q = ui.q.trim().toLowerCase();
      const list = tasks.filter((t) => !q || `${t.feature} ${t.instructions} ${t.id}`.toLowerCase().includes(q));
      const all = list.length && list.every((t) => ui.sel.has(t.id));
      patch('#ne-tasks', html`<div class="filters"><div class="field"><label for="ne-q">Search</label><input id="ne-q" type="search" value="${ui.q}" data-input="ne-q" placeholder="feature or instruction"></div>
          <button class="btn small" type="button" data-act="ne-all">Select all ${list.length} shown</button><button class="btn small" type="button" data-act="ne-none">Clear selection</button>
          <span class="muted small">${tasks.length} runnable tasks (ok or partial) · ${ui.sel.size} selected</span></div>
        ${list.length ? html`<div class="scroll short" data-sk="ne-t" tabindex="0"><div class="tw"><table class="t compact"><thead><tr><th class="check"><input type="checkbox" data-change="ne-allbox" ${all ? 'checked' : ''} aria-label="Select all shown"></th><th>Feature${help('task.col.feature')}</th><th>Runnable${help('task.col.runnable')}</th><th>Last run${help('task.col.last')}</th></tr></thead><tbody>
          ${list.map((t) => html`<tr><td class="check"><input type="checkbox" data-change="ne-sel" value="${t.id}" ${ui.sel.has(t.id) ? 'checked' : ''} aria-label="Select ${t.feature || t.id}"></td>
            <td><a href="${H.task(ui.clone, t.id)}">${t.feature || t.id}</a><div class="sub clamp2">${t.instructions || ''}</div></td><td>${runnableChip((t.runnable || {}).status)}</td>
            <td>${t.last_run ? verdictChip(t.last_run.verdict) : html`<span class="faint">never</span>`}</td></tr>`)}</tbody></table></div></div>` : emptyInline('No runnable task matches.')}`);
      syncEvalPanel($('#ep'), ui.sel.size);
    }
    async function loadList() {
      const d = await api('/api/evals');
      if (!ctx.alive) return false;
      ctx.patch('#el', evalsTable(d.evals || []), JSON.stringify(d));
      return (d.evals || []).some((e) => e.status === 'running');
    }
    const poll = ctx.poll(async () => { poll.set(await loadList()); });
    ctx.changes['ne-clone'] = (el) => { ui.clone = el.value; ui.sel = new Set(); loadTasks(); };
    ctx.inputs['ne-q'] = (el) => { ui.q = el.value; drawTasks(); };
    ctx.changes['ne-sel'] = (el) => { if (el.checked) ui.sel.add(el.value); else ui.sel.delete(el.value); drawTasks(); };
    ctx.changes['ne-allbox'] = (el) => { const q = ui.q.trim().toLowerCase(); tasks.filter((t) => !q || `${t.feature} ${t.instructions} ${t.id}`.toLowerCase().includes(q)).forEach((t) => (el.checked ? ui.sel.add(t.id) : ui.sel.delete(t.id))); drawTasks(); };
    ctx.actions['ne-all'] = () => { const q = ui.q.trim().toLowerCase(); tasks.filter((t) => !q || `${t.feature} ${t.instructions} ${t.id}`.toLowerCase().includes(q)).forEach((t) => ui.sel.add(t.id)); drawTasks(); };
    ctx.actions['ne-none'] = () => { ui.sel = new Set(); drawTasks(); };
    await loadTasks();
    poll.set(await loadList());
  }

  // charts for an evaluation
  function lineChart(series, label, kmax) {
    const W = 520, HH = 210, L = 42, R = 14, T = 14, B = 30;
    const iw = W - L - R, ih = HH - T - B;
    const n = Math.max(1, kmax);
    const x = (i) => f1(L + (n === 1 ? iw / 2 : (i * iw) / (n - 1)));
    const y = (v) => f1(T + ih - v * ih);
    return html`<svg class="chart" viewBox="0 0 ${W} ${HH}" role="img" aria-label="${label}"><title>${label}</title>
      ${[0, 0.25, 0.5, 0.75, 1].map((v) => html`<line class="axis" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" ${v ? raw('stroke-dasharray="2 3"') : ''}/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${Math.round(v * 100)}%</text>`)}
      ${Array.from({ length: n }, (_, i) => html`<text x="${x(i)}" y="${HH - 10}" text-anchor="middle">k=${i + 1}</text>`)}
      ${series.filter((s) => s.values.length).map((s) => html`<polyline class="line ${s.alt ? 'alt' : ''}" points="${s.values.map((v, i) => `${x(i)},${y(v)}`).join(' ')}"/>
        ${s.values.map((v, i) => html`<circle class="pt ${s.alt ? 'alt' : ''}" cx="${x(i)}" cy="${y(v)}" r="3.5"><title>${s.name} pass^${i + 1}: ${pct(v)}</title></circle>`)}`)}
    </svg><div class="legend">${series.map((s) => html`<span><i style="background:var(--${s.alt ? 'accent-2' : 'accent'})"></i>${s.name}</span>`)}</div>`;
  }
  function aimBars(rows, label) {
    // rows: [aim, dyn pass1, dyn se, static pass1, static se]
    const W = 520, HH = 210, L = 42, R = 10, T = 14, B = 30;
    const iw = W - L - R, ih = HH - T - B;
    const y = (v) => f1(T + ih - Math.max(0, Math.min(1, v)) * ih);
    const step = iw / Math.max(1, rows.length), bw = Math.min(46, step * 0.32);
    return html`<svg class="chart" viewBox="0 0 ${W} ${HH}" role="img" aria-label="${label}"><title>${label}</title>
      ${[0, 0.5, 1].map((v) => html`<line class="axis" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" ${v ? raw('stroke-dasharray="2 3"') : ''}/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${Math.round(v * 100)}%</text>`)}
      ${rows.map(([a, d, dse, s, sse], i) => {
        const cx = L + i * step + step / 2;
        const bar = (v, se, xx, cls, name) => (v == null ? '' : html`<rect class="bar ${cls}" x="${f1(xx)}" y="${y(v)}" width="${f1(bw)}" height="${f1(Math.max(1, T + ih - y(v)))}" rx="3"><title>${a} ${name}: ${pct(v)}${se != null ? ' ± ' + pct(se) : ''}</title></rect>
          ${se != null ? html`<line class="eb" x1="${f1(xx + bw / 2)}" x2="${f1(xx + bw / 2)}" y1="${y(v + se)}" y2="${y(v - se)}"/>` : ''}<text class="v" x="${f1(xx + bw / 2)}" y="${y(v) - 6}" text-anchor="middle">${Math.round(v * 100)}%</text>`);
        return html`${bar(d, dse, cx - bw - 2, '', 'world on')}${bar(s, sse, cx + 2, 'alt', 'world off')}<text x="${f1(cx)}" y="${HH - 10}" text-anchor="middle">aim ${a}</text>`;
      })}</svg><div class="legend"><span><i style="background:var(--accent)"></i>world on (dynamic)</span><span><i style="background:var(--accent-2);opacity:.5"></i>world off (static)</span></div>`;
  }
  function trialDots(trials, clone) {
    return html`<span class="dots">${trials.map((t) => {
      const cls = t.status === 'done' ? (t.reward >= 1 ? 'ok' : t.reward > 0 ? 'part' : 'bad') : ACTIVE.has(t.status) ? (t.status === 'queued' ? '' : 'run') : 'err';
      const tip = `trial ${t.trial} · seed ${t.seed} · ${t.status}${t.reward != null ? ` · reward ${rew(t.reward)}` : ''}${t.static != null ? ` · static ${rew(t.static)}` : ''}${t.verdict ? ` · ${t.verdict}` : ''}`;
      return html`<a class="dot-r ${cls}" href="${H.run(t.run_id)}" title="${tip}" aria-label="${tip}"></a>`;
    })}</span>`;
  }

  const evalUi = {};
  async function pageEval(ctx, id) {
    const ui = evalUi[id] || (evalUi[id] = { aim: null, sort: 'pass1' });
    ctx.render(html`<div id="ev"><p class="loading">Loading…</p></div>`);
    let rep = null;
    const poll = ctx.poll(load);
    async function load() {
      rep = await api('/api/evals/' + enc(id));
      if (!ctx.alive) return;
      if (!ui.aim || !rep.per_aim[ui.aim]) ui.aim = rep.aims[0];
      document.title = `${rep.name || 'Evaluation'} · World Driver`;
      ctx.patch('#ev', view(), JSON.stringify([rep, ui]));
      poll.set(rep.status === 'running');
    }
    function view() {
      const a = rep.per_aim[ui.aim];
      const d = a.dynamic, s = a.static, v = a.dynamic_valid_only, c = a.controls;
      const k = rep.k;
      const sorters = { pass1: (x) => -(x.dynamic.pass1 == null ? -1 : x.dynamic.pass1), effect: (x) => -(x.world_effect == null ? -9 : x.world_effect), feature: (x) => x.feature || '' };
      const rows = [...a.tasks].sort((x, y) => { const f = sorters[ui.sort] || sorters.pass1; const fx = f(x), fy = f(y); return fx < fy ? -1 : fx > fy ? 1 : 0; });
      const bandChip = (b) => (b ? chip(b, null, 'Difficulty band from the pass rate') : html`<span class="faint">–</span>`);
      const ctlCell = (x) => (x.controls.valid == null ? html`<span class="faint">${x.controls.nop == null ? 'not yet' : 'nop ' + rew(x.controls.nop)}</span>`
        : x.controls.valid ? chip('valid', 'ok', `nop ${rew(x.controls.nop)} · world-only ${rew(x.controls.world_only)}`) : chip('broken', 'bad', `nop ${rew(x.controls.nop)} · world-only ${rew(x.controls.world_only)}: a control passed`));
      return html`
        <div class="crumbs"><a href="#/evals">Evaluations</a> / <a href="${H.clone(rep.clone)}">${rep.clone}</a> / <span class="mono">${rep.id}</span></div>
        ${pageHead(rep.name || `Evaluation of ${plural(rep.tasks.length, 'task')} × k ${k}`, 'page.eval', html`${chip(rep.status)}
          ${bh(html`<a class="btn" href="/api/evals/${enc(rep.id)}?download=1" download="eval-${rep.id}.json">Download report</a>`, 'ev.download')}
          ${rep.status === 'running' ? bh(html`<button class="btn danger" data-act="ev-cancel">Cancel</button>`, 'ev.cancel') : ''}`)}
        <section class="card">
          <dl class="kv small">
            <dt>Settings</dt><dd>${rep.clone} · ${plural(rep.tasks.length, 'task')} × aims ${rep.aims.join(', ')} × k ${k} · time ${rep.time_policy || 'wall'} ${help('tp.policy')} · busy ×${rep.busy} · seeds ${rep.base_seed}–${rep.base_seed + k - 1} ${help('ev.baseseed')} · static baseline ${rep.static_baseline ? 'on' : 'off'} · controls ${rep.controls ? `on (${rep.control_seconds} s)` : 'off'} · explain ${rep.explain ? 'on' : 'off'}</dd>
            <dt>Progress ${help('ev.progress')}</dt><dd>${progressBar(rep.progress)}</dd>
            <dt>Time</dt><dd>created ${fmtTime(rep.created_at)}${rep.started_at ? ` · started ${fmtTime(rep.started_at)}` : ''}${rep.finished_at ? ` · finished ${fmtTime(rep.finished_at)} · took ${secs(dur(rep.started_at, rep.finished_at))}` : ''}</dd>
            <dt>LLM cost so far ${help('ov.cost')}</dt><dd><span class="mono">${money(rep.cost.cost)}</span> · ${num(rep.cost.calls)} calls · ${num(rep.cost.input)} in / ${num(rep.cost.output)} out tokens ${Object.entries(rep.cost.by_purpose || {}).map(([pp, x]) => html` <span class="chip outline">${pp} ${money(x.cost)}</span>`)}</dd>
          </dl>
        </section>
        ${rep.progress.no_result && rep.status !== 'running' ? html`<div class="card callout bad"><div class="card-head" style="margin-bottom:6px">${h2(`${plural(rep.progress.no_result, 'run')} without a result`, 'ev.noresult')}</div>
          <p>${Object.entries(rep.progress.reasons || {}).map(([kk, v]) => `${v} ${kk}`).join(' · ')}. They are left out of the statistics below, not counted as failures.${(rep.progress.reasons || {})['llm-error'] ? ' The agent\'s LLM stopped answering: put a working key in .env, check it with wd llm test, restart the dashboard, then rerun them.' : ''}</p>
          <div class="row">${bh(html`<button class="btn primary" data-act="ev-resume">Rerun ${plural(rep.progress.no_result, 'run')} without result</button>`, 'ev.resume')}</div></div>` : ''}
        ${rep.aims.length > 1 ? html`<nav class="tabs" aria-label="Aim levels">${rep.aims.map((x) => html`<a href="#" data-act="ev-aim" data-what="${x}" ${x === ui.aim ? raw('aria-current="page"') : ''}>aim ${x}</a>`)}${help('ev.aims')}</nav>` : ''}
        <div class="kpis">
          <div class="kpi accent"><div class="k">pass@1 (world on)${help('st.pass1')}</div><div class="v">${pct(d.pass1)}${pm(d.se)}</div><div class="s">${num(d.runs)} runs over ${plural(d.tasks, 'task')} ${help('st.se')}</div></div>
          ${s ? html`<div class="kpi"><div class="k">Static pass@1 (world off)${help('st.static')}</div><div class="v">${pct(s.pass1)}${pm(s.se)}</div><div class="s">the same agent with the world off</div></div>
          <div class="kpi"><div class="k">World effect${help('st.effect')}</div><div class="v">${a.world_effect == null ? '–' : (a.world_effect > 0 ? '−' : a.world_effect < 0 ? '+' : '') + Math.abs(Math.round(a.world_effect * 1000) / 10) + ' pts'}</div><div class="s">dynamic vs static pass@1</div></div>` : ''}
          ${a.fair ? html`<div class="kpi accent"><div class="k">Fair pass@1${help('st.fair')}</div><div class="v">${pct(a.fair.pass1)}${pm(a.fair.se)}</div><div class="s">the agent's own work · ${num(a.fair.voids || 0)} void ${help('fg.void')}${a.fair.collateral ? ` · ${a.fair.collateral} with collateral` : ''}</div></div>` : ''}
          <div class="kpi"><div class="k">pass@${k}${help('st.passk')}</div><div class="v">${pct(d.pass_at_k)}</div><div class="s">at least one of ${k} runs passes${d.tasks_with_k_runs != null && d.tasks_with_k_runs < d.tasks ? ` · ${d.tasks_with_k_runs} tasks with ${k} runs` : ''}</div></div>
          <div class="kpi"><div class="k">pass^${k}${help('st.passhatk')}</div><div class="v">${pct(d.pass_hat_k)}</div><div class="s">all ${k} runs pass (reliability)</div></div>
          <div class="kpi"><div class="k">Valid tasks${help('ev.valid')}</div><div class="v">${c.checked ? `${c.valid} / ${c.checked}` : '–'}</div><div class="s">${c.world_only_passes ? `${c.world_only_passes} pass with the world alone · ` : ''}${c.nop_passes ? `${c.nop_passes} pass untouched · ` : ''}valid-only pass@1 ${pct(v.pass1)} ${help('st.validonly')}</div></div>
        </div>
        <div class="grid2">
          <section class="card">${h2('pass^k curve', 'ev.curve')}${lineChart([{ name: 'world on', values: d.pass_hat_curve }, ...(s ? [{ name: 'world off (static)', values: s.pass_hat_curve, alt: true }] : [])], 'pass^k by k', Math.max(d.pass_hat_curve.length, s ? s.pass_hat_curve.length : 0, 1))}</section>
          <section class="card">${h2('By aim level', 'ev.byaim')}${aimBars(rep.aims.map((x) => { const pa = rep.per_aim[x]; return [x, pa.dynamic.pass1, pa.dynamic.se, pa.static ? pa.static.pass1 : null, pa.static ? pa.static.se : null]; }), 'pass@1 by aim level')}
            <div class="row section-gap small">${h3('Difficulty bands', 'st.band')}<span class="chips">${['easy', 'medium', 'hard', 'unsolved'].filter((b) => d.bands && d.bands[b]).map((b) => chip(`${b} ${d.bands[b]}`, null))}</span></div></section>
        </div>
        <section class="card">
          <div class="card-head">${h2(`Per task (aim ${ui.aim})`, 'ev.pertask')}<span class="grow"></span>
            <div class="field"><label for="ev-sort">Sort</label><select id="ev-sort" data-change="ev-sort">${[['pass1', 'pass@1, best first'], ['effect', 'world effect, largest first'], ['feature', 'feature name']].map(([kk, l]) => html`<option value="${kk}" ${kk === ui.sort ? 'selected' : ''}>${l}</option>`)}</select></div></div>
          ${tbl(['Task', { t: 'Trials', h: 'ev.pertask' }, { t: 'pass@1 ± SE', h: 'st.pass1', c: 'num' }, { t: `pass@${k}`, h: 'st.passk', c: 'num' }, { t: `pass^${k}`, h: 'st.passhatk', c: 'num' },
            ...(rep.static_baseline ? [{ t: 'Static', h: 'st.static', c: 'num' }, { t: 'Effect', h: 'st.effect', c: 'num' }] : []), ...(a.fair ? [{ t: 'Fair', h: 'st.fair', c: 'num' }] : []), { t: 'Controls', h: 'run.controls' }, { t: 'Band', h: 'st.band' }, { t: 'Impact', h: 'run.impact' }],
            rows.map((x) => [
              html`<a href="${H.task(rep.clone, x.task_id)}"><strong>${x.feature || x.task_id}</strong></a><div class="sub mono">${x.task_id.slice(0, 8)}</div>`,
              trialDots(x.trials, rep.clone),
              html`<span class="pct">${pct(x.dynamic.pass1)}</span><div class="sub">${x.dynamic.se == null ? `n ${x.dynamic.n}` : `± ${pct(x.dynamic.se)} · n ${x.dynamic.n}`}</div>`,
              html`<span class="pct">${pct(x.dynamic.pass_at_k)}</span>`, html`<span class="pct">${pct(x.dynamic.pass_hat_k)}</span>`,
              ...(rep.static_baseline ? [html`<span class="pct">${pct(x.static && x.static.pass1)}</span>`, x.world_effect == null ? html`<span class="faint">–</span>` : html`<span class="pct" style="color:var(--${x.world_effect > 0 ? 'bad' : x.world_effect < 0 ? 'ok' : 'muted'})">${x.world_effect > 0 ? '−' : x.world_effect < 0 ? '+' : ''}${Math.abs(Math.round(x.world_effect * 100))}</span>`] : []),
              ...(a.fair ? [x.fair ? html`<span class="pct">${pct(x.fair.pass1)}</span>${x.fair.voids ? html`<div class="sub">${x.fair.voids} void</div>` : ''}` : html`<span class="faint">–</span>`] : []),
              ctlCell(x), bandChip(x.dynamic.band),
              html`<span class="chips">${Object.entries(x.impact).map(([lv, n]) => chip(`${lv} ${n}`, null, IMPACT_HELP[lv]))}</span>`,
            ]))}
        </section>
        <section class="card"><details data-k="ev-trials"><summary><strong>All trials (${(rep.trials || []).length})</strong> ${help('ev.trials')}</summary>
          ${tbl(['Trial', 'Task', 'Aim', 'Seed', 'Status', { t: 'Verdict', h: 'run.verdict' }, { t: 'Reward', c: 'num', h: 'rw.reward' }, { t: 'Static', c: 'num', h: 'rw.goal_static' }, { t: 'nop', c: 'num', h: 'rw.nop' }, { t: 'World only', c: 'num', h: 'rw.world_only' }, 'Agent'],
            (rep.trials || []).map((t) => [num(t.trial), html`<a href="${H.run(t.run_id)}">${(rep.tasks.find((x) => x.id === t.task_id) || {}).feature || t.task_id}</a>`, t.aim, num(t.seed),
              html`${chip(t.status)}${t.phase && ACTIVE.has(t.status) ? html`<div class="sub phase">${t.phase}</div>` : ''}${t.error ? html`<div class="sub" style="color:var(--bad)">${trunc(t.error, 100)}</div>` : ''}`,
              t.verdict ? verdictChip(t.verdict) : html`<span class="faint">–</span>`, html`<span class="mono">${rew(t.reward)}</span>`, html`<span class="mono">${rew(t.static)}</span>`,
              html`<span class="mono">${rew(t.nop)}</span>`, html`<span class="mono">${rew(t.world_only)}</span>`,
              t.agent_steps != null ? html`<span class="small">${plural(t.agent_steps, 'step')} · ${secs(t.agent_seconds)}</span>` : html`<span class="faint">–</span>`]), 'compact')}
        </details></section>`;
    }
    ctx.actions['ev-aim'] = (el) => { ui.aim = el.dataset.what; ctx.patch('#ev', view(), JSON.stringify([rep, ui])); };
    ctx.changes['ev-sort'] = (el) => { ui.sort = el.value; ctx.patch('#ev', view(), JSON.stringify([rep, ui])); };
    ctx.actions['ev-resume'] = (btn) => act(btn, null, async () => {
      const r = await api('/api/evals/' + enc(id) + '/resume', { body: {} });
      toast(`Queued ${plural(r.queued, 'run')} again`);
      await load();
    });
    ctx.actions['ev-cancel'] = (btn) => {
      if (!confirm('Cancel this evaluation? Queued runs are removed and the running one stops (its changes are undone). Finished runs stay.')) return;
      act(btn, null, async () => { const r = await api('/api/evals/' + enc(id) + '/cancel', { body: {} }); toast(`Cancelled ${plural(r.cancelled, 'run')}`); await load(); });
    };
    await load();
  }

  // ═══ page: guide and glossary ═══════════════════════════════════════════════
  // ═══ oracles: reference solutions (phase 3) ═════════════════════════════════
  const ORACLE_HELP = {
    none: 'No oracle yet: press Write to have the LLM draft one and validate it.',
    draft: 'Saved but never validated.',
    failed: 'Its last validation failed (or no draft passed): see the gate on its page, then Repair or Write a new one.',
    validated: 'Passed the validation gate: world off 1.0, nop and world-only below 1, and a fair pass in every dynamic run.',
    changed: 'Edited by hand since it was validated: validate it again.',
  };
  const oracleChip = (st) => chip(st || 'none', { validated: 'ok', failed: 'bad', draft: 'warn', changed: 'warn', none: 'muted' }[st || 'none'], ORACLE_HELP[st || 'none']);
  function gateCell(g) {
    if (!g || g.passed == null) return html`<span class="faint">not run</span>`;
    const p = (ok, label, title) => chip(label, ok ? 'ok' : 'bad', title);
    return html`<span class="chips">${p(g.static === 1, `off ${rew(g.static)}`, 'world off: the oracle\'s grade (must be 1.0)')}${p(g.nop != null && g.nop < 1, `nop ${rew(g.nop)}`, 'nop control: nobody acts (must stay below 1)')}${p(g.world_only != null && g.world_only < 1, `world-only ${rew(g.world_only)}`, 'the world alone (must stay below 1)')}${p(g.dynamic_runs && g.dynamic_pass + (g.voids || 0) === g.dynamic_runs, `world on ${g.dynamic_pass}/${g.dynamic_runs}`, 'fair passes with the world on, over aims × seeds')}${g.voids ? chip(`${g.voids} void`, 'muted', 'runs where the world took every option the task needed') : ''}</span>`;
  }
  const H2 = {
    oracles: (c) => '#/oracles' + (c ? '?clone=' + enc(c) : ''),
    oracle: (c, id) => '#/oracle/' + henc(c) + '/' + henc(id),
    harbor: (c) => '#/harbor' + (c ? '?clone=' + enc(c) : ''),
  };
  function jobsTableOr(jobs) {
    if (!jobs.length) return emptyInline('No oracle jobs yet.');
    return tbl(['Started', { t: 'Task', h: 'col.task' }, { t: 'Mode', h: 'or.mode' }, { t: 'Status', h: 'col.status' }, 'Phase', { t: 'Drafts', h: 'or.rounds' }, { t: 'Result', h: 'or.gate' }],
      jobs.map((j) => [html`<span class="nowrap">${fmtTime(j.started_at || j.queued_at)}</span>`, html`<a href="${H2.oracle(j.clone, (j.task || {}).id)}">${trunc((j.task || {}).feature || (j.task || {}).id, 44)}</a>`,
        chip(j.mode, 'muted'), chip(j.status), html`<span class="small">${trunc(j.phase || '', 90)}</span>${j.error ? html`<div class="sub bad">${trunc(j.error, 160)}</div>` : ''}`, num(j.rounds),
        j.result && j.result.passed != null ? html`${chip(j.result.passed ? 'validated' : 'not validated', j.result.passed ? 'ok' : 'bad')} <span class="sub">${trunc(j.result.why || '', 70)}</span>` : html`<span class="faint">–</span>`]), 'compact');
  }
  function modelSelect(id, models) {  // the LLM that drafts and repairs oracles (default: llm.yaml's oracle_model)
    const m = models || {};
    return html`<div class="field"><label for="${id}">Drafting model ${help('or.model')}</label><select id="${id}" name="model">
      ${(m.choices || []).map((c) => html`<option value="${c === m.default ? '' : c}" ${c === m.default ? 'selected' : ''}>${c}${c === m.default ? ' (default)' : ''}</option>`)}</select></div>`;
  }
  function gateFields(p, g, models) {
    return html`<div class="fields">
      ${modelSelect(p + '-model', models)}
      <fieldset><legend>Aims ${help('or.aims')}</legend>${['light', 'heavy', 'all'].map((a) => html`<label class="check"><input type="checkbox" name="aims" value="${a}" ${(g.aims || []).includes(a) ? 'checked' : ''}> ${a}</label>`)}</fieldset>
      <div class="field"><label for="${p}-seeds">Seeds per aim ${help('or.seeds')}</label><input id="${p}-seeds" name="seeds" type="number" min="1" max="10" value="${g.seeds || 2}"></div>
      <div class="field"><label for="${p}-pol">Time policy ${help('tp.policy')}</label><select id="${p}-pol" name="policy">${['step', 'paused', 'wall'].map((k) => html`<option value="${k}" ${k === (g.policy || 'step') ? 'selected' : ''}>${k}</option>`)}</select></div>
      <div class="field"><label for="${p}-rounds">Drafts ${help('or.rounds')}</label><input id="${p}-rounds" name="rounds" type="number" min="1" max="6" value="3"></div>
    </div>`;
  }
  const gateBody = (form) => ({ aims: $$('input[name=aims]:checked', form).map((x) => x.value), seeds: Number(form.elements.seeds.value) || 2,
    policy: form.elements.policy.value, rounds: Number(form.elements.rounds.value) || 3, model: form.elements.model ? form.elements.model.value : '' });

  async function pageOracles(ctx) {
    document.title = 'Oracles · World Driver';
    const ui = pageOracles.ui || (pageOracles.ui = { clone: ctx.params.get('clone') || '', q: '' });
    if (ctx.params.get('clone')) ui.clone = ctx.params.get('clone');
    ctx.render(html`<div id="or"><p class="loading">Loading…</p></div>`);
    let d = null;
    const poll = ctx.poll(load, 3000);
    async function load() {
      d = await api('/api/oracles' + (ui.clone ? '?clone=' + enc(ui.clone) : ''));
      if (!ctx.alive) return;
      ui.clone = d.clone || '';
      ctx.patch('#or', view(), JSON.stringify([d, ui.q]));
      poll.set((d.jobs || []).some((j) => ACTIVE.has(j.status)));
    }
    function view() {
      const rows = (d.rows || []).filter((r) => !ui.q || `${r.feature} ${r.task_id}`.toLowerCase().includes(ui.q.toLowerCase()));
      const c = d.counts || {};
      const total = (d.rows || []).length;
      const running = (d.jobs || []).filter((j) => ACTIVE.has(j.status)).length;
      return html`${pageHead('Reference solutions (oracles)', 'page.oracles', html`<div class="field inline"><label for="or-clone">Clone ${help('col.clone')}</label><select id="or-clone" data-change="or-clone">${(d.clones || []).map((n) => html`<option value="${n}" ${n === d.clone ? 'selected' : ''}>${n}</option>`)}</select></div> <a class="btn" href="${H2.harbor(d.clone)}">${icon('layers')} Harbor export</a>`,
        'Every task gets a small program that does it through the app\'s API, reacting to whatever the world changed, and must pass the validation gate. It proves the task can be solved in a moving world, and it is what Harbor\'s oracle agent runs.')}
        ${d.clone && !d.reachable ? html`<div class="card callout bad"><strong>${d.clone} is not running.</strong> Start its sandbox on the <a href="${H.clone(d.clone)}">clone page</a>: oracles are validated against the running app.</div>` : ''}
        ${!d.llm ? html`<div class="card callout warn"><strong>No LLM key.</strong> Writing oracles needs the LLM (OPENAI_API_KEY in .env); validating saved ones does not.</div>` : ''}
        <div class="tiles">
          ${tile('Validated', html`${num(c.validated || 0)}<span class="of">/ ${num(total)}</span>`, 'passed the gate', { icon: 'shield', tone: c.validated === total && total ? 'ok' : '', help: 'or.status' })}
          ${tile('Failed', num(c.failed || 0), 'see the gate, then repair', { icon: 'alert', tone: c.failed ? 'bad' : '', help: 'or.status' })}
          ${tile('Not written', num((c.none || 0) + (c.draft || 0) + (c.changed || 0)), 'no oracle or not validated', { icon: 'list', help: 'or.status' })}
          ${tile('Jobs running', num(running), running ? 'one at a time per clone' : 'idle', { icon: 'clock', tone: running ? 'info' : '', help: 'or.jobs' })}
        </div>
        <form class="card" id="og" data-submit="or-all" aria-labelledby="og-h">
          <div class="card-head">${h2('Write and validate', 'or.panel', 'og-h')}</div>
          ${gateFields('og', d.gate || {}, d.models)}
          <p class="hint">The gate runs the oracle with the world off once, then with the world on for every aim × seed (the first run also runs the nop and world-only controls). A failing gate goes back to the LLM with the evidence (the grader's criteria, the oracle's calls, its error), up to the number of drafts.</p>
          <div class="row section-gap">
            ${bh(html`<button class="btn primary" type="submit" data-mode="write" ${d.llm && d.reachable ? '' : 'disabled'}>${icon('spark')} Write oracles for every task not validated</button>`, 'or.write')}
            ${bh(html`<button class="btn" type="button" data-act="or-validate-all" ${d.reachable ? '' : 'disabled'}>${icon('shield')} Validate every saved oracle</button>`, 'or.validate')}
          </div>
          <div id="og-out" aria-live="polite"></div>
        </form>
        <section class="card" aria-labelledby="ot-h"><div class="card-head">${h2('Tasks', 'or.tasks', 'ot-h')}<span class="grow"></span><div class="field inline"><label for="or-q">Search</label><input id="or-q" type="search" value="${ui.q}" data-input="or-q" placeholder="feature or id"></div></div>
          ${rows.length ? tbl([{ t: 'Task', h: 'col.task' }, { t: 'Oracle', h: 'or.status' }, { t: 'Gate', h: 'or.gate' }, { t: 'Drafts', h: 'or.rounds' }, { t: 'Now', h: 'or.jobs' }, ''],
            rows.map((r) => [html`<a href="${H2.oracle(d.clone, r.task_id)}">${r.feature || r.task_id}</a><div class="sub mono">${r.task_id.slice(0, 8)}${r.drafted_by ? ' · ' + r.drafted_by : ''}</div>`,
              oracleChip(r.status), gateCell(r.gate), num(r.rounds),
              r.job ? html`${chip(r.job.status)} <span class="sub">${trunc(r.job.phase || '', 60)}</span>` : html`<span class="faint">–</span>`,
              html`<span class="row nowrap">${r.status === 'none' ? html`<button class="btn small" data-act="or-one" data-what="write" data-id="${r.task_id}" ${d.llm ? '' : 'disabled'}>Write</button>`
                : html`<button class="btn small" data-act="or-one" data-what="validate" data-id="${r.task_id}">Validate</button><button class="btn small" data-act="or-one" data-what="repair" data-id="${r.task_id}" ${d.llm ? '' : 'disabled'}>Repair</button>`}</span>`]), 'compact') : emptyInline('No task matches.')}
        </section>
        <section class="card" aria-labelledby="oj-h"><div class="card-head">${h2('Recent oracle jobs', 'or.jobs', 'oj-h')}</div>${jobsTableOr(d.jobs || [])}</section>`;
    }
    ctx.changes['or-clone'] = (el) => { ui.clone = el.value; location.hash = H2.oracles(el.value); };
    ctx.inputs['or-q'] = (el) => { ui.q = el.value; ctx.patch('#or', view()); };
    ctx.submits['or-all'] = (form) => act(form.querySelector('[type=submit]'), $('#og-out'), async () => {
      const r = await api('/api/oracles/' + enc(d.clone) + '/write', { body: { all: true, skip_validated: true, ...gateBody(form) } });
      patch('#og-out', html`<div class="okmsg">Queued ${plural(r.queued.length, 'oracle job')}${r.skipped.length ? `; skipped ${r.skipped.length} (validated or already queued)` : ''}.</div>`);
      await load();
    });
    ctx.actions['or-validate-all'] = (btn) => act(btn, $('#og-out'), async () => {
      const r = await api('/api/oracles/' + enc(d.clone) + '/validate', { body: { all: true, ...gateBody($('#og')) } });
      patch('#og-out', html`<div class="okmsg">Queued ${plural(r.queued.length, 'validation')}.</div>`);
      await load();
    });
    ctx.actions['or-one'] = (btn) => act(btn, null, async () => {
      const r = await api('/api/oracles/' + enc(d.clone) + '/' + btn.dataset.what, { body: { task_ids: [btn.dataset.id], ...gateBody($('#og')) } });
      toast(r.queued.length ? `Queued: ${btn.dataset.what}` : 'Already queued or nothing to do');
      await load();
    });
    await load();
  }

  async function pageOracle(ctx, clone, id) {
    ctx.render(html`<div id="oo"><p class="loading">Loading…</p></div>`);
    let d = null;
    const poll = ctx.poll(load, 3000);
    async function load() {
      d = await api('/api/oracles/' + enc(clone) + '/' + enc(id));
      if (!ctx.alive) return;
      document.title = `Oracle: ${d.task.feature || id} · World Driver`;
      ctx.patch('#oo', view(), JSON.stringify(d));
      poll.set((d.jobs || []).some((j) => ACTIVE.has(j.status)));
    }
    function view() {
      const o = d.oracle;
      const g = (o && o.gate) || {};
      const busy = (d.jobs || []).some((j) => ACTIVE.has(j.status));
      return html`<div class="crumbs"><a href="${H2.oracles(clone)}">Oracles</a> / <a href="${H.task(clone, id)}">${clone}</a> / <span class="mono">${id.slice(0, 8)}</span></div>
        ${pageHead(d.task.feature || id, 'page.oracle', html`${oracleChip(o ? o.status : 'none')}
          <span class="inline-model">${modelSelect('oo-model', d.models)}</span>
          ${bh(html`<button class="btn" data-act="oo" data-what="write" ${busy ? 'disabled' : ''}>${icon('spark')} Write a new one</button>`, 'or.write')}
          ${o ? bh(html`<button class="btn" data-act="oo" data-what="repair" ${busy ? 'disabled' : ''}>Repair</button>`, 'or.repair') : ''}
          ${o ? bh(html`<button class="btn" data-act="oo" data-what="validate" ${busy ? 'disabled' : ''}>${icon('shield')} Validate</button>`, 'or.validate') : ''}
          ${o ? bh(html`<button class="btn primary" data-act="oo-run">${icon('play')} Run once (world on)</button>`, 'or.run') : ''}`)}
        <div id="oo-out" aria-live="polite"></div>
        <section class="card"><div class="card-head">${h2('Task', 'page.task')}<span class="grow"></span><a class="small" href="${H.task(clone, id)}">Task page</a></div><p>${d.task.instructions || ''}</p></section>
        ${o ? html`
        <section class="card" aria-labelledby="og2-h"><div class="card-head">${h2('Validation gate', 'or.gate', 'og2-h')}<span class="grow"></span>${g.passed != null ? chip(g.passed ? 'passed' : 'failed', g.passed ? 'ok' : 'bad', g.why) : ''}</div>
          ${g.passed == null ? emptyInline('Not validated yet.') : html`
          <div class="tiles">
            ${tile('World off', rew(g.static), 'must be 1.0', { icon: 'check', tone: g.static === 1 ? 'ok' : 'bad', help: 'or.static' })}
            ${tile('Nop control', rew(g.nop), 'must stay below 1', { icon: 'shield', tone: g.nop != null && g.nop < 1 ? 'ok' : 'bad', help: 'rw.nop' })}
            ${tile('World-only control', rew(g.world_only), 'must stay below 1', { icon: 'world', tone: g.world_only != null && g.world_only < 1 ? 'ok' : 'bad', help: 'rw.world_only' })}
            ${tile('World on', html`${num(g.dynamic_pass)}<span class="of">/ ${num(g.dynamic_runs)}</span>`, `fair passes · ${num(g.voids || 0)} void · met a changed world ${num(g.met_world || 0)}×`, { icon: 'bolt', tone: g.dynamic_runs && g.dynamic_pass + (g.voids || 0) === g.dynamic_runs ? 'ok' : 'bad', help: 'or.dynamic' })}
          </div>
          <p class="small muted">Aims ${(g.config || {}).aims ? g.config.aims.join(', ') : '–'} × ${(g.config || {}).seeds || '–'} seeds from ${(g.config || {}).base_seed || '–'} · time policy ${(g.config || {}).policy || '–'} · ${fmtTime(g.at)}</p>
          ${tbl([{ t: 'Aim', h: 'rp.aim' }, { t: 'Seed', h: 'idea.seed' }, { t: 'Raw', h: 'rw.reward' }, { t: 'Neutral', h: 'rw.neutral' }, { t: 'Fair verdict', h: 'fg.verdict' }, { t: 'Met world', h: 'rw.met_world' }, { t: 'Run', h: 'col.run' }],
            (g.runs || []).map((r) => [r.aim, html`<span class="mono">${r.seed}</span>`, rew(r.raw), rew(r.neutral), r.void ? chip('void', 'muted') : chip(r.verdict || '–', r.verdict && r.verdict.startsWith('pass') ? 'ok' : 'bad'), r.met_world ? chip('yes', 'info') : html`<span class="faint">no</span>`, html`<a class="mono small" href="${H.run(r.run_id)}">${r.run_id}</a>`]), 'compact')}
          ${g.evidence ? html`<details data-k="ev"><summary>Evidence of what failed</summary><pre class="code small">${g.evidence}</pre></details>` : ''}`}
        </section>
        <section class="card" aria-labelledby="oc-h"><div class="card-head">${h2('The oracle', 'or.code', 'oc-h')}<span class="grow"></span><span class="small muted mono">sha256 ${String(o.sha256 || '').slice(0, 12)}${o.model ? ' · drafted by ' + o.model : ''}</span></div>
          ${codeLines(o.source)}
          <p class="small muted">Saved at <span class="mono">oracles/${clone}/${id}/oracle.py</span>. It uses only <span class="mono">oracle_api</span> (the app's API, as the signed-in user); a static check refuses imports, files and builtins it should not need.</p>
          ${(o.rounds || []).length ? html`<h3>Drafts ${help('or.rounds')}</h3>${tbl(['#', 'Kind', 'World off', 'Gate', 'Result'], (o.rounds || []).map((r) => [num(r.round), r.kind, rew(r.world_off), r.gate ? html`${r.gate.dynamic_pass}/${r.gate.dynamic_runs} ${r.gate.passed ? chip('passed', 'ok') : chip('failed', 'bad')}` : html`<span class="faint">–</span>`, html`${r.result || ''}${r.problems ? html`<div class="sub">${r.problems.join('; ')}</div>` : ''}`]), 'compact')}` : ''}
        </section>` : html`<section class="card">${emptyInline('No oracle yet. Write one: the LLM drafts it from the task, its grader, the API and a passing agent run, then it is validated.')}</section>`}
        <section class="card"><div class="card-head">${h2('Jobs', 'or.jobs')}</div>${jobsTableOr(d.jobs || [])}</section>
        ${(d.exports || []).length ? html`<section class="card"><div class="card-head">${h2('Harbor exports', 'hb.exports')}<span class="grow"></span><a class="small" href="${H2.harbor(clone)}">Harbor</a></div>${tbl(['Folder', 'Aim', 'Seed', 'Time'], d.exports.map((x) => [html`<span class="mono small">${x.folder}</span>`, x.aim, x.seed, x.time_policy]), 'compact')}</section>` : ''}`;
    }
    ctx.actions.oo = (btn) => act(btn, $('#oo-out'), async () => {
      const sel = $('#oo-model');
      const r = await api('/api/oracles/' + enc(clone) + '/' + btn.dataset.what, { body: { task_ids: [id], model: sel ? sel.value : '' } });
      toast(r.queued.length ? `Queued: ${btn.dataset.what}${sel && sel.value ? ' with ' + sel.value : ''}` : 'Already queued');
      await load();
    });
    ctx.actions['oo-run'] = (btn) => act(btn, $('#oo-out'), async () => {
      const r = await api('/api/oracles/' + enc(clone) + '/' + enc(id) + '/run', { body: { world: true, aim: 'heavy', controls: true, time_policy: 'step' } });
      location.hash = H.run(r.queued[0]);
    });
    await load();
  }

  // ═══ phase 4: task variants, the review workflow, versioned datasets ══════════
  const H4 = {
    variants: (c) => '#/variants' + (c ? '?clone=' + enc(c) : ''),
    review: (c, st) => '#/review' + (c ? '?clone=' + enc(c) + (st ? '&status=' + enc(st) : '') : ''),
    item: (c, id) => '#/review/' + henc(c) + '/' + henc(id),
    datasets: () => '#/datasets',
    dataset: (n) => '#/dataset/' + henc(n),
    version: (n, v) => '#/dataset/' + henc(n) + '/' + henc(v),
  };
  const REVIEW_TONE = { draft: 'muted', 'awaiting-gate': 'warn', 'awaiting-solver': 'warn', 'awaiting-audit': 'info',
    approved: 'ok', 'changes-requested': 'warn', rejected: 'bad', 'changes-since-approval': 'warn' };
  const REVIEW_HELP = {
    draft: 'no reference solution yet',
    'awaiting-gate': 'has an oracle, but it has not passed the validation gate',
    'awaiting-solver': 'the gate passed; no independent solver (the API agent or a person) has passed it yet',
    'awaiting-audit': 'gated and independently solved: a person should audit it',
    approved: 'a person approved it',
    'changes-requested': 'a person asked for changes',
    rejected: 'a person rejected it',
    'changes-since-approval': 'approved, but its instruction, grader, events or oracle changed since: audit again',
  };
  const reviewChip = (st) => chip(st || '–', REVIEW_TONE[st] || 'muted', REVIEW_HELP[st]);
  const KIND_HELP = { base: 'a task as written (branch or generated)', reactive: 'a variant with a task event the doer must notice and handle', noise: 'the base task under noise: seeded tool failures and a busier world' };
  const kindChip = (k) => chip(k || 'base', { reactive: 'info', noise: 'warn', base: 'muted' }[k || 'base'], KIND_HELP[k || 'base']);
  const BAND_TONE = { easy: 'ok', medium: 'info', hard: 'warn', unsolved: 'bad', 'hard (oracle only)': 'warn' };
  const bandChip = (b) => (b && !['null', 'None', 'no evaluation'].includes(b) ? chip(b, BAND_TONE[b] || 'muted', 'difficulty band from the newest evaluation of this task (fair pass rate)') : html`<span class="faint">no evaluation</span>`);
  const auditChip = (v) => (v ? chip('LLM: ' + v, { ok: 'ok', concerns: 'warn', broken: 'bad' }[v] || 'muted', 'the automatic spec and cheat review') : html`<span class="faint">–</span>`);
  function eventText(v) {
    const evs = (v && v.events) || [];
    if (evs.length) return evs.map((e) => `${e.describe || e.name} (${e.when && e.when.after_calls != null ? 'after call ' + e.when.after_calls : e.when && e.when.at_s != null ? 'at ' + e.when.at_s + ' s' : ''})`).join('; ');
    const n = (v && v.noise) || {};
    return Object.keys(n).length ? `noise: ${n.tool_failures != null ? Math.round(n.tool_failures * 100) + '% tool failures' : ''}${n.busy ? ', world busy ×' + n.busy : ''}` : '';
  }
  function opBox(op, label) {
    if (!op) return '';
    const tone = op.status === 'running' ? 'info' : op.status === 'done' ? 'ok' : 'bad';
    return html`<div class="card callout ${tone === 'bad' ? 'bad' : ''}"><div class="row">${chip(op.status, tone)} <strong>${label || op.op}</strong> <span class="small muted">${fmtTime(op.started)}${op.finished ? ' → ' + fmtTime(op.finished) : ''}</span></div>
      ${op.error ? html`<div class="bad small">${op.error}</div>` : ''}
      ${(op.log || []).length ? html`<details data-k="oplog" ${op.status === 'running' ? 'open' : ''}><summary>Log (${num(op.log.length)} lines)</summary><pre class="code small">${op.log.join('\n')}</pre></details>` : ''}</div>`;
  }
  const cloneSelect = (id, act, clones, cur) => html`<div class="field inline"><label for="${id}">Clone ${help('col.clone')}</label><select id="${id}" data-change="${act}">${(clones || []).map((n) => html`<option value="${n}" ${n === cur ? 'selected' : ''}>${n}</option>`)}</select></div>`;

  // ── Variants ───────────────────────────────────────────────────────────────
  async function pageVariants(ctx) {
    document.title = 'Variants · World Driver';
    const ui = pageVariants.ui || (pageVariants.ui = { clone: '', kind: 'reactive', sel: {} });
    if (ctx.params.get('clone')) ui.clone = ctx.params.get('clone');
    ctx.render(html`<div id="va"><p class="loading">Loading…</p></div>`);
    let d = null;
    const menus = {};
    const poll = ctx.poll(load, 3000);
    async function load() {
      d = await api('/api/variants' + (ui.clone ? '?clone=' + enc(ui.clone) : ''));
      if (!ctx.alive) return;
      ui.clone = d.clone || '';
      ctx.patch('#va', view(), JSON.stringify([d, ui.kind, ui.sel, menus]));
      poll.set(!!(d.op && d.op.status === 'running'));
    }
    function view() {
      const vs = d.variants || [];
      const byKind = countBy(vs, 'kind');
      const valid = vs.filter((v) => v.oracle === 'validated').length;
      const notReactive = vs.filter((v) => v.oracle === 'failed' && String(v.why || '').startsWith('not reactive')).length;
      const bases = (d.bases || []).filter((b) => b.oracle === 'validated');
      const running = d.op && d.op.status === 'running';
      return html`${pageHead('Task variants', 'page.variants', html`${cloneSelect('va-clone', 'va-clone', d.clones, d.clone)} <a class="btn" href="${H4.review(d.clone)}">${icon('check')} Review</a>`,
        'New dynamic tasks made from tasks that already have a validated reference solution: reactive ones (something happens while the agent works, and the right outcome depends on it) and noise ones (the same task with failing tools and a busier world). Each needs its own validated oracle before it can be reviewed and shipped.')}
        ${d.clone && !d.reachable ? html`<div class="card callout bad"><strong>${d.clone} is not running.</strong> The event menu and the gate read the running app: start its sandbox on the <a href="${H.clone(d.clone)}">clone page</a>.</div>` : ''}
        <div class="tiles">
          ${tile('Reactive', num(byKind.reactive || 0), 'event-reactive variants', { icon: 'bolt', help: 'va.reactive' })}
          ${tile('Noise', num(byKind.noise || 0), 'tool failures + busy world', { icon: 'alert', help: 'va.noise' })}
          ${tile('Validated', html`${num(valid)}<span class="of">/ ${num(vs.length)}</span>`, 'oracle passed the gate', { icon: 'shield', tone: valid ? 'ok' : '', help: 'or.gate' })}
          ${tile('Not reactive', num(notReactive), 'a blind replay already passed', { icon: 'target', tone: notReactive ? 'warn' : '', help: 'va.precheck' })}
        </div>
        ${opBox(d.op)}
        <form class="card" id="vm" data-submit="va-make" aria-labelledby="vm-h">
          <div class="card-head">${h2('Make variants', 'va.make', 'vm-h')}</div>
          <fieldset class="fields"><legend>Kind ${help('va.kind')}</legend>
            <label class="check"><input type="radio" name="kind" value="reactive" data-change="va-kind" ${ui.kind === 'reactive' ? 'checked' : ''}> reactive (the LLM picks a real event)</label>
            <label class="check"><input type="radio" name="kind" value="noise" data-change="va-kind" ${ui.kind === 'noise' ? 'checked' : ''}> noise (no LLM)</label>
          </fieldset>
          ${ui.kind === 'noise' ? html`<div class="fields">
            <div class="field"><label for="vm-tf">Tool failures ${help('va.tool_failures')}</label><input id="vm-tf" name="tool_failures" type="number" step="0.05" min="0" max="0.5" value="${(d.noise_default || {}).tool_failures}"></div>
            <div class="field"><label for="vm-busy">World busy ${help('idea.busy')}</label><input id="vm-busy" name="busy" type="number" step="1" min="1" max="100" value="${(d.noise_default || {}).busy}"></div></div>` : ''}
          <p class="hint">Base tasks with a validated oracle (${num(bases.length)}). ${ui.kind === 'reactive' ? 'The menu shows the concrete events this app\'s world can produce near each task; tasks with an empty menu cannot get an honest reactive variant.' : ''}</p>
          ${bases.length ? tbl(['', { t: 'Base task', h: 'col.task' }, { t: 'Variants', h: 'va.kind' }, { t: 'Event menu', h: 'va.menu' }],
            bases.map((b) => [html`<input type="checkbox" aria-label="pick ${b.feature || b.task_id}" data-change="va-sel" data-id="${b.task_id}" ${ui.sel[b.task_id] ? 'checked' : ''}>`,
              html`<a href="${H4.item(d.clone, b.task_id)}">${b.feature || b.task_id}</a><div class="sub mono">${b.task_id.slice(0, 8)}</div>`,
              html`<span class="chips">${Object.entries(b.variants || {}).map(([k, n]) => chip(`${k} ${n}`, k === 'reactive' ? 'info' : 'warn'))}</span>`,
              menus[b.task_id] ? (menus[b.task_id].menu.length ? html`<details data-k="menu-${b.task_id}" open><summary>${plural(menus[b.task_id].menu.length, 'event')}</summary><ul class="small">${menus[b.task_id].menu.map((m) => html`<li><span class="mono">${m.process}</span>: ${m.effect}${m.row ? html` <span class="faint mono">${fmtv(m.row, 120)}</span>` : ''}</li>`)}</ul></details>` : html`<span class="faint">no event near this task</span>`)
                : html`<button class="btn small" type="button" data-act="va-menu" data-id="${b.task_id}">Show</button>`]), 'compact') : emptyInline('No base task has a validated oracle yet: validate oracles first on the Oracles page.')}
          <div class="row section-gap">${bh(html`<button class="btn primary" type="submit" ${running || !d.reachable || (ui.kind === 'reactive' && !d.llm) ? 'disabled' : ''}>${icon('spark')} Make ${ui.kind} variants of the picked tasks</button>`, 'va.make')}</div>
          <div id="vm-out" aria-live="polite"></div>
        </form>
        <section class="card" aria-labelledby="vl-h"><div class="card-head">${h2('Variants', 'page.variants', 'vl-h')}</div>
          ${vs.length ? tbl([{ t: 'Variant', h: 'col.task' }, { t: 'Kind', h: 'va.kind' }, { t: 'Event or noise', h: 'va.event' }, { t: 'Oracle', h: 'or.status' }, { t: 'Review', h: 'rv.status' }, ''],
            vs.map((v) => [html`<a href="${H4.item(d.clone, v.id)}">${trunc(v.title || v.id, 80)}</a><div class="sub mono">${v.id.slice(0, 8)} ← ${String(v.base || '').slice(0, 8)}${v.pattern && v.pattern !== 'noise' ? ' · ' + v.pattern : ''}</div>${v.check && v.check.status !== 'ok' ? html`<div class="sub bad">start check: ${v.check.status} ${v.check.why || ''}</div>` : ''}`,
              kindChip(v.kind), html`<span class="small">${trunc(eventText(v), 140)}</span>`,
              html`${oracleChip(v.oracle)}${(v.why || (v.gate || {}).why) && v.oracle !== 'validated' ? html`<div class="sub">${trunc(v.why || v.gate.why, 90)}</div>` : ''}`,
              reviewChip(((v.review || {}).status)),
              html`<span class="row nowrap">${v.oracle === 'none' || (v.oracle === 'failed' && v.kind === 'reactive') ? html`<button class="btn small" data-act="va-or" data-what="write" data-id="${v.id}" ${d.llm ? '' : 'disabled'}>Write oracle</button>` : html`<button class="btn small" data-act="va-or" data-what="validate" data-id="${v.id}">Validate</button>`}<a class="btn small" href="${H2.oracle(d.clone, v.id)}">Oracle</a><button class="btn small" data-act="va-del" data-id="${v.id}" title="delete this variant and its oracle">Delete</button></span>`]), 'compact') : emptyInline('No variants yet.')}
        </section>`;
    }
    ctx.changes['va-clone'] = (el) => { ui.clone = el.value; ui.sel = {}; location.hash = H4.variants(el.value); };
    ctx.changes['va-kind'] = (el) => { ui.kind = el.value; ctx.patch('#va', view()); };
    ctx.changes['va-sel'] = (el) => { ui.sel[el.dataset.id] = el.checked; };
    ctx.actions['va-menu'] = (btn) => act(btn, null, async () => {
      menus[btn.dataset.id] = await api('/api/variants/' + enc(d.clone) + '/menu/' + enc(btn.dataset.id));
      ctx.patch('#va', view());
    });
    ctx.submits['va-make'] = (form) => act(form.querySelector('[type=submit]'), $('#vm-out'), async () => {
      const ids = Object.keys(ui.sel).filter((k) => ui.sel[k]);
      const body = { kind: ui.kind, task_ids: ids };
      if (ui.kind === 'noise') { body.tool_failures = Number(form.elements.tool_failures.value); body.busy = Number(form.elements.busy.value); }
      await api('/api/variants/' + enc(d.clone) + '/make', { body });
      patch('#vm-out', html`<div class="okmsg">Started: ${plural(ids.length, 'base task')}. Then write (reactive) or validate (noise) each variant's oracle below.</div>`);
      await load();
    });
    ctx.actions['va-or'] = (btn) => act(btn, null, async () => {
      const r = await api('/api/oracles/' + enc(d.clone) + '/' + btn.dataset.what, { body: { task_ids: [btn.dataset.id] } });
      toast(r.queued.length ? `Queued: ${btn.dataset.what} (see Oracles)` : 'Already queued');
    });
    ctx.actions['va-del'] = (btn) => act(btn, null, async () => {
      if (!confirm('Delete this variant and its oracle? Its review record and runs stay.')) return;
      await api('/api/variants/' + enc(d.clone) + '/delete', { body: { id: btn.dataset.id } });
      toast('Deleted');
      await load();
    });
    await load();
  }

  // ── Review ─────────────────────────────────────────────────────────────────
  async function pageReview(ctx) {
    document.title = 'Review · World Driver';
    const ui = pageReview.ui || (pageReview.ui = { clone: '', status: '', q: '' });
    if (ctx.params.get('clone')) ui.clone = ctx.params.get('clone');
    if (ctx.params.has('status')) ui.status = ctx.params.get('status');
    ctx.render(html`<div id="rv"><p class="loading">Loading…</p></div>`);
    let d = null;
    const poll = ctx.poll(load, 4000);
    async function load() {
      d = await api('/api/review' + (ui.clone ? '?clone=' + enc(ui.clone) : ''));
      if (!ctx.alive) return;
      ui.clone = d.clone || '';
      ctx.patch('#rv', view(), JSON.stringify([d, ui.status, ui.q]));
      poll.set(!!(d.op && d.op.status === 'running'));
    }
    function view() {
      const c = d.counts || {};
      const rows = (d.rows || []).filter((r) => (!ui.status || r.status === ui.status) && (!ui.q || `${r.title} ${r.task_id}`.toLowerCase().includes(ui.q.toLowerCase())));
      const stTile = (st, label, sub, tone) => html`<a class="tile-link" href="${H4.review(d.clone, ui.status === st ? '' : st)}">${tile(label, num(c[st] || 0), sub, { tone: (c[st] && tone) || '', help: 'rv.status' })}</a>`;
      return html`${pageHead('Review', 'page.review', html`${cloneSelect('rv-clone', 'rv-clone', d.clones, d.clone)}
          ${bh(html`<button class="btn" data-act="rv-audit-all" ${d.llm && !(d.op && d.op.status === 'running') ? '' : 'disabled'}>${icon('spark')} LLM audit every gated task not yet audited</button>`, 'rv.llm_audit')}`,
        'Every task moves through author → gate → independent solver → auditor, as in industry task pipelines. A person makes the final call. Bands come from evaluations.')}
        <div class="tiles">
          ${stTile('awaiting-gate', 'Awaiting gate', 'oracle not validated', 'warn')}
          ${stTile('awaiting-solver', 'Awaiting solver', 'no independent pass yet', 'warn')}
          ${stTile('awaiting-audit', 'Awaiting audit', 'ready for a person', 'info')}
          ${stTile('approved', 'Approved', 'by a person', 'ok')}
          ${stTile('changes-requested', 'Changes requested', '', 'warn')}
          ${stTile('rejected', 'Rejected', '', 'bad')}
        </div>
        <p class="small muted">Bands: ${Object.entries(d.bands || {}).map(([k, v]) => html`${bandChip(k)} ${num(v)} `)} ${ui.status ? html` · showing ${reviewChip(ui.status)} <a href="${H4.review(d.clone)}">show all</a>` : ''}</p>
        ${opBox(d.op, 'LLM audit')}
        <section class="card" aria-labelledby="rt-h"><div class="card-head">${h2('Tasks', 'rv.board', 'rt-h')}<span class="grow"></span><div class="field inline"><label for="rv-q">Search</label><input id="rv-q" type="search" value="${ui.q}" data-input="rv-q" placeholder="title or id"></div></div>
          ${rows.length ? tbl([{ t: 'Task', h: 'col.task' }, { t: 'Kind', h: 'va.kind' }, { t: 'Status', h: 'rv.status' }, { t: 'Gate', h: 'rv.gate' }, { t: 'Solver', h: 'rv.solver' }, { t: 'Band', h: 'rv.band' }, { t: 'LLM audit', h: 'rv.llm_audit' }, { t: 'Auditor', h: 'rv.audit' }],
            rows.map((r) => { const last = (r.audits || []).slice(-1)[0]; return [html`<a href="${H4.item(d.clone, r.task_id)}">${trunc(r.title || r.task_id, 70)}</a><div class="sub mono">${r.task_id.slice(0, 8)}${r.base ? ' ← ' + r.base.slice(0, 8) : ''}</div>`,
              kindChip(r.kind), reviewChip(r.status), r.gate.passed ? chip('passed', 'ok') : chip(r.gate.oracle, r.gate.oracle === 'failed' ? 'bad' : 'muted'),
              html`${num(r.solver.passes)}<span class="faint"> / ${num(r.solver.runs)}</span>`, bandChip(r.band), auditChip((r.llm_audit || {}).verdict),
              last ? html`${chip(last.decision, { approve: 'ok', changes: 'warn', reject: 'bad' }[last.decision])} <span class="sub">${last.by}</span>` : html`<span class="faint">–</span>`]; }), 'compact') : emptyInline('No task matches.')}
        </section>`;
    }
    ctx.changes['rv-clone'] = (el) => { ui.clone = el.value; location.hash = H4.review(el.value); };
    ctx.inputs['rv-q'] = (el) => { ui.q = el.value; ctx.patch('#rv', view()); };
    ctx.actions['rv-audit-all'] = (btn) => act(btn, null, async () => {
      await api('/api/review/' + enc(d.clone) + '/audit-llm', { body: { all: true } });
      toast('LLM audit started');
      await load();
    });
    await load();
  }

  async function pageReviewItem(ctx, clone, id) {
    ctx.render(html`<div id="ri"><p class="loading">Loading…</p></div>`);
    let d = null;
    const me = (() => { try { return localStorage.getItem('wd-reviewer') || ''; } catch (e) { return ''; } })();
    async function load() {
      d = await api('/api/review/' + enc(clone) + '/' + enc(id));
      if (!ctx.alive) return;
      document.title = `Review: ${d.task.feature || id} · World Driver`;
      ctx.patch('#ri', view(), JSON.stringify(d));
    }
    function stage(n, title, key, ok, body) {
      return html`<section class="card stage"><div class="card-head"><h2><span class="stage-n ${ok === true ? 'ok' : ok === false ? 'bad' : ''}">${n}</span> ${title}${help(key)}</h2></div>${body}</section>`;
    }
    function view() {
      const t = d.task, v = t.variant || null, st = d.review, o = d.oracle;
      const a = st.author || {};
      const g = st.gate || {};
      const la = st.llm_audit;
      const audits = st.audits || [];
      return html`<div class="crumbs"><a href="${H4.review(clone)}">Review</a> / ${clone} / <span class="mono">${id.slice(0, 8)}</span></div>
        ${pageHead(t.feature || id, 'page.reviewitem', html`${kindChip(v ? v.kind : 'base')} ${reviewChip(st.status)} ${bandChip(st.band)} <a class="btn" href="${H.task(clone, id)}">Task page</a> <a class="btn" href="${H2.oracle(clone, id)}">Oracle</a>`)}
        <section class="card"><div class="card-head">${h2('What the agent is asked', 'rv.instruction')}</div><p>${t.instructions || ''}</p>
          ${t.starting_url ? html`<p class="small muted">Starting page <span class="mono">${t.starting_url}</span></p>` : ''}
          ${v && v.events && v.events.length ? html`<h3>Task events ${help('va.event')}</h3><ul>${v.events.map((e) => html`<li><strong>${e.describe || e.name}</strong> <span class="small muted">(${e.when && e.when.after_calls != null ? 'right after the doer\'s call ' + e.when.after_calls : 'at ' + ((e.when || {}).at_s) + ' s'}; ${e.process}; <span class="mono">${e.where || ''}</span>${e.values ? html`; writes <span class="mono">${fmtv(e.values, 200)}</span>` : ''}${e.set ? html`; sets <span class="mono">${fmtv(e.set, 120)}</span>` : ''})</span></li>`)}</ul>${v.why_static_fails ? html`<p class="small">Why the plain solution should fail: ${v.why_static_fails}</p>` : ''}` : ''}
          ${v && v.noise && Object.keys(v.noise).length ? html`<p>Noise: ${eventText(v)} ${help('va.noise')}</p>` : ''}
          ${d.base ? html`<details data-k="base"><summary>Base task (${d.base.feature || d.base.id.slice(0, 8)})</summary><p>${d.base.instructions}</p><p><a href="${H4.item(clone, d.base.id)}">Review the base task</a></p></details>` : ''}
        </section>
        ${stage(1, 'Author', 'rv.author', true, html`<p>${a.by || 'unknown'} ${a.kind ? chip(a.kind, 'muted') : ''} ${a.at ? html`<span class="small muted">${fmtTime(a.at)}</span>` : ''}</p>${a.prompt_sha256 ? html`<p class="small muted">prompt sha256 <span class="mono">${a.prompt_sha256}</span> · event menu ${num(a.menu_size)} items</p>` : ''}${a.source ? html`<p class="small muted">${shortSource(a.kind + ':' + a.source)}</p>` : ''}`)}
        ${stage(2, 'Gate (reference solution)', 'rv.gate', g.passed, html`<p>${oracleChip(g.oracle)} ${g.why ? html`<span class="small">${g.why}</span>` : ''}</p>
          ${g.checks ? html`<span class="chips">${Object.entries(g.checks).map(([k, ok]) => chip(k, ok ? 'ok' : 'bad'))}</span>` : ''}
          ${o && o.adaptation ? html`<p class="small">Adaptation check: a blind replay of the base task's solution scored ${rew(o.adaptation.reward)} ${help('va.adaptation')}</p>` : ''}
          ${o && o.source ? html`<details data-k="orsrc"><summary>The oracle (${o.status})</summary>${codeLines(o.source)}</details>` : ''}`)}
        ${stage(3, 'Independent solver', 'rv.solver', st.solver.passes > 0, html`<p>${num(st.solver.passes)} fair ${st.solver.passes === 1 ? 'pass' : 'passes'} in ${plural(st.solver.runs, 'run')} by ${st.solver.by.length ? st.solver.by.join(', ') : 'nobody yet'}. The solver never sees the oracle or the grader.</p>
          <div class="row">${bh(html`<button class="btn" data-act="ri-agent">${icon('play')} Run the API agent once (world on)</button>`, 'rv.solve_agent')} ${bh(html`<button class="btn" data-act="ri-eval">${icon('chart')} Evaluate k=3</button>`, 'rv.solve_eval')} <a class="btn" href="${H.task(clone, id)}">Do it yourself (task page)</a></div>
          ${d.runs.length ? tbl(['When', 'Doer', 'World', { t: 'Fair verdict', h: 'fg.verdict' }, 'Run'], d.runs.slice(0, 12).map((r) => [fmtTime(r.at), r.doer, r.world ? 'on' : 'off', r.void ? chip('void', 'muted') : chip(r.verdict || (r.passed ? 'pass' : 'fail'), r.passed ? 'ok' : 'bad'), html`<a class="mono small" href="${H.run(r.run_id)}">${r.run_id}</a>`]), 'compact') : ''}
          ${st.difficulty ? html`<p class="small muted">Difficulty: ${bandChip(st.band)} pass@1 ${st.difficulty.pass1 != null ? Math.round(st.difficulty.pass1 * 100) + '%' : '–'} over ${num(st.difficulty.n)} runs (${st.difficulty.by}) in <a href="${H.evalPage(st.difficulty.eval_id)}">${st.difficulty.eval_id}</a></p>` : ''}`)}
        ${stage(4, 'LLM audit (advice)', 'rv.llm_audit', la ? la.verdict === 'ok' : null, html`${la ? html`<p>${auditChip(la.verdict)} ${la.summary || ''} <span class="small muted">${la.model || ''} · ${fmtTime(la.at)}</span></p>
          ${(la.issues || []).length ? html`<ul>${la.issues.map((i) => html`<li>${chip(i.kind, i.kind === 'broken' || i.kind === 'cheat' ? 'bad' : 'warn')} ${i.text}</li>`)}</ul>` : ''}` : html`<p class="faint">Not run yet.</p>`}
          ${bh(html`<button class="btn" data-act="ri-llm">${icon('spark')} ${la ? 'Run again' : 'Run the LLM audit'}</button>`, 'rv.llm_audit')}`)}
        ${stage(5, 'Auditor (a person decides)', 'rv.audit', audits.length ? audits[audits.length - 1].decision === 'approve' : null, html`
          ${audits.length ? tbl(['When', 'Who', 'Decision', 'Notes'], audits.slice().reverse().map((x) => [fmtTime(x.at), x.by, chip(x.decision, { approve: 'ok', changes: 'warn', reject: 'bad' }[x.decision]), html`<span class="small">${x.notes || ''}</span>`]), 'compact') : html`<p class="faint">No decision yet.</p>`}
          <form id="ri-f" data-submit="ri-decide" class="section-gap">
            <div class="fields">
              <div class="field"><label for="ri-by">Your name ${help('rv.by')}</label><input id="ri-by" name="by" required maxlength="60" value="${me}"></div>
              <fieldset><legend>Decision ${help('rv.decide')}</legend>${['approve', 'changes', 'reject'].map((k) => html`<label class="check"><input type="radio" name="decision" value="${k}" ${k === 'approve' ? 'checked' : ''}> ${k === 'changes' ? 'request changes' : k}</label>`)}</fieldset>
            </div>
            <div class="field"><label for="ri-notes">Notes</label><textarea id="ri-notes" name="notes" rows="3" placeholder="what you checked, what is wrong, what to change"></textarea></div>
            ${bh(html`<button class="btn primary" type="submit">${icon('check')} Record the decision</button>`, 'rv.decide')}
            <div id="ri-out" aria-live="polite"></div>
          </form>`)}
        <section class="card"><div class="card-head">${h2('The grader', 'rv.grader')}</div>
          <ul>${(d.criteria || []).map((c) => html`<li>${c.name} <span class="mono small faint">${c.eval_function_name || ''}</span></li>`)}</ul>
          <details data-k="grader"><summary>grader.py</summary>${codeLines(d.grader_py || '')}</details>
          <p class="small muted">What an approval covers (sha256): ${Object.entries(d.hashes || {}).map(([k, h]) => html`<span class="mono">${k} ${String(h).slice(0, 10)}</span> `)}</p></section>`;
    }
    ctx.actions['ri-agent'] = (btn) => act(btn, null, async () => {
      const r = await api('/api/runs', { body: { clone, task_ids: [id], doer: 'agent', world: true, aim: 'light', time_policy: 'step', controls: false } });
      location.hash = H.run(r.queued[0]);
    });
    ctx.actions['ri-eval'] = (btn) => act(btn, null, async () => {
      const r = await api('/api/evals', { body: { clone, task_ids: [id], k: 3, aims: ['light'], time_policy: 'step' } });
      location.hash = H.evalPage(r.eval);
    });
    ctx.actions['ri-llm'] = (btn) => act(btn, null, async () => {
      await api('/api/review/' + enc(clone) + '/audit-llm', { body: { task_ids: [id] } });
      toast('LLM audit started; refreshing in a few seconds');
      setTimeout(() => { if (ctx.alive) load(); }, 9000);
    });
    ctx.submits['ri-decide'] = (form) => act(form.querySelector('[type=submit]'), $('#ri-out'), async () => {
      const by = form.elements.by.value.trim();
      try { localStorage.setItem('wd-reviewer', by); } catch (e) { /* private mode */ }
      await api('/api/review/' + enc(clone) + '/decide', { body: { task_id: id, decision: form.elements.decision.value, by, notes: form.elements.notes.value } });
      toast('Decision recorded');
      await load();
    });
    await load();
  }

  // ── Datasets ───────────────────────────────────────────────────────────────
  async function pageDatasets(ctx) {
    document.title = 'Datasets · World Driver';
    ctx.render(html`<div id="dl"><p class="loading">Loading…</p></div>`);
    let d = null;
    async function load() {
      d = await api('/api/datasets');
      if (!ctx.alive) return;
      ctx.patch('#dl', view(), JSON.stringify(d));
    }
    function view() {
      const dss = d.datasets || [];
      return html`${pageHead('Datasets', 'page.datasets', '', 'A dataset is a reviewed set of tasks from one or more clones, frozen as immutable versions: a manifest of hashes, review status and difficulty, one canary string, public dev seeds and secret held-out seeds, exported to Harbor.')}
        <section class="card"><div class="card-head">${h2('Datasets', 'page.datasets')}</div>
          ${dss.length ? tbl(['Name', 'Items', { t: 'Latest version', h: 'ds.version' }, 'Kinds', 'Bands'], dss.map((s) => { const v = (s.versions || [])[0]; return [html`<a href="${H4.dataset(s.name)}">${s.title || s.name}</a><div class="sub mono">${s.name}</div>`, num((s.items || []).length),
            v ? html`<a href="${H4.version(s.name, v.version)}">${v.version}</a> <span class="sub">${fmtTime(v.created_at)} · ${num(v.counts.items)} items</span>` : html`<span class="faint">none yet</span>`,
            v ? html`<span class="chips">${Object.entries(v.counts.by_kind || {}).map(([k, n]) => html`${kindChip(k)}${n} `)}</span>` : '', v ? html`<span class="chips">${Object.entries(v.counts.by_band || {}).map(([k, n]) => html`${bandChip(k)}${n} `)}</span>` : '']; }), 'compact') : emptyInline('No dataset yet.')}
        </section>
        <form class="card" data-submit="dl-new" aria-labelledby="dn-h"><div class="card-head">${h2('New dataset', 'ds.new', 'dn-h')}</div>
          <div class="fields">
            <div class="field"><label for="dn-name">Name ${help('ds.name')}</label><input id="dn-name" name="name" required pattern="[a-z0-9][a-z0-9-]{1,40}" placeholder="dynamic-zocdoc-signal"></div>
            <div class="field"><label for="dn-title">Title</label><input id="dn-title" name="title" placeholder="Dynamic Zocdoc + Signal"></div>
            <div class="field"><label for="dn-min">Items need ${help('ds.min_status')}</label><select id="dn-min" name="min_status"><option value="awaiting-audit">gate + independent solve (awaiting audit or approved)</option><option value="gated">a validated oracle (hard tasks no agent solved stay in, flagged)</option><option value="approved">a person's approval</option></select></div>
          </div>
          <div class="field"><label for="dn-desc">Description</label><textarea id="dn-desc" name="description" rows="2"></textarea></div>
          ${bh(html`<button class="btn primary" type="submit">${icon('layers')} Create</button>`, 'ds.new')}
          <div id="dn-out" aria-live="polite"></div>
        </form>`;
    }
    ctx.submits['dl-new'] = (form) => act(form.querySelector('[type=submit]'), $('#dn-out'), async () => {
      const r = await api('/api/datasets', { body: { name: form.elements.name.value, title: form.elements.title.value, description: form.elements.description.value, min_status: form.elements.min_status.value } });
      location.hash = H4.dataset(r.name);
    });
    await load();
  }

  async function pageDataset(ctx, name) {
    ctx.render(html`<div id="ds"><p class="loading">Loading…</p></div>`);
    let d = null, check = null;
    const ui = { clone: '', filter: 'awaiting-audit' };
    const poll = ctx.poll(load, 3000);
    async function load() {
      d = await api('/api/datasets/' + enc(name));
      if (!ctx.alive) return;
      document.title = `Dataset ${d.title || name} · World Driver`;
      ctx.patch('#ds', view(), JSON.stringify([d, check, ui]));
      poll.set(!!(d.op && d.op.status === 'running'));
    }
    function view() {
      const vs = d.versions || [];
      const busy = d.op && d.op.status === 'running';
      const latest = vs[0];
      const clones = Array.from(new Set((d.item_rows || []).map((r) => r.clone)));
      return html`<div class="crumbs"><a href="${H4.datasets()}">Datasets</a> / <span class="mono">${name}</span></div>
        ${pageHead(d.title || name, 'page.dataset', '', d.description)}
        <div class="tiles">
          ${tile('Items', num((d.item_rows || []).length), 'in the working set', { icon: 'list', help: 'ds.items' })}
          ${tile('Versions', num(vs.length), latest ? 'latest ' + latest.version : 'none yet', { icon: 'layers', help: 'ds.version' })}
          ${tile('Dev seeds', html`<span class="mono small">${((d.seeds || {}).dev || []).join(', ')}</span>`, 'public', { icon: 'world', help: 'ds.dev' })}
          ${tile('Held-out seeds', num((d.seeds || {}).heldout), 'secret, committed by hash', { icon: 'shield', help: 'ds.heldout' })}
        </div>
        <p class="small muted">Canary ${help('ds.canary')} <span class="mono">${d.canary}</span> · items need ${help('ds.min_status')} ${{ gated: 'a validated oracle (any later review stage but rejected or changes requested)', 'awaiting-audit': 'a validated oracle and an independent solve', approved: 'a person\'s approval' }[d.min_status] || d.min_status}</p>
        ${opBox(d.op)}
        <section class="card" aria-labelledby="dv-h"><div class="card-head">${h2('Versions', 'ds.version', 'dv-h')}</div>
          <form id="db" data-submit="ds-build" class="row">
            <div class="field inline"><label for="db-v">Version ${help('ds.semver')}</label><input id="db-v" name="version" placeholder="auto" size="8" pattern="\\d+\\.\\d+\\.\\d+"></div>
            <div class="field inline grow"><label for="db-n">Notes</label><input id="db-n" name="notes" placeholder="what changed"></div>
            ${bh(html`<button class="btn primary" type="submit" ${busy ? 'disabled' : ''}>${icon('layers')} Build a new version</button>`, 'ds.build')}
          </form>
          ${vs.length ? tbl(['Version', 'Created', 'Items', { t: 'Changes', h: 'ds.semver' }, { t: 'Harbor export', h: 'ds.export' }, ''],
            vs.map((v) => [html`<a href="${H4.version(name, v.version)}">${v.version}</a>`, fmtTime(v.created_at), html`${num(v.counts.items)} <span class="sub">${num(v.counts.excluded)} left out</span>`,
              html`<span class="small">+${num(v.changes.added || 0)} −${num(v.changes.removed || 0)} ~${num(v.changes.changed || 0)}</span>`,
              html`${['dev', 'heldout'].map((s) => (v.exports || {})[s] ? html`<div class="small">${s}: ${num(v.exports[s].tasks)} tasks${v.exports[s].problems ? html` <span class="bad">${v.exports[s].problems} problems</span>` : ''}</div>` : '')}`,
              html`<span class="row nowrap"><button class="btn small" data-act="ds-export" data-v="${v.version}" data-split="dev" ${busy ? 'disabled' : ''}>Export dev</button><button class="btn small" data-act="ds-export" data-v="${v.version}" data-split="heldout" ${busy ? 'disabled' : ''}>Export held-out</button>
                ${(v.exports || {}).dev ? html`<button class="btn small" data-act="ds-run" data-v="${v.version}" data-agent="oracle" ${busy || !d.harbor ? 'disabled' : ''}>Harbor: oracle</button><button class="btn small" data-act="ds-run" data-v="${v.version}" data-agent="nop" ${busy || !d.harbor ? 'disabled' : ''}>Harbor: nop</button>` : ''}
                <button class="btn small" data-act="ds-check" data-v="${v.version}">Check</button></span>`]), 'compact') : emptyInline('No version yet: build one.')}
          ${check ? html`<div class="card callout ${check.ok ? '' : 'bad'}"><strong>${check.version}: ${check.ok ? 'matches its manifest' : 'differs from its manifest'}</strong>
            ${check.drift.length ? html`<div class="small">changed or missing: ${check.drift.map((x) => html`<span class="mono">${x.task_id.slice(0, 8)}</span> (${x.why}${x.files ? ': ' + x.files.join(', ') : ''}) `)}</div>` : ''}
            ${check.world_changed.length ? html`<div class="small">world.yaml changed since: ${check.world_changed.join(', ')}</div>` : ''}
            ${(check.images_changed || []).length ? html`<div class="small">images rebuilt since (re-run the gate under Harbor before trusting old results): ${check.images_changed.join('; ')}</div>` : ''}
            ${Object.entries(check.canary_missing || {}).map(([s, m]) => Object.keys(m).length ? html`<div class="small bad">${s}: canary missing in ${Object.keys(m).join(', ')}</div>` : html`<div class="small">${s} export: canary in every file</div>`)}</div>` : ''}
        </section>
        <section class="card" aria-labelledby="di-h"><div class="card-head">${h2('Items', 'ds.items', 'di-h')}</div>
          <form data-submit="ds-add" class="row">
            <div class="field inline"><label for="da-c">Add from</label><select id="da-c" name="clone">${(d.clones || []).concat(clones).filter((x, i, a) => a.indexOf(x) === i).map((n) => html`<option value="${n}">${n}</option>`)}</select></div>
            <div class="field inline"><label for="da-f">tasks that are ${help('ds.add')}</label><select id="da-f" name="filter"><option value="awaiting-audit">gated and solved (awaiting audit or approved)</option><option value="approved">approved</option><option value="validated">gated (oracle validated)</option></select></div>
            ${bh(html`<button class="btn" type="submit">Add</button>`, 'ds.add')}
          </form>
          ${(d.item_rows || []).length ? tbl([{ t: 'Task', h: 'col.task' }, 'Clone', { t: 'Kind', h: 'va.kind' }, { t: 'Review', h: 'rv.status' }, { t: 'Band', h: 'rv.band' }, ''],
            d.item_rows.map((r) => [html`<a href="${H4.item(r.clone, r.task_id)}">${trunc(r.title || r.task_id, 70)}</a><div class="sub mono">${r.task_id.slice(0, 8)}</div>`, r.clone, kindChip(r.kind), reviewChip(r.status), bandChip(r.band),
              html`<button class="btn small" data-act="ds-rm" data-c="${r.clone}" data-id="${r.task_id}">Remove</button>`]), 'compact') : emptyInline('No items: add tasks from a clone.')}
        </section>`;
    }
    ctx.submits['ds-build'] = (form) => act(form.querySelector('[type=submit]'), null, async () => {
      await api('/api/datasets/' + enc(name) + '/build', { body: { version: form.elements.version.value || null, notes: form.elements.notes.value } });
      toast('Building the version');
      await load();
    });
    ctx.submits['ds-add'] = (form) => act(form.querySelector('[type=submit]'), null, async () => {
      const r = await api('/api/datasets/' + enc(name) + '/items', { body: { add_all: [{ clone: form.elements.clone.value, filter: form.elements.filter.value }] } });
      toast(`${num(r.items)} items now`);
      await load();
    });
    ctx.actions['ds-rm'] = (btn) => act(btn, null, async () => {
      await api('/api/datasets/' + enc(name) + '/items', { body: { remove: [{ clone: btn.dataset.c, task_id: btn.dataset.id }] } });
      await load();
    });
    ctx.actions['ds-export'] = (btn) => act(btn, null, async () => {
      await api('/api/datasets/' + enc(name) + '/export', { body: { version: btn.dataset.v, split: btn.dataset.split } });
      toast(`Exporting ${btn.dataset.split}`);
      await load();
    });
    ctx.actions['ds-run'] = (btn) => act(btn, null, async () => {
      await api('/api/datasets/' + enc(name) + '/run', { body: { version: btn.dataset.v, split: 'dev', agent: btn.dataset.agent, concurrency: 3 } });
      toast(`harbor run -a ${btn.dataset.agent} started (results on the Harbor page)`);
      await load();
    });
    ctx.actions['ds-check'] = (btn) => act(btn, null, async () => {
      check = await api('/api/datasets/' + enc(name) + '/check', { body: { version: btn.dataset.v } });
      ctx.patch('#ds', view());
    });
    await load();
  }

  async function pageDatasetVersion(ctx, name, version) {
    const m = await api('/api/datasets/' + enc(name) + '/versions/' + enc(version));
    if (!ctx.alive) return;
    document.title = `${name}@${version} · World Driver`;
    const c = m.counts || {};
    ctx.render(html`<div class="crumbs"><a href="${H4.datasets()}">Datasets</a> / <a href="${H4.dataset(name)}">${name}</a> / <span class="mono">${version}</span></div>
      ${pageHead(`${m.title || name} ${version}`, 'page.version', '', m.notes || m.description)}
      <div class="tiles">
        ${tile('Items', num(c.items), `${num(c.excluded)} left out`, { icon: 'list', help: 'ds.items' })}
        ${tile('Kinds', html`<span class="chips">${Object.entries(c.by_kind || {}).map(([k, n]) => html`${kindChip(k)}${n} `)}</span>`, '', { icon: 'bolt', help: 'va.kind' })}
        ${tile('Clones', html`<span class="small">${Object.entries(c.by_clone || {}).map(([k, n]) => `${k} ${n}`).join(' · ')}</span>`, '', { icon: 'clones' })}
        ${tile('Bands', html`<span class="chips">${Object.entries(c.by_band || {}).map(([k, n]) => html`${bandChip(k)}${n} `)}</span>`, '', { icon: 'chart', help: 'rv.band' })}
      </div>
      <section class="card"><div class="card-head">${h2('Version facts', 'ds.manifest')}</div>
        <ul class="small">
          <li>Created ${fmtTime(m.created_at)}${m.previous ? html`, after <a href="${H4.version(name, m.previous)}">${m.previous}</a>: +${(m.changes.added || []).length} added, −${(m.changes.removed || []).length} removed, ~${(m.changes.changed || []).length} changed` : ' (first version)'}</li>
          <li>Canary ${help('ds.canary')}: <span class="mono">${m.canary_string}</span></li>
          <li>Dev seeds ${help('ds.dev')}: <span class="mono">${(m.seeds.dev || []).join(', ')}</span>; held-out ${help('ds.heldout')}: ${num(m.seeds.heldout.n)} seeds, commitment <span class="mono">${m.seeds.heldout.commitment}</span></li>
          <li>Settings: time policy ${m.settings.policy}, aim ${(m.settings.aims || []).join(', ')}, busy ${m.settings.busy}, items need ${m.settings.min_status}</li>
          <li>World sha256: ${Object.entries(m.worlds || {}).map(([k, v]) => html`<span class="mono">${k} ${String(v).slice(0, 12)}</span> `)}</li>
          <li>Images: ${Object.entries(m.images || {}).map(([k, v]) => html`<span class="mono small">${k}: ${Object.values(v || {}).join(', ') || 'not built'}</span> `)}</li>
        </ul></section>
      <section class="card"><div class="card-head">${h2('Items', 'ds.items')}</div>
        ${tbl([{ t: 'Task', h: 'col.task' }, 'Clone', { t: 'Kind', h: 'va.kind' }, { t: 'Review', h: 'rv.status' }, { t: 'Band', h: 'rv.band' }, { t: 'Gate', h: 'or.gate' }, 'Dev seed', 'sha256 (instruction · grader · oracle)'],
          (m.items || []).map((i) => [html`<a href="${H4.item(i.clone, i.task_id)}">${trunc(i.title || i.task_id, 64)}</a><div class="sub">${trunc(eventText(i), 100)}</div>`, i.clone, kindChip(i.kind), reviewChip(i.review.status),
            bandChip(i.difficulty.band), i.oracle_gate.passed ? chip(`${i.oracle_gate.dynamic_pass}/${i.oracle_gate.dynamic_runs}`, 'ok') : chip('–', 'muted'), html`<span class="mono">${i.seeds.dev}</span>`,
            html`<span class="mono small">${String(i.sha256['task.json'] || '').slice(0, 8)} · ${String(i.sha256['grader.py'] || '').slice(0, 8)} · ${String(i.sha256['oracle.py'] || '').slice(0, 8)}</span>`]), 'compact')}
      </section>
      ${(m.excluded || []).length ? html`<section class="card"><div class="card-head">${h2('Left out', 'ds.excluded')}</div>${tbl(['Task', 'Clone', 'Why'], m.excluded.map((x) => [html`<a href="${H4.item(x.clone, x.task_id)}">${trunc(x.title || x.task_id, 64)}</a>`, x.clone, html`<span class="small">${x.why}</span>`]), 'compact')}</section>` : ''}`);
  }

  // ═══ Harbor: export and run (phase 3) ═══════════════════════════════════════
  async function pageHarbor(ctx) {
    document.title = 'Harbor · World Driver';
    const ui = pageHarbor.ui || (pageHarbor.ui = { clone: '', sel: null });
    if (ctx.params.get('clone')) ui.clone = ctx.params.get('clone');
    ctx.render(html`<div id="hb"><p class="loading">Loading…</p></div>`);
    let d = null;
    const poll = ctx.poll(load, 2500);
    async function load() {
      d = await api('/api/harbor' + (ui.clone ? '?clone=' + enc(ui.clone) : ''));
      if (!ctx.alive) return;
      ui.clone = d.clone || '';
      if (!ui.sel) ui.sel = new Set((d.validated || []).map((r) => r.task_id));
      ctx.patch('#hb', view(), JSON.stringify([d, [...ui.sel]]));
      poll.set(!!(d.op && d.op.status === 'running'));
    }
    const imgCell = (im) => (im && im.tag ? html`${chip(im.present ? 'built' : 'missing', im.present ? 'ok' : 'bad')} <span class="mono small">${im.tag}</span>` : chip('not built', 'muted'));
    function view() {
      if (!d.clone) return html`${pageHead('Harbor', 'page.harbor')}${empty('No clone has tasks yet.')}`;
      const op = d.op;
      const running = op && op.status === 'running';
      const ready = d.installed && d.docker && d.images.app && d.images.app.present && d.images.world && d.images.world.present;
      const val = d.validated || [];
      const lastJob = (d.jobs || [])[0];
      return html`${pageHead('Harbor', 'page.harbor', html`<div class="field inline"><label for="hb-clone">Clone ${help('col.clone')}</label><select id="hb-clone" data-change="hb-clone">${(d.clones || []).map((n) => html`<option value="${n}" ${n === d.clone ? 'selected' : ''}>${n}</option>`)}</select></div> <a class="btn" href="${H2.oracles(d.clone)}">${icon('shield')} Oracles</a>`,
        'Package each task as a Harbor task (the Terminal-Bench harness) with the world inside it as a sidecar, then run it with Harbor: its oracle agent must score 1, its nop agent 0, and any agent Harbor knows (Claude Code, Codex, OpenHands...) can be evaluated on the dynamic task.')}
        <div class="tiles">
          ${tile('Harbor', d.installed ? 'installed' : 'missing', d.installed ? '.venv-harbor' : 'uv pip install harbor into .venv-harbor', { icon: 'layers', tone: d.installed ? 'ok' : 'bad', help: 'hb.harbor' })}
          ${tile('Docker', d.docker ? 'running' : 'not running', d.docker ? 'local sandboxes' : 'start Docker Desktop', { icon: 'clones', tone: d.docker ? 'ok' : 'bad', help: 'hb.docker' })}
          ${tile('Exported tasks', num((d.exports || []).length), `${num(val.length)} tasks have a validated oracle`, { icon: 'list', help: 'hb.exports' })}
          ${tile('Last job', lastJob ? (lastJob.mean_reward == null ? '–' : rew(lastJob.mean_reward)) : '–', lastJob ? `${lastJob.job.split('-').slice(-1)[0]} · ${plural(lastJob.n, 'trial')} · ${num(lastJob.errors)} errors` : 'none yet', { icon: 'chart', help: 'hb.reward' })}
        </div>
        ${op ? html`<section class="card" aria-labelledby="hop-h"><div class="card-head">${h2(`Operation: ${op.op}`, 'hb.op', 'hop-h')}<span class="grow"></span>${chip(op.status)} <span class="small muted">${fmtTime(op.started)}</span></div>
          <div class="scroll" data-sk="hb-log" data-follow="1" tabindex="0"><pre class="code small">${(op.log || []).join('\n') || '(no output yet)'}</pre></div>
          ${op.error ? errBox({ message: op.error, traceback: op.traceback }) : ''}
          ${op.op === 'run' && op.result ? harborTrials(op.result) : ''}</section>` : ''}
        <section class="card" aria-labelledby="hb1-h"><div class="card-head">${h2('1. Build the images', 'hb.build', 'hb1-h')}<span class="grow"></span>${bh(html`<button class="btn ${ready ? '' : 'primary'}" data-act="hb" data-what="build" ${running || !d.docker ? 'disabled' : ''}>${icon('clones')} Build images</button>`, 'hb.build')}</div>
          <dl class="kv small"><dt>App ${help('hb.app')}</dt><dd>${imgCell(d.images.app)}</dd><dt>World sidecar ${help('hb.sidecar')}</dt><dd>${imgCell(d.images.world)}</dd></dl></section>
        <form class="card" id="hbx" data-submit="hb-export" aria-labelledby="hb2-h"><div class="card-head">${h2('2. Export tasks', 'hb.export', 'hb2-h')}<span class="grow"></span><span class="small muted mono">${d.dataset_dir}</span></div>
          ${val.length ? html`<div class="scroll short" tabindex="0"><div class="tw"><table class="t compact"><thead><tr><th class="check"><input type="checkbox" data-change="hb-allbox" ${val.every((r) => ui.sel.has(r.task_id)) ? 'checked' : ''} aria-label="Select all"></th><th>Task${help('col.task')}</th><th>Gate${help('or.gate')}</th></tr></thead><tbody>
            ${val.map((r) => html`<tr><td class="check"><input type="checkbox" data-change="hb-sel" value="${r.task_id}" ${ui.sel.has(r.task_id) ? 'checked' : ''} aria-label="Select ${r.feature}"></td><td><a href="${H2.oracle(d.clone, r.task_id)}">${r.feature}</a></td><td>${gateCell(r.gate)}</td></tr>`)}</tbody></table></div></div>`
            : emptyInline('No task has a validated oracle yet: write them on the Oracles page first.')}
          <div class="fields section-gap">
            <div class="field"><label for="hbx-seed">World seed ${help('idea.seed')}</label><input id="hbx-seed" name="seed" type="number" value="1000"></div>
            <div class="field"><label for="hbx-aim">Aim ${help('rp.aim')}</label><select id="hbx-aim" name="aim">${['none', 'light', 'heavy', 'all'].map((a) => html`<option value="${a}" ${a === 'light' ? 'selected' : ''}>${a}</option>`)}</select></div>
            <div class="field"><label for="hbx-busy">Busy ${help('idea.busy')}</label><input id="hbx-busy" name="busy" type="number" min="0.1" step="any" value="6"></div>
            <div class="field"><label for="hbx-pol">Time policy ${help('tp.policy')}</label><select id="hbx-pol" name="policy">${['step', 'paused', 'wall'].map((k) => html`<option value="${k}">${k}</option>`)}</select></div>
            <label class="check"><input type="checkbox" name="lint" checked> harbor lint each task ${help('hb.lint')}</label>
          </div>
          <div class="row section-gap">${bh(html`<button class="btn ${ready ? 'primary' : ''}" type="submit" ${running || !ready || !ui.sel.size ? 'disabled' : ''}>${icon('layers')} Export ${plural(ui.sel.size, 'task')}</button>`, 'hb.export')}${!ready ? html`<span class="hint">Build the images first.</span>` : ''}</div>
          <div id="hbx-out" aria-live="polite"></div></form>
        <form class="card" id="hbr" data-submit="hb-run" aria-labelledby="hb3-h"><div class="card-head">${h2('3. Run with Harbor', 'hb.run', 'hb3-h')}</div>
          <div class="fields">
            <div class="field"><label for="hbr-agent">Agent ${help('hb.agent')}</label><input id="hbr-agent" name="agent" list="hbr-agents" value="oracle"><datalist id="hbr-agents">${['oracle', 'nop', 'claude-code', 'codex', 'openhands', 'terminus-2'].map((a) => html`<option value="${a}">`)}</datalist></div>
            <div class="field"><label for="hbr-model">Model ${help('hb.model')}</label><input id="hbr-model" name="model" placeholder="the agent's default"></div>
            <div class="field"><label for="hbr-k">Attempts (k) ${help('ev.k')}</label><input id="hbr-k" name="k" type="number" min="1" max="10" value="1"></div>
            <div class="field"><label for="hbr-n">Concurrent trials ${help('hb.concurrency')}</label><input id="hbr-n" name="concurrency" type="number" min="1" max="8" value="3"></div>
          </div>
          <p class="hint">Runs every exported task of this clone on local Docker: app + world sidecar + the agent's container per trial. The nop agent doing nothing in a dynamic task is the world-only control; it must score 0.</p>
          <div class="row section-gap">${bh(html`<button class="btn primary" type="submit" ${running || !d.installed || !d.docker || !(d.exports || []).length ? 'disabled' : ''}>${icon('play')} Run Harbor</button>`, 'hb.run')}
            ${bh(html`<button class="btn" type="button" data-act="hb" data-what="lint" ${running || !(d.exports || []).length ? 'disabled' : ''}>harbor lint all</button>`, 'hb.lint')}</div>
          <div id="hbr-out" aria-live="polite"></div></form>
        <section class="card" aria-labelledby="hb4-h"><div class="card-head">${h2('Exported tasks', 'hb.exports', 'hb4-h')}</div>
          ${(d.exports || []).length ? tbl(['Folder', { t: 'Task', h: 'col.task' }, { t: 'Aim', h: 'rp.aim' }, { t: 'Seed', h: 'idea.seed' }, { t: 'Time', h: 'tp.policy' }, { t: 'Solution', h: 'hb.solution' }],
            d.exports.map((x) => [html`<span class="mono small">${x.folder}</span>`, html`<a href="${H2.oracle(d.clone, x.task_id)}" class="mono small">${(x.task_id || '').slice(0, 8)}</a>`, x.aim, x.seed, x.time_policy, x.has_solution ? chip('oracle', 'ok') : chip('none', 'muted')]), 'compact') : emptyInline('Nothing exported yet.')}</section>
        <section class="card" aria-labelledby="hb5-h"><div class="card-head">${h2('Harbor jobs', 'hb.jobs', 'hb5-h')}</div>
          ${(d.jobs || []).length ? (d.jobs || []).map((j, i) => html`<details data-k="hj-${j.job}" ${i === 0 ? 'open' : ''}><summary><span class="mono">${j.job}</span> · ${plural(j.n, 'trial')} · mean reward ${j.mean_reward == null ? '–' : rew(j.mean_reward)} ${j.errors ? chip(`${j.errors} errors`, 'bad') : ''}</summary>${harborTrials(j)}</details>`) : emptyInline('No Harbor job yet.')}</section>`;
    }
    ctx.changes['hb-clone'] = (el) => { ui.clone = el.value; ui.sel = null; location.hash = H2.harbor(el.value); };
    ctx.changes['hb-sel'] = (el) => { if (el.checked) ui.sel.add(el.value); else ui.sel.delete(el.value); ctx.patch('#hb', view()); };
    ctx.changes['hb-allbox'] = (el) => { (d.validated || []).forEach((r) => (el.checked ? ui.sel.add(r.task_id) : ui.sel.delete(r.task_id))); ctx.patch('#hb', view()); };
    ctx.actions.hb = (btn) => act(btn, null, async () => { await api('/api/harbor/' + enc(d.clone) + '/' + btn.dataset.what, { body: {} }); toast(`Started: ${btn.dataset.what}`); await load(); });
    ctx.submits['hb-export'] = (form) => act(form.querySelector('[type=submit]'), $('#hbx-out'), async () => {
      await api('/api/harbor/' + enc(d.clone) + '/export', { body: { task_ids: [...ui.sel], seed: Number(form.elements.seed.value) || 1000, aim: form.elements.aim.value,
        busy: Number(form.elements.busy.value) || 6, policy: form.elements.policy.value, lint: form.elements.lint.checked } });
      toast('Export started'); await load();
    });
    ctx.submits['hb-run'] = (form) => act(form.querySelector('[type=submit]'), $('#hbr-out'), async () => {
      await api('/api/harbor/' + enc(d.clone) + '/run', { body: { agent: form.elements.agent.value || 'oracle', model: form.elements.model.value || null,
        k: Number(form.elements.k.value) || 1, concurrency: Number(form.elements.concurrency.value) || 3 } });
      toast('Harbor run started'); await load();
    });
    await load();
  }
  function harborTrials(j) {
    const ts = j.trials || [];
    if (!ts.length) return emptyInline(j.returncode ? 'No trial finished; see the operation log.' : 'No trials yet.');
    return tbl([{ t: 'Task', h: 'col.task' }, { t: 'Agent', h: 'hb.agent' }, { t: 'Reward', h: 'hb.reward' }, { t: 'Raw', h: 'rw.reward' }, { t: 'Neutral', h: 'rw.neutral' }, { t: 'Void', h: 'rw.void' }, { t: 'Met world', h: 'rw.met_world' }, { t: 'Verdict', h: 'fg.verdict' }, 'Error', { t: 'Evidence', h: 'hb.evidence' }],
      ts.map((t) => { const r = t.rewards || {}; return [html`<a class="mono small" href="${H.trial(j.job, t.trial)}">${trunc(String(t.task || '').replace(/^scaler-worlds\//, ''), 48)}</a>`, t.agent || '', html`<strong>${rew(r.reward)}</strong>`, rew(r.raw), rew(r.neutral), r.void ? chip('void', 'muted') : html`<span class="faint">no</span>`, r.met_world ? chip('yes', 'info') : html`<span class="faint">no</span>`,
        t.verdict ? chip(t.verdict, t.verdict.startsWith('pass') ? 'ok' : t.verdict.startsWith('void') ? 'muted' : 'bad', t.why) : html`<span class="faint">–</span>`, t.error ? html`<span class="small bad">${trunc(t.exception ? t.exception + ': ' + t.error : t.error, 140)}</span>` : '',
        html`<a class="btn small" href="${H.trial(j.job, t.trial)}">Open</a>`]; }), 'compact');
  }

  async function pageGuide(ctx) {
    document.title = 'Guide · World Driver';
    let q = ctx.params.get('q') || '';
    const areas = [];
    Object.values(HELP).forEach((h) => { if (!areas.includes(h[2])) areas.push(h[2]); });
    ctx.render(html`${pageHead('Guide and glossary', 'page.guide', '', 'How the World Driver works, step by step, and every term in this dashboard. The (?) buttons across the dashboard show these same texts.')}
      <section class="card">${h2('How it works', 'idea.world')}
        <div class="flow">
          <div><strong>Make an app dynamic</strong><span>Register a clone repo and start a sandbox copy. The repo is never changed.</span></div>
          <div><strong>Discover and check the world</strong><span>Init finds the people, processes and clock in the app's data; Check proves each process changes the app.</span></div>
          <div><strong>Watch it live</strong><span>Start a world: other people and time change the data. Pages opened through the live proxy update in place.</span></div>
          <div><strong>Get tasks</strong><span>Sync grader tasks from the atomic-feature-tasks branch, or upload a FEATURES.md and generate them.</span></div>
          <div><strong>Run a task</strong><span>Grade before, run the world and the agent (or you), grade after, compare with the world off, run the controls, explain, undo.</span></div>
          <div><strong>Evaluate</strong><span>Run tasks k times over seeds and aim levels: pass@1 ± SE, pass@k, pass^k, world effect, broken tasks.</span></div>
          <div><strong>Improve the tasks</strong><span>Failed runs suggest FEATURES.md changes so tasks generated from it stay fair in a moving world.</span></div>
        </div>
      </section>
      <section class="card">${h2('Industry-standard checks (phase 1)', 'page.evals')}
        <ul>
          <li><strong>Negative controls</strong>: a task must not pass when nobody acts (nop) or when only the world acts (world-only). Harbor requires its "nop" agent to score 0.</li>
          <li><strong>Repeated runs</strong>: one run can pass by luck. Evaluations run each task k times and report pass@1 with its standard error, pass@k (capability) and pass^k (reliability, τ-bench).</li>
          <li><strong>Labelled rewards</strong>: each run writes reward.json in Harbor's format: the grader's reward plus sub-scores (static goal, adapted, controls) and a gated reward.</li>
          <li><strong>Paired seeds</strong>: trial i of every task uses the same seed, so tasks meet the same worlds.</li>
        </ul>
        </section>
      <section class="card">${h2('Fair grading in a moving world (phase 2)', 'fg.card')}
        <ul>
          <li><strong>Neutral grade</strong>: the world's changes are undone in the sandbox (except rows the agent built on) and the grader runs again, so the world never earns or costs the agent credit.</li>
          <li><strong>Void runs</strong>: when the world used up every option (no slot left), the run is left out of fair pass rates instead of blaming the agent.</li>
          <li><strong>Collateral</strong>: the agent's changes outside the expected tables (AppWorld's C_expect / C_allow).</li>
          <li><strong>Causality and timing</strong>: whether the world changed the task's rows before the agent acted, so a pass means it adapted.</li>
          <li><strong>Time policies</strong>: wall, paused (the world waits while the model thinks) and step (fixed seconds per action: the same seed and actions give the same world log).</li>
        </ul>
        <p class="small muted">The full research and the roadmap (fair grading in a moving world, time policies, oracles and Harbor export) are in docs/research/INDUSTRY_STANDARD_TASKS.md.</p>
      </section>
      <section class="card">${h2('Reference solutions and Harbor (phase 3)', 'page.oracles')}
        <ul>
          <li><strong>Reactive oracles</strong>: every task gets a small program that does it through the app's API and reacts to what the world changed. The LLM drafts it from the task, its grader, the API and a passing agent run; it is repaired from the evidence until it passes. <a href="#/oracles">Oracles</a></li>
          <li><strong>Validation gate</strong>: world off 1.0; world on, a fair pass at every aim × seed (void allowed); the nop and world-only controls below 1.</li>
          <li><strong>Harbor export</strong>: each task becomes a Harbor task with three containers: the app (the clone's backend), the world sidecar (simulated people and time; the agent's only way to the app) and the agent. Its verifier grades fairly and writes reward.json. <a href="#/harbor">Harbor export</a></li>
          <li><strong>Dynamic task authoring (phase 4)</strong>: validated tasks get <em>variants</em>. A reactive variant carries one concrete task event (the slot the agent just looked at is taken; a friend messages the name to use) drawn from a menu of events this app's world can really produce; a noise variant fails a share of the agent's calls and runs a busier world. Each variant gets its own oracle, and the gate also checks that a blind replay of the base solution fails it. <a href="#/variants">Variants</a></li>
          <li><strong>Review</strong>: every task moves through author → gate → independent solver (the API agent or you) → LLM audit (advice) → a person's decision. Bands come from evaluations. <a href="#/review">Review</a></li>
          <li><strong>Datasets</strong>: reviewed tasks from several clones, frozen as immutable versions with hashes, one canary string, public dev seeds and secret held-out seeds, exported to Harbor. <a href="#/datasets">Datasets</a></li>
          <li><strong>Under Harbor</strong>: the oracle agent must score 1 and the nop agent 0 on every task. Then any agent Harbor knows (Claude Code, Codex, OpenHands...) can be run on the dynamic tasks.</li>
        </ul>
      </section>
      <section class="card"><div class="card-head">${h2(`Glossary (${Object.keys(HELP).length} entries)`, 'page.guide')}<span class="grow"></span>
        <div class="field"><label for="g-q">Search</label><input id="g-q" type="search" value="${q}" data-input="g-q" placeholder="e.g. pass^k, aim, nop"></div></div>
        <div id="g-list"></div></section>`);
    function draw() {
      const qq = q.trim().toLowerCase();
      const items = Object.entries(HELP).filter(([k, h]) => !qq || `${h[0]} ${h[1]} ${h[2]}`.toLowerCase().includes(qq));
      const seen = new Set();
      const uniq = items.filter(([, h]) => { const key = h[0] + '|' + h[1]; if (seen.has(key)) return false; seen.add(key); return true; });
      patch('#g-list', uniq.length ? html`${areas.map((ar) => { const list = uniq.filter(([, h]) => h[2] === ar); return list.length ? html`${h3(ar)}<div class="gloss">${list.map(([, h]) => html`<div class="g"><div class="area">${ar}</div><h3>${h[0]}</h3><p>${h[1]}</p></div>`)}</div>` : ''; })}` : emptyInline('Nothing matches.'));
    }
    ctx.inputs['g-q'] = (el) => { q = el.value; draw(); };
    draw();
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
