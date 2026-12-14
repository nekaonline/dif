/* داشبورد مدیریتی */
import { api, query } from '../api.js';
import ui, { icon, esc, fa, faYear, money, pct } from '../ui.js';
import { drawChartIn } from '../charts.js';

function kpiCard({ label, value, suffix = '', foot = '', iconName = 'activity', gradient = false, href = '' }) {
  const inner = `
    <div class="kpi-top">
      <div class="kpi-icon">${icon(iconName, 19)}</div>
      <div class="kpi-label">${esc(label)}</div>
    </div>
    <div class="kpi-value">${value}${suffix ? `<small>${esc(suffix)}</small>` : ''}</div>
    <div class="kpi-foot">${foot}</div>`;
  if (href) {
    return `<a class="kpi ${gradient ? 'gradient' : ''}" href="${href}" style="display:block;color:inherit">${inner}</a>`;
  }
  return `<div class="kpi ${gradient ? 'gradient' : ''}">${inner}</div>`;
}

async function render(root, ctx) {
  const years = [ctx.meta.current_jalali.year, ctx.meta.current_jalali.year - 1];
  const selectedYear = Number(new URLSearchParams(window.location.hash.split('?')[1] || '').get('year')) ||
    ctx.meta.current_jalali.year;

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>داشبورد مدیریتی</h1>
        <p>نمای کلی مغایرت‌های ویزیت بین HIS و بیمه، وضعیت بررسی و عملکرد پزشکان.</p>
      </div>
      <div class="actions">
        <select class="select" data-year style="min-width:110px">
          ${years.map((year) => `<option value="${year}" ${year === selectedYear ? 'selected' : ''}>سال ${faYear(year)}</option>`).join('')}
        </select>
        <button class="btn" data-refresh>${icon('refresh', 17)} بازخوانی</button>
        ${ctx.can('recon.run') ? `<a class="btn btn-primary" href="#/recon/new">${icon('plus', 17)} مغایرت‌گیری جدید</a>` : ''}
      </div>
    </div>
    <div id="dashboard-body">${ui.spinnerBlock()}</div>`;

  const body = root.querySelector('#dashboard-body');
  root.querySelector('[data-year]').addEventListener('change', (event) => {
    window.location.hash = `#/dashboard?year=${event.target.value}`;
    render(root, ctx);
  });
  root.querySelector('[data-refresh]').addEventListener('click', () => render(root, ctx));

  let data;
  try {
    data = await api.get(`/api/dashboard${query({ year: selectedYear })}`);
  } catch (error) {
    body.innerHTML = ui.alertBox(esc(error.message), 'danger');
    return;
  }

  const k = data.kpis;
  const monthLabel = ctx.meta.months.find((m) => m.value === data.month)?.label || '';
  const trendLabels = data.charts.trend.labels;
  const hasTrend = data.charts.trend.his_only.some((v) => v) || data.charts.trend.insurance_only.some((v) => v);
  const hasCategories = data.charts.categories.values.some((v) => v);
  const hasDoctors = data.charts.top_doctors.labels.length > 0;
  const financialChart = data.charts.financial || { labels: [], paid: [], lost: [] };
  const hasFinancial = financialChart.lost.some((v) => v) || financialChart.paid.some((v) => v);

  body.innerHTML = `
    ${ctx.state.mustChangePassword ? ui.alertBox(
      `رمز عبور شما هنوز رمز پیش‌فرض است. برای امنیت حساب، <a href="#" data-change-pass>رمز را تغییر دهید</a>.`,
      'warn') : ''}
    ${stateTip(data)}

    <div class="grid grid-4 mb-16">
      ${kpiCard({
        label: `مغایرت ${monthLabel}`,
        value: fa(k.mismatch_month),
        suffix: 'مورد',
        foot: `<span>از ${fa(k.runs_month)} پرونده این ماه</span>`,
        iconName: 'alert',
        gradient: true,
        href: '#/runs',
      })}
      ${kpiCard({
        label: 'نرخ تطابق این ماه',
        value: pct(k.match_rate_month),
        foot: `<div class="bar-track" style="width:90px"><i style="width:${Math.min(100, k.match_rate_month)}%;background:var(--ok)"></i></div>
               <span>میانگین سال: ${pct(k.match_rate_year)}</span>`,
        iconName: 'checkCircle',
        href: '#/reports/match_rate',
      })}
      ${kpiCard({
        label: 'در انتظار بررسی',
        value: fa(k.pending_review),
        suffix: 'مورد',
        foot: `<span>${fa(k.reviewed)} بررسی‌شده · ${fa(k.resolved)} حل‌شده</span>`,
        iconName: 'clipboard',
        href: '#/reports/review_status',
      })}
      ${kpiCard({
        label: 'پرونده‌های سال',
        value: fa(k.runs_year),
        suffix: 'پرونده',
        foot: `<span>${fa(k.doctors)} پزشک فعال · ${fa(k.duplicates_year)} مورد تکراری</span>`,
        iconName: 'folder',
        href: '#/runs',
      })}
      ${kpiCard({
        label: 'سهم سازمان در معرض زیان',
        value: money(k.lost_amount_year || 0),
        suffix: 'ریال',
        foot: `<span>این ماه: ${money(k.lost_amount_month || 0)} ریال</span>`,
        iconName: 'coins',
        gradient: true,
        href: '#/reports/financial_loss',
      })}
      ${kpiCard({
        label: 'نرخ بازیافت سهم سازمان',
        value: pct(k.recovery_rate_year || 0),
        foot: `<span>بازیافت‌شده سال: ${money(k.paid_amount_year || 0)} ریال</span>`,
        iconName: 'trend',
        href: '#/reports/financial_monthly',
      })}
    </div>

    <div class="card mb-16">
      <div class="card-head">
        <div><h3>روند مالی مغایرت‌ها</h3>
          <div class="sub">سهم سازمان در معرض زیان در برابر مبلغ بازیافت‌شده — سال ${fa(selectedYear)}</div></div>
        <div class="spacer"></div>
        <a class="btn btn-sm btn-ghost" href="#/reports/financial_monthly">${icon('coins', 14)} گزارش مالی کامل</a>
      </div>
      <div class="card-body">
        <div class="chart-box sm" data-chart="financial">
          ${hasFinancial ? '' : ui.emptyState('برای این سال مبلغ سهم سازمانی ثبت نشده است.', 'coins')}
        </div>
      </div>
    </div>

    <div class="grid grid-side mb-16">
      <div class="card">
        <div class="card-head">
          <div>
            <h3>روند مغایرت ماهانه</h3>
            <div class="sub">سال ${fa(selectedYear)} — تفکیک نوع مغایرت</div>
          </div>
          <div class="spacer"></div>
          <a class="btn btn-sm btn-ghost" href="#/reports/monthly_trend">${icon('chart', 14)} گزارش کامل</a>
        </div>
        <div class="card-body">
          <div class="chart-box" data-chart="trend">
            ${hasTrend ? '' : ui.emptyState('برای این سال هنوز مغایرتی ثبت نشده است.', 'chart')}
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <div><h3>سهم نوع خدمات</h3><div class="sub">کل مغایرت‌های سال</div></div>
        </div>
        <div class="card-body">
          <div class="chart-box sm" data-chart="categories">
            ${hasCategories ? '' : ui.emptyState('داده‌ای برای نمایش نیست', 'pie')}
          </div>
        </div>
      </div>
    </div>

    <div class="grid grid-side mb-16">
      <div class="card">
        <div class="card-head">
          <div><h3>بیشترین مغایرت پزشکان</h3><div class="sub">هفت پزشک نخست</div></div>
          <div class="spacer"></div>
          <a class="btn btn-sm btn-ghost" href="#/reports/top_doctors">${icon('stethoscope', 14)} گزارش کامل</a>
        </div>
        <div class="card-body">
          <div class="chart-box" data-chart="doctors">
            ${hasDoctors ? '' : ui.emptyState('برای این سال پرونده‌ای ثبت نشده است.', 'stethoscope')}
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <div><h3>آخرین پرونده‌ها</h3><div class="sub">۶ پرونده اخیر</div></div>
          <div class="spacer"></div>
          <a class="btn btn-sm btn-ghost" href="#/runs">همه</a>
        </div>
        <div class="card-body tight">
          ${data.recent_runs.length ? `<div class="recent-list">
            ${data.recent_runs.map((run) => {
              const mismatch = (run.stats?.his_only || 0) + (run.stats?.insurance_only || 0);
              return `<a class="recent-item" href="#/runs/${run.id}">
                <span class="ri-icon">${icon('stethoscope', 16)}</span>
                <span class="ri-main">
                  <strong>${esc(run.doctor_name || 'بدون پزشک')}</strong>
                  <span>${esc(run.period)} · ${esc(run.created_at)}</span>
                </span>
                <span class="badge ${mismatch ? 'red' : 'green'}">${fa(mismatch)} مغایرت</span>
              </a>`;
            }).join('')}
          </div>` : ui.emptyState('هنوز پرونده‌ای ثبت نشده است.', 'folder')}
        </div>
      </div>
    </div>

    <div class="grid grid-3">
      <div class="card">
        <div class="card-body">
          <div class="section-title">وضعیت بررسی</div>
          <div class="flex flex-col gap-10">
            ${reviewRow('بررسی نشده', k.pending_review, '#dc2626')}
            ${reviewRow('بررسی شد', k.reviewed, '#d97706')}
            ${reviewRow('حل شد', k.resolved, '#059669')}
          </div>
          <a class="btn btn-sm btn-soft mt-16" href="#/reports/review_status">${icon('clipboard', 14)} گزارش وضعیت بررسی</a>
        </div>
      </div>
      <div class="card">
        <div class="card-body">
          <div class="section-title">حجم داده‌های سال</div>
          <div class="flex flex-col gap-10">
            ${statLine('ردیف‌های HIS', k.his_rows_year, 'file')}
            ${statLine('ردیف‌های بیمه', k.insurance_rows_year, 'file')}
            ${statLine('موارد تکراری', k.duplicates_year, 'copy')}
          </div>
        </div>
      </div>
      <div class="card">
        <div class="card-body">
          <div class="section-title">پشتیبان‌گیری</div>
          ${data.last_backup ? `
            <div class="flex items-center gap-10">
              <span class="kpi-icon">${icon('database', 18)}</span>
              <div>
                <div class="strong" style="font-size:12.5px">آخرین پشتیبان</div>
                <div class="tiny muted">${esc(data.last_backup.created_at)} · ${data.last_backup.kind === 'auto' ? 'خودکار' : 'دستی'}</div>
              </div>
            </div>` : `<div class="muted small">هنوز پشتیبانی ساخته نشده است.</div>`}
          ${ctx.can('backup.manage') ? `<a class="btn btn-sm btn-soft mt-16" href="#/backups">${icon('database', 14)} مدیریت پشتیبان‌ها</a>` : ''}
          <div class="divider"></div>
          <div class="tiny muted">تاریخ تهیه داشبورد: ${esc(data.generated_at)}</div>
        </div>
      </div>
    </div>`;

  body.querySelector('[data-change-pass]')?.addEventListener('click', (event) => {
    event.preventDefault();
    ctx.openChangePassword();
  });

  if (hasTrend) {
    drawChartIn(body.querySelector('[data-chart="trend"]'), {
      kind: 'line',
      labels: trendLabels,
      series: [
        { key: 'his_only', label: 'فقط HIS', color: '#ef4444', data: data.charts.trend.his_only },
        { key: 'insurance_only', label: 'فقط بیمه', color: '#f59e0b', data: data.charts.trend.insurance_only },
        { key: 'duplicate', label: 'تکراری', color: '#8b5cf6', data: data.charts.trend.duplicate },
      ],
    });
  }
  if (hasCategories) {
    drawChartIn(body.querySelector('[data-chart="categories"]'), {
      kind: 'doughnut',
      labels: data.charts.categories.labels,
      series: [{ label: 'تعداد', data: data.charts.categories.values, centerLabel: 'مغایرت' }],
    });
  }
  if (hasFinancial) {
    drawChartIn(body.querySelector('[data-chart="financial"]'), {
      kind: 'line',
      labels: financialChart.labels,
      series: [
        { key: 'paid', label: 'بازیافت‌شده', color: '#10b981', data: financialChart.paid },
        { key: 'lost', label: 'در معرض زیان', color: '#ef4444', data: financialChart.lost },
      ],
    });
  }
  if (hasDoctors) {
    const labels = data.charts.top_doctors.labels.map((label) =>
      label.length > 20 ? `${label.slice(0, 19)}…` : label);
    drawChartIn(body.querySelector('[data-chart="doctors"]'), {
      kind: 'bar',
      labels,
      stacked: true,
      series: [
        { key: 'his_only', label: 'فقط HIS', color: '#ef4444', data: data.charts.top_doctors.his_only },
        { key: 'insurance_only', label: 'فقط بیمه', color: '#f59e0b', data: data.charts.top_doctors.insurance_only },
      ],
    });
  }
}

function reviewRow(label, value, color) {
  const total = Number(value) || 0;
  return `<div class="bar-line">
    <span style="width:76px;color:var(--text-2)">${esc(label)}</span>
    <span class="bar-track"><i style="width:${Math.min(100, total ? 20 + total / 5 : 0)}%;background:${color}"></i></span>
    <b style="width:38px;text-align:left;color:${color}">${fa(total)}</b>
  </div>`;
}

function statLine(label, value, iconName) {
  return `<div class="flex between items-center">
    <span class="small muted flex items-center gap-6">${icon(iconName, 14)} ${esc(label)}</span>
    <b style="font-variant-numeric:tabular-nums">${fa(value)}</b>
  </div>`;
}

function stateTip(data) {
  if (data.kpis.runs_year === 0) {
    return ui.alertBox(
      'هنوز هیچ پرونده مغایرتی ثبت نشده است. برای شروع، از دکمه «مغایرت‌گیری جدید» استفاده کنید یا داده‌های نمونه را در تنظیمات بارگذاری کنید.',
      'info',
    );
  }
  if (data.kpis.pending_review > 0) {
    return ui.alertBox(
      `${fa(data.kpis.pending_review)} مغایرت هنوز بررسی نشده است. برای پیگیری به بخش پرونده‌ها مراجعه کنید.`,
      'warn',
    );
  }
  return '';
}

export default { render };
