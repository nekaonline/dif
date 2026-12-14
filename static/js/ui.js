/* ابزارهای رابط کاربری: آیکن، اعلان، مودال و قالب‌بندی اعداد */

const ICON_PATHS = {
  dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  users: '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  user: '<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
  stethoscope: '<path d="M4.5 3v6a4.5 4.5 0 0 0 9 0V3"/><path d="M3 3h3M12 3h3"/><path d="M9 13.5v2a4.5 4.5 0 0 0 9 0V13"/><circle cx="18" cy="10" r="2.5"/>',
  tags: '<path d="M20.6 13.4 12 22l-9-9V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
  layers: '<path d="M12 2 2 7l10 5 10-5-10-5Z"/><path d="m2 17 10 5 10-5"/><path d="m2 12 10 5 10-5"/>',
  chart: '<path d="M3 3v18h18"/><rect x="7" y="11" width="3" height="6" rx=".8"/><rect x="12.5" y="7" width="3" height="10" rx=".8"/><rect x="18" y="13" width="3" height="4" rx=".8"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.87l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.7 1.7 0 0 0-1.87-.34 1.7 1.7 0 0 0-1 1.55V21a2 2 0 1 1-4 0v-.09a1.7 1.7 0 0 0-1.1-1.55 1.7 1.7 0 0 0-1.88.34l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.7 1.7 0 0 0 .34-1.87 1.7 1.7 0 0 0-1.55-1H3a2 2 0 1 1 0-4h.09a1.7 1.7 0 0 0 1.55-1.1 1.7 1.7 0 0 0-.34-1.88l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.7 1.7 0 0 0 1.87.34H9a1.7 1.7 0 0 0 1-1.55V3a2 2 0 1 1 4 0v.09a1.7 1.7 0 0 0 1 1.55 1.7 1.7 0 0 0 1.87-.34l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.7 1.7 0 0 0-.34 1.87V9a1.7 1.7 0 0 0 1.55 1H21a2 2 0 1 1 0 4h-.09a1.7 1.7 0 0 0-1.55 1z"/>',
  database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.66 3.58 3 8 3s8-1.34 8-3V5"/><path d="M4 11v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
  history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l3 2"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 8 5-5 5 5"/><path d="M12 3v12"/>',
  print: '<path d="M6 9V2h12v7"/><rect x="6" y="14" width="12" height="8"/><path d="M6 18H4a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2h-2"/>',
  check: '<path d="m20 6-11 11-5-5"/>',
  checkCircle: '<circle cx="12" cy="12" r="9"/><path d="m8.5 12.5 2.5 2.5 4.5-5"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  trash: '<path d="M3 6h18"/><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M8 13h8M8 17h8"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 11h18"/>',
  alert: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/>',
  refresh: '<path d="M21 2v6h-6"/><path d="M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M3 22v-6h6"/><path d="M21 12a9 9 0 0 1-15 6.7L3 16"/>',
  arrowLeft: '<path d="M19 12H5"/><path d="m12 19-7-7 7-7"/>',
  arrowRight: '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  eyeOff: '<path d="M17.9 17.9A10.6 10.6 0 0 1 12 19c-6.5 0-10-7-10-7a18 18 0 0 1 5.1-4.9"/><path d="M9.9 4.2A10.6 10.6 0 0 1 12 4c6.5 0 10 7 10 7a18 18 0 0 1-2.2 3.1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/><path d="m2 2 20 20"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  trend: '<path d="m3 17 6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  pie: '<path d="M21.2 15.9A10 10 0 1 1 8.1 2 8 8 0 0 0 21.2 15.9z"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  clipboard: '<path d="M9 3h6a1 1 0 0 1 1 1v1H8V4a1 1 0 0 1 1-1z"/><path d="M8 5H6a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"/><path d="M9 12h6M9 16h4"/>',
  compare: '<path d="M4 6h7M4 12h7M4 18h7"/><path d="M17 4l4 4-4 4"/><path d="M21 8h-6"/><path d="M7 14l-4 4 4 4"/>',
  sparkle: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4"/><path d="m6.3 6.3 2.8 2.8M14.9 14.9l2.8 2.8M17.7 6.3l-2.8 2.8M9.1 14.9l-2.8 2.8"/>',
  home: '<path d="m3 10 9-7 9 7v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 22V12h6v10"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  filter: '<path d="M3 5h18l-7 8v6l-4 2v-8z"/>',
  more: '<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>',
  coins: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v5c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/><path d="M4 11v5c0 1.7 3.6 3 8 3s8-1.3 8-3v-5"/>',
  hospital: '<path d="M4 21V7l8-4 8 4v14"/><path d="M9 21v-6h6v6"/><path d="M12 8v4M10 10h4"/>',
  activity: '<path d="M3 12h4l2 6 4-14 2 8h6"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  mail: '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="m2 7 10 6 10-6"/>',
  phone: '<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.6a2 2 0 0 1-.5 2.1L8.1 9.6a16 16 0 0 0 6 6l1.2-1.2a2 2 0 0 1 2.1-.5c.8.3 1.7.6 2.6.7a2 2 0 0 1 1.7 2z"/>',
};

export function icon(name, size = 18, cls = '') {
  const paths = ICON_PATHS[name] || ICON_PATHS.info;
  return `<svg class="${cls}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
}

const NUMBER_FORMAT = new Intl.NumberFormat('fa-IR');
const YEAR_FORMAT = new Intl.NumberFormat('fa-IR', { useGrouping: false });
const PERCENT_FORMAT = new Intl.NumberFormat('fa-IR', { maximumFractionDigits: 1 });
const MONEY_FORMAT = new Intl.NumberFormat('fa-IR', { maximumFractionDigits: 0 });

export function esc(value) {
  if (value === null || value === undefined) return '';
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function fa(value) {
  if (value === null || value === undefined || value === '') return '۰';
  const number = Number(value);
  if (Number.isNaN(number)) return esc(value);
  return NUMBER_FORMAT.format(number);
}

/** سال و شماره‌های چهاررقمی نباید جداکننده هزارگان بگیرند (۱۴۰۴ نه ۱٬۴۰۴) */
export function money(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return '۰';
  return MONEY_FORMAT.format(Math.round(number));
}

export function faYear(value) {
  if (value === null || value === undefined || value === '') return '';
  const number = Number(value);
  if (!Number.isFinite(number)) return esc(value);
  return YEAR_FORMAT.format(Math.trunc(number));
}

export function pct(value) {
  const number = Number(value || 0);
  return `${PERCENT_FORMAT.format(number)}٪`;
}

export function bytes(size) {
  const value = Number(size || 0);
  if (value < 1024) return `${fa(value)} بایت`;
  if (value < 1024 * 1024) return `${PERCENT_FORMAT.format(value / 1024)} کیلوبایت`;
  return `${PERCENT_FORMAT.format(value / 1024 / 1024)} مگابایت`;
}

export function initials(name = '') {
  const parts = String(name).replace(/^دکتر\s+/, '').trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return '؟';
  if (parts.length === 1) return parts[0].slice(0, 2);
  return parts[0].charAt(0) + parts[1].charAt(0);
}

export function debounce(fn, wait = 320) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

/* ------------------------------------------------------------------ toast */
export function toast(message, type = 'success', timeout = 3800) {
  const root = document.getElementById('toast-root');
  if (!root) return;
  const node = document.createElement('div');
  node.className = `toast ${type}`;
  const glyph = { success: '✓', error: '!', info: 'i', warn: '!' }[type] || 'i';
  node.innerHTML = `<span class="ic">${glyph}</span><span>${esc(message)}</span>`;
  root.appendChild(node);
  setTimeout(() => {
    node.classList.add('out');
    setTimeout(() => node.remove(), 220);
  }, timeout);
}

/* ------------------------------------------------------------------ modal */
let modalStack = [];

export function openModal({ title = '', body = '', footer = '', size = '', onMount, closable = true }) {
  const root = document.getElementById('modal-root');
  const backdrop = document.createElement('div');
  backdrop.className = 'modal-backdrop';
  backdrop.innerHTML = `
    <div class="modal ${size}" role="dialog" aria-modal="true">
      <div class="modal-head">
        <h3>${esc(title)}</h3>
        ${closable ? `<button class="icon-btn close" type="button" aria-label="بستن">${icon('x')}</button>` : ''}
      </div>
      <div class="modal-body">${body}</div>
      ${footer ? `<div class="modal-foot">${footer}</div>` : ''}
    </div>`;
  root.appendChild(backdrop);
  const entry = { backdrop, close };
  modalStack.push(entry);

  function close() {
    backdrop.remove();
    modalStack = modalStack.filter((item) => item !== entry);
  }

  backdrop.querySelector('.close')?.addEventListener('click', close);
  backdrop.addEventListener('mousedown', (event) => {
    if (closable && event.target === backdrop) close();
  });
  const onKey = (event) => {
    if (event.key === 'Escape' && closable) {
      close();
      document.removeEventListener('keydown', onKey);
    }
  };
  document.addEventListener('keydown', onKey);

  if (onMount) onMount(backdrop, close);
  return { root: backdrop, close };
}

export function confirmDialog({
  title = 'تأیید عملیات',
  message = '',
  confirmText = 'تأیید',
  cancelText = 'انصراف',
  danger = false,
  requireText = '',
}) {
  return new Promise((resolve) => {
    const modal = openModal({
      title,
      size: 'sm',
      body: `
        <p style="font-size:13px;line-height:2;color:var(--text-2)">${message}</p>
        ${requireText ? `<div class="field mt-16"><label>برای تأیید عبارت <b>${esc(requireText)}</b> را وارد کنید</label>
          <input class="input" data-confirm-input autocomplete="off"></div>` : ''}
      `,
      footer: `
        <button class="btn" data-cancel>${esc(cancelText)}</button>
        <div class="spacer"></div>
        <button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" data-ok>${esc(confirmText)}</button>
      `,
      onMount(root, close) {
        const okBtn = root.querySelector('[data-ok]');
        const input = root.querySelector('[data-confirm-input]');
        if (requireText && input) {
          okBtn.disabled = true;
          input.addEventListener('input', () => {
            okBtn.disabled = input.value.trim() !== requireText;
          });
        }
        root.querySelector('[data-cancel]').addEventListener('click', () => {
          close();
          resolve(false);
        });
        okBtn.addEventListener('click', () => {
          close();
          resolve(true);
        });
        setTimeout(() => input?.focus(), 60);
      },
    });
    modal.root.addEventListener('mousedown', (event) => {
      if (event.target === modal.root) resolve(false);
    });
  });
}

/* --------------------------------------------------------------- helpers */
export function setLoading(button, loading, label = 'در حال انجام…') {
  if (!button) return;
  if (loading) {
    button.dataset.loading = '1';
    button.dataset.original = button.innerHTML;
    button.innerHTML = `<span class="spinner"></span><span>${esc(label)}</span>`;
    button.disabled = true;
  } else {
    button.disabled = false;
    if (button.dataset.original) button.innerHTML = button.dataset.original;
    delete button.dataset.loading;
    delete button.dataset.original;
  }
}

export function field(label, inputHtml, hint = '') {
  return `<div class="field"><label>${esc(label)}</label>${inputHtml}${hint ? `<div class="hint">${hint}</div>` : ''}</div>`;
}

export function alertBox(message, type = 'info', extra = '') {
  const iconName = { info: 'info', warn: 'alert', danger: 'alert', ok: 'checkCircle' }[type] || 'info';
  return `<div class="alert ${type}">${icon(iconName, 18)}<div style="flex:1">${message}</div>${extra}</div>`;
}

export function emptyState(text, iconName = 'folder', compact = false) {
  return `<div class="table-empty" ${compact ? 'style="padding:26px 20px"' : ''}>${icon(iconName, 38)}<div>${esc(text)}</div></div>`;
}

export function statusBadge(status) {
  const map = {
    open: ['red', 'بررسی نشده'],
    reviewed: ['amber', 'بررسی شد'],
    resolved: ['green', 'حل شد'],
  };
  const [cls, label] = map[status] || ['gray', status];
  return `<span class="badge ${cls} dot">${esc(label)}</span>`;
}

export function typeBadge(type) {
  const map = {
    his_only: ['red', 'فقط HIS'],
    insurance_only: ['amber', 'فقط بیمه'],
    duplicate: ['violet', 'تکراری'],
    matched: ['green', 'مطابق'],
    service_only: ['blue', 'خدمات HIS'],
    insurance_service_only: ['blue', 'خدمات بیمه'],
  };
  const [cls, label] = map[type] || ['gray', type];
  return `<span class="badge ${cls}">${esc(label)}</span>`;
}

export function categoryBadge(category, label) {
  const map = { visit: 'blue', drug: 'green', paraclinic: 'violet', service: 'amber', unknown: 'gray' };
  return `<span class="badge ${map[category] || 'gray'}">${esc(label || category)}</span>`;
}

export function pager(meta, onNavigate) {
  const { page = 1, pages = 1 } = meta;
  if (pages <= 1) return '';
  const items = [];
  const push = (value, label = null, active = false, disabled = false) => {
    items.push(
      `<button type="button" data-page="${value}" class="${active ? 'active' : ''}" ${disabled ? 'disabled' : ''}>${label ?? fa(value)}</button>`,
    );
  };
  push(page - 1, '‹', false, page <= 1);
  const start = Math.max(1, page - 2);
  const end = Math.min(pages, page + 2);
  if (start > 1) push(1, '۱');
  if (start > 2) items.push('<button disabled>…</button>');
  for (let index = start; index <= end; index += 1) push(index, null, index === page);
  if (end < pages - 1) items.push('<button disabled>…</button>');
  if (end < pages) push(pages, fa(pages));
  push(page + 1, '›', false, page >= pages);
  return `<div class="pager" data-pager>${items.join('')}</div>`;
}

export function bindPager(container, handler) {
  container.querySelectorAll('[data-page]').forEach((button) => {
    button.addEventListener('click', () => {
      const page = Number(button.dataset.page);
      if (page >= 1) handler(page);
    });
  });
}

export function downloadLink(filename, content) {
  const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function copyText(text) {
  return navigator.clipboard?.writeText(text).then(() => toast('در حافظه کپی شد.', 'success'));
}

export function spinnerBlock(label = 'در حال بارگذاری…') {
  return `<div class="page-loading"><span class="spinner dark"></span><span>${esc(label)}</span></div>`;
}

export function formatDateTime(value) {
  if (!value) return '—';
  return esc(value);
}

export default {
  icon, esc, fa, faYear, pct, bytes, initials, debounce, toast, openModal, confirmDialog, setLoading,
  field, alertBox, emptyState, statusBadge, typeBadge, categoryBadge, pager, bindPager,
  spinnerBlock, formatDateTime, copyText, downloadLink,
};
