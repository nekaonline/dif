/* گزارش‌های تحلیلی (۱۳ گزارش، شامل سه گزارش مالی) با نمودار، جدول، خروجی اکسل و چاپ */
import { api, query } from '../api.js';
import ui, { icon, esc, fa, faYear, money, pct, toast } from '../ui.js';
import { drawChartIn, destroyAllCharts } from '../charts.js';

const REPORT_ICONS = {
  top_doctors: 'stethoscope',
  monthly_trend: 'trend',
  category_split: 'pie',
  doctor_month_matrix: 'grid',
  match_rate: 'checkCircle',
  top_patients: 'user',
  review_status: 'clipboard',
  his_vs_insurance: 'compare',
  weekday: 'calendar',
  monthly_performance: 'chart',
  financial_loss: 'coins',
  financial_monthly: 'trend',
  financial_details: 'list',
};

async function render(root, ctx) {
  const state = {
    key: ctx.params.key || 'top_doctors',
    year: ctx.meta.current_jalali.year,
    month: '',
    doctor_id: '',
    catalog: [],
    doctors: [],
  };

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>گزارش‌های تحلیلی</h1>
        <p>سیزده گزارش کاربردی از مغایرت‌های ثبت‌شده، شامل سه گزارش مالی؛ همه گزارش‌ها قابل چاپ و خروجی اکسل هستند.</p>
      </div>
    </div>
    <div class="report-layout">
      <aside class="card report-nav">
        <div class="card-body" style="padding:10px" data-nav>${ui.spinnerBlock('در حال بارگذاری…')}</div>
      </aside>
      <div data-report>${ui.spinnerBlock()}</div>
    </div>`;

  const navHost = root.querySelector('[data-nav]');
  const reportHost = root.querySelector('[data-report]');

  try {
    const [catalog, facets] = await Promise.all([
      api.get('/api/reports'),
      api.get('/api/runs/facets').catch(() => ({ years: [], doctors: [] })),
    ]);
    state.catalog = catalog.items;
    state.doctors = facets.doctors || [];
    if (facets.years?.length && !facets.years.includes(state.year)) state.year = facets.years[0];
    if (!state.catalog.find((item) => item.key === state.key)) state.key = state.catalog[0]?.key;
  } catch (error) {
    reportHost.innerHTML = ui.alertBox(esc(error.message), 'danger');
    return;
  }

  function renderNav() {
    const groups = [];
    state.catalog.forEach((item) => {
      let group = groups.find((entry) => entry.name === item.group);
      if (!group) {
        group = { name: item.group, items: [] };
        groups.push(group);
      }
      group.items.push(item);
    });
    navHost.innerHTML = `<div class="groups">
      ${groups.map((group) => `
        <div class="group">${esc(group.name)}</div>
        ${group.items.map((item) => `
          <a href="#/reports/${item.key}" class="${item.key === state.key ? 'active' : ''}">
            ${icon(REPORT_ICONS[item.key] || 'chart', 17)} <span>${esc(item.title)}</span>
          </a>`).join('')}
      `).join('')}
    </div>`;
  }

  function filtersHTML() {
    const years = [...new Set([ctx.meta.current_jalali.year, ctx.meta.current_jalali.year - 1, state.year])].sort((a, b) => b - a);
    return `
      <div class="report-filters no-print">
        <span class="label">سال</span>
        <select class="select" data-f-year>
          ${years.map((year) => `<option value="${year}" ${year === state.year ? 'selected' : ''}>${faYear(year)}</option>`).join('')}
        </select>
        <span class="label">ماه</span>
        <select class="select" data-f-month>
          <option value="">کل سال</option>
          ${ctx.meta.months.map((month) => `<option value="${month.value}" ${String(month.value) === String(state.month) ? 'selected' : ''}>${esc(month.label)}</option>`).join('')}
        </select>
        <span class="label">پزشک</span>
        <select class="select" data-f-doctor style="max-width:210px">
          <option value="">همه پزشکان</option>
          ${state.doctors.map((doctor) => `<option value="${doctor.id}" ${String(doctor.id) === String(state.doctor_id) ? 'selected' : ''}>${esc(doctor.name)}</option>`).join('')}
        </select>
        <button class="btn btn-sm" data-refresh>${icon('refresh', 14)} اعمال</button>
        <div style="flex:1"></div>
        ${ctx.can('reports.export') ? `<button class="btn btn-sm btn-soft" data-export>${icon('download', 14)} خروجی اکسل</button>` : ''}
        <button class="btn btn-sm" data-print>${icon('print', 14)} چاپ</button>
      </div>`;
  }

  async function loadReport() {
    destroyAllCharts();
    reportHost.innerHTML = ui.spinnerBlock('در حال تهیه گزارش…');
    let report;
    try {
      report = await api.get(`/api/reports/${state.key}${query({
        year: state.year, month: state.month, doctor_id: state.doctor_id,
      })}`);
    } catch (error) {
      reportHost.innerHTML = `<div class="card"><div class="card-body">${ui.alertBox(esc(error.message), 'danger')}</div></div>`;
      return;
    }

    const doctorName = state.doctors.find((doctor) => String(doctor.id) === String(state.doctor_id))?.name;
    const period = `${state.month ? ctx.meta.months.find((month) => month.value === Number(state.month))?.label + ' ' : ''}${faYear(state.year)}${doctorName ? ' · ' + doctorName : ''}`;
    const hospital = ctx.settings?.general?.hospital_name || ctx.meta.hospital_name || '';

    reportHost.innerHTML = `
      <div class="print-head" style="display:none">
        <h3>${esc(report.title)}</h3>
        <span>${esc(hospital)} | ${esc(period)}</span>
      </div>
      <div class="report-head">
        <div>
          <h2>${esc(report.title)}</h2>
          <p>${esc(report.description || '')}</p>
        </div>
        <div style="margin-inline-start:auto" class="no-print">
          <span class="badge gray">${icon('calendar', 13)} ${esc(period)}</span>
        </div>
      </div>
      ${filtersHTML()}
      ${report.summary ? `<div class="alert info mb-16">${icon('info', 18)}<div>${esc(report.summary)}</div></div>` : ''}

      ${report.chart !== 'table' ? `
      <div class="card">
        <div class="card-head"><div><h3>نمای نموداری</h3><div class="sub">${esc(period)}</div></div></div>
        <div class="card-body">
          <div class="chart-box lg" data-chart>
            ${(report.rows || []).length ? '' : ui.emptyState('داده‌ای برای این بازه وجود ندارد.', 'chart')}
          </div>
        </div>
      </div>` : ''}

      <div class="card ${report.chart === 'table' ? '' : 'mt-16'}">
        <div class="card-head">
          <div><h3>جدول داده‌ها</h3><div class="sub">${fa((report.rows || []).length)} ردیف</div></div>
          <div class="spacer"></div>
          <span class="tiny muted no-print">برای مشاهده جزئیات بیشتر، از پرونده‌ها استفاده کنید.</span>
        </div>
        <div class="card-body tight" data-table>
          ${tableHTML(report)}
        </div>
      </div>
      ${report.table_extra ? `
      <div class="card mt-16">
        <div class="card-head"><div><h3>${esc(report.table_extra.title || '')}</h3></div></div>
        <div class="card-body tight">
          ${simpleTable(report.table_extra.columns, report.table_extra.rows)}
        </div>
      </div>` : ''}
      <div class="tiny muted mt-16">تاریخ تهیه گزارش: ${esc(report.generated_at || '')}</div>`;

    bindFilters();
    if (report.chart !== 'table' && (report.rows || []).length) {
      drawReportChart(report);
    }
  }

  function tableHTML(report) {
    if (report.key === 'doctor_month_matrix') return heatmapTable(report);
    return simpleTable(report.columns || [], report.rows || []);
  }

  function simpleTable(columns, rows) {
    if (!rows.length) {
      return ui.emptyState('داده‌ای برای این بازه وجود ندارد.', 'chart');
    }
    return `<div class="table-wrap">
      <table class="data">
        <thead><tr>${columns.map((column) => `<th class="${column.align === 'center' ? 'num' : ''}">${esc(column.label)}</th>`).join('')}</tr></thead>
        <tbody>
          ${rows.map((row) => `<tr>${columns.map((column) => {
            const value = row[column.key];
            let display = value;
            if (column.type === 'percent') display = pct(value);
            else if (column.type === 'number') display = fa(value ?? 0);
            else if (column.type === 'money') display = `${money(value ?? 0)} ریال`;
            else display = esc(value ?? '');
            return `<td class="${column.align === 'center' ? 'num' : ''}">${display}</td>`;
          }).join('')}</tr>`).join('')}
        </tbody>
      </table>
    </div>`;
  }

  function heatmapTable(report) {
    const rows = report.rows || [];
    if (!rows.length) return ui.emptyState('داده‌ای برای این بازه وجود ندارد.', 'grid');
    const monthKeys = report.columns.filter((column) => /^m\d+$/.test(column.key)).map((column) => column.key);
    let max = 0;
    rows.forEach((row) => monthKeys.forEach((key) => { max = Math.max(max, Number(row[key]) || 0); }));
    const heatClass = (value) => {
      if (!value) return 'heat-0';
      const ratio = value / (max || 1);
      if (ratio <= 0.2) return 'heat-1';
      if (ratio <= 0.4) return 'heat-2';
      if (ratio <= 0.6) return 'heat-3';
      if (ratio <= 0.8) return 'heat-4';
      return 'heat-5';
    };
    return `<div class="table-wrap">
      <table class="data">
        <thead><tr>
          <th>پزشک</th>
          ${report.columns.filter((column) => /^m\d+$/.test(column.key)).map((column) => `<th class="num">${esc(column.label)}</th>`).join('')}
          <th class="num">جمع</th>
        </tr></thead>
        <tbody>
          ${rows.map((row) => `<tr>
            <td class="nowrap">${esc(row.label)}</td>
            ${monthKeys.map((key) => `<td class="num heat-cell ${heatClass(Number(row[key]) || 0)}">${fa(row[key] || 0)}</td>`).join('')}
            <td class="num strong">${fa(row.total || 0)}</td>
          </tr>`).join('')}
        </tbody>
      </table>
    </div>
    <div class="card-body tiny muted">رنگ‌های تیره‌تر نشان‌دهنده مغایرت بیشتر است. حداکثر مقدار در این جدول: ${fa(max)}</div>`;
  }

  function drawReportChart(report) {
    const container = reportHost.querySelector('[data-chart]');
    if (!container) return;
    const labels = (report.rows || []).map((row) => {
      const value = row[report.label_key || 'label'] ?? '';
      return String(value).length > 22 ? `${String(value).slice(0, 21)}…` : String(value);
    });
    const series = (report.series || []).map((item) => ({
      label: item.label,
      color: item.color,
      data: report.rows.map((row) => Number(row[item.key]) || 0),
    }));
    let kind = report.chart;
    if (kind === 'table') return;
    drawChartIn(container, { kind, labels, series, valueLabel: kind === 'bar' || kind === 'bar_horizontal' });
  }

  function bindFilters() {
    const yearSelect = reportHost.querySelector('[data-f-year]');
    const monthSelect = reportHost.querySelector('[data-f-month]');
    const doctorSelect = reportHost.querySelector('[data-f-doctor]');
    yearSelect?.addEventListener('change', () => { state.year = Number(yearSelect.value); loadReport(); });
    monthSelect?.addEventListener('change', () => { state.month = monthSelect.value; loadReport(); });
    doctorSelect?.addEventListener('change', () => { state.doctor_id = doctorSelect.value; loadReport(); });
    reportHost.querySelector('[data-refresh]')?.addEventListener('click', () => loadReport());
    reportHost.querySelector('[data-print]')?.addEventListener('click', () => window.print());
    reportHost.querySelector('[data-export]')?.addEventListener('click', async (event) => {
      const button = event.currentTarget;
      ui.setLoading(button, true, 'تهیه فایل…');
      try {
        await ctx.download(`/api/reports/${state.key}/export${query({
          year: state.year, month: state.month, doctor_id: state.doctor_id,
        })}`, `report_${state.key}.xlsx`);
        toast('خروجی اکسل دانلود شد.', 'success');
      } catch (error) {
        toast(error.message, 'error');
      } finally {
        ui.setLoading(button, false);
      }
    });
  }

  renderNav();
  loadReport();
}

export default { render };
