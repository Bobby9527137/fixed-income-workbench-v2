/* 固收工作台 V2 — single-page front-end (offline, no dependencies) */
(() => {
  'use strict';

  // ---------------------------------------------------------------- helpers
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || '');
  const modKey = isMac ? '⌘' : 'Ctrl';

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
    play: '<path d="m8 5 11 7-11 7Z"/>',
    stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    arrowUpRight: '<path d="M7 17 17 7"/><path d="M8 7h9v9"/>',
    chevronRight: '<path d="m9 6 6 6-6 6"/>',
    chevronLeft: '<path d="m15 6-6 6 6 6"/>',
    terminal: '<path d="m5 7 5 5-5 5"/><path d="M12 17h7"/>',
    external: '<path d="M14 4h6v6"/><path d="M20 4 10 14"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
    inbox: '<path d="M4 13h4l2 3h4l2-3h4"/><path d="M5.5 5h13L21 13v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-5Z"/>',
    trash: '<path d="M4 7h16"/><path d="M9 7V5h6v2"/><path d="M6 7l1 13h10l1-13"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a1 1 0 0 1 1-1h10"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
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
    command: '<path d="M9 6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3Z"/>',
    download: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
  };
  function icon(name, size = 18, cls = '') {
    const body = ICONS[name] || ICONS.info;
    return `<svg class="${cls}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  }

  const TOOL_META = {
    bondtable: { icon: 'table', tint: 'blue' },
    bidbook: { icon: 'fileCheck', tint: 'violet' },
    quoteline: { icon: 'message', tint: 'cyan' },
    settlementtext: { icon: 'coins', tint: 'green' },
    tradeextract: { icon: 'list', tint: 'orange' },
    listing: { icon: 'list', tint: 'blue' },
    bidstats: { icon: 'barChart', tint: 'violet' },
    bondcalc: { icon: 'calculator', tint: 'blue' },
    futuresbasis: { icon: 'trending', tint: 'orange' },
    repo: { icon: 'repeat', tint: 'green' },
    cashflow: { icon: 'calendar', tint: 'cyan' },
    portfoliorisk: { icon: 'shield', tint: 'red' },
    wacc: { icon: 'percent', tint: 'grey' },
  };
  function toolMeta(id) { return TOOL_META[id] || { icon: 'grid', tint: 'grey' }; }
  function toolIcon(id, size = 38, extra = '') {
    const m = toolMeta(id);
    return `<span class="icon-tile tint-${m.tint} ${extra}" style="width:${size}px;height:${size}px">${icon(m.icon, Math.round(size * 0.5))}</span>`;
  }

  const STATUS_TEXT = { stopped: '未启动', starting: '启动中', running: '运行中', failed: '启动失败' };
  function statusPill(status) {
    return `<span class="status-pill ${esc(status)}"><span class="dot"></span>${STATUS_TEXT[status] || esc(status)}</span>`;
  }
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
    lastStatusSig: '',
    wsLogs: null,
  };

  function toolById(id) { return S.state?.tools?.find((t) => t.id === id) || null; }
  function tools() { return S.state?.tools || []; }
  function effectiveTheme() {
    if (S.theme === 'system') {
      return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    }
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
    try { resp = await fetch(path, init); }
    catch (e) { throw new Error('无法连接本地工作台服务'); }
    let data = null;
    try { data = await resp.json(); } catch (e) { /* ignore */ }
    if (!resp.ok || (data && data.ok === false)) {
      throw new Error((data && (data.error || data.message)) || ('HTTP ' + resp.status));
    }
    return data;
  }

  // ---------------------------------------------------------------- toasts
  function toast(msg, type = '') {
    const box = $('#toasts');
    if (!box) return;
    const el = document.createElement('div');
    el.className = 'toast' + (type === 'error' ? ' error' : '');
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity .25s'; setTimeout(() => el.remove(), 280); }, type === 'error' ? 4200 : 2600);
  }

  // ---------------------------------------------------------------- data loaders
  async function loadState() {
    S.state = await api('/api/state');
    const sig = tools().map((t) => `${t.id}:${t.status}:${t.port}`).join('|');
    const changed = sig !== S.lastStatusSig;
    S.lastStatusSig = sig;
    return changed;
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

  // ---------------------------------------------------------------- sidebar / topbar
  const PAGES = [
    { id: 'home', hash: '#/home', label: '概览', icon: 'home', sub: '今天的工作，从这里开始' },
    { id: 'tools', hash: '#/tools', label: '全部工具', icon: 'grid', sub: '13 个固收工具，统一入口' },
    { id: 'scenarios', hash: '#/scenarios', label: '场景工作流', icon: 'layers', sub: '把常用任务串成流程' },
    { id: 'data', hash: '#/data', label: '数据与接口', icon: 'database', sub: '本地收件箱 · 数据源能力' },
    { id: 'settings', hash: '#/settings', label: '设置', icon: 'settings', sub: '更新 · 环境 · 关于' },
  ];

  function sidebarHtml() {
    const running = tools().filter((t) => t.status === 'running').length;
    return `
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">${icon('layers', 19)}</div>
        <div class="brand-text">
          <span class="brand-name">固收工作台</span>
          <span class="brand-sub">Fixed Income Desk</span>
        </div>
        <span class="brand-badge">V2</span>
      </div>
      <nav class="nav" aria-label="主导航">
        <div class="nav-label">工作区</div>
        ${PAGES.slice(0, 4).map((p) => `
          <button class="nav-item ${S.page === p.id ? 'active' : ''}" data-action="nav" data-hash="${p.hash}">
            ${icon(p.icon, 18)}<span>${p.label}</span>
            ${p.id === 'tools' ? `<span class="nav-count">${running}/${tools().length}</span>` : ''}
          </button>`).join('')}
        <div class="nav-label">系统</div>
        <button class="nav-item ${S.page === 'settings' ? 'active' : ''}" data-action="nav" data-hash="#/settings">
          ${icon('settings', 18)}<span>设置</span>
        </button>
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
        <button class="search-trigger" data-action="open-palette" title="搜索工具与页面">
          ${icon('search', 15)}<span>搜索工具、页面…</span><span class="kbd">${modKey} K</span>
        </button>
        <button class="icon-btn outline" id="theme-btn" data-action="toggle-theme" title="切换外观">${icon(eff === 'dark' ? 'sun' : 'moon', 17)}</button>
        <button class="update-pill" id="top-update-pill" data-action="refresh-update"></button>
      </div>
    </header>`;
  }

  function updatePillHtml() {
    const u = S.state?.update || {};
    let cls = 'update-pill', html = '';
    if (S.updateBusy) return { cls: cls, html: `<span class="spinner" style="width:11px;height:11px;border-width:1.5px"></span><span>检查中…</span>` };
    if (u.staged) { cls += ' has-update'; html = `<span class="dot"></span><span>更新 v${esc(u.stagedVersion || u.latest)} 待重启</span>`; }
    else if (u.hasUpdate) { cls += ' has-update'; html = `<span class="dot"></span><span>发现 v${esc(u.latest)}</span>`; }
    else if (u.error) { cls += ' error'; html = `<span class="dot"></span><span>更新检查异常</span>`; }
    else { html = `<span class="dot"></span><span>已是最新 v${esc(S.state?.version || '')}</span>`; }
    return { cls, html };
  }
  function sideUpdateHtml() {
    const u = S.state?.update || {};
    if (S.updateBusy) return { cls: 'side-update', html: `<span class="spinner" style="width:11px;height:11px;border-width:1.5px"></span><span class="label">正在检查更新…</span>` };
    if (u.staged) return { cls: 'side-update has-update', html: `<span class="dot"></span><span class="label">新版本 v${esc(u.stagedVersion || u.latest)} 已就绪 · 重启生效</span>` };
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
      return `<div class="update-banner">${icon('download', 16)}<span>新版本 v${esc(u.stagedVersion || u.latest)} 已验证并暂存</span><span class="spacer"></span><button class="link-btn" data-action="restart-hint">如何生效？</button>${u.htmlUrl ? `<a class="link-btn" href="${esc(u.htmlUrl)}" target="_blank" rel="noreferrer">发布说明</a>` : ''}</div>`;
    }
    if (u.hasUpdate && !u.error) {
      return `<div class="update-banner" style="background:var(--orange-soft);color:var(--orange)">${icon('download', 16)}<span>发现新版本 v${esc(u.latest)}，正在后台准备更新</span><span class="spacer"></span><button class="link-btn" data-action="refresh-update">立即检查</button></div>`;
    }
    return '';
  }
  function renderPageBanner() {
    const el = $('#page-banner');
    if (el) el.innerHTML = pageBannerHtml();
  }

  // ---------------------------------------------------------------- pages
  function renderHome() {
    ensureProviders().then(afterHomeAsync);
    ensureRecent().then(afterHomeAsync);
    ensureScenarios().then(afterHomeAsync);

    const quickIds = ['bondtable', 'bidbook', 'quoteline', 'settlementtext'];
    const quick = quickIds.map((id) => {
      const t = toolById(id); if (!t) return '';
      return `<button class="quick-card" data-action="open-tool" data-tool="${esc(id)}">
        ${toolIcon(id, 38)}
        <span class="q-body"><span class="q-name">${esc(t.name)}</span><span class="q-desc">${esc(t.desc)}</span></span>
        <span class="q-arrow">${icon('arrowUpRight', 16)}</span>
      </button>`;
    }).join('');

    const ordered = ['bondtable', 'bidbook', 'quoteline', 'settlementtext', 'tradeextract', 'listing', 'bondcalc', 'repo', 'cashflow', 'portfoliorisk', 'futuresbasis', 'bidstats', 'wacc'];
    const sortedTools = ordered.map((id) => toolById(id)).filter(Boolean);
    const primaryList = sortedTools.slice(0, 8);
    const toolRows = primaryList.map((t) => `
      <div class="tool-row">
        ${toolIcon(t.id, 32, 'sm')}
        <div class="tr-body">
          <div class="tr-name">${esc(t.name)} <span class="badge" style="font-weight:500">${esc(t.group)}</span></div>
          <div class="tr-desc">${esc(t.desc)}</div>
        </div>
        <span data-status-tool="${esc(t.id)}">${statusPill(t.status)}</span>
        <div class="row-actions">
          <button class="btn sm" data-action="open-tool" data-tool="${esc(t.id)}">打开</button>
        </div>
      </div>`).join('');

    return `
      <div class="page">
        ${pageBannerHtml()}
        <div class="hero">
          <div>
            <h1>${greeting()}，欢迎回来</h1>
            <p>把一级、二级、资金与研究的日常工作，收进一个安静、可靠的工作台。</p>
          </div>
          <div class="hero-side"><span class="date-chip">${icon('calendar', 14)}${todayText()}</span></div>
        </div>

        <div class="section-head"><h2>快速开始</h2><span class="sub">高频工具，一步直达</span></div>
        <div class="quick-grid">${quick}</div>

        <div class="home-grid">
          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>工具状态</h3><button class="link-btn" data-action="nav" data-hash="#/tools">全部 ${tools().length} 个工具 ${icon('chevronRight', 12)}</button></div>
            ${toolRows || '<div class="empty"><strong>还没有工具</strong><span>请检查 tools.json</span></div>'}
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

        <div class="section-head"><h2>场景工作流</h2><button class="link-btn" data-action="nav" data-hash="#/scenarios">查看全部 ${icon('chevronRight', 12)}</button></div>
        <div class="scenario-grid" id="home-scenarios"><div class="empty" style="grid-column:1/-1"><span class="spinner"></span></div></div>
      </div>`;
  }

  function afterHomeAsync() {
    if (S.page !== 'home') return;
    const recentEl = $('#recent-files');
    if (recentEl) recentEl.innerHTML = recentHtml();
    const provEl = $('#home-providers');
    if (provEl) provEl.innerHTML = providersMiniHtml();
    const scEl = $('#home-scenarios');
    if (scEl) scEl.innerHTML = scenariosHtml((S.scenarios || []).slice(0, 4), true) || '<div class="empty" style="grid-column:1/-1"><strong>暂无场景</strong></div>';
  }

  function recentHtml() {
    const items = S.recent || [];
    if (!items.length) {
      return `<div class="empty">${icon('folder', 22)}<strong>暂无产物</strong><span>工具生成的表格/文本会出现在这里（例如境内债制表的输出目录）。</span></div>`;
    }
    return items.map((f) => `
      <div class="file-row" title="${esc(f.path)}">
        <span class="icon-tile sm tint-grey">${icon('folder', 15)}</span>
        <div class="f-body">
          <div class="f-name">${esc(f.name)}</div>
          <div class="f-meta"><span>${esc(f.toolName || f.tool)}</span><span>·</span><span>${fmtBytes(f.size)}</span><span>·</span><span>${relTime(f.mtime)}</span></div>
        </div>
      </div>`).join('');
  }

  function providersMiniHtml() {
    const ps = S.providers?.providers || [];
    if (!ps.length) return `<div class="empty"><span>暂无数据源信息</span></div>`;
    const pick = ['manual', 'ifind_http', 'wind_sdk', 'choice_api'].map((id) => ps.find((p) => p.id === id)).filter(Boolean);
    return `<div class="provider-mini-grid" style="grid-template-columns:1fr 1fr;margin-top:2px">
      ${pick.map((p) => `
        <div class="provider-mini">
          <div class="pm-name">${esc(p.name)} ${providerStatusBadge(p.status)}</div>
          <div class="pm-sub">${esc(p.summary)}</div>
        </div>`).join('')}
    </div>`;
  }

  function scenariosHtml(list, compact = false) {
    return list.map((sc) => `
      <article class="panel scenario-card">
        <div class="scenario-head">
          <div>
            <h3>${esc(sc.name)}</h3>
            <p class="scenario-tagline">${esc(sc.tagline)}</p>
          </div>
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

  function toolName(id) { return toolById(id)?.name || id; }

  function filteredTools() {
    return tools().filter((t) => {
      if (S.toolFilter !== 'all' && t.group !== S.toolFilter) return false;
      if (S.toolQuery) {
        const q = S.toolQuery.toLowerCase();
        if (!(`${t.name} ${t.en || ''} ${t.desc || ''} ${t.group}`.toLowerCase().includes(q))) return false;
      }
      return true;
    });
  }
  function toolCardHtml(t) {
    const starting = t.status === 'starting';
    const running = t.status === 'running';
    return `
      <article class="panel tool-card" data-card-tool="${esc(t.id)}">
        <div class="tool-card-top">
          ${toolIcon(t.id, 40)}
          <div class="t-title">
            <div class="t-name">${esc(t.name)} ${t.status === 'running' ? '<span class="badge green">运行中</span>' : ''}</div>
            <div class="t-en">${esc(t.en || '')}</div>
          </div>
        </div>
        <div class="t-desc">${esc(t.desc || '')}</div>
        <div class="t-foot">
          <span data-status-tool="${esc(t.id)}">${statusPill(t.status)}</span>
          <div class="t-actions">
            <button class="btn icon ghost" data-action="open-logs" data-tool="${esc(t.id)}" title="查看日志">${icon('terminal', 15)}</button>
            ${running ? `<button class="btn sm ghost" data-action="stop-tool" data-tool="${esc(t.id)}" title="停止">${icon('stop', 13)}</button>` : ''}
            <button class="btn sm ${running ? '' : 'primary'}" data-action="open-tool" data-tool="${esc(t.id)}" ${starting ? 'disabled' : ''}>
              ${starting ? '启动中…' : (t.status === 'failed' ? '重试' : (running ? '打开' : '启动并打开'))}
            </button>
          </div>
        </div>
      </article>`;
  }
  function toolGridHtml() {
    const list = filteredTools();
    if (!list.length) return `<div class="empty" style="grid-column:1/-1">${icon('search', 24)}<strong>没有匹配的工具</strong><span>试试其他关键词或分类。</span></div>`;
    return list.map(toolCardHtml).join('');
  }

  function renderTools() {
    const groups = ['all', ...Array.from(new Set(tools().map((t) => t.group)))];
    const chips = groups.map((g) => `<button class="chip ${S.toolFilter === g ? 'active' : ''}" data-action="filter-tools" data-group="${esc(g)}">${g === 'all' ? '全部' : esc(g)}</button>`).join('');
    return `
      <div class="page">
        ${pageBannerHtml()}
        <div class="page-head">
          <div><h1>全部工具</h1><p>${tools().length} 个固收工具，统一的窗口、字体与启停方式；内核保持原样，不复制源码。</p></div>
        </div>
        <div class="filter-row">
          <div class="chips">${chips}</div>
          <label class="search-input">${icon('search', 15)}<input id="tool-search" type="search" placeholder="搜索工具…" value="${esc(S.toolQuery)}" autocomplete="off" /></label>
        </div>
        <div class="tool-grid" id="tool-grid">${toolGridHtml()}</div>
      </div>`;
  }

  function renderScenarios() {
    return `
      <div class="page">
        ${pageBannerHtml()}
        <div class="page-head">
          <div><h1>场景工作流</h1><p>把常见任务拆成可执行的步骤，串起多个工具。v0.1 为引导式流程，后续可接入数据源与自动填充。</p></div>
        </div>
        <div class="scenario-grid" id="scenario-grid">${scenariosHtml(S.scenarios || [], false) || '<div class="empty" style="grid-column:1/-1"><span class="spinner"></span></div>'}</div>
      </div>`;
  }

  function renderData() {
    ensureProviders().then(() => { if (S.page === 'data') { const el = $('#provider-list'); if (el) el.innerHTML = providersHtml(); } });
    ensureInbox().then(() => { if (S.page === 'data') { const el = $('#inbox-list'); if (el) el.innerHTML = inboxHtml(); } });
    return `
      <div class="page">
        ${pageBannerHtml()}
        <div class="page-head">
          <div><h1>数据与接口</h1><p>本地收件箱先把手工内容沉淀下来；数据源能力清单告诉你：每个终端/接口接通后能做什么。</p></div>
        </div>
        <div class="data-grid">
          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>本地收件箱</h3><span class="badge">SQLite · 仅本机</span></div>
            <p class="muted" style="font-size:12.5px;margin:2px 0 12px">把询价行、聊天记录或公告片段先存进来；后续场景包/数据适配器可直接读取。所有内容只保存在本机。</p>
            <form id="inbox-form" class="inbox-form" autocomplete="off">
              <div class="row">
                <input class="input" id="inbox-title" type="text" placeholder="标题（可选）" maxlength="120" style="flex:1" />
                <select class="input" id="inbox-kind" style="width:118px">
                  <option value="text">文本</option>
                  <option value="quote">询价行</option>
                  <option value="chat">聊天记录</option>
                  <option value="notice">公告片段</option>
                </select>
              </div>
              <textarea class="input" id="inbox-text" placeholder="粘贴内容，例如一行询价 / 一段成交聊天 / 一条发行公告…" required></textarea>
              <div style="display:flex;justify-content:space-between;align-items:center">
                <span class="faint" style="font-size:11.5px">内容不会离开本机</span>
                <button class="btn primary" type="submit">${icon('inbox', 15)} 存入收件箱</button>
              </div>
            </form>
            <div style="margin-top:14px">
              <div class="panel-title-row"><h3 style="font-size:12.5px">最近条目</h3><button class="link-btn" data-action="refresh-inbox">${icon('refresh', 12)}</button></div>
              <div id="inbox-list"><div class="empty"><span class="spinner"></span></div></div>
            </div>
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
        <div class="provider-card-head">
          <span class="provider-card-name">${esc(p.name)}</span>
          ${providerStatusBadge(p.status)}
          ${(p.platforms || []).map((pl) => `<span class="badge">${esc(pl)}</span>`).join('')}
        </div>
        <p class="provider-card-desc">${esc(p.summary || '')}</p>
        ${(p.capabilities || []).length ? `<div class="provider-caps">${p.capabilities.map((c) => `<span class="cap">${esc(c)}</span>`).join('')}</div>` : ''}
        ${(p.setup || []).length ? `<ul class="provider-setup">${p.setup.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>` : ''}
        <div class="provider-foot">
          ${p.docs ? `<a href="${esc(p.docs)}" target="_blank" rel="noreferrer">官方文档 ${icon('arrowUpRight', 11)}</a>` : ''}
          ${p.mcp ? `<span>MCP：${esc(p.mcp)}</span>` : ''}
        </div>
      </article>`).join('');
  }

  function inboxHtml() {
    const items = S.inbox || [];
    if (!items.length) return `<div class="empty">${icon('inbox', 22)}<strong>收件箱是空的</strong><span>先存一条询价行或聊天记录试试。</span></div>`;
    return items.map((it) => `
      <div class="inbox-item">
        <div class="inbox-item-head">
          <span class="badge accent">${esc(it.kind || 'text')}</span>
          <span class="inbox-item-title">${esc(it.title || '未命名内容')}</span>
          <span class="inbox-item-time">${relTime(it.created_at)}</span>
        </div>
        <div class="inbox-item-text">${esc(it.payload || '')}</div>
        <div class="inbox-item-actions">
          <button class="btn sm ghost" data-action="copy-inbox" data-id="${it.id}">${icon('copy', 13)} 复制</button>
          <button class="btn sm ghost danger" data-action="delete-inbox" data-id="${it.id}">${icon('trash', 13)} 删除</button>
        </div>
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
    const envEntries = Object.entries(sd.envs || {});
    const themeBtn = (val, label) => `<button class="chip ${S.theme === val ? 'active' : ''}" data-action="set-theme" data-theme-val="${val}">${esc(label)}</button>`;
    const row = (name, desc, control) => `<div class="setting-row"><div class="setting-info"><div class="setting-name">${esc(name)}</div><div class="setting-desc">${esc(desc)}</div></div><div class="setting-control">${control}</div></div>`;
    const sw = (key, on, disabled = false) => `<button class="switch ${on ? 'on' : ''}" data-setting-toggle="${key}" ${disabled ? 'disabled' : ''} role="switch" aria-checked="${on ? 'true' : 'false'}"></button>`;
    return `
      <div class="page">
        ${pageBannerHtml()}
        <div class="page-head">
          <div><h1>设置</h1><p>外观、自动更新、本地路径与工具环境。全部设置保存在本机。</p></div>
        </div>
        <div class="settings-grid">
          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>外观</h3><span class="badge">跟随系统 / 浅色 / 深色</span></div>
            ${row('主题', '界面配色；默认跟随系统。所有颜色变量与工具窗口外壳统一。', `<div class="chips">${themeBtn('system', '跟随系统')}${themeBtn('light', '浅色')}${themeBtn('dark', '深色')}</div>`)}
          </section>

          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>自动更新</h3><span class="badge ${u.staged ? 'accent' : ''}">当前 v${esc(sd.version)}${u.staged ? ` → v${esc(u.stagedVersion || u.latest)}` : (u.hasUpdate ? ` → v${esc(u.latest)}` : '')}</span></div>
            ${row('启用自动更新', '从 GitHub Releases 检查新版本；不会阻断离线使用。', sw('enabled', upd.enabled !== false))}
            ${row('启动时检查', '每次启动工作台时检查一次更新。', sw('checkOnLaunch', upd.checkOnLaunch !== false))}
            ${row('页面访问时检查', '每次打开/刷新页面时检查（服务端按间隔节流）。', sw('checkOnVisit', upd.checkOnVisit !== false))}
            ${row('自动下载并暂存', '发现新版本后自动下载、校验 SHA-256 并暂存；下次启动生效。', sw('autoStage', upd.autoStage !== false))}
            ${row('检查间隔（分钟）', '页面访问时的最小检查间隔。', `<input class="input num-input" type="number" min="5" max="1440" step="1" data-setting-number="checkIntervalMinutes" value="${Number(upd.checkIntervalMinutes ?? 30)}" />`)}
            <div class="setting-row">
              <div class="setting-info">
                <div class="setting-name">更新状态</div>
                <div class="setting-desc">
                  仓库 <span class="mono">${esc(upd.repo || '')}</span><br/>
                  ${u.checkedAt ? `上次检查：${fmtDateTime(u.checkedAt)}` : '尚未检查'}
                  ${u.error ? ` · <span style="color:var(--red)">${esc(u.error)}</span>` : ''}
                  ${u.staged ? ' · 新版本已暂存，重启工作台后生效' : ''}
                </div>
              </div>
              <div class="setting-control">
                <button class="btn" data-action="refresh-update">${icon('refresh', 14)} 检查更新</button>
                ${u.htmlUrl ? `<a class="btn ghost" href="${esc(u.htmlUrl)}" target="_blank" rel="noreferrer">${icon('external', 14)} Releases</a>` : ''}
              </div>
            </div>
          </section>

          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>本地路径</h3><span class="badge">本机 · 不上传</span></div>
            <dl class="kv">
              <dt>数据目录</dt><dd class="mono">${esc(sd.paths.home)}</dd>
              <dt>本地数据库</dt><dd class="mono">${esc(sd.paths.data)}${'\\'}workbench.db</dd>
              <dt>日志目录</dt><dd class="mono">${esc(sd.paths.logs)}</dd>
            </dl>
            <div class="panel-title-row" style="margin-top:14px"><h3 style="font-size:12.5px">工具 Python 环境</h3></div>
            <div class="env-list">
              ${envEntries.map(([name, p]) => `<div class="env-row"><span class="env-name">${esc(name)}</span><span class="env-path">${p ? esc(p) : '<span style="color:var(--orange)">未找到解释器（见 docs/ENV.md）</span>'}</span></div>`).join('') || '<div class="faint">无环境信息</div>'}
            </div>
          </section>

          <section class="panel panel-pad">
            <div class="panel-title-row"><h3>关于</h3><span class="badge">v${esc(sd.version)}</span></div>
            <p class="muted" style="font-size:12.5px;line-height:1.7;margin:2px 0 10px">
              固收工作台 V2 是独立的新一代个人工作台：保留 13 个工具内核，统一窗口与视觉标准，
              新增本地收件箱、数据源能力目录、场景工作流与 MCP 桥，并为 Wind / iFinD / Choice 等终端预留接入点。
            </p>
            <dl class="kv">
              <dt>当前版本</dt><dd>v${esc(sd.version)}</dd>
              <dt>平台</dt><dd>${esc(S.state?.platform || '')}（macOS 优先）</dd>
              <dt>更新仓库</dt><dd class="mono">${esc(upd.repo || '')}</dd>
              <dt>MCP 桥</dt><dd class="mono">python -m app.mcp_server</dd>
            </dl>
          </section>
        </div>
      </div>`;
  }

  // ---------------------------------------------------------------- workspace
  function renderWorkspace() {
    const t = toolById(S.toolId);
    if (!t) {
      return `<div class="page"><div class="empty">${icon('alert', 24)}<strong>工具不存在</strong><span>请返回工具列表重新选择。</span><div style="margin-top:8px"><button class="btn" data-action="nav" data-hash="#/tools">返回全部工具</button></div></div></div>`;
    }
    S.wsLogs = null;
    return `
      <div class="workspace">
        <div class="ws-bar">
          <button class="icon-btn outline" data-action="nav" data-hash="#/tools" title="返回全部工具">${icon('chevronLeft', 17)}</button>
          ${toolIcon(t.id, 30, 'sm')}
          <div class="ws-title">
            <strong>${esc(t.name)} <span id="ws-status" data-status-tool="${esc(t.id)}">${statusPill(t.status)}</span></strong>
            <span>${esc(t.desc || '')} · 端口 <span class="mono">${t.port}</span></span>
          </div>
          <button class="btn sm ghost" data-action="restart-tool" data-tool="${esc(t.id)}" title="重新启动">${icon('refresh', 14)} 重启</button>
          <button class="btn sm" data-action="open-logs" data-tool="${esc(t.id)}" title="查看日志">${icon('terminal', 14)} 日志</button>
          <button class="btn sm ${t.status === 'running' ? '' : 'ghost'}" id="ws-open-external" data-action="open-external" data-url="${esc(t.url || '')}" ${t.status === 'running' ? '' : 'disabled'}>${icon('external', 14)} 新窗口打开</button>
        </div>
        <div class="ws-body" id="ws-body"></div>
      </div>`;
  }

  function wsStateHtml(status, t) {
    if (status === 'starting') {
      return `<div class="ws-state"><span class="spinner lg"></span><h3>正在启动 ${esc(t.name)}…</h3><p>首次启动可能需要几秒；就绪后会自动载入工具页面。若长时间无响应，可查看日志排查。</p><div class="ws-actions"><button class="btn" data-action="open-logs" data-tool="${esc(t.id)}">查看日志</button></div></div>`;
    }
    if (status === 'failed') {
      return `<div class="ws-state">${icon('alert', 26, '')}<h3>${esc(t.name)} 启动失败</h3><p>${esc(t.error || '进程启动失败，请查看日志。')}</p>
        <div class="ws-actions"><button class="btn primary" data-action="start-tool" data-tool="${esc(t.id)}">${icon('refresh', 14)} 重试</button><button class="btn" data-action="open-logs" data-tool="${esc(t.id)}">查看日志</button></div>
        <pre id="ws-log-preview">正在读取日志…</pre>
      </div>`;
    }
    if (status === 'stopped') {
      return `<div class="ws-state">${toolIcon(t.id, 44)}<h3>${esc(t.name)} 尚未启动</h3><p>点击下方按钮启动工具。工具会在 127.0.0.1 的独立端口运行，只在本机可见。</p>
        <div class="ws-actions"><button class="btn primary" data-action="start-tool" data-tool="${esc(t.id)}">${icon('play', 14)} 启动工具</button></div>
      </div>`;
    }
    return '';
  }

  async function syncWorkspace(force = false) {
    const t = toolById(S.toolId);
    const body = $('#ws-body');
    if (!t || !body) return;
    const st = t.status;
    const cur = body.dataset.state || '';
    const statusEl = $('#ws-status');
    if (statusEl) statusEl.innerHTML = statusPill(st);
    const ext = $('#ws-open-external');
    if (ext) { ext.disabled = st !== 'running'; ext.dataset.url = t.url || ''; ext.classList.toggle('ghost', st !== 'running'); }
    const barSpan = $('.ws-title > span');
    if (barSpan) barSpan.innerHTML = `${esc(t.desc || '')} · 端口 <span class="mono">${t.port}</span>`;
    if (st === 'running') {
      if (cur !== 'running' || force) {
        body.dataset.state = 'running';
        body.innerHTML = `<iframe id="ws-frame" src="${esc(t.url || '')}" title="${esc(t.name)}" allow="clipboard-read; clipboard-write; fullscreen; autoplay" referrerpolicy="no-referrer"></iframe>`;
      }
      return;
    }
    if (cur === st && !force) return;
    body.dataset.state = st;
    body.innerHTML = wsStateHtml(st, t);
    if (st === 'failed') {
      try {
        const d = await api(`/api/tools/${encodeURIComponent(t.id)}/logs?tail=40`);
        const pre = $('#ws-log-preview');
        if (pre) pre.textContent = (d.lines || []).join('\n') || '（暂无日志）';
      } catch (e) { /* ignore */ }
    }
  }

  // ---------------------------------------------------------------- overlays
  function paletteItems() {
    const q = S.paletteQuery.trim().toLowerCase();
    const items = [];
    for (const p of PAGES) items.push({ group: '页面', label: p.label, sub: p.sub, icon: p.icon, hash: p.hash });
    for (const t of tools()) items.push({ group: '工具', label: t.name, sub: t.group || '', icon: toolMeta(t.id).icon, tool: t.id });
    for (const sc of S.scenarios || []) items.push({ group: '场景', label: sc.name, sub: sc.tagline || '', icon: 'layers', hash: '#/scenarios' });
    if (!q) return items;
    return items.filter((it) => `${it.label} ${it.sub || ''}`.toLowerCase().includes(q));
  }
  function paletteListHtml(items) {
    if (!items.length) return `<div class="empty" style="padding:22px"><span>没有匹配结果</span></div>`;
    let lastGroup = null, html = '';
    items.forEach((it, i) => {
      if (it.group !== lastGroup) { html += `<div class="palette-group">${esc(it.group)}</div>`; lastGroup = it.group; }
      html += `<div class="palette-item ${i === S.paletteSel ? 'sel' : ''}" data-palette-index="${i}">
        ${icon(it.icon, 16)}<span>${esc(it.label)}</span><span class="pi-sub">${esc(it.sub || '')}</span></div>`;
    });
    return html;
  }
  function renderPalette() {
    const items = paletteItems();
    if (S.paletteSel >= items.length) S.paletteSel = Math.max(0, items.length - 1);
    const old = $('#palette-root');
    if (!S.paletteOpen) { if (old) old.remove(); return; }
    const focusId = document.activeElement && document.activeElement.id === 'palette-input';
    const html = `<div class="palette-backdrop" id="palette-root" data-action="close-palette-bg">
      <div class="palette" role="dialog" aria-label="命令面板">
        <div class="palette-input">${icon('search', 17)}<input id="palette-input" type="text" placeholder="搜索工具、页面、场景…" value="${esc(S.paletteQuery)}" autocomplete="off" spellcheck="false" /><span class="kbd">Esc</span></div>
        <div class="palette-list" id="palette-list">${paletteListHtml(items)}</div>
        <div class="palette-foot"><span><span class="kbd">↑</span> <span class="kbd">↓</span> 选择</span><span><span class="kbd">↵</span> 打开</span><span><span class="kbd">${modKey} K</span> 呼出</span></div>
      </div>
    </div>`;
    let root = old;
    if (!root) { const wrap = document.createElement('div'); wrap.id = 'palette-root'; document.body.appendChild(wrap); root = wrap; }
    root.innerHTML = html;
    if (focusId || !old) { const inp = $('#palette-input'); if (inp) { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); } }
  }
  function paletteChoose(index) {
    const items = paletteItems();
    const it = items[index];
    if (!it) return;
    S.paletteOpen = false; S.paletteQuery = ''; S.paletteSel = 0; renderPalette();
    if (it.tool) openTool(it.tool); else if (it.hash) location.hash = it.hash;
  }

  function logsModalHtml() {
    const m = S.modal;
    if (!m || m.type !== 'logs') return '';
    const lines = m.data?.lines || [];
    const tool = toolById(m.toolId);
    const body = lines.length ? lines.join('\n') : '（暂无日志输出）';
    return `<div class="modal-backdrop" id="modal-root" data-action="close-modal-bg">
      <div class="modal" role="dialog" aria-label="工具日志">
        <div class="modal-head">${toolIcon(m.toolId, 28, 'sm')}<h3>${esc(tool?.name || m.toolId)} · 运行日志</h3>
          <button class="btn sm ghost" data-action="copy-logs">${icon('copy', 13)} 复制</button>
          <button class="icon-btn" data-action="close-modal">${icon('x', 17)}</button></div>
        <div class="modal-body"><pre id="log-pre">${esc(body)}</pre><div class="faint" style="margin-top:8px;font-size:11px">日志文件：<span class="mono">${esc(m.data?.path || '')}</span></div></div>
      </div>
    </div>`;
  }
  function renderModal() {
    let root = $('#modal-root');
    const html = logsModalHtml();
    if (!html) { if (root) root.remove(); return; }
    if (!root) { root = document.createElement('div'); root.id = 'modal-root'; document.body.appendChild(root); }
    root.outerHTML = html;
  }

  // ---------------------------------------------------------------- actions
  async function refreshStateNow() {
    try {
      const changed = await loadState();
      renderUpdatePills();
      if (S.page === 'tool') { syncWorkspace(); return changed; }
      if (changed) render(); else { renderUpdatePills(); renderPageBanner(); }
      return changed;
    } catch (e) { return false; }
  }

  async function startTool(id) {
    const t = toolById(id);
    try {
      const res = await api(`/api/tools/${encodeURIComponent(id)}/start`, { method: 'POST', body: {} });
      if (res.tool) mergeTool(res.tool);
      toast(`正在启动 ${t?.name || id}…`);
      await refreshStateNow();
    } catch (e) { toast(e.message || '启动失败', 'error'); await refreshStateNow(); }
  }
  async function stopTool(id) {
    try {
      const res = await api(`/api/tools/${encodeURIComponent(id)}/stop`, { method: 'POST', body: {} });
      if (res.tool) mergeTool(res.tool);
      toast('已停止');
      await refreshStateNow();
    } catch (e) { toast(e.message || '停止失败', 'error'); await refreshStateNow(); }
  }
  async function restartTool(id) {
    try {
      await api(`/api/tools/${encodeURIComponent(id)}/stop`, { method: 'POST', body: {} });
      toast('正在重启…');
      await refreshStateNow();
      await api(`/api/tools/${encodeURIComponent(id)}/start`, { method: 'POST', body: {} });
      await refreshStateNow();
    } catch (e) { toast(e.message || '重启失败', 'error'); await refreshStateNow(); }
  }
  function mergeTool(runtime) {
    if (!S.state || !runtime) return;
    const idx = S.state.tools.findIndex((t) => t.id === runtime.id);
    if (idx >= 0) Object.assign(S.state.tools[idx], runtime);
  }
  async function openTool(id) {
    const t = toolById(id);
    if (!t) { toast('找不到该工具', 'error'); return; }
    location.hash = '#/tool/' + encodeURIComponent(id);
    if (t.status === 'stopped' || t.status === 'failed') await startTool(id);
  }
  async function openLogs(toolId) {
    try {
      const data = await api(`/api/tools/${encodeURIComponent(toolId)}/logs?tail=300`);
      S.modal = { type: 'logs', toolId, data };
      renderModal();
    } catch (e) { toast('读取日志失败: ' + e.message, 'error'); }
  }
  async function refreshUpdate(force = true) {
    if (S.updateBusy) return;
    S.updateBusy = true; renderUpdatePills();
    try {
      const res = await api('/api/update/check', { method: 'POST', body: { force } });
      if (res.update && S.state) S.state.update = res.update;
      const u = res.update || {};
      if (u.staged) toast(`新版本 v${u.stagedVersion || u.latest} 已下载并校验完成，重启后生效`);
      else if (u.hasUpdate) toast(`发现新版本 v${u.latest}`);
      else if (u.error) toast('检查更新失败：' + u.error, 'error');
      else toast('已是最新版本');
    } catch (e) { toast('检查更新失败：' + e.message, 'error'); }
    finally {
      S.updateBusy = false;
      renderUpdatePills();
      if (S.page === 'settings') { S.settingsData = null; await ensureSettings(); }
      if (S.page !== 'tool') render();
    }
  }
  async function refreshRecent() {
    S.recent = null; await ensureRecent();
    if (S.page === 'home') { const el = $('#recent-files'); if (el) el.innerHTML = recentHtml(); }
  }
  async function refreshInbox() {
    await ensureInbox(true);
    if (S.page === 'data') { const el = $('#inbox-list'); if (el) el.innerHTML = inboxHtml(); }
  }
  async function copyText(text, msg = '已复制') {
    try { await navigator.clipboard.writeText(text); toast(msg); }
    catch (e) {
      try {
        const ta = document.createElement('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove(); toast(msg);
      } catch (e2) { toast('复制失败，请手动选择文本', 'error'); }
    }
  }
  async function saveSettingToggle(key) {
    // Compute from the settings data we have (authoritative), not from the button state.
    const upd = S.settingsData?.settings?.update || {};
    const current = upd[key] !== undefined ? !!upd[key] : true;
    const next = !current;
    try {
      await api('/api/settings', { method: 'POST', body: { update: { [key]: next } } });
      S.settingsData = null; await ensureSettings();
      await refreshStateNow();
      if (S.page === 'settings') render();
      toast('设置已保存');
    } catch (e) { toast(e.message, 'error'); }
  }
  async function saveSettingNumber(key, value) {
    try {
      await api('/api/settings', { method: 'POST', body: { update: { [key]: Number(value) } } });
      S.settingsData = null; await ensureSettings();
      await refreshStateNow();
      toast('设置已保存');
    } catch (e) { toast(e.message, 'error'); }
  }

  // ---------------------------------------------------------------- events
  async function onClick(e) {
    const paletteItem = e.target.closest('[data-palette-index]');
    if (paletteItem) { paletteChoose(Number(paletteItem.dataset.paletteIndex)); return; }
    const bg = e.target;
    if (bg.id === 'palette-root') { S.paletteOpen = false; renderPalette(); return; }
    if (bg.id === 'modal-root') { S.modal = null; renderModal(); return; }

    const el = e.target.closest('[data-action]');
    if (!el) return;
    const act = el.dataset.action;
    switch (act) {
      case 'nav': location.hash = el.dataset.hash || '#/home'; break;
      case 'open-tool': openTool(el.dataset.tool); break;
      case 'start-tool': startTool(el.dataset.tool); break;
      case 'stop-tool': stopTool(el.dataset.tool); break;
      case 'restart-tool': restartTool(el.dataset.tool); break;
      case 'open-logs': openLogs(el.dataset.tool); break;
      case 'copy-logs': { const pre = $('#log-pre'); if (pre) copyText(pre.textContent || '', '日志已复制'); break; }
      case 'close-modal': S.modal = null; renderModal(); break;
      case 'toggle-theme': setTheme(effectiveTheme() === 'dark' ? 'light' : 'dark'); break;
      case 'set-theme': setTheme(el.dataset.themeVal || 'system'); break;
      case 'open-palette': S.paletteOpen = true; S.paletteQuery = ''; S.paletteSel = 0; renderPalette(); break;
      case 'refresh-update': refreshUpdate(true); break;
      case 'refresh-recent': refreshRecent(); break;
      case 'refresh-inbox': refreshInbox(); break;
      case 'filter-tools': S.toolFilter = el.dataset.group || 'all'; render(); break;
      case 'open-external': { const u = el.dataset.url; if (u) window.open(u, '_blank', 'noopener'); break; }
      case 'start-scenario': {
        const sc = (S.scenarios || []).find((x) => x.id === el.dataset.scenario);
        if (sc && sc.steps && sc.steps.length) openTool(sc.steps[0].tool); else if (sc && sc.tools) openTool(sc.tools[0]);
        break;
      }
      case 'restart-hint': toast('退出并重新打开工作台，新版本会在启动时自动应用'); break;
      case 'copy-inbox': {
        const it = (S.inbox || []).find((x) => String(x.id) === String(el.dataset.id));
        if (it) copyText(it.payload || '', '内容已复制'); break;
      }
      case 'delete-inbox': {
        const id = el.dataset.id;
        try { await api('/api/inbox/' + encodeURIComponent(id), { method: 'DELETE' }); toast('已删除'); await refreshInbox(); }
        catch (err) { toast(err.message, 'error'); }
        break;
      }
      default: break;
    }
  }

  function setTheme(val) {
    S.theme = val;
    try { localStorage.setItem('fiw2.theme', val); } catch (e) { /* ignore */ }
    applyTheme();
    const btn = $('#theme-btn'); if (btn) btn.innerHTML = icon(effectiveTheme() === 'dark' ? 'sun' : 'moon', 17);
    if (S.page === 'settings') render(); else { const wrap = $('.settings-grid'); if (wrap) render(); }
  }

  async function onInput(e) {
    if (e.target.id === 'tool-search') { S.toolQuery = e.target.value; const grid = $('#tool-grid'); if (grid) grid.innerHTML = toolGridHtml(); return; }
    if (e.target.id === 'palette-input') {
      S.paletteQuery = e.target.value; S.paletteSel = 0;
      const list = $('#palette-list'); if (list) list.innerHTML = paletteListHtml(paletteItems());
      return;
    }
  }

  async function onChange(e) {
    const num = e.target.closest('[data-setting-number]');
    if (num) { await saveSettingNumber(num.dataset.settingNumber, num.value); }
    const sel = e.target.closest('[data-setting-select]');
    if (sel) { /* reserved */ }
  }

  async function onSubmit(e) {
    if (e.target.id === 'inbox-form') {
      e.preventDefault();
      const ta = $('#inbox-text');
      const text = ta ? ta.value.trim() : '';
      if (!text) { toast('请输入内容', 'error'); return; }
      const title = ($('#inbox-title')?.value || '').trim() || text.split(/\r?\n/)[0].slice(0, 40);
      const kind = $('#inbox-kind')?.value || 'text';
      try {
        await api('/api/inbox', { method: 'POST', body: { text, title, kind } });
        if (ta) ta.value = '';
        const ti = $('#inbox-title'); if (ti) ti.value = '';
        toast('已存入本地收件箱');
        await refreshInbox();
      } catch (err) { toast(err.message, 'error'); }
    }
  }

  async function onKeydown(e) {
    const key = e.key;
    if ((e.metaKey || e.ctrlKey) && key.toLowerCase() === 'k') {
      e.preventDefault();
      if (S.paletteOpen) { S.paletteOpen = false; renderPalette(); }
      else { S.paletteOpen = true; S.paletteQuery = ''; S.paletteSel = 0; renderPalette(); }
      return;
    }
    if (key === 'Escape') {
      if (S.modal) { S.modal = null; renderModal(); return; }
      if (S.paletteOpen) { S.paletteOpen = false; renderPalette(); return; }
    }
    if (S.paletteOpen) {
      const items = paletteItems();
      if (key === 'ArrowDown') { e.preventDefault(); S.paletteSel = Math.min(items.length - 1, S.paletteSel + 1); updatePaletteSelection(); }
      else if (key === 'ArrowUp') { e.preventDefault(); S.paletteSel = Math.max(0, S.paletteSel - 1); updatePaletteSelection(); }
      else if (key === 'Enter') { e.preventDefault(); paletteChoose(S.paletteSel); }
    }
  }
  function updatePaletteSelection() {
    const items = paletteItems();
    const list = $('#palette-list');
    if (list) { list.innerHTML = paletteListHtml(items); const sel = list.querySelector('.palette-item.sel'); if (sel) sel.scrollIntoView({ block: 'nearest' }); }
  }

  // swap the setting-switch click handler: [data-setting-toggle] buttons are handled here (they have no data-action)
  async function onSwitchClick(e) {
    const btn = e.target.closest('[data-setting-toggle]');
    if (!btn) return;
    e.preventDefault();
    await saveSettingToggle(btn.dataset.settingToggle);
  }

  // ---------------------------------------------------------------- routing/render
  function parseHash() {
    const raw = (location.hash || '').replace(/^#\/?/, '');
    const parts = raw.split('/').filter(Boolean);
    const page = parts[0] || 'home';
    if (page === 'tool' && parts[1]) return { page: 'tool', toolId: decodeURIComponent(parts[1]) };
    if (['home', 'tools', 'scenarios', 'data', 'settings'].includes(page)) return { page, toolId: null };
    return { page: 'home', toolId: null };
  }

  function render() {
    applyTheme();
    const app = $('#app');
    const pageInfo = PAGES.find((p) => p.id === S.page);
    const title = S.page === 'tool' ? `${toolById(S.toolId)?.name || '工具'} · 固收工作台` : `${pageInfo?.label || '概览'} · 固收工作台`;
    document.title = title;
    const topTitle = S.page === 'tool' ? (toolById(S.toolId)?.name || '工具') : (pageInfo?.label || '概览');
    const topSub = S.page === 'tool' ? '工具工作区 · 独立窗口' : (pageInfo?.sub || '');

    let contentHtml;
    let noPad = false;
    switch (S.page) {
      case 'tools': contentHtml = renderTools(); break;
      case 'scenarios': contentHtml = renderScenarios(); break;
      case 'data': contentHtml = renderData(); break;
      case 'settings': contentHtml = renderSettings(); break;
      case 'tool': contentHtml = renderWorkspace(); noPad = true; break;
      default: contentHtml = renderHome();
    }
    app.innerHTML = `${sidebarHtml()}<div class="main">${topbarHtml(topTitle, topSub)}<main class="content ${noPad ? 'no-pad' : ''}" id="content">${contentHtml}</main></div>`;
    renderUpdatePills();
    if (S.page === 'scenarios' && !S.scenarios) ensureScenarios().then(() => { if (S.page === 'scenarios') render(); });
    if (S.page === 'tool') syncWorkspace(true);
  }

  function onRouteChange() {
    const r = parseHash();
    const changed = r.page !== S.page || r.toolId !== S.toolId;
    S.page = r.page; S.toolId = r.toolId;
    if (S.page !== 'data') S.modal = null;
    render();
    if (S.page === 'tool' && changed) {
      // If the target tool is stopped/failed and the user navigated directly, show state; openTool handles auto-start.
    }
  }

  async function poll() {
    if (document.hidden) return;
    try {
      const changed = await loadState();
      if (S.page === 'tool') { syncWorkspace(); renderUpdatePills(); }
      else if (changed) { render(); }
      else { renderUpdatePills(); }
    } catch (e) { /* keep silent; next poll retries */ }
  }

  async function bootstrap() {
    applyTheme();
    try { await loadState(); } catch (e) { toast('无法连接工作台服务: ' + e.message, 'error'); }
    try { await Promise.all([ensureScenarios(), ensureProviders()]); } catch (e) { /* ignore */ }
    document.addEventListener('click', onClick);
    document.addEventListener('click', onSwitchClick);
    document.addEventListener('input', onInput);
    document.addEventListener('change', onChange);
    document.addEventListener('submit', onSubmit);
    document.addEventListener('keydown', onKeydown);
    window.addEventListener('hashchange', onRouteChange);
    if (window.matchMedia) {
      window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { if (S.theme === 'system') applyTheme(); });
    }
    onRouteChange();
    setInterval(poll, 2500);
    // Every page visit asks the server to check updates (the server throttles by interval).
    if (S.state?.updateConfig?.checkOnVisit !== false) {
      api('/api/update/check', { method: 'POST', body: { force: false } })
        .then((res) => { if (res.update && S.state) { S.state.update = res.update; renderUpdatePills(); renderPageBanner(); } })
        .catch(() => {});
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bootstrap);
  else bootstrap();
})();
