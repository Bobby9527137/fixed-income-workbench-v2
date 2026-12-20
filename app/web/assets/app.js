/* 固收工作台 V2.1 — 原生 13 工具 · 单页前端（离线、无依赖） */
(() => {
  'use strict';

  // ---------------------------------------------------------------- helpers
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || '');
  const modKey = isMac ? '⌘' : 'Ctrl';
  const deep = (v) => JSON.parse(JSON.stringify(v ?? null));

  function fmtBytes(n) {
    n = Number(n) || 0;
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
    return (n / 1024 / 1024).toFixed(1) + ' MB';
  }
  function relTime(iso) {
    if (!iso) return '';
    const t = new Date(iso); const d = Date.now() - t.getTime();
    if (isNaN(t)) return '';
    if (d < 60e3) return '刚刚';
    if (d < 3600e3) return Math.round(d / 60e3) + ' 分钟前';
    if (d < 86400e3) return Math.round(d / 3600e3) + ' 小时前';
    return `${t.getMonth() + 1}月${t.getDate()}日 ${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`;
  }
  function fmtDateTime(iso) {
    if (!iso) return '';
    const t = new Date(iso); if (isNaN(t)) return '';
    return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}-${String(t.getDate()).padStart(2, '0')} ${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`;
  }
  function greeting() {
    const h = new Date().getHours();
    if (h < 6) return '夜深了';
    if (h < 12) return '上午好';
    if (h < 14) return '中午好';
    if (h < 18) return '下午好';
    return '晚上好';
  }
  function todayText() {
    const t = new Date();
    const wd = ['日', '一', '二', '三', '四', '五', '六'][t.getDay()];
    return `${t.getFullYear()}年${t.getMonth() + 1}月${t.getDate()}日 · 星期${wd}`;
  }
  function uid() { return Math.random().toString(36).slice(2, 10); }

  // ---------------------------------------------------------------- icons
  const ICONS = {
    home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M9.5 21v-6h5v6"/>',
    grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    layers: '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 13 9 5 9-5"/><path d="m3 18 9 5 9-5"/>',
    database: '<ellipse cx="12" cy="5.5" rx="8" ry="3"/><path d="M4 5.5v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6"/><path d="M4 11.5v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.35-4.35"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/>',
    moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z"/>',
    refresh: '<path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/>',
    arrowUpRight: '<path d="M7 17 17 7"/><path d="M8 7h9v9"/>',
    chevronRight: '<path d="m9 6 6 6-6 6"/>',
    chevronLeft: '<path d="m15 6-6 6 6 6"/>',
    external: '<path d="M14 4h6v6"/><path d="M20 4 10 14"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
    inbox: '<path d="M4 13h4l2 3h4l2-3h4"/><path d="M5.5 5h13L21 13v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-5Z"/>',
    trash: '<path d="M4 7h16"/><path d="M9 7V5h6v2"/><path d="M6 7l1 13h10l1-13"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a1 1 0 0 1 1-1h10"/>',
    x: '<path d="m6 6 12 12M18 6 6 18"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5h.01"/>',
    table: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M9 4v16"/>',
    fileCheck: '<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8Z"/><path d="M14 3v5h5"/><path d="m9 15 2 2 4-4"/>',
    message: '<path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8Z"/>',
    coins: '<circle cx="9" cy="9" r="6"/><path d="M15 7.5a6 6 0 1 1-7.5 7.5"/>',
    list: '<path d="M8 6h13M8 12h13M8 18h13"/><path d="M3.5 6h.01M3.5 12h.01M3.5 18h.01"/>',
    barChart: '<path d="M4 20h16"/><rect x="6" y="11" width="3" height="6" rx="1"/><rect x="11" y="7" width="3" height="10" rx="1"/><rect x="16" y="13" width="3" height="4" rx="1"/>',
    calculator: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8"/><path d="M8 11h.01M12 11h.01M16 11h.01M8 15h.01M12 15h.01M16 15h.01M8 18h8"/>',
    trending: '<path d="m3 17 6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
    repeat: '<path d="m17 2 4 4-4 4"/><path d="M3 11V9a4 4 0 0 1 4-4h14"/><path d="m7 22-4-4 4-4"/><path d="M21 13v2a4 4 0 0 1-4 4H3"/>',
    calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    shield: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6Z"/><path d="m9 12 2 2 4-4"/>',
    percent: '<path d="m19 5-14 14"/><circle cx="7.5" cy="7.5" r="2.5"/><circle cx="16.5" cy="16.5" r="2.5"/>',
    alert: '<path d="M12 3 2.5 20h19Z"/><path d="M12 9v5M12 17h.01"/>',
    folder: '<path d="M3 7a1 1 0 0 1 1-1h5l2 2h9a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z"/>',
    download: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
    upload: '<path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M5 21h14"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    sparkles: '<path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8Z"/><path d="m19 15 .9 2.6L22.5 19l-2.6.9L19 22.5l-.9-2.6L15.5 19l2.6-.9Z"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    rotate: '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/>',
    book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5Z"/><path d="M4 5.5v15A2.5 2.5 0 0 1 6.5 18H20"/>',
    link: '<path d="M10 13a5 5 0 0 0 7.07 0l2-2A5 5 0 0 0 12 4l-1.1 1.1"/><path d="M14 11a5 5 0 0 0-7.07 0l-2 2A5 5 0 0 0 12 20l1.1-1.1"/>',
  };
  function icon(name, size = 18, cls = '') {
    const body = ICONS[name] || ICONS.info;
    return `<svg class="${cls}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  }

  const TINTS = {
    bondtable: 'blue', bidbook: 'violet', quoteline: 'cyan', settlementtext: 'green', tradeextract: 'orange',
    listing: 'blue', bidstats: 'violet', bondcalc: 'blue', futuresbasis: 'orange', repo: 'green',
    cashflow: 'cyan', portfoliorisk: 'red', wacc: 'grey',
  };
  function toolTile(t, size = 38, extra = '') {
    const tint = TINTS[t.id] || 'grey';
    return `<span class="icon-tile tint-${tint} ${extra}" style="width:${size}px;height:${size}px">${icon(t.icon || 'grid', Math.round(size * 0.5))}</span>`;
  }
  function groupBadge(group) { return group ? `<span class="badge">${esc(group)}</span>` : ''; }
  function providerStatusBadge(status) {
    const map = {
      ready: ['green', '可用'], needs_auth: ['orange', '需要授权'], not_installed: ['grey', '未安装'],
      needs_config: ['orange', '需要配置'], unavailable_platform: ['grey', '当前平台不可用'], planned: ['grey', '规划中'],
    };
    const [cls, label] = map[status] || ['grey', status];
    return `<span class="badge ${cls}">${esc(label)}</span>`;
  }

  // ---------------------------------------------------------------- state
  const S = {
    state: null,
    native: [],
    specs: {},
    ocr: {},
    forms: {},
    results: {},
    running: {},
    providers: null,
    scenarios: null,
    settingsData: null,
    inbox: null,
    recent: null,
    page: 'home',
    toolId: null,
    theme: (() => { try { return localStorage.getItem('fiw2.theme') || 'system'; } catch { return 'system'; } })(),
    toolFilter: 'all',
    toolQuery: '',
    paletteOpen: false,
    paletteQuery: '',
    paletteSel: 0,
    modal: null,
    updateBusy: false,
    scenario: null,
    workflows: null,
    workflowId: null,
    workflowResults: {},
    workflowRunning: false,
    guideOpen: false,
    guideTab: 'update',
    remote: null,
    remoteHeartbeat: null,
  };

  function nativeById(id) { return S.native.find((t) => t.id === id) || null; }
  function currentSpec(id) { return S.specs[id] || null; }
  function currentForm(id) { return S.forms[id] || {}; }
  function effectiveTheme() {
    if (S.theme === 'system') return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    return S.theme === 'dark' ? 'dark' : 'light';
  }
  function applyTheme() { document.documentElement.dataset.theme = effectiveTheme(); }

  // ---------------------------------------------------------------- API
  async function api(path, opts = {}) {
    const init = { method: opts.method || 'GET', headers: { Accept: 'application/json' } };
    if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    let resp;
    try { resp = await fetch(path, init); } catch (e) { throw new Error('无法连接本地工作台服务'); }
    let data = null;
    try { data = await resp.json(); } catch (e) { /* ignore */ }
    if (!resp.ok || (data && data.ok === false && !data.error && !data.errors)) {
      throw new Error((data && (data.error || (data.errors && data.errors[0]) || data.message)) || ('HTTP ' + resp.status));
    }
    if (data && data.ok === false) {
      // result-level failure from a native tool — surface message to the caller
      return data;
    }
    return data;
  }
  async function apiStrict(path, opts = {}) {
    const data = await api(path, opts);
    if (data && data.ok === false) throw new Error(data.error || (data.errors && data.errors[0]) || '请求失败');
    return data;
  }

  // ---------------------------------------------------------------- toasts
  function toast(msg, type = '') {
    const box = $('#toasts'); if (!box) return;
    const el = document.createElement('div');
    el.className = 'toast' + (type === 'error' ? ' error' : '');
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity .25s'; setTimeout(() => el.remove(), 280); }, type === 'error' ? 4200 : 2600);
  }

  // ---------------------------------------------------------------- loaders
  async function loadState() {
    const st = await api('/api/state');
    S.state = st;
    S.native = st.nativeTools || S.native || [];
    updateNativeCountUI();
  }
  async function ensureSpec(id) {
    if (S.specs[id]) return S.specs[id];
    const res = await api('/api/native/tool/' + encodeURIComponent(id));
    S.specs[id] = res.tool;
    if (res.ocr) S.ocr[id] = res.ocr;
    if (!S.forms[id]) S.forms[id] = deep(res.tool.defaults || {});
    return S.specs[id];
  }
  async function ensureProviders() {
    if (S.providers) return S.providers;
    try { S.providers = await api('/api/providers'); } catch { S.providers = { providers: [], ready: [] }; }
    return S.providers;
  }
  async function ensureScenarios() {
    if (S.scenarios) return S.scenarios;
    try { S.scenarios = (await api('/api/scenarios')).scenarios || []; } catch { S.scenarios = []; }
    return S.scenarios;
  }
  async function ensureWorkflows() {
    if (S.workflows) return S.workflows;
    try { S.workflows = (await api('/api/workflows')).workflows || []; } catch { S.workflows = []; }
    if (S.workflows.length && !S.workflowId) S.workflowId = S.workflows[0].id;
    return S.workflows;
  }
  function wfKey(id) { return 'wf:' + id; }
  function currentWorkflow(id) { const wfId = id || S.workflowId; return (S.workflows || []).find((w) => w.id === wfId) || null; }
  async function ensureWorkflowSpec(id) {
    const key = wfKey(id);
    if (S.specs[key]) return S.specs[key];
    const res = await api('/api/workflows/' + encodeURIComponent(id));
    const wf = res.workflow || {};
    const spec = { ...wf, sections: wf.sections || [], defaults: wf.defaults || {}, sample: wf.sample || {}, notes: wf.notes || [] };
    S.specs[key] = spec;
    if (!S.forms[key]) S.forms[key] = deep(spec.defaults || {});
    return spec;
  }
  async function ensureRecent(force = false) {
    if (S.recent && !force) return S.recent;
    try { S.recent = (await api('/api/files/recent?limit=12')).items || []; } catch { S.recent = []; }
    return S.recent;
  }
  async function ensureInbox(force = false) {
    if (S.inbox && !force) return S.inbox;
    try { S.inbox = (await api('/api/inbox?limit=30')).items || []; } catch { S.inbox = []; }
    return S.inbox;
  }
  async function ensureSettings(force = false) {
    if (S.settingsData && !force) return S.settingsData;
    S.settingsData = await api('/api/settings');
    return S.settingsData;
  }
  function updateNativeCountUI() {
    $$('[data-native-count]').forEach((el) => { el.textContent = String(S.native.length || 0); });
  }

  // ---------------------------------------------------------------- sidebar / topbar
  const PAGES = [
    { id: 'home', hash: '#/home', label: '概览', icon: 'home', sub: '今天的工作，从这里开始' },
    { id: 'tools', hash: '#/tools', label: '全部工具', icon: 'grid', sub: '13 个原生固收工具，统一体验' },
    { id: 'scenarios', hash: '#/scenarios', label: '决策工作流', icon: 'layers', sub: '输入端口 → 预置指标 → 规则化复核' },
    { id: 'data', hash: '#/data', label: '数据与接口', icon: 'database', sub: '本地收件箱 · 数据源能力' },
    { id: 'settings', hash: '#/settings', label: '设置', icon: 'settings', sub: '更新 · 环境 · 关于' },
    { id: 'remote', hash: '#/remote', label: '远程协助', icon: 'shield', sub: '被协助端 · 主控端 · 配对码' },
  ];

  function sidebarHtml() {
    return `
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">${icon('layers', 19)}</div>
        <div class="brand-text"><span class="brand-name">固收工作台</span><span class="brand-sub">Fixed Income Desk</span></div>
        <span class="brand-badge">V2</span>
      </div>
      <nav class="nav" aria-label="主导航">
        <div class="nav-label">工作区</div>
        ${PAGES.slice(0, 4).map((p) => `
          <button class="nav-item ${S.page === p.id ? 'active' : ''}" data-action="nav" data-hash="${p.hash}">
            ${icon(p.icon, 18)}<span>${p.label}</span>
            ${p.id === 'tools' ? `<span class="nav-count" data-native-count>${S.native.length || 13}</span>` : ''}
          </button>`).join('')}
        <div class="nav-label">系统</div>
        <button class="nav-item ${S.page === 'remote' ? 'active' : ''}" data-action="nav" data-hash="#/remote">${icon('shield', 18)}<span>远程协助</span></button>
        <button class="nav-item ${S.page === 'settings' ? 'active' : ''}" data-action="nav" data-hash="#/settings">${icon('settings', 18)}<span>设置</span></button>
      </nav>
      <div class="sidebar-foot">
        <button class="side-update" id="side-update" data-action="refresh-update"></button>
        <div class="version-line"><span>v${esc(S.state?.version || '—')}</span><span>${S.state?.platform === 'macos' ? 'macOS 优先' : esc(S.state?.platform || '')}</span></div>
      </div>
    </aside>`;
  }

  function topbarHtml(title, sub) {
    const eff = effectiveTheme();
    return `
    <header class="topbar">
      <div class="topbar-title"><strong>${esc(title)}</strong><span>${esc(sub)}</span></div>
      <div class="topbar-spacer"></div>
      <div class="topbar-actions">
        <button class="search-trigger" data-action="open-palette" title="搜索工具与页面">${icon('search', 15)}<span>搜索工具、页面…</span><span class="kbd">${modKey} K</span></button>
        <button class="guide-trigger" data-action="open-guide" title="使用教程：每个工具怎么用、工作流、接口、MCP、远程协助">${icon('book', 15)}<span>教程</span></button>
        <button class="icon-btn outline" id="theme-btn" data-action="toggle-theme" title="切换外观">${icon(eff === 'dark' ? 'sun' : 'moon', 17)}</button>
        <button class="update-pill" id="top-update-pill" data-action="refresh-update"></button>
      </div>
    </header>`;
  }

  function updateAutoApplying(u) {
    return !!(u && u.staged && (u.restarting || u.autoApply !== false));
  }
  function updatePillHtml() {
    const u = S.state?.update || {};
    let cls = 'update-pill', html = '';
    if (S.updateBusy) return { cls, html: `<span class="spinner" style="width:11px;height:11px;border-width:1.5px"></span><span>检查中…</span>` };
    if (u.staged) { cls += ' has-update'; const applying = updateAutoApplying(u); html = `<span class="dot"></span><span>${applying ? `更新 v${esc(u.stagedVersion || u.latest)} 自动应用中…` : `更新 v${esc(u.stagedVersion || u.latest)} 待重启`}</span>`; }
    else if (u.hasUpdate) { cls += ' has-update'; html = `<span class="dot"></span><span>发现 v${esc(u.latest)}</span>`; }
    else if (u.error) { cls += ' error'; html = `<span class="dot"></span><span>更新检查异常</span>`; }
    else { html = `<span class="dot"></span><span>已是最新 v${esc(S.state?.version || '')}</span>`; }
    return { cls, html };
  }
  function sideUpdateHtml() {
    const u = S.state?.update || {};
    if (S.updateBusy) return { cls: 'side-update', html: `<span class="spinner" style="width:11px;height:11px;border-width:1.5px"></span><span class="label">正在检查更新…</span>` };
    if (u.staged) { const applying = updateAutoApplying(u); return { cls: 'side-update has-update', html: `<span class="dot"></span><span class="label">${applying ? `新版本 v${esc(u.stagedVersion || u.latest)} 正在自动更新…` : `新版本 v${esc(u.stagedVersion || u.latest)} 已就绪 · 重启生效`}</span>` }; }
    if (u.hasUpdate) return { cls: 'side-update has-update', html: `<span class="dot"></span><span class="label">发现新版本 v${esc(u.latest)} · 点击下载</span>` };
    if (u.error) return { cls: 'side-update error', html: `<span class="dot"></span><span class="label">更新检查异常 · 点击重试</span>` };
    return { cls: 'side-update', html: `<span class="dot"></span><span class="label">已是最新版本</span>` };
  }
  function renderUpdatePills() {
    const top = $('#top-update-pill');
    if (top) { const p = updatePillHtml(); top.className = p.cls; top.innerHTML = p.html; }
    const side = $('#side-update');
    if (side) { const p = sideUpdateHtml(); side.className = p.cls; side.innerHTML = p.html; }
  }
  function pageBannerHtml() {
    const u = S.state?.update || {};
    if (u.staged) {
      const applying = updateAutoApplying(u);
      if (applying) {
        return `<div class="update-banner">${icon('download', 16)}<span>新版本 v${esc(u.stagedVersion || u.latest)} 已验证，正在自动应用并重启本地服务（无需重启电脑）…</span><span class="spacer"></span>${u.htmlUrl ? `<a class="link-btn" href="${esc(u.htmlUrl)}" target="_blank" rel="noreferrer">发布说明</a>` : ''}</div>`;
      }
      return `<div class="update-banner">${icon('download', 16)}<span>新版本 v${esc(u.stagedVersion || u.latest)} 已验证并暂存</span><span class="spacer"></span><button class="link-btn" data-action="restart-hint">如何生效？</button>${u.htmlUrl ? `<a class="link-btn" href="${esc(u.htmlUrl)}" target="_blank" rel="noreferrer">发布说明</a>` : ''}</div>`;
    }
    return '';
  }
  function pageBanner() { return pageBannerHtml(); }

  // ---------------------------------------------------------------- built-in guide / remote assistance
  function guideData() {
    return window.FIW2_GUIDE || { tools: [], workflows: [], providers: [], tabs: [] };
  }
  function guideTabDefs() {
    const g = guideData();
    const tabs = g.tabs || [];
    const ensure = (id, title) => { if (!tabs.some((t) => t.id === id)) tabs.unshift({ id, title, html: '' }); };
    ensure('tools', '工具教程');
    ensure('workflows', '工作流');
    ensure('update', '本次更新');
    return tabs;
  }
  function guideContentHtml(tabId) {
    const g = guideData();
    const tab = (g.tabs || []).find((t) => t.id === tabId) || (g.tabs || [])[0] || { id: 'update', title: '本次更新', html: '' };
    if (tab.id === 'update' || tabId === 'update') {
      const ver = S.state?.version || '';
      const notes = S.state?.update?.notes || '';
      const features = `
        <h3>v${esc(ver)} 快速上手</h3>
        <ol>
          <li><b>13 个工具：</b>左侧「全部工具」按一级发行、二级交易、资金头寸、分析计算分组；每个工具都有「示例」按钮，先点示例运行再改成自己的数据。</li>
          <li><b>3 个决策工作流：</b>左侧「决策工作流」把单券交易决策、报价结算、组合复核串成“输入 → 指标 → 规则结论”。</li>
          <li><b>数据与接口：</b>查看数据源凭据状态和接入方法；“教程 → 接口与数据源”有接口/环境变量/MCP 说明。</li>
          <li><b>远程协助：</b>侧栏「远程协助」；客户端生成一次性协助码，主控端（仅你的电脑本地启用）输入地址和协助码即可协助。</li>
          <li><b>自动更新：</b>右上角版本号/设置 → 检查更新；默认自动应用并重启本地服务，无需重启电脑。详情看“更新与镜像”。</li>
        </ol>`;
      const releaseBlock = notes
        ? `<h3>本次更新说明</h3><pre class="guide-notes">${esc(notes)}</pre>`
        : `<p class="muted">当前已是最新版本。每次新版本更新后，这里会自动显示更新教程；右上角「教程」可随时打开完整手册。</p>`;
      return features + releaseBlock;
    }
    if (tab.id === 'tools') {
      const cards = (g.tools || []).map((t) => `
        <div class="guide-card">
          <div class="guide-card-head"><strong>${esc(t.name)}</strong><span class="badge">${esc(t.group || '')}</span></div>
          <p>${esc(t.what || '')}</p>
          <p class="muted"><b>怎么用：</b>${esc(t.how || '')}</p>
          <button class="link-btn" data-action="guide-open-tool" data-tool="${esc(t.id)}">打开这个工具 →</button>
        </div>`).join('');
      return `<h2>13 个原生工具怎么用</h2><p class="muted">核心工具只依赖 Python 标准库；不安装 OCR/数据源也能用文本、表格方式。每个工具都支持载入示例、复制结果和下载产物。</p><div class="guide-cards">${cards}</div>`;
    }
    if (tab.id === 'workflows') {
      const cards = (g.workflows || []).map((w) => `
        <div class="guide-card">
          <div class="guide-card-head"><strong>${esc(w.name)}</strong><span class="badge accent">决策工作流</span></div>
          <p><b>有什么用：</b>${esc(w.purpose || '')}</p>
          <p class="muted"><b>怎么用：</b>${esc(w.how || '')}</p>
          <button class="link-btn" data-action="guide-open-wf" data-workflow="${esc(w.id)}">打开这个工作流 →</button>
        </div>`).join('');
      return `<h2>决策工作流</h2><p class="muted">工作流调用原生工具的计算结果，并给出规则化核对清单和结论；仅作交易前辅助，不代替信用研究与授权。</p><div class="guide-cards">${cards}</div>`;
    }
    let html = tab.html || '';
    if (html.includes('data-guide-providers')) {
      const prov = (g.providers || []).map((p) => `
        <div class="guide-card">
          <div class="guide-card-head"><strong>${esc(p.name)}</strong><code>${esc(p.env || '')}</code></div>
          <p class="muted">${esc(p.how || '')}</p>
        </div>`).join('');
      html = html.replace(/<div data-guide-providers><\/div>/, `<div class="guide-cards">${prov}</div>`);
    }
    return html;
  }
  function renderGuide() {
    let root = $('#guide-root');
    if (!S.guideOpen) { if (root) root.remove(); return; }
    if (!root) {
      root = document.createElement('div');
      root.id = 'guide-root';
      root.className = 'guide-overlay';
      document.body.appendChild(root);
    }
    const tabs = guideTabDefs();
    const active = tabs.some((t) => t.id === S.guideTab) ? S.guideTab : (tabs[0] && tabs[0].id) || 'update';
    S.guideTab = active;
    root.innerHTML = `<div class="guide-dialog" role="dialog" aria-modal="true" aria-label="使用教程">
      <div class="guide-head">
        <div class="guide-title"><strong>使用教程</strong><span class="guide-version">v${esc(S.state?.version || '')}</span></div>
        <button class="icon-btn" data-action="close-guide" title="关闭教程">${icon('x', 18)}</button>
      </div>
      <div class="guide-layout">
        <nav class="guide-nav">${tabs.map((t) => `<button class="guide-tab ${t.id === active ? 'active' : ''}" data-action="guide-tab" data-tab="${esc(t.id)}">${esc(t.title)}</button>`).join('')}</nav>
        <section class="guide-content">${guideContentHtml(active)}</section>
      </div>
    </div>`;
  }
  function openGuide(tab) {
    S.guideOpen = true;
    S.guideTab = tab || S.guideTab || 'update';
    renderGuide();
    if (S.state?.version) { try { localStorage.setItem('fiw2.guide.seenVersion', S.state.version); } catch (e) { /* ignore */ } }
  }
  function closeGuide() { S.guideOpen = false; renderGuide(); }

  async function ensureRemote(force = false) {
    if (S.remote && !force) return S.remote;
    try {
      const res = await api('/api/remote/status');
      S.remote = res.remote || {};
    } catch (e) {
      S.remote = { master: false, running: false, error: e.message || '加载远程协助失败' };
    }
    return S.remote;
  }
  function ensureRemoteHeartbeat() {
    if (S.remoteHeartbeat) return;
    S.remoteHeartbeat = setInterval(async () => {
      if (!S.remote || !S.remote.running) {
        clearInterval(S.remoteHeartbeat); S.remoteHeartbeat = null; return;
      }
      try {
        const res = await api('/api/remote/heartbeat', { method: 'POST', body: {} });
        const r = res.remote || {};
        if (!r.running) {
          S.remote = r;
          clearInterval(S.remoteHeartbeat); S.remoteHeartbeat = null;
          if (S.page === 'remote') render();
        }
      } catch (e) { /* server restarting */ }
    }, 10000);
  }
  function renderRemote() {
    const r = S.remote;
    if (!r) return `<div class="page"><div class="page-head"><div><h1>远程协助</h1><p>正在读取会话状态…</p></div></div></div>`;
    const running = !!r.running;
    const code = r.code || '';
    const urls = Array.isArray(r.urls) ? r.urls : [];
    const error = r.error ? `<div class="remote-error">${esc(r.error)}</div>` : '';
    const expireText = running && r.expiresAt ? new Date(r.expiresAt * 1000).toLocaleTimeString() : '';
    return `<div class="page">
      <div class="page-head"><div><h1>远程协助</h1><p>两台电脑都运行工作台并打开页面；同一局域网或 Tailscale/VPN 私网，用一次性协助码连接。</p></div><span class="badge">${r.master ? '主控端 · 可发起协助' : '客户端 · 默认角色'}</span></div>
      ${error}
      <div class="remote-grid">
        <section class="panel panel-pad">
          <div class="panel-title-row"><h3>接受协助（本机被协助）</h3><span class="badge ${running ? 'accent' : ''}">${running ? '会话进行中' : '未开启'}</span></div>
          <p class="muted">开启后仅在当前页面保持打开且持续心跳时有效；关闭页面约 45 秒后自动失效。不要把地址暴露到公网。</p>
          ${running ? `
            <div class="remote-code-box"><div class="remote-code-label">一次性协助码</div><div class="remote-code">${esc(code)}</div></div>
            <div class="setting-name" style="margin-top:12px">发给协助者的地址</div>
            <div class="remote-urls">${urls.length ? urls.map((u) => `<div class="mono remote-url">${esc(u)}</div>`).join('') : '<div class="muted">未检测到局域网地址，请让协助者使用本机 IP 或 Tailscale IP 加端口 ' + esc(String(r.port || 8792)) + '</div>'}</div>
            ${expireText ? `<p class="muted">会话最晚到 ${esc(expireText)} 失效；每次重新开启会生成新协助码。</p>` : ''}
            <div class="remote-actions"><button class="btn" data-action="remote-stop">${icon('x', 14)} 结束协助</button></div>
          ` : `
            <p class="muted">主控端只会在你输入地址和协助码后连接到本页面；客户端没有权限反向控制主控端。</p>
            <div class="remote-actions"><button class="btn primary" data-action="remote-start">${icon('link', 14)} 开启接受协助</button></div>
          `}
        </section>
        <section class="panel panel-pad">
          <div class="panel-title-row"><h3>发起协助（主控端）</h3><span class="badge ${r.master ? 'accent' : ''}">${r.master ? '已在本机启用' : '客户端默认未启用'}</span></div>
          ${r.master ? `
            <p class="muted">输入被协助电脑显示的地址（如 <span class="mono">192.168.1.20:8792</span> 或 Tailscale IP）和协助码，在新窗口远程操作其工作台。</p>
            <label class="field-label">对方地址</label>
            <input class="input" id="remote-addr" placeholder="例如 100.64.0.12:8792" autocomplete="off" />
            <label class="field-label" style="margin-top:10px">协助码</label>
            <input class="input" id="remote-code" placeholder="例如 ABCD-EFGH" autocomplete="off" />
            <div class="remote-actions"><button class="btn primary" data-action="remote-open">${icon('external', 14)} 打开协助窗口</button></div>
            <p class="muted" style="margin-top:12px">主控端只发起连接，不监听远程控制入口；别人不能远程操作你的工作台。</p>
          ` : `
            <p class="muted">GitHub 发布的版本默认是客户端（被协助端）。主控端只在你的电脑本地启用：在 <span class="mono">~/.fiw2/remote.json</span> 写入 <span class="mono">{"master": true}</span>，重启工作台服务后出现此面板。</p>
          `}
        </section>
      </div>
      <section class="panel panel-pad" style="margin-top:16px">
        <h3 style="margin:0 0 8px">原理与安全</h3>
        <p class="muted" style="margin:0;line-height:1.75">被协助端在本机 <span class="mono">8792</span> 端口临时开启配对代理（监听局域网/Tailscale，非公网）；协助者用协助码登录后代理到被协助端工作台界面，所有写操作仍在被协助端本机执行。关闭“接受协助”或客户端页面失联后会话自动失效；建议只在可信网络临时使用。更完整的图文步骤见右上角「教程 → 远程协助」。</p>
      </section>
    </div>`;
  }

  // ---------------------------------------------------------------- pages: home / tools / scenarios / data / settings
  function quickIds() { return ['bondtable', 'bidbook', 'quoteline', 'settlementtext'].filter((id) => nativeById(id)); }

  function renderHome() {
    ensureProviders().then(afterHomeAsync);
    ensureRecent().then(afterHomeAsync);
    ensureScenarios().then(afterHomeAsync);
    ensureWorkflows().then(afterHomeAsync);
    const quick = quickIds().map((id) => {
      const t = nativeById(id);
      return `<button class="quick-card" data-action="open-tool" data-tool="${esc(id)}">
        ${toolTile(t, 38)}
        <span class="q-body"><span class="q-name">${esc(t.name)}</span><span class="q-desc">${esc(t.desc)}</span></span>
        <span class="q-arrow">${icon('arrowUpRight', 16)}</span></button>`;
    }).join('');
    const groupsOrder = ['一级发行', '二级交易', '资金头寸', '分析计算', '其他'];
    const groupList = Array.from(new Set(S.native.map((t) => t.group))).sort((a, b) => (groupsOrder.indexOf(a) + 99 * (groupsOrder.indexOf(a) < 0)) - (groupsOrder.indexOf(b) + 99 * (groupsOrder.indexOf(b) < 0)));
    const toolRows = S.native.slice(0, 10).map((t) => `
      <div class="tool-row">
        ${toolTile(t, 32, 'sm')}
        <div class="tr-body"><div class="tr-name">${esc(t.name)} ${groupBadge(t.group)}</div><div class="tr-desc">${esc(t.desc)}</div></div>
        <div class="row-actions"><button class="btn sm" data-action="open-tool" data-tool="${esc(t.id)}">打开</button></div>
      </div>`).join('');
    return `
      <div class="page">
        ${pageBanner()}
        <div class="hero">
          <div><h1>${greeting()}，欢迎回来</h1><p>13 个工具原生重写，统一交互与视觉标准；数据只在本机处理。</p></div>
          <div class="hero-side"><span class="date-chip">${icon('calendar', 14)}${todayText()}</span></div>
        </div>
        <div class="section-head"><h2>快速开始</h2><span class="sub">高频工具，一步直达</span></div>
        <div class="quick-grid">${quick}</div>
        <div class="home-grid">
          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>全部工具</h3><button class="link-btn" data-action="nav" data-hash="#/tools">全部 <span data-native-count>${S.native.length}</span> 个工具 ${icon('chevronRight', 12)}</button></div>
            ${toolRows || '<div class="empty"><strong>还没有工具</strong></div>'}
          </section>
          <div style="display:flex;flex-direction:column;gap:16px">
            <section class="panel panel-pad">
              <div class="panel-title-row"><h3>最近产物</h3><button class="link-btn" data-action="refresh-recent">${icon('refresh', 12)}</button></div>
              <div id="recent-files"><div class="empty"><span class="spinner"></span></div></div>
            </section>
            <section class="panel panel-pad">
              <div class="panel-title-row"><h3>数据源</h3><button class="link-btn" data-action="nav" data-hash="#/data">能力清单 ${icon('chevronRight', 12)}</button></div>
              <div id="home-providers"><div class="empty"><span class="spinner"></span></div></div>
            </section>
          </div>
        </div>
        <div class="section-head"><h2>决策工作流</h2><button class="link-btn" data-action="nav" data-hash="#/scenarios">查看全部 ${icon('chevronRight', 12)}</button></div>
        <div class="wf-grid" id="home-workflows"><div class="empty" style="grid-column:1/-1"><span class="spinner"></span></div></div>
      </div>`;
  }

  function afterHomeAsync() {
    if (S.page !== 'home') return;
    const recentEl = $('#recent-files'); if (recentEl) recentEl.innerHTML = recentHtml();
    const provEl = $('#home-providers'); if (provEl) provEl.innerHTML = providersMiniHtml();
    const wfEl = $('#home-workflows'); if (wfEl) wfEl.innerHTML = workflowCardsHtml();
    const scEl = $('#home-scenarios'); if (scEl) scEl.innerHTML = scenariosHtml((S.scenarios || []).slice(0, 4)) || '<div class="empty" style="grid-column:1/-1"><strong>暂无场景</strong></div>';
  }

  function recentHtml() {
    const items = S.recent || [];
    if (!items.length) return `<div class="empty">${icon('folder', 22)}<strong>暂无产物</strong><span>工具生成的文件会自动归档到本机 ~/.fiw2/exports，并显示在这里。</span></div>`;
    return items.map((f) => `
      <div class="file-row" title="${esc(f.path || '')}">
        <span class="icon-tile sm tint-grey">${icon('folder', 15)}</span>
        <div class="f-body">
          <div class="f-name">${esc(f.name)}</div>
          <div class="f-meta"><span>${esc(f.toolName || f.tool || '')}</span><span>·</span><span>${fmtBytes(f.size)}</span><span>·</span><span>${relTime(f.mtime)}</span></div>
        </div>
      </div>`).join('');
  }

  function providersMiniHtml() {
    const ps = S.providers?.providers || [];
    if (!ps.length) return `<div class="empty"><span>暂无数据源信息</span></div>`;
    const pick = ['manual', 'ifind_http', 'wind_sdk', 'choice_api'].map((id) => ps.find((p) => p.id === id)).filter(Boolean);
    return `<div class="provider-mini-grid" style="grid-template-columns:1fr 1fr;margin-top:2px">
      ${pick.map((p) => `<div class="provider-mini"><div class="pm-name">${esc(p.name)} ${providerStatusBadge(p.status)}</div><div class="pm-sub">${esc(p.summary)}</div></div>`).join('')}
    </div>`;
  }

  function toolName(id) { return nativeById(id)?.name || currentSpec(id)?.name || id; }

  function scenariosHtml(list) {
    return list.map((sc) => `
      <article class="panel scenario-card">
        <div class="scenario-head">
          <div><h3>${esc(sc.name)}</h3><p class="scenario-tagline">${esc(sc.tagline)}</p></div>
          <span class="badge ${sc.priority === 'high' ? 'accent' : ''}">${esc(sc.group || '')}</span>
        </div>
        <ol class="steps">
          ${(sc.steps || []).map((st, i) => `
            <li class="step">
              <span class="step-num">${i + 1}</span>
              <div class="step-body">
                <div class="step-title">${esc(st.title)}
                  <button class="link-btn" data-action="open-tool" data-tool="${esc(st.tool)}">${esc(toolName(st.tool))} ${icon('arrowUpRight', 11)}</button>
                </div>
                <div class="step-detail">${esc(st.detail || '')}</div>
              </div>
            </li>`).join('')}
        </ol>
        <div class="scenario-foot">
          <div class="chips">${(sc.outputs || []).map((o) => `<span class="badge">${esc(o)}</span>`).join('')}</div>
          <button class="btn sm primary" data-action="start-scenario" data-scenario="${esc(sc.id)}">开始</button>
        </div>
      </article>`).join('');
  }

  function filteredTools() {
    return S.native.filter((t) => {
      if (S.toolFilter !== 'all' && t.group !== S.toolFilter) return false;
      if (S.toolQuery) {
        const q = S.toolQuery.toLowerCase();
        if (!(`${t.name} ${t.en || ''} ${t.desc || ''} ${t.group}`.toLowerCase().includes(q))) return false;
      }
      return true;
    });
  }
  function toolCardHtml(t) {
    return `
      <article class="panel tool-card">
        <div class="tool-card-top">${toolTile(t, 40)}
          <div class="t-title"><div class="t-name">${esc(t.name)}</div><div class="t-en">${esc(t.en || '')}</div></div>
        </div>
        <div class="t-desc">${esc(t.desc || '')}</div>
        <div class="t-foot">
          <span class="badge">${esc(t.group || '')}</span>
          <div class="t-actions"><button class="btn sm primary" data-action="open-tool" data-tool="${esc(t.id)}">打开 ${icon('arrowUpRight', 13)}</button></div>
        </div>
      </article>`;
  }
  function toolGridHtml() {
    const list = filteredTools();
    if (!list.length) return `<div class="empty" style="grid-column:1/-1">${icon('search', 24)}<strong>没有匹配的工具</strong><span>试试其他关键词或分类。</span></div>`;
    return list.map(toolCardHtml).join('');
  }
  function renderTools() {
    const groups = ['all', ...Array.from(new Set(S.native.map((t) => t.group)))];
    const chips = groups.map((g) => `<button class="chip ${S.toolFilter === g ? 'active' : ''}" data-action="filter-tools" data-group="${esc(g)}">${g === 'all' ? '全部' : esc(g)}</button>`).join('');
    return `
      <div class="page">
        ${pageBanner()}
        <div class="page-head"><div><h1>全部工具</h1><p>13 个固收工具全部由 V2 原生实现：同一套表单、结果、表格、复制与导出交互，不再嵌套旧页面。</p></div></div>
        <div class="filter-row">
          <div class="chips">${chips}</div>
          <label class="search-input">${icon('search', 15)}<input id="tool-search" type="search" placeholder="搜索工具…" value="${esc(S.toolQuery)}" autocomplete="off" /></label>
        </div>
        <div class="tool-grid" id="tool-grid">${toolGridHtml()}</div>
      </div>`;
  }
  function workflowCardsHtml() {
    const list = S.workflows || [];
    if (!list.length) return '<div class="empty" style="grid-column:1/-1"><span class="spinner"></span></div>';
    return list.map((w) => {
      const active = S.workflowId === w.id;
      const inPorts = ((w.ports && w.ports.inputs) || []).map((p) => p.label).join(' · ') || '参数表单';
      const outPorts = (w.outputsPreview || []).slice(0, 4).join(' · ') || '指标与结论';
      const tint = w.id === 'bond_decision' ? 'blue' : (w.id === 'quote_settlement' ? 'green' : 'violet');
      return `<article class="panel wf-card ${active ? 'active' : ''}" data-action="wf-select" data-workflow="${esc(w.id)}" role="button" tabindex="0" aria-pressed="${active ? 'true' : 'false'}">
        <div class="wf-card-head">
          <span class="icon-tile tint-${tint}" style="width:38px;height:38px">${icon(w.icon || 'layers', 19)}</span>
          <div class="wf-card-title"><h3>${esc(w.name)}</h3><div class="wf-card-en">${esc(w.en || '')}</div></div>
          <span class="badge ${w.priority === 'high' ? 'accent' : ''}">${esc(w.group || '')}</span>
        </div>
        <p class="wf-card-tagline">${esc(w.tagline || '')}</p>
        <div class="wf-card-io">
          <div class="wf-io-row"><span class="wf-io-label">输入</span><span class="wf-io-text">${esc(inPorts)}</span></div>
          <div class="wf-io-row"><span class="wf-io-label out">输出</span><span class="wf-io-text">${esc(outPorts)}</span></div>
        </div>
        <div class="wf-card-foot"><span class="faint">${active ? '已选中，在下方填写并运行' : '点击选择此流程'}</span><span class="wf-card-cta">${active ? icon('check', 15) : icon('chevronRight', 15)}</span></div>
      </article>`;
    }).join('');
  }

  function renderScenarios() {
    return `
      <div class="page">
        ${pageBanner()}
        <div class="page-head"><div><h1>决策工作流</h1><p>不是把工具按钮串起来：选择业务场景与输入端口，工作流自动调用原生工具，算出预先指定的指标、核对清单和买入/卖出或调仓复核提示；全部本机计算，不自动下单。</p></div></div>
        <div class="section-head"><h2>选择一个流程</h2><span class="sub">输入端口 → 原生计算 → 预置指标与规则结论</span></div>
        <div class="wf-grid" id="wf-cards">${workflowCardsHtml()}</div>
        <div class="native-layout" style="margin-top:16px">
          <section class="panel native-form-panel" id="wf-form-root"><div class="empty"><span class="spinner"></span></div></section>
          <section class="panel native-result-panel" id="wf-result-root">${workflowResultPlaceholder()}</section>
        </div>
        <details class="wf-legacy">
          <summary>${icon('layers', 14)} 旧版引导式演练（仅演示点击步骤）</summary>
          <div class="scenario-grid" style="margin-top:12px">${scenariosHtml(S.scenarios || []) || '<div class="empty" style="grid-column:1/-1"><span class="spinner"></span></div>'}</div>
        </details>
      </div>`;
  }

  function workflowResultPlaceholder() {
    return `<div class="empty result-empty">${icon('sparkles', 26)}<strong>结果将显示在这里</strong><span>选择流程、填写参数（或点「示例」自动运行），工作流会一次算出预设指标、核对清单和结论。</span></div>`;
  }

  function renderWorkflowForm() {
    const wf = currentWorkflow();
    const root = $('#wf-form-root'); if (!root) return;
    if (!wf) { root.innerHTML = '<div class="empty"><span class="spinner"></span></div>'; return; }
    const key = wfKey(wf.id); const spec = S.specs[key];
    if (!spec) { root.innerHTML = '<div class="empty"><span class="spinner"></span></div>'; return; }
    const form = currentForm(key);
    const sections = (spec.sections || []).map((sec) => `
      <section class="form-section">
        <div class="form-section-head"><h3>${esc(sec.title || '')}</h3>${sec.desc ? `<p>${esc(sec.desc)}</p>` : ''}</div>
        <div class="field-grid">${(sec.fields || []).map((f) => fieldHtml(f, form[f.key], key)).join('')}</div>
      </section>`).join('');
    const notes = (spec.notes || []).length ? `<div class="spec-notes"><div class="spec-notes-title">${icon('info', 13)} 说明</div><ul>${spec.notes.map((n) => `<li>${esc(n)}</li>`).join('')}</ul></div>` : '';
    const ports = spec.ports || {}; const inPorts = ports.inputs || []; const outPort = (ports.outputs || [])[0] || {};
    const portHtml = inPorts.length ? `<div class="wf-port-line">${inPorts.map((p) => `<span class="wf-port-chip">${icon('arrowUpRight', 12)} ${esc(p.label)} <em>${esc(p.hint || '')}</em></span>`).join('')}</div>` : '';
    const outLabels = (spec.outputsPreview || []).length ? `<div class="wf-preview"><span class="wf-preview-label">预置结果</span><div class="chips">${spec.outputsPreview.map((x) => `<span class="badge">${esc(x)}</span>`).join('')}</div></div>` : '';
    const research = spec.research || {};
    const basis = research.basis ? `<div class="wf-basis">${icon('info', 13)} <span>${esc(research.basis)}</span></div>` : '';
    const apiHint = outPort.api ? `<div class="wf-api-hint">端口：<span class="mono">${esc(outPort.api)}</span> · 当前数据源：本地手工（接入 iFinD/Wind/内部接口后可由端口带入）</div>` : '';
    const running = !!S.workflowRunning;
    root.innerHTML = `<div class="wf-form-head"><div class="wf-form-title"><h2>${esc(wf.name)}</h2><p>${esc(wf.desc || '')}</p></div>${outLabels}${portHtml}${apiHint}${basis}</div>${sections}${notes}
      <div class="form-actions">
        <button class="btn ghost" data-action="wf-reset" data-workflow="${esc(wf.id)}">重置</button>
        <button class="btn ghost" data-action="wf-sample" data-workflow="${esc(wf.id)}">${icon('sparkles', 14)} 示例</button>
        <span class="spacer"></span>
        <button class="btn primary" data-action="wf-run" data-workflow="${esc(wf.id)}" ${running ? 'disabled' : ''}>${running ? '<span class="spinner" style="width:12px;height:12px;border-width:1.5px"></span> 运行中…' : esc(spec.submitLabel || '运行工作流')}</button>
      </div>`;
  }

  function renderWorkflowResult() {
    const wf = currentWorkflow();
    const root = $('#wf-result-root'); if (!root) return;
    if (!wf) { root.innerHTML = workflowResultPlaceholder(); return; }
    const result = (S.workflowResults || {})[wf.id];
    if (!result) { root.innerHTML = workflowResultPlaceholder(); return; }
    if (result.ok === false) {
      const msg = result.error || '执行失败';
      root.innerHTML = `<div class="notice error">${icon('alert', 16)}<div><strong>执行失败</strong><div style="margin-top:2px">${esc(msg)}</div></div></div>`;
      return;
    }
    const verdict = result.verdict || {};
    const parts = [];
    parts.push(`<div class="wf-verdict ${esc(verdict.tone || 'neutral')}">
      <div class="wf-verdict-head"><span class="wf-verdict-label">${esc(verdict.label || '已完成')}</span><span class="wf-verdict-kind">规则化交易前核对 · 不自动下单</span></div>
      <p>${esc(verdict.summary || '')}</p>
    </div>`);
    if ((result.warnings || []).length) {
      parts.push(`<div class="notice warn">${icon('alert', 15)}<div><strong>提示（${result.warnings.length}）</strong><ul>${result.warnings.map((w) => `<li>${esc(w)}</li>`).join('')}</ul></div></div>`);
    }
    if ((result.metrics || []).length) {
      parts.push(`<div class="metric-grid">${result.metrics.map((m) => `<div class="metric-card"><div class="m-label">${esc(m.label)}</div><div class="m-value">${esc(m.value)}${m.unit ? `<span class="m-unit">${esc(m.unit)}</span>` : ''}</div></div>`).join('')}</div>`);
    }
    if ((result.checks || []).length) {
      const statusLabels = { good: '通过', bad: '需注意', neutral: '参考' };
      parts.push(`<div class="wf-checks"><div class="wf-section-title">核对清单</div>${result.checks.map((c) => `<div class="wf-check ${esc(c.status || 'neutral')}">
        <span class="wf-check-icon">${icon(c.status === 'good' ? 'check' : (c.status === 'bad' ? 'alert' : 'info'), 14)}</span>
        <div class="wf-check-body"><div class="wf-check-head"><strong>${esc(c.label || '')}</strong><span class="wf-check-status">${esc(statusLabels[c.status] || '参考')}</span></div>
        <div class="wf-check-detail">${esc(c.detail || '')}</div>${c.rule ? `<div class="wf-check-rule">${esc(c.rule)}</div>` : ''}</div>
      </div>`).join('')}</div>`);
    }
    (result.tables || []).forEach((tb) => {
      if (!tb || typeof tb !== 'object') return;
      const cols = tb.columns || [];
      const hl = new Set(tb.highlight_rows || []);
      const rows = tb.rows || [];
      const head = cols.map((c) => `<th class="${c.align === 'right' ? 'num' : ''}">${esc(c.label ?? c.key)}</th>`).join('');
      const body = rows.map((row, ri) => `<tr class="${hl.has(ri) ? 'hl' : ''}">${cols.map((c) => {
        const v = row[c.key] ?? '';
        return `<td class="${c.align === 'right' ? 'num' : ''}">${esc(v)}</td>`;
      }).join('')}</tr>`).join('');
      parts.push(`<div class="result-table-block"><div class="result-table-head"><h3>${esc(tb.title || '结果')}</h3><span class="badge">${rows.length} 行</span></div>${tb.note ? `<div class="table-note">${esc(tb.note)}</div>` : ''}<div class="table-wrap result-table-wrap"><table class="result-table"><thead><tr>${head}</tr></thead><tbody>${body || `<tr><td colspan="${cols.length || 1}" class="empty-cell">无数据行</td></tr>`}</tbody></table></div></div>`);
    });
    (result.textBlocks || []).forEach((tb, idx) => {
      parts.push(`<div class="output-block"><div class="output-head"><span>${esc(tb.title || '输出')}</span><button class="btn sm ghost" data-action="copy-wf-text" data-idx="${idx}">${icon('copy', 13)} 复制</button></div><pre class="output-pre">${esc(tb.text || '')}</pre></div>`);
    });
    if ((result.steps || []).length) {
      parts.push(`<div class="wf-trace"><span class="faint">执行链</span>${result.steps.map((st) => `<span class="wf-trace-step">${esc(st.title || st.tool || '步骤')}<em>${esc(st.tool || '')}</em></span>`).join('<span class="ss-arrow">→</span>')}</div>`);
    }
    if ((result.nextActions || []).length) {
      parts.push(`<div class="wf-next"><div class="wf-section-title">下一步（人工复核 / 操作）</div><div class="chips">${result.nextActions.map((a) => `<button class="btn sm" data-action="open-tool" data-tool="${esc(a.tool)}">${esc(a.label || toolName(a.tool))} ${icon('chevronRight', 12)}</button>`).join('')}</div></div>`);
    }
    if ((result.notes || []).length) {
      parts.push(`<div class="spec-notes"><div class="spec-notes-title">${icon('info', 13)} 口径与限制</div><ul>${result.notes.map((n) => `<li>${esc(n)}</li>`).join('')}</ul></div>`);
    }
    if (!parts.length) parts.push(`<div class="notice info">${icon('check', 15)}<div>已完成，没有可显示的结果。</div></div>`);
    root.innerHTML = parts.join('');
  }

  function renderFormFor(id) {
    if (String(id).startsWith('wf:')) {
      if (S.page === 'scenarios') { renderWorkflowForm(); renderWorkflowResult(); }
    } else {
      renderNativeForm(id);
    }
  }

  async function runWorkflow(id, opts = {}) {
    if (S.workflowRunning) return;
    const wf = currentWorkflow(id); if (!wf) return;
    const key = wfKey(id);
    try { await ensureWorkflowSpec(id); } catch (err) { toast(err.message || '加载工作流失败', 'error'); return; }
    S.workflowRunning = true;
    if (S.page === 'scenarios' && S.workflowId === id) renderWorkflowForm();
    try {
      const res = await api('/api/workflows/' + encodeURIComponent(id) + '/run', { method: 'POST', body: currentForm(key) });
      S.workflowResults[id] = res;
      if (res && res.ok === false) toast(res.error || '工作流执行失败', 'error');
      else if (!opts.silent) toast('工作流完成：' + ((res && res.verdict && res.verdict.label) || wf.name));
    } catch (err) {
      S.workflowResults[id] = { ok: false, error: err.message || '工作流执行失败' };
      toast(err.message || '工作流执行失败', 'error');
    } finally {
      S.workflowRunning = false;
      if (S.page === 'scenarios' && S.workflowId === id) { renderWorkflowForm(); renderWorkflowResult(); }
    }
  }

  async function selectWorkflow(id) {
    if (!currentWorkflow(id)) return;
    S.workflowId = id;
    try { await ensureWorkflowSpec(id); } catch (err) { toast(err.message || '加载工作流失败', 'error'); return; }
    if (S.page === 'scenarios') render();
  }

  async function openWorkflow(id) {
    if (!currentWorkflow(id)) return;
    S.scenario = null; S.workflowId = id;
    try { await ensureWorkflowSpec(id); } catch (err) { toast(err.message || '加载工作流失败', 'error'); return; }
    if (location.hash !== '#/scenarios') location.hash = '#/scenarios'; else render();
  }

  function renderData() {
    ensureProviders().then(() => { if (S.page === 'data') { const el = $('#provider-list'); if (el) el.innerHTML = providersHtml(); } });
    ensureInbox().then(() => { if (S.page === 'data') { const el = $('#inbox-list'); if (el) el.innerHTML = inboxHtml(); } });
    return `
      <div class="page">
        ${pageBanner()}
        <div class="page-head"><div><h1>数据与接口</h1><p>本地收件箱沉淀手工内容；数据源能力清单告诉你：每个终端/接口接通后能做什么。</p></div></div>
        <div class="data-grid">
          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>本地收件箱</h3><span class="badge">SQLite · 仅本机</span></div>
            <p class="muted" style="font-size:12.5px;margin:2px 0 12px">把询价行、聊天记录或公告片段先存进来；后续场景包/数据适配器可直接读取。所有内容只保存在本机。</p>
            <form id="inbox-form" class="inbox-form" autocomplete="off">
              <div class="row">
                <input class="input" id="inbox-title" type="text" placeholder="标题（可选）" maxlength="120" style="flex:1" />
                <select class="input" id="inbox-kind" style="width:118px"><option value="text">文本</option><option value="quote">询价行</option><option value="chat">聊天记录</option><option value="notice">公告片段</option></select>
              </div>
              <textarea class="input" id="inbox-text" placeholder="粘贴内容，例如一行询价 / 一段成交聊天 / 一条发行公告…" required></textarea>
              <div style="display:flex;justify-content:space-between;align-items:center"><span class="faint" style="font-size:11.5px">内容不会离开本机</span><button class="btn primary" type="submit">${icon('inbox', 15)} 存入收件箱</button></div>
            </form>
            <div style="margin-top:14px"><div class="panel-title-row"><h3 style="font-size:12.5px">最近条目</h3><button class="link-btn" data-action="refresh-inbox">${icon('refresh', 12)}</button></div><div id="inbox-list"><div class="empty"><span class="spinner"></span></div></div></div>
          </section>
          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>数据源与终端能力</h3><span class="badge">自动探测 · 不联网</span></div>
            <p class="muted" style="font-size:12.5px;margin:2px 0 12px">真实接入前先看清每个来源能提供什么；需要授权的会在配置账号/Token 后变为可用。</p>
            <div class="provider-list" id="provider-list">${S.providers ? providersHtml() : '<div class="empty"><span class="spinner"></span></div>'}</div>
          </section>
        </div>
      </div>`;
  }
  function providersHtml() {
    const ps = S.providers?.providers || [];
    if (!ps.length) return `<div class="empty"><strong>暂无数据源</strong></div>`;
    return ps.map((p) => `
      <article class="provider-card">
        <div class="provider-card-head"><span class="provider-card-name">${esc(p.name)}</span>${providerStatusBadge(p.status)}${(p.platforms || []).map((pl) => `<span class="badge">${esc(pl)}</span>`).join('')}</div>
        <p class="provider-card-desc">${esc(p.summary || '')}</p>
        ${(p.capabilities || []).length ? `<div class="provider-caps">${p.capabilities.map((c) => `<span class="cap">${esc(c)}</span>`).join('')}</div>` : ''}
        ${(p.setup || []).length ? `<ul class="provider-setup">${p.setup.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>` : ''}
        <div class="provider-foot">${p.docs ? `<a href="${esc(p.docs)}" target="_blank" rel="noreferrer">官方文档 ${icon('arrowUpRight', 11)}</a>` : ''}${p.mcp ? `<span>MCP：${esc(p.mcp)}</span>` : ''}</div>
      </article>`).join('');
  }
  function inboxHtml() {
    const items = S.inbox || [];
    if (!items.length) return `<div class="empty">${icon('inbox', 22)}<strong>收件箱是空的</strong><span>先存一条询价行或聊天记录试试。</span></div>`;
    return items.map((it) => `
      <div class="inbox-item">
        <div class="inbox-item-head"><span class="badge accent">${esc(it.kind || 'text')}</span><span class="inbox-item-title">${esc(it.title || '未命名内容')}</span><span class="inbox-item-time">${relTime(it.created_at)}</span></div>
        <div class="inbox-item-text">${esc(it.payload || '')}</div>
        <div class="inbox-item-actions"><button class="btn sm ghost" data-action="copy-inbox" data-id="${it.id}">${icon('copy', 13)} 复制</button><button class="btn sm ghost danger" data-action="delete-inbox" data-id="${it.id}">${icon('trash', 13)} 删除</button></div>
      </div>`).join('');
  }

  function renderSettings() {
    const sd = S.settingsData;
    if (!sd) {
      ensureSettings().then(() => { if (S.page === 'settings') render(); }).catch((e) => toast(e.message, 'error'));
      return `<div class="page"><div class="empty"><span class="spinner lg"></span><strong>正在读取设置…</strong></div></div>`;
    }
    const upd = sd.settings?.update || {};
    const u = S.state?.update || {};
    const ocr = sd.native?.ocr || { available: false, error: '', engines: [], configured: 'auto', options: [] };
    const ocrEngines = Array.isArray(ocr.engines) ? ocr.engines : [];
    const ocrOpts = (Array.isArray(ocr.options) && ocr.options.length) ? ocr.options : [{ value: 'auto', label: '自动' }];
    const ocrOptions = ocrOpts.map((o) => `<option value="${esc(o.value)}" ${String(o.value) === String(ocr.configured || 'auto') ? 'selected' : ''}>${esc(o.label)}</option>`).join('');
    const ocrLabel = (id) => ({ vision: 'Apple Vision（macOS 自带）', rapidocr: 'RapidOCR（开源 PP-OCR）' }[id] || id || '未就绪');
    const ocrStatusText = ocr.available ? `当前使用：${ocrLabel(ocr.engine)}` : (ocr.error || '未就绪');
    const themeBtn = (val, label) => `<button class="chip ${S.theme === val ? 'active' : ''}" data-action="set-theme" data-theme-val="${val}">${esc(label)}</button>`;
    const row = (name, desc, control) => `<div class="setting-row"><div class="setting-info"><div class="setting-name">${esc(name)}</div><div class="setting-desc">${esc(desc)}</div></div><div class="setting-control">${control}</div></div>`;
    const sw = (key, on) => `<button class="switch ${on ? 'on' : ''}" data-setting-toggle="${key}" role="switch" aria-checked="${on ? 'true' : 'false'}"></button>`;
    return `
      <div class="page">
        ${pageBanner()}
        <div class="page-head"><div><h1>设置</h1><p>外观、自动更新、本机运行与关于。全部设置保存在本机。</p></div></div>
        <div class="settings-grid">
          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>外观</h3><span class="badge">跟随系统 / 浅色 / 深色</span></div>
            ${row('主题', '界面配色；默认跟随系统。所有页面（含 13 个原生工具）共用同一套设计变量。', `<div class="chips">${themeBtn('system', '跟随系统')}${themeBtn('light', '浅色')}${themeBtn('dark', '深色')}</div>`)}
          </section>
          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>自动更新</h3><span class="badge ${u.staged ? 'accent' : ''}">当前 v${esc(sd.version)}${u.staged ? ` → v${esc(u.stagedVersion || u.latest)}` : (u.hasUpdate ? ` → v${esc(u.latest)}` : '')}</span></div>
            ${row('启用自动更新', '从 GitHub Releases 检查新版本；GitHub 检查或下载失败时自动回退 GitCode 备用仓库；不会阻断离线使用。', sw('enabled', upd.enabled !== false))}
            ${row('启动时检查', '每次启动工作台时检查一次更新。', sw('checkOnLaunch', upd.checkOnLaunch !== false))}
            ${row('页面访问时检查', '每次打开/刷新页面时检查（服务端按间隔节流）。', sw('checkOnVisit', upd.checkOnVisit !== false))}
            ${row('自动下载并校验', '发现新版本后自动下载并校验 SHA-256。', sw('autoStage', upd.autoStage !== false))}
            ${row('自动应用并重启服务', '下载校验完成后自动替换本地代码并重启后台服务，无需重启电脑；页面会自动刷新。关闭后新版本只暂存，待下次启动生效。', sw('autoApply', upd.autoApply !== false))}
            ${row('GitCode 备用仓库（可选）', 'GitHub 检查失败或更新包下载失败时，从该 GitCode 仓库读取 Release 与源码归档作为备用更新源（需仓库 Release 说明含 SHA-256 标记，随官方发布脚本自动生成）。留空则禁用备用源。', `<input class="input" type="text" data-setting-text="gitcodeRepo" value="${esc(upd.gitcodeRepo || '')}" placeholder="Keen-neeK/fixed-income-workbench-v2" spellcheck="false" autocomplete="off" />`)}
            ${row('更新镜像地址（可选）', '直连 GitHub 慢时填写静态镜像目录（如 https://your-mirror.example/fiw2/）或模板（含 {asset}）；先试镜像，SHA-256 校验失败或不可用时自动回退 GitHub 与 GitCode。', `<input class="input" type="text" data-setting-text="mirror" value="${esc(upd.mirror || '')}" placeholder="https://your-mirror.example/fiw2/" spellcheck="false" autocomplete="off" />`)}
            ${row('检查间隔（分钟）', '页面访问和后台预下载的最小检查间隔（后台按此间隔检查并提前下载）。', `<input class="input num-input" type="number" min="5" max="1440" step="1" data-setting-number="checkIntervalMinutes" value="${Number(upd.checkIntervalMinutes ?? 30)}" />`)}
            <div class="setting-row">
              <div class="setting-info"><div class="setting-name">更新状态</div><div class="setting-desc">仓库 <span class="mono">${esc(upd.repo || '')}</span><br/>${u.checkedAt ? `上次检查：${fmtDateTime(u.checkedAt)}` : '尚未检查'}${u.error ? ` · <span style="color:var(--red)">${esc(u.error)}</span>` : ''}${u.staged ? (updateAutoApplying(u) ? ' · 新版本正在自动应用并重启本地服务…' : ' · 新版本已暂存，重启工作台或重新打开应用后生效') : ''}</div></div>
              <div class="setting-control"><button class="btn" data-action="refresh-update">${icon('refresh', 14)} 检查更新</button>${(u.hasUpdate || u.staged) ? `<button class="btn primary" data-action="apply-update">${icon('download', 14)} 立即更新</button>` : ''}${u.htmlUrl ? `<a class="btn ghost" href="${esc(u.htmlUrl)}" target="_blank" rel="noreferrer">${icon('external', 14)} Releases</a>` : ''}</div>
            </div>
          </section>
          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>本机运行</h3><span class="badge">原生工具 · 离线</span></div>
            <dl class="kv">
              <dt>原生工具</dt><dd>${esc(String(sd.native?.count ?? S.native.length))} 个 · 全部在本进程内计算，无需启动子服务</dd>
              <dt>OCR 引擎</dt><dd>${ocr.available ? `<span style="color:var(--green)">${esc(ocrLabel(ocr.engine))} 可用</span>（可选；用于投标簿记 / 报价要素截图）` : '<span style="color:var(--orange)">未就绪</span>（可选；文本与表格方式照常可用）'}</dd>
              <dt>数据目录</dt><dd class="mono">${esc(sd.paths.home)}</dd>
              <dt>本地数据库</dt><dd class="mono">${esc(sd.paths.data)}${'\\'}workbench.db</dd>
              <dt>产物归档</dt><dd class="mono">${esc(sd.paths.home)}${'\\'}exports</dd>
            </dl>
          </section>
          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>OCR 截图识别</h3><span class="badge ${ocr.available ? 'accent' : ''}">可选 · 多引擎</span></div>
            <p class="muted" style="font-size:12.5px;margin:2px 0 12px">用于投标簿记 / 报价要素的截图识别；可切换引擎，文本与表格方式不受影响。</p>
            ${row('识别引擎', '自动：macOS 优先使用系统自带 Apple Vision（免安装）；其他平台或需要离线开源引擎时使用 RapidOCR（可选环境：python scripts/setup_envs.py --env ocr）。', `<select class="input" data-setting-ocr-engine>${ocrOptions}</select>`)}
            <div class="setting-row">
              <div class="setting-info"><div class="setting-name">当前状态</div><div class="setting-desc">${ocr.available ? `当前生效：${esc(ocrLabel(ocr.engine))}` : `<span style="color:var(--orange)">未就绪：${esc(ocr.error || '')}</span>`}<br/>${ocrEngines.map((e) => `${esc(e.name)}：${e.available ? '可用' : '不可用'}${e.error ? '（' + esc(e.error) + '）' : ''}`).join('<br/>')}</div></div>
              <div class="setting-control"><span class="badge ${ocr.available ? 'accent' : ''}">${esc(ocrStatusText)}</span></div>
            </div>
          </section>
          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>关于</h3><span class="badge">v${esc(sd.version)}</span></div>
            <p class="muted" style="font-size:12.5px;line-height:1.7;margin:2px 0 10px">固收工作台 V2 将 13 个固收工具全部原生重写：统一设计系统、统一表单与结果视图、统一复制/导出交互；支持本地收件箱、场景工作流、数据源能力目录、外接 Provider 协议与 MCP 桥。</p>
            <dl class="kv"><dt>当前版本</dt><dd>v${esc(sd.version)}</dd><dt>平台</dt><dd>${esc(S.state?.platform || '')}（macOS 优先）</dd><dt>更新仓库</dt><dd class="mono">${esc(upd.repo || '')}</dd><dt>MCP 桥</dt><dd class="mono">python -m app.mcp_server</dd></dl>
          </section>
        </div>
      </div>`;
  }

  // ---------------------------------------------------------------- native tools: form & result
  function fieldLabel(f) {
    return `<label class="field-label">${esc(f.label || f.key)}${f.required ? ' <span class="req">*</span>' : ''}${f.hint ? `<span class="field-hint">${esc(f.hint)}</span>` : ''}</label>`;
  }

  function fieldHtml(f, value, toolId) {
    const key = f.key;
    const kind = f.type || 'text';
    if (kind === 'textarea') {
      return `<div class="field field-wide" data-field-wrap="${esc(key)}">${fieldLabel(f)}<textarea class="input" rows="${f.rows || 4}" data-field="${esc(key)}" placeholder="${esc(f.placeholder || '')}">${esc(value ?? '')}</textarea></div>`;
    }
    if (kind === 'select') {
      const options = (f.options || []).map((o) => `<option value="${esc(o.value)}" ${String(o.value) === String(value ?? f.default ?? '') ? 'selected' : ''}>${esc(o.label)}</option>`).join('');
      return `<div class="field" data-field-wrap="${esc(key)}">${fieldLabel(f)}<select class="input" data-field="${esc(key)}">${options}</select></div>`;
    }
    if (kind === 'bool') {
      return `<div class="field field-bool" data-field-wrap="${esc(key)}"><label class="bool-label"><input type="checkbox" data-field="${esc(key)}" ${value ? 'checked' : ''}/> <span>${esc(f.label || key)}</span></label>${f.hint ? `<div class="field-hint">${esc(f.hint)}</div>` : ''}</div>`;
    }
    if (kind === 'number') {
      return `<div class="field" data-field-wrap="${esc(key)}">${fieldLabel(f)}<input class="input" type="number" step="${esc(f.step ?? 'any')}" data-field="${esc(key)}" value="${esc(value ?? '')}" placeholder="${esc(f.placeholder || '')}" /></div>`;
    }
    if (kind === 'date') {
      return `<div class="field" data-field-wrap="${esc(key)}">${fieldLabel(f)}<input class="input" type="date" data-field="${esc(key)}" value="${esc(value ?? '')}" /></div>`;
    }
    if (kind === 'file') {
      const v = value && value.name ? `<span class="file-chip">${icon('check', 12)} ${esc(value.name)}</span>` : '<span class="faint">未选择文件</span>';
      return `<div class="field field-wide" data-field-wrap="${esc(key)}">${fieldLabel(f)}<div class="file-drop"><label class="btn sm">${icon('upload', 14)} 选择文件<input type="file" hidden accept="${esc(f.accept || '.xlsx,.csv')}" data-file-field="${esc(key)}" /></label><span class="file-name" data-file-label="${esc(key)}">${v}</span></div></div>`;
    }
    if (kind === 'image' || kind === 'images') {
      const list = kind === 'images' ? (Array.isArray(value) ? value : []) : (value && value.name ? [value] : []);
      const chips = list.map((im, i) => `<span class="file-chip">${esc(im.name || 'image')} <button class="chip-x" data-action="drop-image" data-tool="${esc(toolId)}" data-field="${esc(key)}" data-index="${i}" title="移除">×</button></span>`).join('');
      return `<div class="field field-wide" data-field-wrap="${esc(key)}">${fieldLabel(f)}<div class="file-drop"><label class="btn sm">${icon('upload', 14)} 选择图片<input type="file" hidden accept="${esc(f.accept || 'image/*')}" ${kind === 'images' ? 'multiple' : ''} data-image-field="${esc(key)}" /></label><div class="file-chips">${chips || '<span class="faint">未选择图片</span>'}</div></div></div>`;
    }
    if (kind === 'table') {
      return tableFieldHtml(f, Array.isArray(value) ? value : [], toolId);
    }
    return `<div class="field" data-field-wrap="${esc(key)}">${fieldLabel(f)}<input class="input" type="text" data-field="${esc(key)}" value="${esc(value ?? '')}" placeholder="${esc(f.placeholder || '')}" /></div>`;
  }

  function tableFieldHtml(f, rows, toolId) {
    const cols = f.columns || [];
    const key = f.key;
    const head = cols.map((c) => `<th>${esc(c.label || c.key)}</th>`).join('') + '<th class="th-del"></th>';
    const body = rows.map((row, ri) => `<tr>${cols.map((c) => {
      const val = row[c.key] ?? '';
      if (c.type === 'select') {
        const opts = (c.options || []).map((o) => `<option value="${esc(o.value)}" ${String(o.value) === String(val) ? 'selected' : ''}>${esc(o.label)}</option>`).join('');
        return `<td><select class="cell-input" data-table-tool="${esc(toolId)}" data-table-key="${esc(key)}" data-row="${ri}" data-col="${esc(c.key)}">${opts}</select></td>`;
      }
      return `<td><input class="cell-input" type="${c.type === 'number' ? 'number' : (c.type === 'date' ? 'date' : 'text')}" step="any" data-table-tool="${esc(toolId)}" data-table-key="${esc(key)}" data-row="${ri}" data-col="${esc(c.key)}" value="${esc(val)}" /></td>`;
    }).join('')}<td class="td-del"><button class="icon-btn sm" data-action="del-row" data-tool="${esc(toolId)}" data-field="${esc(key)}" data-row="${ri}" title="删除该行">${icon('x', 14)}</button></td></tr>`).join('');
    const importBtn = f.import ? `<label class="btn sm ghost">${icon('upload', 13)} 导入 Excel/CSV<input type="file" hidden accept=".xlsx,.csv" data-import-field="${esc(key)}" data-tool="${esc(toolId)}" /></label>` : '';
    return `<div class="field table-field field-wide" data-field-wrap="${esc(key)}">
      ${fieldLabel(f)}
      <div class="table-wrap"><table class="edit-table"><thead><tr>${head}</tr></thead><tbody>${body || `<tr><td colspan="${cols.length + 1}" class="empty-cell">暂无数据行，可添加或导入</td></tr>`}</tbody></table></div>
      <div class="table-actions"><button class="btn sm" data-action="add-row" data-tool="${esc(toolId)}" data-field="${esc(key)}">${icon('plus', 13)} 添加一行</button>${importBtn}</div>
    </div>`;
  }

  function renderNativeForm(toolId) {
    const spec = currentSpec(toolId); const form = currentForm(toolId);
    const root = $('#native-form-root'); if (!spec || !root) return;
    const sections = (spec.sections || []).map((sec) => `
      <section class="form-section">
        <div class="form-section-head"><h3>${esc(sec.title || '')}</h3>${sec.desc ? `<p>${esc(sec.desc)}</p>` : ''}</div>
        <div class="field-grid">${(sec.fields || []).map((f) => fieldHtml(f, form[f.key], toolId)).join('')}</div>
      </section>`).join('');
    const notes = (spec.notes || []).length ? `<div class="spec-notes"><div class="spec-notes-title">${icon('info', 13)} 说明</div><ul>${spec.notes.map((n) => `<li>${esc(n)}</li>`).join('')}</ul></div>` : '';
    const ocrWarn = (toolId === 'bidbook' || toolId === 'quoteline') && S.ocr[toolId] && !S.ocr[toolId].available
      ? `<div class="notice warn" style="margin:0 0 4px">${icon('alert', 14)}<div>OCR 引擎未就绪：截图识别暂不可用；文本/表格方式照常可用。${S.ocr[toolId].error ? `<div class="faint" style="font-size:11px;margin-top:2px">${esc(S.ocr[toolId].error)}</div>` : ''}</div></div>` : '';
    const actionBtn = spec.action ? `<button class="btn" data-action="native-action" data-tool="${esc(toolId)}" data-key="${esc(spec.action.key)}">${icon('sparkles', 14)} ${esc(spec.action.label || '执行')}</button>` : '';
    const running = !!S.running[toolId];
    root.innerHTML = `${ocrWarn}${sections}${notes}
      <div class="form-actions">
        <button class="btn ghost" data-action="native-reset" data-tool="${esc(toolId)}">清空</button>
        <button class="btn ghost" data-action="native-sample" data-tool="${esc(toolId)}">${icon('sparkles', 14)} 示例</button>
        <span class="spacer"></span>
        ${actionBtn}
        <button class="btn primary" id="native-submit" data-action="native-submit" data-tool="${esc(toolId)}" ${running ? 'disabled' : ''}>${running ? '<span class="spinner" style="width:12px;height:12px;border-width:1.5px"></span> 计算中…' : esc(spec.submitLabel || '提交')}</button>
      </div>`;
  }

  function renderNativeResult(toolId) {
    const root = $('#native-result-root'); if (!root) return;
    const spec = currentSpec(toolId) || {};
    const result = S.results[toolId];
    if (!result) {
      root.innerHTML = `<div class="empty result-empty">${icon('sparkles', 26)}<strong>结果将显示在这里</strong><span>在左侧填写参数（或点「示例」自动填入并运行），然后点击「${esc(spec.submitLabel || '提交')}」。</span></div>`;
      return;
    }
    if (result.ok === false) {
      const msg = result.error || (result.errors && result.errors.join('；')) || '执行失败';
      root.innerHTML = `<div class="notice error">${icon('alert', 16)}<div><strong>执行失败</strong><div style="margin-top:2px">${esc(msg)}</div></div></div>`;
      return;
    }
    const parts = [];
    if ((result.metrics || []).length) {
      parts.push(`<div class="metric-grid">${result.metrics.map((m) => `<div class="metric-card"><div class="m-label">${esc(m.label)}</div><div class="m-value">${esc(m.value)}${m.unit ? `<span class="m-unit">${esc(m.unit)}</span>` : ''}</div></div>`).join('')}</div>`);
    }
    if ((result.warnings || []).length) {
      parts.push(`<div class="notice warn">${icon('alert', 15)}<div><strong>提示（${result.warnings.length}）</strong><ul>${result.warnings.map((w) => `<li>${esc(w)}</li>`).join('')}</ul></div></div>`);
    }
    if ((result.textBlocks || []).length) {
      result.textBlocks.forEach((tb, idx) => {
        parts.push(`<div class="output-block"><div class="output-head"><span>${esc(tb.title || '输出')}</span><button class="btn sm ghost" data-action="copy-text" data-tool="${esc(toolId)}" data-idx="${idx}">${icon('copy', 13)} 复制</button></div><pre class="output-pre">${esc(tb.text || '')}</pre></div>`);
      });
    } else if (result.text) {
      parts.push(`<div class="output-block"><div class="output-head"><span>输出</span><button class="btn sm ghost" data-action="copy-text" data-tool="${esc(toolId)}" data-idx="-1">${icon('copy', 13)} 复制</button></div><pre class="output-pre">${esc(result.text)}</pre></div>`);
    }
    (result.tables || []).forEach((tb, ti) => {
      const cols = tb.columns || [];
      const hl = new Set(tb.highlight_rows || []);
      const rows = tb.rows || [];
      const head = cols.map((c) => `<th class="${c.align === 'right' ? 'num' : ''}">${esc(c.label ?? c.key)}</th>`).join('');
      const body = rows.map((row, ri) => `<tr class="${hl.has(ri) ? 'hl' : ''}">${cols.map((c) => {
        const v = row[c.key] ?? '';
        return `<td class="${c.align === 'right' ? 'num' : ''}">${esc(v)}</td>`;
      }).join('')}</tr>`).join('');
      parts.push(`<div class="result-table-block"><div class="result-table-head"><h3>${esc(tb.title || '结果')}</h3><span class="badge">${rows.length} 行</span></div>${tb.note ? `<div class="table-note">${esc(tb.note)}</div>` : ''}${tb.highlight_note ? `<div class="table-note">${esc(tb.highlight_note)}</div>` : ''}<div class="table-wrap result-table-wrap"><table class="result-table"><thead><tr>${head}</tr></thead><tbody>${body || `<tr><td colspan="${cols.length || 1}" class="empty-cell">无数据行</td></tr>`}</tbody></table></div></div>`);
    });
    if ((result.outputs || []).length) {
      const savedNote = (result.saved || []).length ? `<div class="faint" style="font-size:11px;margin-top:4px">已归档到本机 exports 目录：${esc((result.saved || []).join('、'))}</div>` : '';
      parts.push(`<div class="outputs-row">${result.outputs.map((o, i) => `<button class="btn" data-action="download-output" data-tool="${esc(toolId)}" data-idx="${i}">${icon('download', 14)} ${esc(o.name || '下载')}</button>`).join('')}<span class="faint" style="font-size:11.5px">${esc((result.saved || []).length ? '已自动归档一份到本机' : '')}</span></div>${savedNote}`);
    }
    if (!parts.length) parts.push(`<div class="notice info">${icon('check', 15)}<div>已完成，没有可显示的结果。</div></div>`);
    root.innerHTML = parts.join('');
  }

  async function openNativeTool(id) {
    const basic = nativeById(id) || { id, name: id, en: '', desc: '' };
    if (S.page !== 'tool' || S.toolId !== id) {
      S.page = 'tool'; S.toolId = id;
    }
    render();
    if (!S.specs[id]) {
      try {
        await ensureSpec(id);
      } catch (err) {
        toast(err.message || '加载工具失败', 'error');
        return;
      }
      if (S.page === 'tool' && S.toolId === id) render();
    }
  }

  function scenarioStripHtml() {
    const sc = S.scenario; if (!sc) return '';
    const steps = sc.steps || [];
    const done = steps.filter((st) => S.results[st.tool] && S.results[st.tool].ok).length;
    const chips = steps.map((st, i) => {
      const r = S.results[st.tool]; const cls = r ? (r.ok ? 'done' : 'failed') : 'pending';
      const mark = r ? (r.ok ? '✓' : '!') : String(i + 1);
      return `<button class="ss-step ${cls} ${S.toolId === st.tool ? 'current' : ''}" data-action="scenario-step" data-tool="${esc(st.tool)}" title="${esc(st.detail || '')}"><span class="ss-mark">${mark}</span><span class="ss-step-title">${esc(st.title || toolName(st.tool))}</span><span class="ss-step-tool">${esc(toolName(st.tool))}</span></button>`;
    }).join('<span class="ss-arrow">→</span>');
    return `<div class="scenario-strip panel">
      <div class="ss-head">${icon('layers', 16)}<div class="ss-title"><strong>${esc(sc.name)}</strong><span>演练模式 · 各步骤已用工具内置示例自动填充并运行；换真实数据请在工具里修改后重新提交。</span></div>
        <div class="ss-actions"><button class="btn sm ghost" data-action="scenario-rerun">重新演练</button><button class="btn sm ghost" data-action="scenario-exit">退出演练</button></div></div>
      <div class="ss-steps">${chips}</div>
      <div class="ss-foot"><span>${done}/${steps.length} 步已有结果</span><span>示例数据仅用于演示流程，不代表真实交易。</span></div>
    </div>`;
  }

  async function startScenario(scenarioId) {
    const sc = (S.scenarios || []).find((s) => s.id === scenarioId);
    if (!sc) { toast('场景不存在', 'error'); return; }
    S.scenario = sc;
    toast(`场景演练开始：${sc.name}`);
    const tools = [];
    for (const st of sc.steps || []) if (st.tool && !tools.includes(st.tool)) tools.push(st.tool);
    for (const tid of tools) {
      try {
        const spec = await ensureSpec(tid);
        S.forms[tid] = deep(spec.sample || spec.defaults || {});
        S.results[tid] = await api('/api/native/tool/' + encodeURIComponent(tid) + '/run', { method: 'POST', body: currentForm(tid) });
      } catch (err) {
        S.results[tid] = { ok: false, error: err.message || '运行失败' };
      }
    }
    const first = (sc.steps || [])[0];
    if (first) await openNativeTool(first.tool); else render();
    toast('场景演练完成：各步骤已填入示例并运行，可点击步骤查看结果');
  }

  function renderNativeWorkspace() {
    const id = S.toolId;
    const t = nativeById(id) || currentSpec(id) || { id, name: '工具', en: '', desc: '', icon: 'grid' };
    const spec = currentSpec(id);
    return `
      <div class="page native-page">
        ${pageBanner()}
        ${S.scenario ? scenarioStripHtml() : ''}
        <div class="native-head">
          ${toolTile(t, 44)}
          <div class="native-head-text"><div class="native-title"><h1>${esc(t.name)}</h1><span class="badge accent">V2 原生</span><span class="badge">${esc(t.group || '')}</span></div><p>${esc(spec?.intro || t.desc || '')}</p></div>
          <button class="btn ghost sm" data-action="nav" data-hash="#/tools">${icon('chevronLeft', 13)} 全部工具</button>
        </div>
        <div class="native-layout">
          <section class="panel native-form-panel" id="native-form-root"><div class="empty"><span class="spinner"></span></div></section>
          <section class="panel native-result-panel" id="native-result-root"><div class="empty result-empty">${icon('sparkles', 26)}<strong>结果将显示在这里</strong><span>填写参数后提交即可看到结果。</span></div></section>
        </div>
      </div>`;
  }

  // form field helpers
  function setField(toolId, key, value) {
    if (!S.forms[toolId]) S.forms[toolId] = {};
    S.forms[toolId][key] = value;
  }
  function fieldSpec(toolId, key) {
    const spec = currentSpec(toolId); if (!spec) return null;
    for (const sec of spec.sections || []) for (const f of sec.fields || []) if (f.key === key) return f;
    return null;
  }
  async function runNativeTool(toolId, opts = {}) {
    if (S.running[toolId]) return;
    S.running[toolId] = true;
    if (S.page === 'tool' && S.toolId === toolId) { const btn = $('#native-submit'); if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner" style="width:12px;height:12px;border-width:1.5px"></span> 计算中…'; } }
    try {
      const res = await api('/api/native/tool/' + encodeURIComponent(toolId) + '/run', { method: 'POST', body: currentForm(toolId) });
      S.results[toolId] = res;
      if (S.page === 'tool' && S.toolId === toolId) { renderNativeResult(toolId); revealResultIfHidden(); }
      if (res.ok === false) toast(res.error || '执行失败', 'error');
      else if (!opts.silent) toast('已完成');
    } catch (err) {
      S.results[toolId] = { ok: false, error: err.message || '执行失败' };
      if (S.page === 'tool' && S.toolId === toolId) { renderNativeResult(toolId); revealResultIfHidden(); }
      toast(err.message || '执行失败', 'error');
    } finally {
      S.running[toolId] = false;
      if (S.page === 'tool' && S.toolId === toolId) { const btn = $('#native-submit'); if (btn) { const spec = currentSpec(toolId) || {}; btn.disabled = false; btn.innerHTML = esc(spec.submitLabel || '提交'); } }
    }
  }

  function revealResultIfHidden() {
    const rp = $('#native-result-root'); const content = $('#content');
    if (!rp || !content) return;
    const cr = content.getBoundingClientRect(); const rr = rp.getBoundingClientRect();
    if (rr.top < cr.top - 4) { try { rp.scrollIntoView({ block: 'start', behavior: 'smooth' }); } catch (e) { /* ignore */ } }
  }
  function downloadOutput(toolId, idx) {
    const res = S.results[toolId]; const out = res && res.outputs && res.outputs[idx]; if (!out) return;
    try {
      const bin = atob(out.base64 || '');
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      const blob = new Blob([bytes], { type: out.mime || 'application/octet-stream' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a'); a.href = url; a.download = out.name || 'download'; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      toast('已开始下载：' + (out.name || '文件'));
    } catch (e) { toast('下载失败：' + e.message, 'error'); }
  }
  async function copyText(text, msg = '已复制') {
    try { await navigator.clipboard.writeText(text); toast(msg); }
    catch (e) {
      try { const ta = document.createElement('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0'; document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove(); toast(msg); }
      catch (e2) { toast('复制失败，请手动选择文本', 'error'); }
    }
  }

  // ---------------------------------------------------------------- overlays
  function paletteItems() {
    const q = S.paletteQuery.trim().toLowerCase();
    const items = [];
    for (const p of PAGES) items.push({ group: '页面', label: p.label, sub: p.sub, icon: p.icon, hash: p.hash });
    for (const t of S.native) items.push({ group: '工具', label: t.name, sub: t.group || '', icon: t.icon || 'grid', tool: t.id });
    for (const w of S.workflows || []) items.push({ group: '工作流', label: w.name, sub: w.tagline || '', icon: w.icon || 'layers', wf: w.id });
    for (const sc of S.scenarios || []) items.push({ group: '演练', label: sc.name, sub: sc.tagline || '', icon: 'layers', hash: '#/scenarios' });
    if (!q) return items;
    return items.filter((it) => `${it.label} ${it.sub || ''}`.toLowerCase().includes(q));
  }
  function paletteListHtml(items) {
    if (!items.length) return `<div class="empty" style="padding:22px"><span>没有匹配结果</span></div>`;
    let lastGroup = null, html = '';
    items.forEach((it, i) => {
      if (it.group !== lastGroup) { html += `<div class="palette-group">${esc(it.group)}</div>`; lastGroup = it.group; }
      html += `<div class="palette-item ${i === S.paletteSel ? 'sel' : ''}" data-palette-index="${i}">${icon(it.icon, 16)}<span>${esc(it.label)}</span><span class="pi-sub">${esc(it.sub || '')}</span></div>`;
    });
    return html;
  }
  function renderPalette() {
    const items = paletteItems();
    if (S.paletteSel >= items.length) S.paletteSel = Math.max(0, items.length - 1);
    const old = $('#palette-root');
    if (!S.paletteOpen) { if (old) old.remove(); return; }
    const focusId = document.activeElement && document.activeElement.id === 'palette-input';
    const html = `<div class="palette-backdrop" id="palette-root"><div class="palette" role="dialog" aria-label="命令面板">
        <div class="palette-input">${icon('search', 17)}<input id="palette-input" type="text" placeholder="搜索工具、页面、场景…" value="${esc(S.paletteQuery)}" autocomplete="off" spellcheck="false" /><span class="kbd">Esc</span></div>
        <div class="palette-list" id="palette-list">${paletteListHtml(items)}</div>
        <div class="palette-foot"><span><span class="kbd">↑</span> <span class="kbd">↓</span> 选择</span><span><span class="kbd">↵</span> 打开</span><span><span class="kbd">${modKey} K</span> 呼出</span></div>
      </div></div>`;
    let root = old;
    if (!root) { const wrap = document.createElement('div'); wrap.id = 'palette-root'; document.body.appendChild(wrap); root = wrap; }
    root.innerHTML = html;
    if (focusId || !old) { const inp = $('#palette-input'); if (inp) { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); } }
  }
  function paletteChoose(index) {
    const items = paletteItems(); const it = items[index]; if (!it) return;
    S.paletteOpen = false; S.paletteQuery = ''; S.paletteSel = 0; renderPalette();
    if (it.tool) { S.scenario = null; openNativeTool(it.tool); }
    else if (it.wf) { S.scenario = null; S.workflowId = it.wf; if (location.hash !== '#/scenarios') location.hash = '#/scenarios'; else render(); }
    else if (it.hash) { S.scenario = null; location.hash = it.hash; }
  }

  // ---------------------------------------------------------------- events
  const onClickActions = {
    'wf-select': (el) => selectWorkflow(el.dataset.workflow),
    'wf-open': (el) => openWorkflow(el.dataset.workflow),
    'wf-run': (el) => runWorkflow(el.dataset.workflow),
    'wf-reset': (el) => { const id = el.dataset.workflow; const wf = currentWorkflow(id); if (!wf) return; const key = wfKey(id); const spec = S.specs[key] || {}; S.forms[key] = deep(spec.defaults || {}); S.workflowResults[id] = null; renderWorkflowForm(); renderWorkflowResult(); toast('已重置为默认参数'); },
    'wf-sample': async (el) => { const id = el.dataset.workflow; const wf = currentWorkflow(id); if (!wf) return; const key = wfKey(id); const spec = S.specs[key] || {}; S.forms[key] = deep(spec.sample || spec.defaults || {}); S.workflowResults[id] = null; renderWorkflowForm(); renderWorkflowResult(); await runWorkflow(id, { silent: true }); toast('已载入示例并运行'); },
    'copy-wf-text': (el) => { const wf = currentWorkflow(); const res = wf ? (S.workflowResults || {})[wf.id] : null; const idx = Number(el.dataset.idx); if (res && res.textBlocks && res.textBlocks[idx]) copyText(res.textBlocks[idx].text || '', '已复制'); },
    'nav': (el) => { S.scenario = null; location.hash = el.dataset.hash || '#/home'; },
    'open-tool': (el) => { S.scenario = null; openNativeTool(el.dataset.tool); },
    'start-scenario': (el) => startScenario(el.dataset.scenario),
    'scenario-step': (el) => openNativeTool(el.dataset.tool),
    'scenario-exit': () => { S.scenario = null; render(); toast('已退出场景演练'); },
    'scenario-rerun': () => { if (S.scenario) startScenario(S.scenario.id); },
    'toggle-theme': () => setTheme(effectiveTheme() === 'dark' ? 'light' : 'dark'),
    'set-theme': (el) => setTheme(el.dataset.themeVal || 'system'),
    'open-palette': () => { S.paletteOpen = true; S.paletteQuery = ''; S.paletteSel = 0; renderPalette(); },
    'refresh-update': () => refreshUpdate(true),
    'apply-update': () => applyUpdate(),
    'open-guide': (el) => openGuide(el.dataset.tab || 'update'),
    'close-guide': () => closeGuide(),
    'guide-tab': (el) => { S.guideTab = el.dataset.tab || 'update'; renderGuide(); },
    'guide-open-tool': (el) => { closeGuide(); openNativeTool(el.dataset.tool); },
    'guide-open-wf': (el) => { closeGuide(); S.scenario = null; S.workflowId = el.dataset.workflow; if (location.hash !== '#/scenarios') location.hash = '#/scenarios'; else render(); },
    'remote-start': async () => { try { const res = await api('/api/remote/start', { method: 'POST', body: {} }); S.remote = res.remote || {}; ensureRemoteHeartbeat(); if (S.page === 'remote') render(); toast(res.ok ? '已开启接受协助，请保持本页打开' : ('开启失败：' + (res.error || '未知错误')), res.ok ? '' : 'error'); } catch (e) { toast(e.message || '开启失败', 'error'); } },
    'remote-stop': async () => { try { const res = await api('/api/remote/stop', { method: 'POST', body: {} }); S.remote = res.remote || {}; if (S.remoteHeartbeat) { clearInterval(S.remoteHeartbeat); S.remoteHeartbeat = null; } if (S.page === 'remote') render(); toast('已结束协助'); } catch (e) { toast(e.message || '结束失败', 'error'); } },
    'remote-open': () => {
      const addrEl = $('#remote-addr'); const codeEl = $('#remote-code');
      let addr = (addrEl?.value || '').trim(); const code = (codeEl?.value || '').trim();
      if (!addr || !code) { toast('请填写对方地址和协助码', 'error'); return; }
      if (!/^https?:\/\//i.test(addr)) addr = 'http://' + addr;
      if (!/^https?:\/\/[^/\s]+/i.test(addr)) { toast('对方地址格式不正确', 'error'); return; }
      addr = addr.replace(/\/+$/, '');
      window.open(addr + '/?code=' + encodeURIComponent(code), '_blank', 'noopener');
    },
    'refresh-recent': () => refreshRecent(),
    'refresh-inbox': () => refreshInbox(),
    'restart-hint': () => toast('开启“自动应用并重启服务”后，工作台会自动替换代码并重启后台服务（无需重启电脑）；也可关闭应用后重新打开生效'),
    'filter-tools': (el) => { S.toolFilter = el.dataset.group || 'all'; render(); },
    'open-external': (el) => { const u = el.dataset.url; if (u) window.open(u, '_blank', 'noopener'); },
    'copy-inbox': (el) => { const it = (S.inbox || []).find((x) => String(x.id) === String(el.dataset.id)); if (it) copyText(it.payload || '', '内容已复制'); },
    'delete-inbox': async (el) => { try { await api('/api/inbox/' + encodeURIComponent(el.dataset.id), { method: 'DELETE' }); toast('已删除'); await refreshInbox(); } catch (err) { toast(err.message, 'error'); } },
    'copy-text': (el) => { const tool = el.dataset.tool; const idx = Number(el.dataset.idx); const res = S.results[tool]; if (!res) return; if (idx >= 0 && res.textBlocks && res.textBlocks[idx]) copyText(res.textBlocks[idx].text || '', '已复制'); else if (res.text) copyText(res.text, '已复制'); },
    'download-output': (el) => downloadOutput(el.dataset.tool, Number(el.dataset.idx)),
    'native-submit': (el) => runNativeTool(el.dataset.tool),
    'native-sample': async (el) => { const id = el.dataset.tool; const spec = currentSpec(id); if (!spec) return; S.forms[id] = deep(spec.sample || spec.defaults || {}); S.results[id] = null; renderNativeForm(id); await runNativeTool(id, { silent: true }); renderNativeResult(id); toast('已载入示例并运行'); },
    'native-reset': (el) => { const id = el.dataset.tool; const spec = currentSpec(id); if (!spec) return; S.forms[id] = deep(spec.defaults || {}); S.results[id] = null; renderNativeForm(id); renderNativeResult(id); },
    'native-action': async (el) => {
      const id = el.dataset.tool; const key = el.dataset.key;
      if (id === 'bidbook' && key === 'ocr') {
        const form = currentForm(id); const images = Array.isArray(form.images) ? form.images : [];
        if (!images.length) { toast('请先上传投标量表截图（表格数据也可手工录入）'); return; }
        try {
          const res = await apiStrict('/api/native/tool/bidbook/ocr', { method: 'POST', body: { images } });
          const rows = (res.rows || []).map((r) => ({ code: r.code || '', name: r.name || '', margin_rate: r.margin_rate ?? null, full_ratio: r.full_ratio ?? null, edge_ratio: r.edge_ratio ?? null }));
          setField(id, 'tableRows', rows);
          renderNativeForm(id);
          S.results[id] = { ok: true, metrics: [{ label: '识别到表格行', value: String(rows.length), unit: '行' }], warnings: res.warnings || [], tables: [] };
          renderNativeResult(id);
          toast(rows.length ? `已识别 ${rows.length} 行，已填入表格` : '没有识别出数据行，请查看提示');
        } catch (err) { toast(err.message || '截图识别失败', 'error'); }
      }
    },
    'add-row': (el) => { const id = el.dataset.tool; const key = el.dataset.field; const f = fieldSpec(id, key); if (!f) return; const rows = currentForm(id)[key]; if (!Array.isArray(rows)) setField(id, key, []); const item = {}; (f.columns || []).forEach((c) => { item[c.key] = c.type === 'number' ? '' : ''; }); currentForm(id)[key].push(item); renderFormFor(id); },
    'del-row': (el) => { const id = el.dataset.tool; const key = el.dataset.field; const ri = Number(el.dataset.row); const rows = currentForm(id)[key]; if (Array.isArray(rows)) { rows.splice(ri, 1); renderFormFor(id); } },
    'drop-image': (el) => { const id = el.dataset.tool; const key = el.dataset.field; const i = Number(el.dataset.index); const spec = fieldSpec(id, key); if (!spec) return; if ((spec.type || '') === 'images') { const arr = currentForm(id)[key]; if (Array.isArray(arr)) { arr.splice(i, 1); renderFormFor(id); } } else { setField(id, key, null); renderFormFor(id); } },
  };

  async function onClick(e) {
    const paletteItem = e.target.closest('[data-palette-index]');
    if (paletteItem) { paletteChoose(Number(paletteItem.dataset.paletteIndex)); return; }
    if (e.target.id === 'palette-root') { S.paletteOpen = false; renderPalette(); return; }
    if (e.target.id === 'modal-root') { S.modal = null; renderModal(); return; }
    if (e.target.id === 'guide-root') { closeGuide(); return; }
    const sw = e.target.closest('[data-setting-toggle]');
    if (sw) { e.preventDefault(); await saveSettingToggle(sw.dataset.settingToggle); return; }
    const el = e.target.closest('[data-action]');
    if (!el) return;
    const fn = onClickActions[el.dataset.action];
    if (fn) { try { await fn(el); } catch (err) { toast(err.message || '操作失败', 'error'); } }
  }

  async function onInput(e) {
    const t = e.target;
    if (t.id === 'tool-search') { S.toolQuery = t.value; const grid = $('#tool-grid'); if (grid) grid.innerHTML = toolGridHtml(); return; }
    if (t.id === 'palette-input') { S.paletteQuery = t.value; S.paletteSel = 0; const list = $('#palette-list'); if (list) list.innerHTML = paletteListHtml(paletteItems()); return; }
    if (S.page !== 'tool' && S.page !== 'scenarios') return;
    const id = S.page === 'tool' ? S.toolId : (S.workflowId ? wfKey(S.workflowId) : '');
    if (!id) return;
    if (t.dataset.field !== undefined && t.dataset.field !== '' && t.tagName !== 'SELECT') {
      setField(id, t.dataset.field, t.type === 'checkbox' ? t.checked : t.value);
      return;
    }
    if (t.dataset.tableTool === id) {
      const rows = currentForm(id)[t.dataset.tableKey]; if (Array.isArray(rows) && rows[Number(t.dataset.row)]) rows[Number(t.dataset.row)][t.dataset.col] = t.value;
    }
  }
  async function onChange(e) {
    const t = e.target;
    if (t.dataset.settingNumber) { await saveSettingNumber(t.dataset.settingNumber, t.value); return; }
    if (t.dataset.settingText) { await saveSettingText(t.dataset.settingText, t.value); return; }
    if (t.dataset.settingOcrEngine !== undefined) { await saveSettingOcrEngine(t.value); return; }
    if (S.page !== 'tool' && S.page !== 'scenarios') { if (t.id === 'inbox-kind') return; return; }
    const id = S.page === 'tool' ? S.toolId : (S.workflowId ? wfKey(S.workflowId) : '');
    if (!id) return;
    if (t.tagName === 'SELECT' && t.dataset.field) { setField(id, t.dataset.field, t.value); return; }
    if (t.type === 'checkbox' && t.dataset.field && t.dataset.field !== '') { setField(id, t.dataset.field, t.checked); return; }
    if (t.dataset.fileField) {
      const file = t.files && t.files[0]; if (!file) return;
      const b64 = await readFileBase64(file);
      setField(id, t.dataset.fileField, { name: file.name, base64: b64 });
      renderFormFor(id); return;
    }
    if (t.dataset.imageField) {
      const files = Array.from(t.files || []); if (!files.length) return;
      const fspec = fieldSpec(id, t.dataset.imageField); const multiple = (fspec?.type || '') === 'images';
      const list = [];
      for (const file of files) list.push({ name: file.name, base64: await readFileBase64(file) });
      if (multiple) { const cur = Array.isArray(currentForm(id)[t.dataset.imageField]) ? currentForm(id)[t.dataset.imageField] : []; setField(id, t.dataset.imageField, cur.concat(list)); }
      else setField(id, t.dataset.imageField, list[0]);
      renderFormFor(id); return;
    }
    if (t.dataset.importField) {
      const file = t.files && t.files[0]; if (!file) return;
      const f = fieldSpec(id, t.dataset.importField); if (!f) return;
      try {
        const b64 = await readFileBase64(file);
        const res = await apiStrict('/api/native/import', { method: 'POST', body: { file: { name: file.name, base64: b64 }, columns: f.columns || [] } });
        setField(id, t.dataset.importField, res.rows || []);
        renderFormFor(id);
        toast(`已导入 ${res.totalRows ?? (res.rows || []).length} 行${res.sheet ? '（' + res.sheet + '）' : ''}` + ((res.warnings || []).length ? '，请查看提示' : ''));
        if ((res.warnings || []).length) { S.results[id] = { ok: true, warnings: res.warnings, metrics: [], tables: [] }; if (!String(id).startsWith('wf:')) renderNativeResult(id); }
      } catch (err) { toast(err.message || '导入失败', 'error'); }
      return;
    }
  }
  function readFileBase64(file) {
    return new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => { const s = String(r.result || ''); resolve(s.includes(',') ? s.split(',', 2)[1] : s); };
      r.onerror = () => reject(new Error('读取文件失败'));
      r.readAsDataURL(file);
    });
  }
  async function onSubmit(e) {
    if (e.target.id === 'inbox-form') {
      e.preventDefault();
      const ta = $('#inbox-text'); const text = ta ? ta.value.trim() : '';
      if (!text) { toast('请输入内容', 'error'); return; }
      const title = ($('#inbox-title')?.value || '').trim() || text.split(/\r?\n/)[0].slice(0, 40);
      const kind = $('#inbox-kind')?.value || 'text';
      try {
        await api('/api/inbox', { method: 'POST', body: { text, title, kind } });
        if (ta) ta.value = ''; const ti = $('#inbox-title'); if (ti) ti.value = '';
        toast('已存入本地收件箱'); await refreshInbox();
      } catch (err) { toast(err.message, 'error'); }
    }
  }
  function onKeydown(e) {
    const key = e.key;
    if ((e.metaKey || e.ctrlKey) && key.toLowerCase() === 'k') {
      e.preventDefault();
      if (S.paletteOpen) { S.paletteOpen = false; renderPalette(); } else { S.paletteOpen = true; S.paletteQuery = ''; S.paletteSel = 0; renderPalette(); }
      return;
    }
    if (key === 'Escape') { if (S.guideOpen) { closeGuide(); return; } if (S.modal) { S.modal = null; renderModal(); return; } if (S.paletteOpen) { S.paletteOpen = false; renderPalette(); return; } }
    if (S.paletteOpen) {
      const items = paletteItems();
      if (key === 'ArrowDown') { e.preventDefault(); S.paletteSel = Math.min(items.length - 1, S.paletteSel + 1); updatePaletteSelection(); }
      else if (key === 'ArrowUp') { e.preventDefault(); S.paletteSel = Math.max(0, S.paletteSel - 1); updatePaletteSelection(); }
      else if (key === 'Enter') { e.preventDefault(); paletteChoose(S.paletteSel); }
    }
  }
  function updatePaletteSelection() { const list = $('#palette-list'); if (list) { list.innerHTML = paletteListHtml(paletteItems()); const sel = list.querySelector('.palette-item.sel'); if (sel) sel.scrollIntoView({ block: 'nearest' }); } }

  // modal not used in the native UI today; kept as a minimal hook for future logs/detail dialogs
  function renderModal() { const old = $('#modal-root'); if (!S.modal) { if (old) old.remove(); return; } }

  // ---------------------------------------------------------------- misc actions
  function setTheme(val) {
    S.theme = val; try { localStorage.setItem('fiw2.theme', val); } catch (e) { /* ignore */ }
    applyTheme();
    const btn = $('#theme-btn'); if (btn) btn.innerHTML = icon(effectiveTheme() === 'dark' ? 'sun' : 'moon', 17);
    if (S.page === 'settings') render();
  }
  async function waitForAutoUpdate(info) {
    const target = info?.stagedVersion || info?.latest || '';
    const before = S.state?.version || '';
    const started = Date.now();
    toast(target ? `正在自动应用 v${target} 并重启本地服务（无需重启电脑）…` : '正在自动应用更新并重启本地服务…');
    while (Date.now() - started < 30000) {
      await new Promise((resolve) => setTimeout(resolve, 450));
      try {
        const h = await api('/api/health');
        if (h && h.ok && h.version && (target ? h.version === target : h.version !== before)) {
          toast(`已更新到 v${h.version}，页面即将刷新`);
          setTimeout(() => location.reload(), 400);
          return;
        }
      } catch (e) { /* local service is restarting */ }
    }
    toast('自动更新等待超时，请刷新页面或查看日志 ~/Library/Logs/fixed-income-workbench.err.log', 'error');
  }
  async function applyUpdate() {
    if (S.updateBusy) return;
    S.updateBusy = true; renderUpdatePills();
    let autoWait = null;
    try {
      toast('正在应用更新并重启本地服务…');
      const res = await api('/api/update/apply', { method: 'POST', body: {} });
      const u = res.update || {};
      if (S.state) S.state.update = u;
      if (updateAutoApplying(u)) autoWait = u;
      else if (res.error || u.error) toast('更新失败：' + (res.error || u.error), 'error');
      else if (u.staged) toast('更新包已暂存，等待下一次启动生效');
      else toast('当前没有可应用的更新');
    } catch (e) { toast('更新失败：' + e.message, 'error'); }
    finally {
      S.updateBusy = false; renderUpdatePills(); renderPageBanner();
      if (S.page === 'settings') { S.settingsData = null; try { await ensureSettings(); } catch (e) { /* ignore */ } render(); }
      else if (S.page !== 'tool') render();
    }
    if (autoWait) await waitForAutoUpdate(autoWait);
  }
  async function refreshUpdate(force = true) {
    if (S.updateBusy) return;
    S.updateBusy = true; renderUpdatePills();
    toast('正在检查更新…');
    let autoWait = null;
    try {
      const res = await api('/api/update/check', { method: 'POST', body: { force } });
      if (res.update && S.state) S.state.update = res.update;
      const u = res.update || {};
      if (updateAutoApplying(u)) autoWait = u;
      else if (u.staged || (u.hasUpdate && force)) {
        // Manual click/check applies even when background autoApply is disabled.
        const res2 = await api('/api/update/apply', { method: 'POST', body: {} });
        const u2 = res2.update || {};
        if (S.state) S.state.update = u2;
        if (updateAutoApplying(u2)) autoWait = u2;
        else if (res2.error || u2.error) toast('更新失败：' + (res2.error || u2.error), 'error');
        else if (u2.staged) toast(`新版本 v${u2.stagedVersion || u2.latest} 已下载，等待下一次启动生效`);
        else if (u2.hasUpdate) toast(`发现新版本 v${u2.latest}`);
        else toast('已是最新版本');
      }
      else if (u.hasUpdate) toast(`发现新版本 v${u.latest}`);
      else if (u.error) toast('检查更新失败：' + u.error, 'error');
      else toast('已是最新版本');
    } catch (e) { toast('检查更新失败：' + e.message, 'error'); }
    finally {
      S.updateBusy = false; renderUpdatePills(); renderPageBanner();
      if (S.page === 'settings') { S.settingsData = null; try { await ensureSettings(); } catch (e) { /* ignore */ } render(); }
      else if (S.page !== 'tool') render();
    }
    if (autoWait) await waitForAutoUpdate(autoWait);
  }
  function renderPageBanner() { const el = $('#page-banner'); if (el) el.innerHTML = pageBannerHtml(); }
  function renderUpdatePillsSafe() { renderUpdatePills(); }
  async function refreshRecent() { S.recent = null; await ensureRecent(); if (S.page === 'home') { const el = $('#recent-files'); if (el) el.innerHTML = recentHtml(); } }
  async function refreshInbox() { await ensureInbox(true); if (S.page === 'data') { const el = $('#inbox-list'); if (el) el.innerHTML = inboxHtml(); } }
  async function saveSettingToggle(key) {
    const upd = S.settingsData?.settings?.update || {};
    const next = !(upd[key] !== undefined ? !!upd[key] : true);
    try {
      await api('/api/settings', { method: 'POST', body: { update: { [key]: next } } });
      S.settingsData = null; await ensureSettings(); await loadState();
      if (S.page === 'settings') render();
      toast('设置已保存');
    } catch (e) { toast(e.message, 'error'); }
  }
  async function saveSettingNumber(key, value) {
    try {
      await api('/api/settings', { method: 'POST', body: { update: { [key]: Number(value) } } });
      S.settingsData = null; await ensureSettings(); await loadState();
      toast('设置已保存');
    } catch (e) { toast(e.message, 'error'); }
  }
  async function saveSettingText(key, value) {
    try {
      await api('/api/settings', { method: 'POST', body: { update: { [key]: String(value ?? '') } } });
      S.settingsData = null; await ensureSettings(); await loadState();
      if (S.page === 'settings') render();
      toast('设置已保存');
    } catch (e) { toast(e.message, 'error'); }
  }
  async function saveSettingOcrEngine(value) {
    try {
      await api('/api/settings', { method: 'POST', body: { ocr: { engine: value } } });
      S.settingsData = null; S.ocr = {}; S.specs = {};
      await ensureSettings(); await loadState();
      if (S.page === 'settings') render();
      toast('OCR 引擎设置已保存');
    } catch (e) { toast(e.message, 'error'); }
  }

  // ---------------------------------------------------------------- routing / render
  function parseHash() {
    const raw = (location.hash || '').replace(/^#\/?/, '');
    const parts = raw.split('/').filter(Boolean);
    const page = parts[0] || 'home';
    if (page === 'tool' && parts[1]) return { page: 'tool', toolId: decodeURIComponent(parts[1]) };
    if (['home', 'tools', 'scenarios', 'data', 'settings', 'remote'].includes(page)) return { page, toolId: null };
    return { page: 'home', toolId: null };
  }

  function render() {
    applyTheme();
    const app = $('#app');
    const pageInfo = PAGES.find((p) => p.id === S.page);
    const tool = S.page === 'tool' ? (nativeById(S.toolId) || currentSpec(S.toolId)) : null;
    document.title = S.page === 'tool' ? `${tool?.name || S.toolId} · 固收工作台` : `${pageInfo?.label || '概览'} · 固收工作台`;
    const topTitle = S.page === 'tool' ? (tool?.name || '工具') : (pageInfo?.label || '概览');
    const topSub = S.page === 'tool' ? 'V2 原生工具 · 一体化工作区' : (pageInfo?.sub || '');
    let contentHtml;
    switch (S.page) {
      case 'tools': contentHtml = renderTools(); break;
      case 'scenarios': contentHtml = renderScenarios(); break;
      case 'data': contentHtml = renderData(); break;
      case 'settings': contentHtml = renderSettings(); break;
      case 'remote': contentHtml = renderRemote(); break;
      case 'tool': contentHtml = renderNativeWorkspace(); break;
      default: contentHtml = renderHome();
    }
    app.innerHTML = `${sidebarHtml()}<div class="main">${topbarHtml(topTitle, topSub)}<main class="content" id="content">${contentHtml}</main></div>`;
    renderUpdatePills();
    if (S.page === 'tool') {
      (async () => {
        const id = S.toolId;
        if (!S.specs[id]) { try { await ensureSpec(id); } catch (e) { toast(e.message || '加载工具失败', 'error'); return; } if (S.page === 'tool' && S.toolId === id) { render(); return; } }
        if (S.page === 'tool' && S.toolId === id) { renderNativeForm(id); renderNativeResult(id); }
      })();
    }
    if (S.page === 'scenarios') {
      ensureWorkflows().then(async () => {
        if (!S.workflowId && S.workflows && S.workflows.length) S.workflowId = S.workflows[0].id;
        if (S.workflowId) { try { await ensureWorkflowSpec(S.workflowId); } catch (e) { toast(e.message || '加载工作流失败', 'error'); } }
        if (S.page === 'scenarios') { const cards = $('#wf-cards'); if (cards) cards.innerHTML = workflowCardsHtml(); renderWorkflowForm(); renderWorkflowResult(); }
      });
      if (!S.scenarios) ensureScenarios().then(() => { if (S.page === 'scenarios') render(); });
    }
    if (S.page === 'settings' && !S.settingsData) ensureSettings().then(() => { if (S.page === 'settings') render(); });
    updateNativeCountUI();
  }

  function onRouteChange() {
    const r = parseHash();
    S.page = r.page; S.toolId = r.toolId;
    if (S.page !== 'data') S.modal = null;
    render();
    if (S.page === 'remote') {
      ensureRemote(true).then(() => {
        if (S.page === 'remote') {
          render();
          if (S.remote && S.remote.running) ensureRemoteHeartbeat();
        }
      });
    }
  }

  async function poll() {
    if (document.hidden) return;
    try {
      const prevUpdate = JSON.stringify(S.state?.update || {});
      await loadState();
      renderUpdatePillsSafe();
      updateNativeCountUI();
      const nextUpdate = JSON.stringify(S.state?.update || {});
      if (nextUpdate !== prevUpdate && S.page !== 'tool') render();
    } catch (e) { /* ignore */ }
  }

  async function bootstrap() {
    applyTheme();
    try { await loadState(); } catch (e) { toast('无法连接工作台服务: ' + e.message, 'error'); }
    try { await Promise.all([ensureScenarios(), ensureWorkflows(), ensureProviders()]); } catch (e) { /* ignore */ }
    document.addEventListener('click', onClick);
    document.addEventListener('input', onInput);
    document.addEventListener('change', onChange);
    document.addEventListener('submit', onSubmit);
    document.addEventListener('keydown', onKeydown);
    window.addEventListener('hashchange', onRouteChange);
    if (window.matchMedia) {
      const mq = window.matchMedia('(prefers-color-scheme: dark)');
      const onSchemeChange = () => { if (S.theme === 'system') applyTheme(); };
      // Safari 13 (macOS 10.15) only has the legacy addListener API.
      if (mq.addEventListener) mq.addEventListener('change', onSchemeChange);
      else if (mq.addListener) mq.addListener(onSchemeChange);
    }
    onRouteChange();
    try {
      const seen = localStorage.getItem('fiw2.guide.seenVersion');
      if (S.state?.version && seen !== S.state.version) setTimeout(() => { if (!S.guideOpen) openGuide('update'); }, 500);
    } catch (e) { /* ignore */ }
    setInterval(poll, 60000);
    if (S.state?.updateConfig?.checkOnVisit !== false) {
      api('/api/update/check', { method: 'POST', body: { force: false } }).then((res) => {
        if (res.update) {
          if (S.state) S.state.update = res.update;
          renderUpdatePills(); renderPageBanner();
          if (updateAutoApplying(res.update)) waitForAutoUpdate(res.update);
        }
      }).catch(() => {});
    }
    // If a background auto-update restarts the local service to a new version, refresh the page automatically.
    setInterval(async () => {
      if (document.visibilityState === 'hidden') return;
      try {
        const h = await api('/api/health');
        if (h && h.ok && h.version && S.state?.version && h.version !== S.state.version) location.reload();
      } catch (e) { /* backend restarting; next tick will retry */ }
    }, 10000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bootstrap);
  else bootstrap();
})();
