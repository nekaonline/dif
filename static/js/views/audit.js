/* گزارش عملیات کاربران */
import { api, query } from '../api.js';
import ui, { icon, esc, fa, debounce } from '../ui.js';

async function render(root, ctx) {
  const state = { q: '', page: 1 };

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>گزارش عملیات</h1>
        <p>سابقه ورود، تغییرات داده‌ها، مغایرت‌گیری، خروجی‌ها و پشتیبان‌گیری کاربران.</p>
      </div>
    </div>
    <div class="card">
      <div class="table-tools">
        <div class="search">${icon('search', 16)}<input class="input" placeholder="جستجوی کاربر یا شرح عملیات…" data-q></div>
        <div class="spacer"></div>
        <span class="small muted" data-total></span>
      </div>
      <div data-list>${ui.spinnerBlock()}</div>
    </div>`;

  const listHost = root.querySelector('[data-list]');
  const totalLabel = root.querySelector('[data-total]');

  async function load(page = 1) {
    state.page = page;
    listHost.innerHTML = `<div class="page-loading"><span class="spinner dark"></span> در حال بارگذاری…</div>`;
    try {
      const data = await api.get(`/api/audit${query({ q: state.q, page, page_size: 40 })}`);
      totalLabel.textContent = `${fa(data.total)} رویداد`;
      if (!data.items.length) {
        listHost.innerHTML = ui.emptyState('رویدادی با این شرایط پیدا نشد.', 'history');
        return;
      }
      listHost.innerHTML = `
        <div class="table-wrap">
          <table class="data">
            <thead><tr><th>زمان</th><th>کاربر</th><th>عملیات</th><th>شرح</th><th>IP</th></tr></thead>
            <tbody>
              ${data.items.map((item) => `
                <tr>
                  <td class="tiny muted nowrap">${esc(item.created_at)}</td>
                  <td class="strong small">${esc(item.username)}</td>
                  <td><span class="badge ${item.action.includes('fail') ? 'red' : item.action.includes('delete') ? 'amber' : 'blue'}">
                    ${esc(item.action_label)}</span></td>
                  <td class="small">${esc(item.detail || '—')}</td>
                  <td class="tiny muted mono">${esc(item.ip || '—')}</td>
                </tr>`).join('')}
            </tbody>
          </table>
        </div>
        <div class="table-foot">
          <span>صفحه ${fa(data.page)} از ${fa(data.pages)}</span>
          ${ui.pager(data)}
        </div>`;
      ui.bindPager(listHost, (pageNumber) => load(pageNumber));
    } catch (error) {
      listHost.innerHTML = `<div class="card-body">${ui.alertBox(esc(error.message), 'danger')}</div>`;
    }
  }

  root.querySelector('[data-q]').addEventListener('input', debounce((event) => {
    state.q = event.target.value.trim();
    load(1);
  }, 350));

  load(1);
}

export default { render };
