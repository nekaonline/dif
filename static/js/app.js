/* نقطه ورود رابط کاربری: راه‌اندازی، نشست، مسیرها و قالب اصلی */
import { api, onUnauthorized, download, query } from './api.js';
import ui, { icon, esc, toast, openModal } from './ui.js';
import { destroyAllCharts } from './charts.js';

import loginView from './views/login.js';
import dashboardView from './views/dashboard.js';
import reconNewView from './views/recon-new.js';
import runsView from './views/runs.js';
import runDetailView from './views/run-detail.js';
import reportsView from './views/reports.js';
import doctorsView from './views/doctors.js';
import catalogView from './views/catalog.js';
import usersView from './views/users.js';
import settingsView, { applyFontScale } from './views/settings.js';
import backupsView from './views/backups.js';
import auditView from './views/audit.js';
import profileView from './views/profile.js';

const appRoot = document.getElementById('app');
const FALLBACK_THEME = {
  id: 'teal', name: 'سبز درمانی', primary: '#0f766e', primary_dark: '#115e59', accent: '#14b8a6',
  soft: '#ecfdf5', border: '#99f6e4', gradient: ['#0f766e', '#0d9488', '#14b8a6'],
  charts: ['#0f766e', '#14b8a6', '#0ea5e9', '#f59e0b', '#8b5cf6', '#ef4444'],
};

export const state = {
  user: null,
  permissions: [],
  settings: {},
  meta: null,
  theme: FALLBACK_THEME,
  mustChangePassword: false,
  currentRoute: '',
  routeReady: true,
};

export function can(permission) {
  if (!permission) return true;
  if (!state.user) return false;
  if (state.user.role === 'admin') return true;
  return state.permissions.includes(permission);
}

const ROUTES = [
  { path: '/dashboard', view: dashboardView, permission: 'dashboard.view', title: 'داشبورد', breadcrumb: ['خانه'] },
  { path: '/recon/new', view: reconNewView, permission: 'recon.run', title: 'مغایرت‌گیری جدید', breadcrumb: ['مغایرت‌گیری'] },
  { path: '/runs', view: runsView, permission: 'recon.view', title: 'پرونده‌های مغایرت', breadcrumb: ['مغایرت‌گیری'] },
  { path: '/runs/:id', view: runDetailView, permission: 'recon.view', title: 'جزئیات پرونده', breadcrumb: ['پرونده‌های مغایرت'] },
  { path: '/reports', view: reportsView, permission: 'reports.view', title: 'گزارش‌های تحلیلی', breadcrumb: ['گزارش‌ها'] },
  { path: '/reports/:key', view: reportsView, permission: 'reports.view', title: 'گزارش تحلیلی', breadcrumb: ['گزارش‌ها'] },
  { path: '/doctors', view: doctorsView, permission: 'recon.view', title: 'مدیریت پزشکان', breadcrumb: ['مدیریت'] },
  { path: '/catalog', view: catalogView, permission: 'recon.view', title: 'کاتالوگ خدمات', breadcrumb: ['مدیریت'] },
  { path: '/users', view: usersView, permission: 'users.manage', title: 'کاربران و دسترسی‌ها', breadcrumb: ['مدیریت'] },
  { path: '/backups', view: backupsView, permission: 'backup.manage', title: 'پشتیبان‌گیری و بازگردانی', breadcrumb: ['سیستم'] },
  { path: '/settings', view: settingsView, permission: 'settings.manage', title: 'تنظیمات برنامه', breadcrumb: ['سیستم'] },
  { path: '/audit', view: auditView, permission: 'audit.view', title: 'گزارش عملیات', breadcrumb: ['سیستم'] },
  { path: '/profile', view: profileView, permission: null, title: 'حساب کاربری من', breadcrumb: ['حساب من'] },
];

const NAV_GROUPS = [
  {
    title: 'عملیات',
    items: [
      { href: '#/dashboard', label: 'داشبورد', icon: 'dashboard', permission: 'dashboard.view' },
      { href: '#/recon/new', label: 'مغایرت‌گیری جدید', icon: 'plus', permission: 'recon.run' },
      { href: '#/runs', label: 'پرونده‌های مغایرت', icon: 'list', permission: 'recon.view' },
      { href: '#/reports', label: 'گزارش‌های تحلیلی', icon: 'chart', permission: 'reports.view' },
    ],
  },
  {
    title: 'مدیریت',
    items: [
      { href: '#/doctors', label: 'پزشکان', icon: 'stethoscope', permission: 'recon.view' },
      { href: '#/catalog', label: 'کاتالوگ خدمات', icon: 'tags', permission: 'recon.view' },
      { href: '#/users', label: 'کاربران و دسترسی', icon: 'users', permission: 'users.manage' },
    ],
  },
  {
    title: 'سیستم',
    items: [
      { href: '#/backups', label: 'پشتیبان‌گیری', icon: 'database', permission: 'backup.manage' },
      { href: '#/settings', label: 'تنظیمات', icon: 'settings', permission: 'settings.manage' },
      { href: '#/audit', label: 'گزارش عملیات', icon: 'history', permission: 'audit.view' },
    ],
  },
];

/* ------------------------------------------------------------------ theme */
export function applyTheme(themeId, { persist = true } = {}) {
  const themes = state.meta?.themes || [FALLBACK_THEME];
  const theme = themes.find((item) => item.id === themeId) || themes[0] || FALLBACK_THEME;
  state.theme = theme;
  const root = document.documentElement;
  root.style.setProperty('--primary', theme.primary);
  root.style.setProperty('--primary-dark', theme.primary_dark || theme.primary);
  root.style.setProperty('--accent', theme.accent);
  root.style.setProperty('--soft', theme.soft);
  root.style.setProperty('--border', theme.border);
  root.style.setProperty('--g1', theme.gradient?.[0] || theme.primary);
  root.style.setProperty('--g2', theme.gradient?.[1] || theme.primary);
  root.style.setProperty('--g3', theme.gradient?.[2] || theme.accent);
  (theme.charts || []).forEach((color, index) => {
    root.style.setProperty(`--chart-${index + 1}`, color);
  });
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme.primary);
  if (persist) {
    try {
      localStorage.setItem('dif_theme', theme.id);
    } catch {
      /* noop */
    }
  }
  return theme;
}

function preferredTheme() {
  try {
    return localStorage.getItem('dif_theme');
  } catch {
    return null;
  }
}

function routeMatch(hashPath) {
  const segments = hashPath.split('/').filter(Boolean);
  for (const route of ROUTES) {
    const routeSegments = route.path.split('/').filter(Boolean);
    if (routeSegments.length !== segments.length) continue;
    const params = {};
    let matched = true;
    for (let index = 0; index < routeSegments.length; index += 1) {
      const pattern = routeSegments[index];
      if (pattern.startsWith(':')) {
        params[pattern.slice(1)] = decodeURIComponent(segments[index]);
      } else if (pattern !== segments[index]) {
        matched = false;
        break;
      }
    }
    if (matched) return { route, params };
  }
  return null;
}

function currentHashPath() {
  const hash = window.location.hash.replace(/^#/, '');
  if (!hash || hash === '/') return '/dashboard';
  return hash.split('?')[0];
}

/* ------------------------------------------------------------------- boot */
async function boot() {
  onUnauthorized(() => {
    if (state.user) {
      state.user = null;
      toast('نشست شما منقضی شده است؛ دوباره وارد شوید.', 'warn');
      renderLogin();
    }
  });

  let meta;
  try {
    meta = await api.get('/api/meta');
  } catch {
    appRoot.innerHTML = `<div class="boot-screen">
      <div class="boot-logo">!</div>
      <div class="boot-text">ارتباط با سرور برقرار نشد. برنامه را اجرا و صفحه را بازخوانی کنید.</div>
      <button class="btn btn-primary" onclick="location.reload()">تلاش مجدد</button>
    </div>`;
    return;
  }
  state.meta = meta;
  applyTheme(preferredTheme() || meta.theme, { persist: false });

  try {
    const session = await api.get('/api/auth/me');
    startApp(session);
  } catch {
    renderLogin();
  }
}

function startApp(session) {
  state.user = session.user;
  state.permissions = session.permissions || [];
  state.settings = session.settings || {};
  state.meta = session.meta || state.meta;
  state.mustChangePassword = Boolean(session.user.must_change_password);
  state.currentRoute = '';
  state.routeReady = true;
  applyTheme(state.settings?.general?.theme || state.theme.id);
  applyFontScale(state.settings?.general?.font_scale || 'normal');
  renderShell();
  if (!window.location.hash) {
    window.location.hash = '#/dashboard';
  }
  scheduleRoute();
  if (state.mustChangePassword) {
    setTimeout(() => openChangePassword(true), 400);
  }
}

function renderLogin() {
  destroyAllCharts();
  state.currentRoute = '';
  state.routeReady = true;
  appRoot.innerHTML = '';
  const host = document.createElement('div');
  appRoot.appendChild(host);
  loginView.render(host, {
    meta: state.meta,
    theme: state.theme,
    applyTheme: (id) => applyTheme(id),
    onSuccess: (session) => {
      startApp(session);
      window.location.hash = '#/dashboard';
    },
  });
}

/* ------------------------------------------------------------------ shell */
function shellHTML() {
  const nav = NAV_GROUPS.map((group) => {
    const items = group.items.filter((item) => can(item.permission));
    if (!items.length) return '';
    return `<div class="nav-section">${esc(group.title)}</div>
      ${items.map((item) => `<a class="nav-item" href="${item.href}" data-nav="${item.href}">
        ${icon(item.icon, 19)}<span>${esc(item.label)}</span></a>`).join('')}`;
  }).join('');

  const today = state.meta?.current_jalali?.label || '';
  const hospital = state.settings?.general?.hospital_name || state.meta?.hospital_name || '';
  const roleLabel = state.user?.role_label || '';

  return `
  <div class="shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">${icon('hospital', 24)}</div>
        <div class="brand-text">
          <strong>مغایرت‌گیری ویزیت</strong>
          <span>${esc(hospital)}</span>
        </div>
      </div>
      <nav class="nav">${nav}</nav>
      <div class="sidebar-foot">
        <div class="user-chip">
          <span class="avatar">${esc(ui.initials(state.user?.full_name || state.user?.username))}</span>
          <div class="meta" style="line-height:1.5">
            <strong style="font-size:12px">${esc(state.user?.full_name || state.user?.username)}</strong>
            <span style="font-size:10px;opacity:.75">${esc(roleLabel)}</span>
          </div>
        </div>
        <div class="flex between items-center" style="opacity:.85">
          <span>${icon('clock', 13)} ${esc(today)}</span>
          <span>نسخه ${esc(state.meta?.version || '')}</span>
        </div>
      </div>
    </aside>
    <div class="sidebar-backdrop" data-sidebar-close></div>
    <div class="main">
      <header class="topbar">
        <button class="icon-btn menu-toggle" data-menu-toggle aria-label="منو">${icon('menu')}</button>
        <div>
          <h2 id="page-title">داشبورد</h2>
          <div class="crumbs" id="page-crumbs">خانه</div>
        </div>
        <div class="top-actions">
          <span class="badge gray hide-sm" title="تاریخ امروز">${icon('calendar', 14)} ${esc(today)}</span>
          ${can('settings.manage') ? `<a class="icon-btn" href="#/settings" title="تنظیمات">${icon('settings')}</a>` : ''}
          <div class="user-menu">
            <button class="user-chip" data-user-menu aria-label="حساب کاربری">
              <span class="avatar">${esc(ui.initials(state.user?.full_name || state.user?.username))}</span>
              <span class="meta">
                <strong>${esc(state.user?.full_name || state.user?.username)}</strong>
                <span>${esc(roleLabel)}</span>
              </span>
              ${icon('chevronDown', 14)}
            </button>
            <div class="dropdown" id="user-dropdown">
              <a href="#/profile">${icon('user', 16)} حساب کاربری من</a>
              ${can('settings.manage') ? `<a href="#/settings">${icon('settings', 16)} تنظیمات</a>` : ''}
              ${can('audit.view') ? `<a href="#/audit">${icon('history', 16)} گزارش عملیات</a>` : ''}
              <hr>
              <button class="danger" data-logout>${icon('logout', 16)} خروج از سامانه</button>
            </div>
          </div>
        </div>
      </header>
      <main class="page" id="view-container"></main>
    </div>
  </div>`;
}

function renderShell() {
  document.body.classList.remove('sidebar-open');
  appRoot.innerHTML = shellHTML();
  bindShell();
}

function bindShell() {
  document.querySelector('[data-menu-toggle]')?.addEventListener('click', () => {
    document.body.classList.toggle('sidebar-open');
  });
  document.querySelector('[data-sidebar-close]')?.addEventListener('click', () => {
    document.body.classList.remove('sidebar-open');
  });

  const dropdown = document.getElementById('user-dropdown');
  const menuButton = document.querySelector('[data-user-menu]');
  menuButton?.addEventListener('click', (event) => {
    event.stopPropagation();
    dropdown.classList.toggle('open');
  });
  document.addEventListener('click', (event) => {
    if (dropdown && !dropdown.contains(event.target) && !menuButton?.contains(event.target)) {
      dropdown.classList.remove('open');
    }
  });
  document.querySelector('[data-logout]')?.addEventListener('click', async () => {
    try {
      await api.post('/api/auth/logout');
    } catch {
      /* noop */
    }
    state.user = null;
    renderLogin();
    window.location.hash = '';
  });
  document.querySelectorAll('[data-nav]').forEach((link) => {
    link.addEventListener('click', () => document.body.classList.remove('sidebar-open'));
  });
}

function setActiveNav(path) {
  document.querySelectorAll('[data-nav]').forEach((link) => {
    const href = (link.getAttribute('href') || '').replace(/^#/, '');
    const active = path === href || (href !== '/dashboard' && path.startsWith(href)) ||
      (href === '/runs' && path.startsWith('/runs/')) ||
      (href === '/reports' && path.startsWith('/reports/'));
    link.classList.toggle('active', active);
  });
}

function setHeader(route, params) {
  const title = document.getElementById('page-title');
  const crumbs = document.getElementById('page-crumbs');
  if (!title) return;
  let label = route.title;
  if (route.path === '/runs/:id') label = 'جزئیات پرونده مغایرت';
  title.textContent = label;
  const parts = [...(route.breadcrumb || []), label];
  if (crumbs) crumbs.innerHTML = parts.map((part, index) =>
    `${index ? '<span class="sep">/</span>' : ''}${esc(part)}`).join('');
}

export function navigate(path) {
  window.location.hash = path.startsWith('#') ? path : `#${path}`;
}

/* ----------------------------------------------------------------- router */
async function handleRoute() {
  if (!state.user) return;
  const path = currentHashPath();
  if (path === state.currentRoute && state.routeReady) return;
  state.currentRoute = path;
  state.routeReady = false;
  const matched = routeMatch(path);

  if (!matched) {
    renderNotFound(path);
    state.routeReady = true;
    return;
  }
  const { route, params } = matched;
  if (!can(route.permission)) {
    renderForbidden();
    state.routeReady = true;
    return;
  }

  destroyAllCharts();
  setActiveNav(path);
  setHeader(route, params);
  const container = document.getElementById('view-container');
  if (!container) return;
  container.innerHTML = ui.spinnerBlock();
  const ctx = {
    state,
    can,
    params,
    navigate,
    download,
    query,
    meta: state.meta,
    settings: state.settings,
    applyTheme,
    refreshSession: async () => {
      const session = await api.get('/api/auth/me');
      state.user = session.user;
      state.permissions = session.permissions;
      state.settings = session.settings;
      state.meta = session.meta || state.meta;
    },
    openChangePassword: () => openChangePassword(false),
    reload: () => {
      state.routeReady = true;
      return handleRoute();
    },
  };
  try {
    await route.view.render(container, ctx);
  } catch (error) {
    console.error(error);
    container.innerHTML = `<div class="card"><div class="card-body">
      ${ui.alertBox(esc(error.message || 'خطای نامشخص'), 'danger')}
      <button class="btn mt-16" data-retry>تلاش مجدد</button>
    </div></div>`;
    container.querySelector('[data-retry]')?.addEventListener('click', () => handleRoute());
  } finally {
    state.routeReady = true;
  }
}

function renderForbidden() {
  const container = document.getElementById('view-container');
  if (!container) return;
  container.innerHTML = `<div class="card"><div class="card-body center" style="padding:60px 20px">
    <div style="font-size:40px;opacity:.25;margin-bottom:10px">${icon('lock', 48)}</div>
    <h3>دسترسی به این بخش مجاز نیست</h3>
    <p class="muted mt-6">برای دریافت دسترسی با مدیر سیستم تماس بگیرید.</p>
    <a class="btn btn-primary mt-16" href="#/dashboard">بازگشت به داشبورد</a>
  </div></div>`;
}

function renderNotFound(path) {
  const container = document.getElementById('view-container');
  if (!container) return;
  container.innerHTML = `<div class="card"><div class="card-body center" style="padding:60px 20px">
    <h3>صفحه پیدا نشد</h3>
    <p class="muted mt-6">مسیر «${esc(path)}» وجود ندارد.</p>
    <a class="btn btn-primary mt-16" href="#/dashboard">بازگشت به داشبورد</a>
  </div></div>`;
}

/* -------------------------------------------------------- password change */
export function openChangePassword(force = false) {
  const modal = openModal({
    title: force ? 'تغییر رمز عبور الزامی است' : 'تغییر رمز عبور',
    closable: !force,
    body: `
      ${force ? ui.alertBox('برای امنیت حساب، لطفاً رمز عبور پیش‌فرض را تغییر دهید.', 'warn') : ''}
      <div class="field mt-16"><label>رمز عبور فعلی</label><input class="input" type="password" data-current autocomplete="current-password"></div>
      <div class="field"><label>رمز عبور جدید</label><input class="input" type="password" data-new autocomplete="new-password"></div>
      <div class="field"><label>تکرار رمز جدید</label><input class="input" type="password" data-repeat autocomplete="new-password"></div>
      <div data-error></div>`,
    footer: `<div class="spacer"></div><button class="btn btn-primary" data-save>ذخیره رمز جدید</button>`,
    onMount(root, close) {
      const button = root.querySelector('[data-save]');
      const errorBox = root.querySelector('[data-error]');
      button.addEventListener('click', async () => {
        const current = root.querySelector('[data-current]').value;
        const next = root.querySelector('[data-new]').value;
        const repeat = root.querySelector('[data-repeat]').value;
        errorBox.innerHTML = '';
        if (!current || !next) {
          errorBox.innerHTML = ui.alertBox('همه فیلدها را پر کنید.', 'danger');
          return;
        }
        if (next !== repeat) {
          errorBox.innerHTML = ui.alertBox('رمز جدید و تکرار آن یکسان نیست.', 'danger');
          return;
        }
        ui.setLoading(button, true);
        try {
          await api.post('/api/auth/change-password', { current_password: current, new_password: next });
          state.mustChangePassword = false;
          state.user.must_change_password = false;
          toast('رمز عبور با موفقیت تغییر کرد.', 'success');
          close();
        } catch (error) {
          errorBox.innerHTML = ui.alertBox(esc(error.message), 'danger');
        } finally {
          ui.setLoading(button, false);
        }
      });
    },
  });
  return modal;
}

/* --------------------------------------------------------------- listeners */
let routeTimer = null;
function scheduleRoute() {
  // برخی مرورگرها/محیط‌ها رویداد hashchange را بیش از یک‌بار می‌فرستند؛
  // یک بارگذاری تکراری می‌تواند باعث دوباره‌سازی هم‌زمان صفحه و نمودارها شود.
  clearTimeout(routeTimer);
  routeTimer = setTimeout(() => {
    routeTimer = null;
    if (state.user) handleRoute();
  }, 16);
}

window.addEventListener('hashchange', scheduleRoute);
window.addEventListener('unhandledrejection', (event) => {
  if (event.reason?.status === 401 || event.reason?.status === 403) return;
  console.error(event.reason);
});

boot();

export { download, query };
