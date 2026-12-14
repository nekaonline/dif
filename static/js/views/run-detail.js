/* جزئیات یک پرونده مغایرت */
import { api, query } from '../api.js';
import ui, { icon, esc, fa, money, pct, toast, debounce, statusBadge, typeBadge, categoryBadge } from '../ui.js';

const TABS = [
  { key: 'mismatch', label: 'همه مغایرت‌ها', countKey: 'mismatch' },
  { key: 'his_only', label: 'فقط HIS', countKey: 'his_only' },
  { key: 'insurance_only', label: 'فقط بیمه', countKey: 'insurance_only' },
  { key: 'duplicate', label: 'تکراری', countKey: 'duplicate' },
  { key: 'matched', label: 'مطابق', countKey: 'matched' },
  { key: 'service_only', label: 'خدمات HIS', countKey: 'service_only' },
  { key: 'records', label: 'داده‌های ورودی', countKey: null },
  { key: 'info', label: 'تنظیمات و نقشه ستون‌ها', countKey: null },
];

const FIELD_LABELS = {
  patient_name: 'نام بیمار',
  national_code: 'کد ملی',
  date: 'تاریخ',
  doctor_name: 'نام پزشک',
  service: 'نوع خدمت',
  prescription_type: 'نوع نسخه / نوع خدمت',
  tariff_amount: 'مبلغ تعرفه',
  patient_share: 'سهم بیمار',
  organization_share: 'سهم سازمان',
  tracking_code: 'کد رهگیری',
};

async function render(root, ctx) {
  const runId = ctx.params.id;
  const viewState = { tab: 'mismatch', q: '', status: '', page: 1, selection: new Set(), recordsSource: 'his' };
  let run;

  root.innerHTML = `<div class="page-loading"><span class="spinner dark"></span> در حال بارگذاری پرونده…</div>`;
  try {
    run = await api.get(`/api/runs/${runId}`);
  } catch (error) {
    root.innerHTML = `<div class="card"><div class="card-body">${ui.alertBox(esc(error.message), 'danger')}
      <a class="btn mt-16" href="#/runs">بازگشت به فهرست پرونده‌ها</a></div></div>`;
    return;
  }

  const stats = run.stats || {};
  const mismatch = (run.his_only || 0) + (run.insurance_only || 0);
  const counts = {
    mismatch,
    his_only: run.his_only || 0,
    insurance_only: run.insurance_only || 0,
    duplicate: run.duplicate || 0,
    matched: run.matched || 0,
    service_only: run.type_counts?.service_only?.count || 0,
  };
  const warnings = run.warnings || [];
  const financial = stats.financial || {};
  const lostAmount = financial.lost_organization_share || 0;
  const paidAmount = financial.matched_organization_share || 0;
  const hisAmount = financial.his_organization_share_total || 0;
  const hospital = ctx.settings?.general?.hospital_name || ctx.meta.hospital_name || '';

  root.innerHTML = `
    <div class="print-head" style="display:none">
      <h3>گزارش مغایرت ویزیت — ${esc(run.doctor_name)}</h3>
      <span>${esc(hospital)} | ${esc(run.period_label)}</span>
    </div>

    <div class="run-hero">
      <div class="rh-main">
        <h1>${esc(run.doctor_name || 'بدون پزشک')}</h1>
        <div class="rh-meta">
          <span>${icon('calendar', 14)} ${esc(run.period_label)}</span>
          <span>${icon('clock', 14)} ثبت: ${esc(run.created_at)}</span>
          <span>${icon('file', 14)} HIS: ${esc(run.his_filename || '—')}</span>
          <span>${icon('shield', 14)} بیمه: ${esc(run.insurance_filename || '—')}</span>
          <span>${icon('checkCircle', 14)} نرخ تطابق: ${pct(run.match_rate)}</span>
        </div>
        <div class="match-bar"><i style="width:${Math.min(100, run.match_rate || 0)}%"></i></div>
      </div>
      <div class="actions no-print">
        <a class="btn btn-sm" href="#/runs">${icon('arrowRight', 15)} بازگشت</a>
        ${ctx.can('reports.export') ? `<button class="btn btn-sm btn-primary" data-export>${icon('download', 15)} خروجی کامل</button>` : ''}
        ${ctx.can('reports.export') ? `<button class="btn btn-sm" data-export-parts>${icon('layers', 15)} خروجی‌های جداگانه</button>` : ''}
        <button class="btn btn-sm" data-print>${icon('print', 15)} چاپ</button>
        ${ctx.can('recon.delete') ? `<button class="btn btn-sm" data-delete>${icon('trash', 15)}</button>` : ''}
      </div>
    </div>

    <div class="grid grid-4 mt-16">
      ${statCard('کل مغایرت', mismatch, 'alert', 'red')}
      ${statCard('در HIS و نه بیمه', run.his_only || 0, 'file', 'red')}
      ${statCard('در بیمه و نه HIS', run.insurance_only || 0, 'shield', 'amber')}
      ${statCard('موارد تکراری', run.duplicate || 0, 'copy', 'violet')}
      ${statCard('ویزیت‌های مطابق', run.matched || 0, 'checkCircle', 'green')}
      ${statCard('خدمات HIS', counts.service_only, 'activity', 'blue')}
      ${statCard('ردیف HIS / بیمه', `${fa(stats.his_rows || 0)} / ${fa(stats.insurance_rows || 0)}`, 'database', '')}
      ${statCard('در انتظار بررسی', (run.status_counts?.open || 0), 'clipboard', 'red')}
      ${statCard('سهم سازمان HIS', `${money(hisAmount)} ریال`, 'coins', 'blue')}
      ${statCard('بازیافت‌شده', `${money(paidAmount)} ریال`, 'checkCircle', 'green')}
      ${statCard('در معرض زیان', `${money(lostAmount)} ریال`, 'alert', 'red')}
      ${statCard('نرخ بازیافت', pct(financial.recovery_rate || 0), 'trend', 'amber')}
    </div>

    ${(financial.insurance_tracking_missing || 0) ? `<div class="mt-16 no-print">
      ${ui.alertBox(`${fa(financial.insurance_tracking_missing)} ردیف بیمه بدون کد رهگیری است؛ برای حسابرسی مالی، کد رهگیری را در فایل بیمه بررسی کنید.`, 'warn')}
    </div>` : ''}

    ${warnings.length ? `<div class="mt-16 no-print">
      ${warnings.map((warning) => ui.alertBox(esc(warning), 'warn')).join('')}
    </div>` : ''}

    <div class="card mt-16">
      <div class="tabs" data-tabs>
        ${TABS.map((tab) => `<button class="tab ${tab.key === 'mismatch' ? 'active' : ''}" data-tab="${tab.key}">
          ${esc(tab.label)}
          ${tab.countKey !== null ? `<span class="count">${fa(counts[tab.countKey] || 0)}</span>` : ''}
        </button>`).join('')}
      </div>
      <div data-tab-panel>${ui.spinnerBlock()}</div>
    </div>`;

  root.querySelector('[data-print]').addEventListener('click', () => window.print());
  root.querySelector('[data-export]')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    ui.setLoading(button, true, 'در حال تهیه…');
    try {
      await ctx.download(`/api/runs/${run.id}/export`, `moghayerat_${run.id}.xlsx`);
      toast('فایل اکسل دانلود شد.', 'success');
    } catch (error) {
      toast(error.message, 'error');
    } finally {
      ui.setLoading(button, false);
    }
  });
  root.querySelector('[data-export-parts]')?.addEventListener('click', () => {
    const parts = [
      { key: 'his_only', label: 'ویزیت‌های HIS بدون بیمه', count: counts.his_only, hint: 'در HIS ثبت شده و در بیمه نیست' },
      { key: 'insurance_only', label: 'نسخه‌های بیمه بدون HIS', count: counts.insurance_only, hint: 'در بیمه ثبت شده و در HIS نیست' },
      { key: 'matched', label: 'ویزیت‌های مطابق', count: counts.matched, hint: 'در هر دو سامانه ثبت شده' },
      { key: 'duplicate', label: 'ویزیت‌های تکراری', count: counts.duplicate, hint: 'بیش از یک ویزیت در یک روز' },
    ];
    if (counts.service_only) {
      parts.push({ key: 'service_only', label: 'خدمات پزشکی HIS', count: counts.service_only, hint: 'خدماتی که از مغایرت ویزیت جدا شده‌اند' });
    }
    const financialCount = counts.his_only + counts.insurance_only + counts.duplicate + counts.service_only;
    parts.push({
      key: 'financial', label: 'حسابرسی مالی', count: financialCount,
      hint: `${money(lostAmount)} ریال سهم سازمان در معرض زیان`,
    });
    const modal = ui.openModal({
      title: 'دانلود خروجی‌های جداگانه',
      body: `
        <div class="hint mb-10">هر خروجی یک فایل اکسل مستقل با سربرگ بیمارستان است. برای دانلود همه، روی دکمه‌های زیر به‌ترتیب بزنید.</div>
        ${parts.map((part) => `
          <div class="flex between items-center" style="padding:10px 0;border-bottom:1px solid var(--line)">
            <div>
              <div class="strong small">${esc(part.label)}</div>
              <div class="tiny muted">${esc(part.hint)} — ${fa(part.count || 0)} ردیف</div>
            </div>
            <button class="btn btn-sm btn-soft" data-download-part="${part.key}" ${part.count ? '' : 'disabled'}>
              ${icon('download', 14)} دانلود
            </button>
          </div>`).join('')}`,
      footer: `<div class="spacer"></div><button class="btn btn-sm" data-close>بستن</button>`,
      onMount(root, close) {
        root.querySelector('[data-close]').addEventListener('click', close);
        root.querySelectorAll('[data-download-part]').forEach((button) => {
          button.addEventListener('click', async (event) => {
            const target = event.currentTarget;
            const part = target.dataset.downloadPart;
            ui.setLoading(target, true, '…');
            try {
              await ctx.download(`/api/runs/${run.id}/export?part=${part}`, `${part}_${run.id}.xlsx`);
              toast('فایل دانلود شد.', 'success');
            } catch (error) {
              toast(error.message, 'error');
            } finally {
              ui.setLoading(target, false);
            }
          });
        });
      },
    });
    return modal;
  });
  root.querySelector('[data-delete]')?.addEventListener('click', async () => {
    const confirmed = await ui.confirmDialog({
      title: 'حذف پرونده',
      message: `پرونده «${run.doctor_name} — ${run.period_label}» و همه مغایرت‌های آن حذف می‌شود. این عمل قابل بازگشت نیست.`,
      confirmText: 'حذف پرونده',
      danger: true,
    });
    if (!confirmed) return;
    try {
      await api.del(`/api/runs/${run.id}`);
      toast('پرونده حذف شد.', 'success');
      ctx.navigate('/runs');
    } catch (error) {
      toast(error.message, 'error');
    }
  });

  const panel = root.querySelector('[data-tab-panel]');
  const tabsHost = root.querySelector('[data-tabs]');
  tabsHost.querySelectorAll('[data-tab]').forEach((button) => {
    button.addEventListener('click', () => {
      tabsHost.querySelectorAll('.tab').forEach((tab) => tab.classList.remove('active'));
      button.classList.add('active');
      viewState.tab = button.dataset.tab;
      viewState.page = 1;
      viewState.q = '';
      viewState.status = '';
      viewState.selection.clear();
      loadTab();
    });
  });

  function loadTab() {
    if (viewState.tab === 'info') {
      renderInfo();
      return;
    }
    if (viewState.tab === 'records') {
      renderRecords();
      return;
    }
    renderDiscrepancies();
  }

  function renderInfo() {
    const mapping = (run.his_mapping || {});
    const insuranceMapping = (run.insurance_mapping || {});
    const options = run.options || {};
    const mappingTable = (data) => `
      <table class="data">
        <thead><tr><th>فیلد</th><th class="num">شماره ستون</th></tr></thead>
        <tbody>${Object.entries(data).map(([field, column]) => `
          <tr><td>${esc(FIELD_LABELS[field] || field)}</td><td class="num">${fa(Number(column) + 1)}</td></tr>`).join('')}
        </tbody>
      </table>`;
    panel.innerHTML = `
      <div class="card-body">
        <div class="grid grid-2">
          <div>
            <div class="section-title">نقشه ستون‌های فایل HIS</div>
            <div class="table-wrap">${mappingTable(mapping)}</div>
            <div class="tiny muted mt-6">صفحه: ${esc(run.his_sheet || '—')}</div>
            ${run.files?.his ? `<a class="btn btn-sm btn-ghost mt-10" href="/api/runs/${run.id}/files/his">${icon('download', 14)} دانلود فایل اصلی</a>` : ''}
          </div>
          <div>
            <div class="section-title">نقشه ستون‌های فایل بیمه</div>
            <div class="table-wrap">${mappingTable(insuranceMapping)}</div>
            <div class="tiny muted mt-6">صفحه: ${esc(run.insurance_sheet || '—')}</div>
            ${run.files?.insurance ? `<a class="btn btn-sm btn-ghost mt-10" href="/api/runs/${run.id}/files/insurance">${icon('download', 14)} دانلود فایل اصلی</a>` : ''}
          </div>
        </div>
        <div class="divider"></div>
        <div class="section-title">تنظیمات اجرای مغایرت‌گیری</div>
        <div class="flex gap-6" style="flex-wrap:wrap">
          <span class="badge blue">تطبیق نوع خدمت: ${esc(options.category_match_mode || '—')}</span>
          <span class="badge gray">خدمات جدا: ${options.exclude_services ? 'بله' : 'خیر'}</span>
          <span class="badge gray">تکراری در مغایرت: ${options.count_duplicates_as_mismatch ? 'بله' : 'خیر'}</span>
          <span class="badge gray">حداکثر در روز: ${fa(options.max_per_category_per_day || 1)}</span>
          <span class="badge gray">تطبیق بیمار: ${esc(options.match_mode || '—')}</span>
          <span class="badge gray">ترتیب تاریخ: ${esc(options.date_order || 'auto')}</span>
        </div>
        <div class="divider"></div>
        <div class="section-title">هشدارهای ثبت‌شده</div>
        ${warnings.length ? warnings.map((warning) => ui.alertBox(esc(warning), 'warn')).join('') :
          '<div class="muted small">هشداری ثبت نشده است.</div>'}
      </div>`;
  }

  async function renderRecords() {
    panel.innerHTML = `<div class="table-tools">
        <span class="pill-tabs">
          <button class="${viewState.recordsSource === 'his' ? 'active' : ''}" data-records-source="his">${icon('file', 14)} HIS</button>
          <button class="${viewState.recordsSource === 'insurance' ? 'active' : ''}" data-records-source="insurance">${icon('shield', 14)} بیمه</button>
        </span>
        <div class="spacer"></div>
        <span class="tiny muted">داده‌های خوانده‌شده و دسته‌بندی‌شده از فایل ورودی</span>
      </div>
      <div data-records>${ui.spinnerBlock()}</div>`;
    panel.querySelectorAll('[data-records-source]').forEach((button) => {
      button.addEventListener('click', () => {
        viewState.recordsSource = button.dataset.recordsSource;
        viewState.page = 1;
        renderRecords();
      });
    });
    const host = panel.querySelector('[data-records]');
    try {
      const data = await api.get(`/api/runs/${run.id}/records${query({ source: viewState.recordsSource, page: viewState.page, page_size: 100 })}`);
      host.innerHTML = `
        <div class="table-wrap">
          <table class="data">
            <thead><tr><th class="num">ردیف فایل</th><th>بیمار</th><th>کد ملی</th><th>تاریخ</th><th>دسته</th>
              <th>خدمت / نوع نسخه</th><th>پزشک</th><th class="num">تعرفه</th><th class="num">سهم سازمان</th><th>کد رهگیری</th></tr></thead>
            <tbody>
              ${data.items.length ? data.items.map((item) => `
                <tr>
                  <td class="num">${fa(item.row_number)}</td>
                  <td>${esc(item.patient_name)}</td>
                  <td class="mono">${esc(item.national_code)}</td>
                  <td class="nowrap">${esc(item.jalali_date)}</td>
                  <td>${categoryBadge(item.category, item.category_label)}</td>
                  <td>${esc(item.service_text || '—')}</td>
                  <td class="small">${esc(item.doctor_name || '—')}</td>
                  <td class="num">${money(item.tariff_amount || 0)}</td>
                  <td class="num">${money(item.organization_share || 0)}</td>
                  <td class="tiny mono">${esc(item.tracking_code || '—')}</td>
                </tr>`).join('') : `<tr><td colspan="10" class="table-empty">داده‌ای وجود ندارد</td></tr>`}
            </tbody>
          </table>
        </div>
        <div class="table-foot">
          <span>${fa(data.total)} ردیف — صفحه ${fa(data.page)}</span>
          ${ui.pager({ page: data.page, pages: Math.ceil(data.total / data.page_size) })}
        </div>`;
      ui.bindPager(host, (page) => { viewState.page = page; renderRecords(); });
    } catch (error) {
      host.innerHTML = ui.alertBox(esc(error.message), 'danger');
    }
  }

  async function renderDiscrepancies() {
    const tab = viewState.tab;
    const typeParam = tab === 'mismatch' ? 'mismatch' : tab;
    panel.innerHTML = `
      <div class="table-tools">
        <div class="search">
          ${icon('search', 16)}
          <input class="input" placeholder="جستجو در نام، کد ملی یا خدمت…" data-q value="${esc(viewState.q)}">
        </div>
        <select class="select" data-status style="width:150px">
          <option value="">همه وضعیت‌ها</option>
          <option value="open" ${viewState.status === 'open' ? 'selected' : ''}>بررسی نشده</option>
          <option value="reviewed" ${viewState.status === 'reviewed' ? 'selected' : ''}>بررسی شد</option>
          <option value="resolved" ${viewState.status === 'resolved' ? 'selected' : ''}>حل شد</option>
        </select>
        <div class="spacer"></div>
        <div class="flex gap-6" data-bulk-actions></div>
      </div>
      <div data-disc>${ui.spinnerBlock()}</div>`;
    const search = panel.querySelector('[data-q]');
    panel.querySelector('[data-status]').addEventListener('change', (event) => {
      viewState.status = event.target.value;
      viewState.page = 1;
      renderDiscrepancies();
    });
    search.addEventListener('input', debounce(() => {
      viewState.q = search.value.trim();
      viewState.page = 1;
      renderDiscrepancies();
    }, 350));

    const host = panel.querySelector('[data-disc]');
    try {
      const data = await api.get(`/api/runs/${run.id}/discrepancies${query({
        type: typeParam, status: viewState.status, q: viewState.q,
        page: viewState.page, page_size: 50,
      })}`);
      host.innerHTML = tableHTML(data, tab);
      bindTable(host, data);
    } catch (error) {
      host.innerHTML = ui.alertBox(esc(error.message), 'danger');
    }
  }

  function tableHTML(data, tab) {
    if (!data.items.length) {
      return ui.emptyState(tab === 'matched'
        ? 'هیچ رکورد مطابقی در این پرونده ثبت نشده است.'
        : 'موردی در این بخش وجود ندارد.', 'checkCircle');
    }
    const showStatus = ['mismatch', 'his_only', 'insurance_only', 'duplicate'].includes(tab);
    const canEdit = ctx.can('discrepancy.update') && showStatus;
    return `
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              ${canEdit ? '<th style="width:34px"><input type="checkbox" data-select-all></th>' : ''}
              <th>بیمار</th><th>کد ملی</th><th>تاریخ</th><th>روز</th><th>دسته</th>
              <th>خدمت HIS</th><th>نوع بیمه</th>
              <th class="num">تعرفه</th><th class="num">سهم بیمار</th><th class="num">سهم سازمان</th>
              <th>کد رهگیری بیمه</th>
              <th>نوع مغایرت</th><th>توضیح</th>
              ${showStatus ? '<th>وضعیت</th>' : ''}
            </tr>
          </thead>
          <tbody>
            ${data.items.map((item) => `
              <tr data-row="${item.id}">
                ${canEdit ? `<td><input type="checkbox" data-select="${item.id}" ${viewState.selection.has(item.id) ? 'checked' : ''}></td>` : ''}
                <td>${esc(item.patient_name)}</td>
                <td class="mono">${esc(item.national_code || '—')}</td>
                <td class="nowrap">${esc(item.jalali_date)}</td>
                <td class="tiny muted nowrap">${esc(item.weekday || '')}</td>
                <td>${categoryBadge(item.category, item.category_label)}</td>
                <td class="small">${esc(item.his_service || '—')}</td>
                <td class="small">${esc(item.insurance_type || '—')}</td>
                <td class="num">${money(item.tariff_amount || 0)}</td>
                <td class="num">${money(item.patient_share || 0)}</td>
                <td class="num"><span class="badge ${(item.organization_share || 0) && item.type !== 'matched' ? 'red' : 'gray'}">${money(item.organization_share || 0)}</span></td>
                <td class="tiny mono">${esc(item.insurance_tracking_code || item.tracking_code || '—')}</td>
                <td>${typeBadge(item.type)}</td>
                <td class="tiny muted">${esc(item.detail || '')}</td>
                ${showStatus ? `<td>
                  ${ctx.can('discrepancy.update') ? `
                    <select class="status-select s-${item.status}" data-status-id="${item.id}">
                      <option value="open" ${item.status === 'open' ? 'selected' : ''}>بررسی نشده</option>
                      <option value="reviewed" ${item.status === 'reviewed' ? 'selected' : ''}>بررسی شد</option>
                      <option value="resolved" ${item.status === 'resolved' ? 'selected' : ''}>حل شد</option>
                    </select>` : statusBadge(item.status)}
                </td>` : ''}
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
      <div class="table-foot">
        <span>${fa(data.total)} مورد — صفحه ${fa(data.page)} از ${fa(data.pages)}</span>
        ${ui.pager(data)}
      </div>`;
  }

  function bindTable(host, data) {
    ui.bindPager(host, (page) => {
      viewState.page = page;
      renderDiscrepancies();
    });

    host.querySelectorAll('[data-status-id]').forEach((select) => {
      select.addEventListener('change', async () => {
        const id = Number(select.dataset.statusId);
        try {
          await api.patch(`/api/discrepancies/${id}`, { status: select.value });
          select.className = `status-select s-${select.value}`;
          toast('وضعیت بررسی ذخیره شد.', 'success');
          updateBulkBar();
        } catch (error) {
          toast(error.message, 'error');
        }
      });
    });

    host.querySelectorAll('[data-select]').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const id = Number(checkbox.dataset.select);
        if (checkbox.checked) viewState.selection.add(id);
        else viewState.selection.delete(id);
        updateBulkBar();
      });
    });
    host.querySelector('[data-select-all]')?.addEventListener('change', (event) => {
      data.items.forEach((item) => {
        if (event.target.checked) viewState.selection.add(item.id);
        else viewState.selection.delete(item.id);
      });
      host.querySelectorAll('[data-select]').forEach((checkbox) => {
        checkbox.checked = event.target.checked;
      });
      updateBulkBar();
    });
    updateBulkBar();
  }

  function updateBulkBar() {
    const bar = panel.querySelector('[data-bulk-actions]');
    if (!bar) return;
    const count = viewState.selection.size;
    bar.innerHTML = count ? `
      <span class="badge blue">${fa(count)} مورد انتخاب‌شده</span>
      <button class="btn btn-sm btn-soft" data-bulk="reviewed">${icon('check', 14)} بررسی شد</button>
      <button class="btn btn-sm btn-soft" data-bulk="resolved">${icon('checkCircle', 14)} حل شد</button>
      <button class="btn btn-sm btn-ghost" data-bulk-clear>لغو انتخاب</button>` : '';
    bar.querySelectorAll('[data-bulk]').forEach((button) => {
      button.addEventListener('click', async () => {
        ui.setLoading(button, true, 'ذخیره…');
        try {
          const result = await api.post('/api/discrepancies/bulk-status', {
            ids: [...viewState.selection],
            status: button.dataset.bulk,
          });
          toast(result.message, 'success');
          viewState.selection.clear();
          renderDiscrepancies();
        } catch (error) {
          toast(error.message, 'error');
          ui.setLoading(button, false);
        }
      });
    });
    bar.querySelector('[data-bulk-clear]')?.addEventListener('click', () => {
      viewState.selection.clear();
      renderDiscrepancies();
    });
  }

  loadTab();
}

function statCard(label, value, iconName, tone) {
  return `
    <div class="kpi" style="padding:14px 16px">
      <div class="kpi-top">
        <div class="kpi-icon" style="width:32px;height:32px">${icon(iconName, 16)}</div>
        <div class="kpi-label">${esc(label)}</div>
      </div>
      <div class="kpi-value" style="font-size:20px;margin-top:6px">${typeof value === 'string' ? value : fa(value)}</div>
    </div>`;
}

export default { render };
