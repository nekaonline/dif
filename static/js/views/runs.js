/* فهرست پرونده‌های مغایرت */
import { api, query } from '../api.js';
import ui, { icon, esc, fa, faYear, pct, toast, debounce } from '../ui.js';

async function render(root, ctx) {
  const filters = { q: '', year: '', month: '', doctor_id: '', page: 1 };
  let facets = { years: [], doctors: [] };

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>پرونده‌های مغایرت</h1>
        <p>هر پرونده متعلق به یک پزشک و یک ماه شمسی است. برای دیدن جزئیات و تغییر وضعیت بررسی، روی پرونده کلیک کنید.</p>
      </div>
      <div class="actions">
        <a class="btn" href="#/reports/top_doctors">${icon('chart', 16)} گزارش تحلیلی</a>
        ${ctx.can('recon.run') ? `<a class="btn btn-primary" href="#/recon/new">${icon('plus', 17)} مغایرت‌گیری جدید</a>` : ''}
      </div>
    </div>
    <div class="card">
      <div class="table-tools">
        <div class="search">
          ${icon('search', 16)}
          <input class="input" placeholder="جستجوی پزشک یا نام فایل…" data-q>
        </div>
        <select class="select" data-year style="width:120px"><option value="">همه سال‌ها</option></select>
        <select class="select" data-month style="width:130px"><option value="">همه ماه‌ها</option></select>
        <select class="select" data-doctor style="width:190px"><option value="">همه پزشکان</option></select>
        <button class="btn btn-sm" data-refresh>${icon('refresh', 14)} بازخوانی</button>
        <div class="spacer"></div>
        <span class="small muted" data-total></span>
      </div>
      <div data-list>${ui.spinnerBlock()}</div>
    </div>`;

  const listHost = root.querySelector('[data-list]');
  const searchInput = root.querySelector('[data-q]');
  const yearSelect = root.querySelector('[data-year]');
  const monthSelect = root.querySelector('[data-month]');
  const doctorSelect = root.querySelector('[data-doctor]');
  const totalLabel = root.querySelector('[data-total]');

  ctx.meta.months.forEach((month) => {
    monthSelect.insertAdjacentHTML('beforeend', `<option value="${month.value}">${esc(month.label)}</option>`);
  });

  try {
    facets = await api.get('/api/runs/facets');
    facets.years.forEach((year) => {
      yearSelect.insertAdjacentHTML('beforeend', `<option value="${year}">سال ${faYear(year)}</option>`);
    });
    facets.doctors.forEach((doctor) => {
      doctorSelect.insertAdjacentHTML('beforeend', `<option value="${doctor.id}">${esc(doctor.name)}</option>`);
    });
  } catch {
    /* ignore facets errors */
  }

  async function load(page = 1) {
    filters.page = page;
    listHost.innerHTML = `<div class="page-loading"><span class="spinner dark"></span> در حال بارگذاری…</div>`;
    try {
      const data = await api.get(`/api/runs${query(filters)}`);
      totalLabel.textContent = `${fa(data.total)} پرونده`;
      renderList(data);
    } catch (error) {
      listHost.innerHTML = `<div class="card-body">${ui.alertBox(esc(error.message), 'danger')}</div>`;
    }
  }

  function renderList(data) {
    if (!data.items.length) {
      listHost.innerHTML = ui.emptyState('پرونده‌ای با این شرایط پیدا نشد.', 'folder');
      return;
    }
    listHost.innerHTML = `
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>پزشک</th><th>دوره</th><th class="num">فقط HIS</th><th class="num">فقط بیمه</th>
              <th class="num">مطابق</th><th class="num">تکراری</th><th class="num">نرخ تطابق</th>
              <th>تاریخ ثبت</th><th class="num">عملیات</th>
            </tr>
          </thead>
          <tbody>
            ${data.items.map((run) => `
              <tr>
                <td>
                  <a href="#/runs/${run.id}" class="strong">${esc(run.doctor_name || 'بدون پزشک')}</a>
                  ${run.is_demo ? '<span class="badge gray" style="margin-inline-start:6px">نمونه</span>' : ''}
                  <div class="tiny muted">${esc(run.his_filename || '')} — ${esc(run.insurance_filename || '')}</div>
                </td>
                <td class="nowrap">${esc(run.period_label)}</td>
                <td class="num"><span class="badge ${run.his_only ? 'red' : 'gray'}">${fa(run.his_only)}</span></td>
                <td class="num"><span class="badge ${run.insurance_only ? 'amber' : 'gray'}">${fa(run.insurance_only)}</span></td>
                <td class="num"><span class="badge green">${fa(run.matched)}</span></td>
                <td class="num"><span class="badge ${run.duplicate ? 'violet' : 'gray'}">${fa(run.duplicate)}</span></td>
                <td class="num">${pct(run.match_rate)}</td>
                <td class="tiny muted nowrap">${esc(run.created_at)}</td>
                <td>
                  <div class="row-actions">
                    <a class="btn btn-sm btn-ghost" href="#/runs/${run.id}" title="جزئیات">${icon('eye', 15)}</a>
                    ${ctx.can('reports.export') ? `<button class="btn btn-sm btn-ghost" data-export="${run.id}" title="خروجی اکسل">${icon('download', 15)}</button>` : ''}
                    ${ctx.can('recon.delete') ? `<button class="btn btn-sm btn-ghost" data-delete="${run.id}" title="حذف">${icon('trash', 15)}</button>` : ''}
                  </div>
                </td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
      <div class="table-foot">
        <span>صفحه ${fa(data.page)} از ${fa(data.pages)}</span>
        ${ui.pager(data)}
      </div>`;

    ui.bindPager(listHost, (page) => load(page));

    listHost.querySelectorAll('[data-export]').forEach((button) => {
      button.addEventListener('click', async () => {
        ui.setLoading(button, true, '');
        try {
          await ctx.download(`/api/runs/${button.dataset.export}/export`, 'moghayerat.xlsx');
          toast('فایل اکسل دانلود شد.', 'success');
        } catch (error) {
          toast(error.message, 'error');
        } finally {
          ui.setLoading(button, false);
        }
      });
    });

    listHost.querySelectorAll('[data-delete]').forEach((button) => {
      button.addEventListener('click', async () => {
        const confirmed = await ui.confirmDialog({
          title: 'حذف پرونده مغایرت',
          message: 'این پرونده و همه مغایرت‌های آن برای همیشه حذف می‌شود. ادامه می‌دهید؟',
          confirmText: 'حذف پرونده',
          danger: true,
        });
        if (!confirmed) return;
        try {
          await api.del(`/api/runs/${button.dataset.delete}`);
          toast('پرونده حذف شد.', 'success');
          load(filters.page);
        } catch (error) {
          toast(error.message, 'error');
        }
      });
    });
  }

  searchInput.addEventListener('input', debounce(() => {
    filters.q = searchInput.value.trim();
    load(1);
  }, 350));
  yearSelect.addEventListener('change', () => { filters.year = yearSelect.value; load(1); });
  monthSelect.addEventListener('change', () => { filters.month = monthSelect.value; load(1); });
  doctorSelect.addEventListener('change', () => { filters.doctor_id = doctorSelect.value; load(1); });
  root.querySelector('[data-refresh]').addEventListener('click', () => load(filters.page));

  load(1);
}

export default { render };
