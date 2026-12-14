/* مغایرت‌گیری جدید: انتخاب پزشک و دوره، بارگذاری فایل‌ها، پیش‌نمایش و ثبت */
import { api } from '../api.js';
import ui, { icon, esc, fa, faYear, money, pct, bytes, toast } from '../ui.js';

const FIELD_LABELS = {
  patient_name: 'نام و نام خانوادگی بیمار',
  national_code: 'کد ملی بیمار',
  date: 'تاریخ',
  doctor_name: 'نام پزشک',
  service: 'نوع خدمت',
  prescription_type: 'نوع نسخه / نوع خدمت',
  tariff_amount: 'مبلغ تعرفه',
  patient_share: 'سهم بیمار',
  organization_share: 'سهم سازمان',
  tracking_code: 'کد رهگیری',
};

const MATCH_MODES = [
  { value: 'lenient', label: 'هوشمند (پیشنهادی)' },
  { value: 'strict', label: 'سختگیرانه (نوع خدمت باید یکسان باشد)' },
  { value: 'ignore_category', label: 'فقط بر اساس بیمار و روز' },
];

const CATEGORIES = [
  { value: 'visit', label: 'ویزیت' },
  { value: 'drug', label: 'دارو' },
  { value: 'paraclinic', label: 'پاراکلینیک' },
  { value: 'service', label: 'خدمات' },
  { value: 'unknown', label: 'نامشخص' },
];

const STEPS = [
  { index: 1, label: 'پزشک و دوره' },
  { index: 2, label: 'بارگذاری فایل‌ها' },
  { index: 3, label: 'پیش‌نمایش و تأیید' },
];

let state;

async function render(root, ctx) {
  const comparison = ctx.settings?.comparison || {};
  state = {
    ctx,
    step: 1,
    doctors: [],
    doctorId: null,
    year: ctx.meta.current_jalali.year,
    month: ctx.meta.current_jalali.month,
    hisFile: null,
    insuranceFile: null,
    options: {
      exclude_services: comparison.exclude_services !== false,
      category_match_mode: comparison.category_match_mode || 'lenient',
      count_duplicates_as_mismatch: Boolean(comparison.count_duplicates_as_mismatch),
      max_per_category_per_day: comparison.max_per_category_per_day || 1,
      match_mode: comparison.match_mode || 'code',
      date_order: comparison.date_order || 'auto',
      include_other_doctors: Boolean(comparison.include_other_doctors),
      filter_period: comparison.filter_period !== false,
      auto_learn_services: comparison.auto_learn_services !== false,
      auto_create_doctors: comparison.auto_create_doctors !== false,
    },
    tempId: '',
    preview: null,
    mappings: null,
    result: null,
    busy: false,
  };

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>مغایرت‌گیری جدید</h1>
        <p>پزشک و دوره را انتخاب کنید، فایل HIS و بیمه را بارگذاری کنید و نتیجه را پس از پیش‌نمایش ذخیره کنید.</p>
      </div>
      <div class="actions">
        <a class="btn" href="#/runs">${icon('list', 16)} پرونده‌ها</a>
      </div>
    </div>
    <div class="steps" data-steps>${stepsHTML(1)}</div>
    <div id="wizard-body">${ui.spinnerBlock()}</div>`;

  try {
    const data = await api.get('/api/doctors?active_only=true&page_size=300');
    state.doctors = data.items;
  } catch (error) {
    root.querySelector('#wizard-body').innerHTML = ui.alertBox(esc(error.message), 'danger');
    return;
  }
  state.doctorId = 'all';
  renderStep();
}

function stepsHTML(active) {
  return STEPS.map((step, index) => {
    const cls = step.index === active ? 'active' : step.index < active ? 'done' : '';
    return `<div class="step ${cls}">
      <span class="num">${step.index < active ? '✓' : fa(step.index)}</span>
      <span class="txt">${esc(step.label)}</span>
      ${index < STEPS.length - 1 ? '<span class="line"></span>' : ''}
    </div>`;
  }).join('');
}

function setStep(step) {
  state.step = step;
  const steps = document.querySelector('[data-steps]');
  if (steps) steps.innerHTML = stepsHTML(step);
}

function doctorName() {
  if (state.doctorId === 'all') return 'همهٔ پزشکان فایل';
  return state.doctors.find((doctor) => doctor.id === state.doctorId)?.full_name || '';
}

function isSplitMode() {
  return state.doctorId === 'all';
}

function renderStep() {
  if (state.step === 1) renderStepOne();
  else if (state.step === 2) renderStepTwo();
  else if (state.step === 3) renderPreview();
  else renderResult();
}

/* ------------------------------------------------------------- step one */
function renderStepOne() {
  const body = document.getElementById('wizard-body');
  const years = [state.ctx.meta.current_jalali.year, state.ctx.meta.current_jalali.year - 1,
    state.ctx.meta.current_jalali.year - 2];
  if (!years.includes(state.year)) years.unshift(state.year);
  const months = state.ctx.meta.months;

  body.innerHTML = `
    <div class="grid grid-2">
      <div class="card">
        <div class="card-head"><div><h3>پزشک و دوره گزارش</h3><div class="sub">هر پرونده برای یک پزشک و یک ماه است</div></div></div>
        <div class="card-body">
          <div class="field">
            <label>پزشک</label>
            <select class="select" data-doctor>
              <option value="all" ${state.doctorId === 'all' ? 'selected' : ''}>همهٔ پزشکان فایل — تفکیک خودکار</option>
              ${state.doctors.map((doctor) => `<option value="${doctor.id}" ${doctor.id === state.doctorId ? 'selected' : ''}>
                ${esc(doctor.full_name)}${doctor.specialty ? ` — ${esc(doctor.specialty)}` : ''}</option>`).join('')}
            </select>
            <div class="hint">
              اگر فایل HIS چند پزشک دارد، «تفکیک خودکار» را انتخاب کنید؛ هر پزشک پروندهٔ جداگانه می‌گیرد.
              پزشکان ناشناخته در صورت فعال بودن گزینهٔ هوشمند، خودکار ساخته می‌شوند.
            </div>
          </div>
          <div class="form-row">
            <div class="field">
              <label>سال شمسی</label>
              <select class="select" data-year>
                ${years.map((year) => `<option value="${year}" ${year === state.year ? 'selected' : ''}>${faYear(year)}</option>`).join('')}
              </select>
            </div>
            <div class="field">
              <label>ماه شمسی</label>
              <select class="select" data-month>
                ${months.map((month) => `<option value="${month.value}" ${month.value === state.month ? 'selected' : ''}>${esc(month.label)}</option>`).join('')}
              </select>
            </div>
          </div>
          <div class="alert info">${icon('info', 18)}
            <div>تاریخ فایل HIS فقط روز و ماه دارد و سال از همین انتخاب گرفته می‌شود. ردیف‌های خارج از ماه انتخابی نادیده گرفته می‌شوند.</div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-head"><div><h3>تنظیمات مغایرت‌گیری</h3><div class="sub">مقادیر پیش‌فرض از تنظیمات برنامه خوانده شده است</div></div></div>
        <div class="card-body">
          <div class="field">
            <label>شیوه تطبیق نوع خدمت</label>
            <select class="select" data-option="category_match_mode">
              ${MATCH_MODES.map((mode) => `<option value="${mode.value}" ${mode.value === state.options.category_match_mode ? 'selected' : ''}>${esc(mode.label)}</option>`).join('')}
            </select>
            <div class="hint">در حالت هوشمند، اگر «نوع نسخه» بیمه نامشخص باشد با هر دسته‌ای در همان روز تطبیق داده می‌شود.</div>
          </div>
          <label class="checkbox">
            <input type="checkbox" data-option="exclude_services" ${state.options.exclude_services ? 'checked' : ''}>
            <span class="txt"><strong>خدمات پزشکی جدا از ویزیت بررسی شود</strong>
              <span>خدمات HIS بدون معادل بیمه، در شیت جداگانه گزارش می‌شوند و مغایرت محسوب نمی‌شوند.</span></span>
          </label>
          <label class="checkbox">
            <input type="checkbox" data-option="count_duplicates_as_mismatch" ${state.options.count_duplicates_as_mismatch ? 'checked' : ''}>
            <span class="txt"><strong>موارد تکراری در شمارش مغایرت لحاظ شود</strong>
              <span>در غیر این صورت، تکراری‌ها فقط در گزارش «تکراری» می‌آیند.</span></span>
          </label>
          <label class="checkbox">
            <input type="checkbox" data-option="include_other_doctors" ${state.options.include_other_doctors ? 'checked' : ''}>
            <span class="txt"><strong>ردیف‌های سایر پزشکان هم بررسی شود</strong>
              <span>اگر فایل HIS چند پزشک دارد و می‌خواهید همه لحاظ شوند.</span></span>
          </label>
          <label class="checkbox">
            <input type="checkbox" data-option="auto_learn_services" ${state.options.auto_learn_services ? 'checked' : ''}>
            <span class="txt"><strong>یادگیری خودکار خدمات جدید</strong>
              <span>خدمات فایل که در کاتالوگ نیستند ولی دسته‌شان قابل تشخیص است، هنگام ثبت نهایی خودکار به کاتالوگ اضافه می‌شوند.</span></span>
          </label>
          <label class="checkbox">
            <input type="checkbox" data-option="auto_create_doctors" ${state.options.auto_create_doctors ? 'checked' : ''}>
            <span class="txt"><strong>ساخت خودکار پزشکان ناشناخته</strong>
              <span>در حالت تفکیک خودکار، پزشکی که در سیستم ثبت نشده است با نام همان فایل ساخته می‌شود.</span></span>
          </label>

          <details class="mt-10">
            <summary style="cursor:pointer;font-size:12.5px;font-weight:600;color:var(--primary)">تنظیمات پیشرفته</summary>
            <div class="mt-10">
              <div class="form-row">
                <div class="field">
                  <label>تطبیق بیمار بر اساس</label>
                  <select class="select" data-option="match_mode">
                    <option value="code" ${state.options.match_mode === 'code' ? 'selected' : ''}>کد ملی</option>
                    <option value="auto" ${state.options.match_mode === 'auto' ? 'selected' : ''}>کد ملی معتبر، در غیر این صورت نام</option>
                    <option value="name" ${state.options.match_mode === 'name' ? 'selected' : ''}>نام و نام خانوادگی</option>
                  </select>
                </div>
                <div class="field">
                  <label>ترتیب تاریخ دو بخشی</label>
                  <select class="select" data-option="date_order">
                    <option value="auto" ${state.options.date_order === 'auto' ? 'selected' : ''}>تشخیص خودکار</option>
                    <option value="day_month" ${state.options.date_order === 'day_month' ? 'selected' : ''}>روز/ماه</option>
                    <option value="month_day" ${state.options.date_order === 'month_day' ? 'selected' : ''}>ماه/روز</option>
                  </select>
                </div>
              </div>
              <div class="field">
                <label>حداکثر مجاز هر دسته در یک روز</label>
                <input class="input" type="number" min="1" max="10" data-option="max_per_category_per_day" value="${state.options.max_per_category_per_day}">
                <div class="hint">مقدار ۱ یعنی هر بیمار در یک روز فقط یک ویزیت، یک دارو و یک پاراکلینیک می‌تواند داشته باشد.</div>
              </div>
              <label class="checkbox" style="padding-top:0">
                <input type="checkbox" data-option="filter_period" ${state.options.filter_period ? 'checked' : ''}>
                <span class="txt"><strong>فقط ردیف‌های ماه/سال انتخاب‌شده</strong>
                  <span>اگر خاموش باشد، همه ردیف‌های فایل پردازش می‌شوند.</span></span>
              </label>
            </div>
          </details>
        </div>
      </div>
    </div>
    <div class="flex between items-center mt-16">
      <a class="btn btn-ghost" href="#/runs">انصراف</a>
      <button class="btn btn-primary btn-lg" data-next>${icon('arrowLeft', 18)} مرحله بعد: بارگذاری فایل‌ها</button>
    </div>`;

  body.querySelector('[data-doctor]').addEventListener('change', (event) => {
    state.doctorId = event.target.value === 'all' ? 'all' : Number(event.target.value);
  });
  body.querySelector('[data-year]').addEventListener('change', (event) => {
    state.year = Number(event.target.value);
  });
  body.querySelector('[data-month]').addEventListener('change', (event) => {
    state.month = Number(event.target.value);
  });
  body.querySelectorAll('[data-option]').forEach((input) => {
    input.addEventListener('change', () => {
      const key = input.dataset.option;
      if (input.type === 'checkbox') state.options[key] = input.checked;
      else if (input.type === 'number') state.options[key] = Math.max(1, Number(input.value) || 1);
      else state.options[key] = input.value;
    });
  });
  body.querySelector('[data-next]').addEventListener('click', () => {
    setStep(2);
    renderStepTwo();
  });
}

/* ------------------------------------------------------------- step two */
function renderStepTwo() {
  const body = document.getElementById('wizard-body');
  body.innerHTML = `
    <div class="grid grid-2">
      <div class="card">
        <div class="card-head">
          <div><h3>فایل گزارش HIS</h3><div class="sub">خروجی نرم‌افزار HIS شامل نام بیمار، تاریخ، کد ملی، پزشک و خدمت</div></div>
          <div class="spacer"></div>
          <a class="btn btn-sm btn-ghost" href="/api/templates/his" data-template="his">${icon('download', 14)} قالب</a>
        </div>
        <div class="card-body">
          <div class="dropzone" data-drop="his">
            <input type="file" accept=".xlsx,.xls,.xlsm" data-file="his">
            <div class="dz-icon">${icon('file', 22)}</div>
            <strong>فایل اکسل HIS را اینجا رها کنید</strong>
            <div class="dz-hint">یا کلیک کنید — پشتیبانی از xlsx و xls (حداکثر ۳۰ مگابایت)</div>
          </div>
          <div data-file-info="his"></div>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <div><h3>فایل گزارش بیمه</h3><div class="sub">خروجی سامانه بیمه شامل کد ملی، نام، نوع نسخه و تاریخ</div></div>
          <div class="spacer"></div>
          <a class="btn btn-sm btn-ghost" href="/api/templates/insurance" data-template="insurance">${icon('download', 14)} قالب</a>
        </div>
        <div class="card-body">
          <div class="dropzone" data-drop="insurance">
            <input type="file" accept=".xlsx,.xls,.xlsm" data-file="insurance">
            <div class="dz-icon">${icon('shield', 22)}</div>
            <strong>فایل اکسل بیمه را اینجا رها کنید</strong>
            <div class="dz-hint">یا کلیک کنید — پشتیبانی از xlsx و xls (حداکثر ۳۰ مگابایت)</div>
          </div>
          <div data-file-info="insurance"></div>
        </div>
      </div>
    </div>

    <div class="alert info mt-16">${icon('sparkle', 18)}
      <div>
        <b>تشخیص هوشمند ستون‌ها:</b> ترتیب و عنوان ستون‌ها مهم نیست؛ برنامه بر اساس عنوان و محتوای هر ستون
        (کد ملی، تاریخ شمسی، نام بیمار و خدمت) ستون‌ها را تشخیص می‌دهد. در مرحله بعد می‌توانید نقشه ستون‌ها را
        به‌صورت دستی اصلاح کنید.
      </div>
    </div>

    <div id="wizard-error" class="mt-10"></div>

    <div class="flex between items-center mt-16">
      <button class="btn btn-ghost" data-back>${icon('arrowRight', 16)} مرحله قبل</button>
      <button class="btn btn-primary btn-lg" data-analyze disabled>${icon('activity', 18)} تحلیل و مغایرت‌گیری</button>
    </div>`;

  const analyzeButton = body.querySelector('[data-analyze]');
  const errorBox = body.querySelector('#wizard-error');

  const refresh = () => {
    const ready = Boolean(state.hisFile && state.insuranceFile);
    analyzeButton.disabled = !ready || state.busy;
    body.querySelectorAll('[data-file-info]').forEach((info) => {
      const kind = info.dataset.fileInfo;
      const file = kind === 'his' ? state.hisFile : state.insuranceFile;
      const zone = body.querySelector(`[data-drop="${kind}"]`);
      zone.classList.toggle('has-file', Boolean(file));
      info.innerHTML = file ? `
        <div class="file-chip">
          ${icon('file', 17)}
          <span class="name" title="${esc(file.name)}">${esc(file.name)}</span>
          <span class="size">${bytes(file.size)}</span>
          <button type="button" data-remove="${kind}" title="حذف فایل">${icon('x', 15)}</button>
        </div>` : '';
    });
    body.querySelectorAll('[data-remove]').forEach((button) => {
      button.addEventListener('click', () => {
        const kind = button.dataset.remove;
        if (kind === 'his') state.hisFile = null;
        else state.insuranceFile = null;
        state.tempId = '';
        body.querySelector(`[data-file="${kind}"]`).value = '';
        refresh();
      });
    });
  };

  ['his', 'insurance'].forEach((kind) => {
    const zone = body.querySelector(`[data-drop="${kind}"]`);
    const input = body.querySelector(`[data-file="${kind}"]`);
    zone.addEventListener('click', () => input.click());
    input.addEventListener('change', () => {
      if (input.files?.[0]) {
        if (kind === 'his') state.hisFile = input.files[0];
        else state.insuranceFile = input.files[0];
        state.tempId = '';
        refresh();
      }
    });
    ['dragenter', 'dragover'].forEach((eventName) => {
      zone.addEventListener(eventName, (event) => {
        event.preventDefault();
        zone.classList.add('dragover');
      });
    });
    ['dragleave', 'drop'].forEach((eventName) => {
      zone.addEventListener(eventName, (event) => {
        event.preventDefault();
        zone.classList.remove('dragover');
      });
    });
    zone.addEventListener('drop', (event) => {
      const file = event.dataTransfer?.files?.[0];
      if (!file) return;
      if (!/\.(xlsx|xls|xlsm)$/i.test(file.name)) {
        toast('فقط فایل اکسل با پسوند xlsx یا xls پذیرفته می‌شود.', 'error');
        return;
      }
      if (kind === 'his') state.hisFile = file;
      else state.insuranceFile = file;
      state.tempId = '';
      refresh();
    });
  });

  body.querySelector('[data-back]').addEventListener('click', () => {
    setStep(1);
    renderStepOne();
  });

  analyzeButton.addEventListener('click', async () => {
    errorBox.innerHTML = '';
    state.busy = true;
    ui.setLoading(analyzeButton, true, 'در حال تحلیل فایل‌ها…');
    try {
      const form = new FormData();
      if (state.hisFile) form.append('his_file', state.hisFile);
      if (state.insuranceFile) form.append('insurance_file', state.insuranceFile);
      form.append('doctor_id', state.doctorId === 'all' ? 0 : state.doctorId);
      form.append('split_doctors', state.doctorId === 'all' ? '1' : '0');
      form.append('year', state.year);
      form.append('month', state.month);
      form.append('options', JSON.stringify(state.options));
      form.append('mappings', JSON.stringify(state.mappings || {}));
      if (state.tempId) form.append('temp_id', state.tempId);
      const data = await api.upload('/api/recon/preview', form);
      state.preview = data;
      state.tempId = data.temp_id;
      state.mappings = null;
      setStep(3);
      renderPreview();
    } catch (error) {
      errorBox.innerHTML = ui.alertBox(esc(error.message), 'danger');
    } finally {
      state.busy = false;
      ui.setLoading(analyzeButton, false);
      if (document.body.contains(analyzeButton)) refresh();
    }
  });

  refresh();
}

/* ------------------------------------------------------------- preview */
function summaryPills(summary) {
  return `
    <div class="stat-row">
      <span class="stat-pill">${icon('file', 14)} HIS <b>${fa(summary.his_rows || 0)}</b></span>
      <span class="stat-pill">${icon('shield', 14)} بیمه <b>${fa(summary.insurance_rows || 0)}</b></span>
      <span class="stat-pill green">${icon('check', 14)} مطابق <b>${fa(summary.matched || 0)}</b></span>
      <span class="stat-pill red">${icon('alert', 14)} فقط HIS <b>${fa(summary.his_only || 0)}</b></span>
      <span class="stat-pill amber">${icon('alert', 14)} فقط بیمه <b>${fa(summary.insurance_only || 0)}</b></span>
      <span class="stat-pill violet">${icon('copy', 14)} تکراری <b>${fa(summary.duplicate || 0)}</b></span>
      <span class="stat-pill blue">${icon('activity', 14)} خدمات HIS <b>${fa(summary.service_only || 0)}</b></span>
      <span class="stat-pill">${icon('checkCircle', 14)} نرخ تطابق <b>${pct(summary.match_rate || 0)}</b></span>
    </div>`;
}

function financialPills(summary) {
  const his = Number(summary.his_amount_total || 0);
  const paid = Number(summary.paid_amount || 0);
  const lost = Number(summary.lost_amount || 0);
  if (!his && !lost) return '';
  return `
    <div class="stat-row mt-10">
      <span class="stat-pill">${icon('coins', 14)} سهم سازمان HIS <b>${money(his)}</b> ریال</span>
      <span class="stat-pill green">${icon('check', 14)} بازیافت‌شده <b>${money(paid)}</b> ریال</span>
      <span class="stat-pill red">${icon('alert', 14)} در معرض زیان <b>${money(lost)}</b> ریال</span>
      <span class="stat-pill amber">${icon('trend', 14)} نرخ بازیافت <b>${pct(summary.recovery_rate || 0)}</b></span>
    </div>`;
}

function filePreviewCard(kind, payload) {
  const isHis = kind === 'his';
  const title = isHis ? 'فایل HIS' : 'فایل بیمه';
  const iconName = isHis ? 'file' : 'shield';
  const mapping = payload.mapping || {};
  const fields = Object.keys(FIELD_LABELS).filter((field) => mapping[field]);
  const missing = (isHis ? ['patient_name', 'date', 'national_code', 'doctor_name', 'service'] :
    ['national_code', 'patient_name', 'prescription_type', 'date']).filter((field) => !mapping[field]);
  const headers = payload.header_values || [];
  const columnCount = payload.column_count || 0;

  const columnOptions = (selected) => {
    const options = [`<option value="-1">— انتخاب نشده —</option>`];
    for (let index = 0; index < columnCount; index += 1) {
      const header = headers[index] ? `${String(headers[index]).slice(0, 30)}` : `ستون ${fa(index + 1)}`;
      options.push(`<option value="${index}" ${Number(selected) === index ? 'selected' : ''}>${esc(header)} (ستون ${fa(index + 1)})</option>`);
    }
    return options.join('');
  };

  const mappingRows = (isHis
    ? ['patient_name', 'national_code', 'date', 'doctor_name', 'service', 'tariff_amount', 'patient_share', 'organization_share']
    : ['national_code', 'patient_name', 'prescription_type', 'date', 'doctor_name', 'tracking_code'])
    .map((field) => {
      const item = mapping[field];
      return `<tr>
        <td>${esc(FIELD_LABELS[field])}</td>
        <td>${item ? esc(item.header || '—') : '<span class="badge red">پیدا نشد</span>'}</td>
        <td class="num">${item ? fa(item.column + 1) : '—'}</td>
        <td class="num">${item ? fa(Math.round(item.score)) : '—'}</td>
        <td>${item ? `<span class="badge ${item.source === 'manual' ? 'violet' : item.source === 'content' ? 'blue' : 'green'}">
          ${item.source === 'manual' ? 'دستی' : item.source === 'content' ? 'از محتوا' : 'عنوان و محتوا'}</span>` : '—'}</td>
      </tr>`;
    }).join('');

  const previewRows = payload.preview || [];
  const previewHead = (isHis
    ? ['patient_name', 'national_code', 'date', 'doctor_name', 'service', 'tariff_amount', 'patient_share', 'organization_share']
    : ['national_code', 'patient_name', 'prescription_type', 'date', 'doctor_name', 'tracking_code']);

  const categoryChips = (payload.categories || []).map((item) =>
    `<span class="badge gray">${esc(item.label)}: ${fa(item.count)}</span>`).join(' ');

  return `
    <div class="card mt-16">
      <div class="card-head">
        <span class="ri-icon" style="width:36px;height:36px">${icon(iconName, 18)}</span>
        <div>
          <h3>${title} — ${esc(payload.sheet || '')}</h3>
          <div class="sub">
            ${fa(payload.stats?.accepted || 0)} ردیف معتبر از ${fa(payload.stats?.rows || 0)} ردیف
            · ردیف عنوان: ${payload.header_row === null || payload.header_row === undefined ? 'ندارد' : fa(payload.header_row + 1)}
            · ترتیب تاریخ: ${payload.date_order === 'month_day' ? 'ماه/روز' : 'روز/ماه'}
          </div>
        </div>
        <div class="spacer"></div>
        <button class="btn btn-sm btn-ghost" data-toggle-map="${kind}">${icon('settings', 14)} نقشه ستون‌ها</button>
      </div>
      <div class="card-body">
        ${missing.length ? ui.alertBox(
          `این ستون‌ها شناسایی نشدند: ${missing.map((field) => FIELD_LABELS[field]).join('، ')}.`,
          'warn') : ''}
        <div class="flex gap-6 mb-16" style="flex-wrap:wrap">
          ${categoryChips || '<span class="badge gray">دسته‌بندی: نامشخص</span>'}
        </div>
        <div class="table-wrap">
          <table class="data">
            <thead><tr><th>فیلد</th><th>عنوان تشخیص‌داده‌شده</th><th class="num">ستون</th><th class="num">امتیاز</th><th>روش</th></tr></thead>
            <tbody>${mappingRows}</tbody>
          </table>
        </div>

        <div class="hidden mt-16" data-map-editor="${kind}">
          <div class="alert info mb-16">${icon('info', 18)}
            <div>اگر ستون اشتباهی تشخیص داده شده، آن را اصلاح کنید و «تحلیل مجدد» را بزنید. ردیف عنوان از ۱ شماره‌گذاری می‌شود (۰ = فایل بدون عنوان).</div>
          </div>
          <div class="form-row">
            ${(isHis
              ? ['patient_name', 'national_code', 'date', 'doctor_name', 'service', 'tariff_amount', 'patient_share', 'organization_share']
              : ['national_code', 'patient_name', 'prescription_type', 'date', 'doctor_name', 'tracking_code'])
              .map((field) => `<div class="field">
                <label>${esc(FIELD_LABELS[field])}</label>
                <select class="select" data-map-select="${kind}:${field}">${columnOptions(mapping[field]?.column)}</select>
              </div>`).join('')}
            <div class="field">
              <label>ردیف عنوان</label>
              <input class="input" type="number" min="0" data-header-row="${kind}"
                value="${payload.header_row === null || payload.header_row === undefined ? 0 : payload.header_row + 1}">
            </div>
            <div class="field" style="justify-content:flex-end">
              <button class="btn btn-soft" data-reanalyze>${icon('refresh', 15)} تحلیل مجدد</button>
            </div>
          </div>
        </div>

        <div class="section-title mt-16">نمونه ردیف‌های خوانده‌شده</div>
        <div class="table-wrap">
          <table class="data">
            <thead><tr>${previewHead.map((field) => `<th>${esc(FIELD_LABELS[field])}</th>`).join('')}</tr></thead>
            <tbody>
              ${previewRows.length ? previewRows.map((row) => `<tr>
                ${previewHead.map((field) => `<td>${esc(row[field] ?? '')}</td>`).join('')}
              </tr>`).join('') : `<tr><td colspan="${previewHead.length}" class="table-empty">نمونه‌ای برای نمایش نیست</td></tr>`}
            </tbody>
          </table>
        </div>
        ${(payload.warnings || []).length ? `<div class="mt-16">
          ${payload.warnings.map((warning) => ui.alertBox(esc(warning), 'warn')).join('')}
        </div>` : ''}
      </div>
    </div>`;
}

function renderPreview() {
  const body = document.getElementById('wizard-body');
  const preview = state.preview;
  if (!preview) {
    setStep(2);
    renderStepTwo();
    return;
  }
  if (preview.split_doctors) {
    renderSplitPreview();
    return;
  }
  const summary = preview.summary || {};
  const unknown = preview.unknown_values || [];

  body.innerHTML = `
    <div class="card">
      <div class="card-head">
        <div>
          <h3>پیش‌نمایش نتیجه — ${esc(preview.doctor.full_name)}</h3>
          <div class="sub">${esc(preview.period.label)} · ${esc(preview.his.sheet || '')} / ${esc(preview.insurance.sheet || '')}</div>
        </div>
        <div class="spacer"></div>
        <span class="badge ${summary.mismatch_total ? 'red' : 'green'}">
          ${fa(summary.mismatch_total || 0)} مغایرت
        </span>
      </div>
      <div class="card-body">
        ${summaryPills(summary)}
        ${financialPills(summary)}
        ${(preview.warnings || []).length ? `<div class="mt-16">
          ${preview.warnings.map((warning) => ui.alertBox(esc(warning), 'warn')).join('')}
        </div>` : ''}
        ${summary.matched === 0 && summary.his_rows > 0 && summary.insurance_rows > 0 ? ui.alertBox(
          'هیچ رکورد مطابقی پیدا نشد. بررسی کنید سال/ماه انتخاب‌شده درست باشد و ستون تاریخ و کد ملی درست تشخیص داده شده باشد.',
          'danger') : ''}
      </div>
    </div>

    ${learnedCard(preview.learned_services)}

    <div class="grid grid-2">
      ${filePreviewCard('his', preview.his)}
      ${filePreviewCard('insurance', preview.insurance)}
    </div>

    ${unknown.length ? `
    <div class="card mt-16">
      <div class="card-head"><div><h3>مقادیر نامشخص در دسته‌بندی</h3>
        <div class="sub">با افزودن این موارد به کاتالوگ، دقت مغایرت‌گیری بیشتر می‌شود.</div></div></div>
      <div class="card-body">
        ${unknown.map((group) => `
          <div class="mb-16">
            <div class="small strong mb-10">${esc(group.source)} — ستون ${esc(group.field)}</div>
            <div class="hint mb-10">${esc(group.hint)}</div>
            <div class="flex gap-6" style="flex-wrap:wrap">
              ${(group.values || []).map((value) => `
                <span class="badge gray" style="gap:6px;padding:4px 8px">
                  ${esc(value)}
                  ${state.ctx.can('catalog.manage') ? `<select class="status-select" data-unknown-cat style="min-height:24px;font-size:10px">
                    ${CATEGORIES.map((cat) => `<option value="${cat.value}">${esc(cat.label)}</option>`).join('')}
                  </select>
                  <button class="btn btn-sm btn-ghost" data-add-catalog="${esc(value)}" style="min-height:22px;padding:0 4px">+</button>` : ''}
                </span>`).join('')}
            </div>
          </div>`).join('')}
      </div>
    </div>` : ''}

    <div class="card mt-16">
      <div class="card-head"><div><h3>تنظیمات اعمال‌شده</h3></div></div>
      <div class="card-body">
        <div class="flex gap-6" style="flex-wrap:wrap">
          <span class="badge blue">شیوه تطبیق: ${MATCH_MODES.find((mode) => mode.value === preview.options.category_match_mode)?.label || '—'}</span>
          <span class="badge ${preview.options.exclude_services ? 'green' : 'gray'}">خدمات: ${preview.options.exclude_services ? 'جدا از مغایرت' : 'شامل مغایرت'}</span>
          <span class="badge ${preview.options.count_duplicates_as_mismatch ? 'amber' : 'gray'}">تکراری‌ها: ${preview.options.count_duplicates_as_mismatch ? 'در شمارش مغایرت' : 'فقط گزارش جدا'}</span>
          <span class="badge gray">حداکثر هر دسته در روز: ${fa(preview.options.max_per_category_per_day)}</span>
          <span class="badge gray">تطبیق بیمار: ${preview.options.match_mode === 'name' ? 'نام' : preview.options.match_mode === 'auto' ? 'کد معتبر / نام' : 'کد ملی'}</span>
        </div>
        <div class="hint mt-10">
          اگر تنظیمات نیاز به تغییر دارد، به مرحله قبل برگردید؛ فایل‌ها دوباره بارگذاری نمی‌شوند.
        </div>
      </div>
    </div>

    <div id="wizard-error" class="mt-10"></div>
    <div class="flex between items-center mt-16">
      <button class="btn btn-ghost" data-back>${icon('arrowRight', 16)} بازگشت به فایل‌ها</button>
      <button class="btn btn-primary btn-lg" data-confirm>${icon('check', 18)} ثبت نهایی و ذخیره پرونده</button>
    </div>`;

  body.querySelectorAll('[data-toggle-map]').forEach((button) => {
    button.addEventListener('click', () => {
      const editor = body.querySelector(`[data-map-editor="${button.dataset.toggleMap}"]`);
      editor.classList.toggle('hidden');
    });
  });

  body.querySelectorAll('[data-add-catalog]').forEach((button) => {
    button.addEventListener('click', async () => {
      const value = button.dataset.addCatalog;
      const select = button.parentElement.querySelector('[data-unknown-cat]');
      try {
        await api.post('/api/catalog', { name: value, category: select.value });
        toast(`«${value}» به کاتالوگ اضافه شد. برای اعمال، تحلیل مجدد کنید.`, 'success');
        button.disabled = true;
        button.textContent = '✓';
      } catch (error) {
        toast(error.message, 'error');
      }
    });
  });

  body.querySelector('[data-back]').addEventListener('click', () => {
    setStep(2);
    renderStepTwo();
  });

  body.querySelector('[data-reanalyze]')?.addEventListener('click', () => reanalyze(body));

  body.querySelector('[data-confirm]').addEventListener('click', async (event) => {
    const button = event.currentTarget;
    const errorBox = body.querySelector('#wizard-error');
    errorBox.innerHTML = '';
    ui.setLoading(button, true, 'در حال ثبت پرونده…');
    try {
      const result = await api.post('/api/recon/execute', {
        temp_id: state.tempId,
        options: state.options,
        his_override: state.mappings?.his || null,
        insurance_override: state.mappings?.insurance || null,
      });
      state.result = result;
      state.tempId = '';
      setStep(4);
      renderResult();
      toast(result.message || 'پرونده ذخیره شد.', 'success');
    } catch (error) {
      errorBox.innerHTML = ui.alertBox(esc(error.message), 'danger');
      ui.setLoading(button, false);
    }
  });
}

async function reanalyze(body) {
  const errorBox = body.querySelector('#wizard-error');
  const mappings = { his: { mapping: {} }, insurance: { mapping: {} } };
  ['his', 'insurance'].forEach((kind) => {
    const headerInput = body.querySelector(`[data-header-row="${kind}"]`);
    if (headerInput) mappings[kind].header_row = Math.max(0, Number(headerInput.value) - 1);
    body.querySelectorAll(`[data-map-select^="${kind}:"]`).forEach((select) => {
      const field = select.dataset.mapSelect.split(':')[1];
      const value = Number(select.value);
      mappings[kind].mapping[field] = value >= 0 ? value : -1;
    });
  });
  state.mappings = mappings;
  state.busy = true;
  errorBox.innerHTML = '';
  const buttons = body.querySelectorAll('button');
  buttons.forEach((button) => { button.disabled = true; });
  try {
    const form = new FormData();
    form.append('doctor_id', state.doctorId === 'all' ? 0 : state.doctorId);
    form.append('split_doctors', state.doctorId === 'all' ? '1' : '0');
    form.append('year', state.year);
    form.append('month', state.month);
    form.append('options', JSON.stringify(state.options));
    form.append('mappings', JSON.stringify(mappings));
    form.append('temp_id', state.tempId);
    const data = await api.upload('/api/recon/preview', form);
    state.preview = data;
    state.tempId = data.temp_id;
    renderPreview();
    toast('تحلیل با نقشه ستون‌های جدید انجام شد.', 'success');
  } catch (error) {
    errorBox.innerHTML = ui.alertBox(esc(error.message), 'danger');
    buttons.forEach((button) => { button.disabled = false; });
  } finally {
    state.busy = false;
  }
}

/* ------------------------------------------------- split preview (multi doctor) */
function splitPills(summary) {
  return `${summaryPills(summary)}
    ${financialPills(summary)}
    <div class="stat-row mt-10">
      <span class="stat-pill blue">${icon('stethoscope', 14)} پزشکان فایل <b>${fa(summary.doctors || 0)}</b></span>
      <span class="stat-pill amber">${icon('plus', 14)} پزشک جدید <b>${fa(summary.new_doctors || 0)}</b></span>
      <span class="stat-pill red">${icon('shield', 14)} بیمه بی‌پزشک <b>${fa(summary.unassigned_insurance || 0)}</b></span>
      <span class="stat-pill violet">${icon('copy', 14)} بیمه مبهم <b>${fa(summary.ambiguous_insurance || 0)}</b></span>
    </div>`;
}

function learnedCard(services) {
  if (!services?.length) return '';
  return `
    <div class="card mt-16">
      <div class="card-head">
        <span class="ri-icon" style="width:36px;height:36px">${icon('sparkle', 18)}</span>
        <div><h3>خدمات جدیدی که یاد گرفته می‌شوند</h3>
          <div class="sub">این خدمات در کاتالوگ نیستند ولی دسته‌شان از روی متن تشخیص داده شد؛ با ثبت نهایی خودکار اضافه می‌شوند.</div></div>
        <div class="spacer"></div>
        <span class="badge green">${fa(services.length)} خدمت</span>
      </div>
      <div class="card-body">
        <div class="flex gap-6" style="flex-wrap:wrap">
          ${services.map((item) => `<span class="badge gray" style="gap:6px;padding:5px 9px">
            ${esc(item.name)}
            <span class="badge blue" style="font-size:10px">${esc(item.category_label)}</span>
            <span class="muted">${fa(item.count)} ردیف</span>
          </span>`).join('')}
        </div>
      </div>
    </div>`;
}

function splitUnknownCard(values) {
  if (!values?.length) return '';
  return `
    <div class="card mt-16">
      <div class="card-head"><div><h3>خدمات ناشناخته (نیازمند دسته‌بندی)</h3>
        <div class="sub">برای این متن‌ها دسته‌ای تشخیص داده نشد. دسته را انتخاب و با «+» به کاتالوگ اضافه کنید؛ در ثبت نهایی استفاده می‌شود.</div></div></div>
      <div class="card-body">
        <div class="flex gap-6" style="flex-wrap:wrap">
          ${values.map((value) => `
            <span class="badge gray" style="gap:6px;padding:4px 8px">
              ${esc(value)}
              ${state.ctx.can('catalog.manage') ? `<select class="status-select" data-unknown-cat style="min-height:24px;font-size:10px">
                ${CATEGORIES.filter((cat) => cat.value !== 'unknown').map((cat) => `<option value="${cat.value}">${esc(cat.label)}</option>`).join('')}
              </select>
              <button class="btn btn-sm btn-ghost" data-add-catalog="${esc(value)}" style="min-height:22px;padding:0 4px">+</button>` : ''}
            </span>`).join('')}
        </div>
      </div>
    </div>`;
}

function splitDoctorRows(doctors) {
  return (doctors || []).map((doctor) => {
    const stats = doctor.summary || {};
    return `<tr>
      <td>
        <div class="strong">${esc(doctor.name)}</div>
        ${doctor.raw_name !== doctor.name ? `<div class="hint">در فایل: ${esc(doctor.raw_name)}</div>` : ''}
      </td>
      <td>${doctor.doctor_id ? '<span class="badge green">ثبت‌شده</span>'
        : doctor.is_new ? '<span class="badge amber">پزشک جدید</span>'
        : '<span class="badge gray">بدون پزشک</span>'}</td>
      <td class="num">${fa(doctor.his_rows || 0)}</td>
      <td class="num">${fa(doctor.insurance_rows || 0)}</td>
      <td class="num">${fa(stats.matched || 0)}</td>
      <td class="num ${(stats.his_only || 0) ? 'text-red' : ''}">${fa(stats.his_only || 0)}</td>
      <td class="num ${(stats.insurance_only || 0) ? 'text-red' : ''}">${fa(stats.insurance_only || 0)}</td>
      <td class="num"><span class="badge ${(stats.mismatch_total || 0) ? 'red' : 'green'}">${fa(stats.mismatch_total || 0)}</span></td>
      <td class="num">${money(stats.financial?.lost_organization_share || 0)}</td>
    </tr>`;
  }).join('');
}

async function refreshSplitPreview() {
  const body = document.getElementById('wizard-body');
  const form = new FormData();
  form.append('temp_id', state.tempId);
  form.append('doctor_id', '0');
  form.append('split_doctors', '1');
  form.append('year', state.year);
  form.append('month', state.month);
  form.append('options', JSON.stringify(state.options));
  form.append('mappings', JSON.stringify(state.mappings || {}));
  try {
    const data = await api.upload('/api/recon/preview', form);
    state.preview = data;
    state.tempId = data.temp_id;
    renderPreview();
  } catch (error) {
    const box = body.querySelector('#wizard-error');
    if (box) box.innerHTML = ui.alertBox(esc(error.message), 'danger');
    else toast(error.message, 'error');
  }
}

function renderSplitPreview() {
  const body = document.getElementById('wizard-body');
  const preview = state.preview;
  const summary = preview.summary || {};
  const doctors = preview.doctors || [];
  const runCount = doctors.length + ((summary.unassigned_insurance || 0) + (summary.ambiguous_insurance || 0) ? 1 : 0);

  body.innerHTML = `
    <div class="card">
      <div class="card-head">
        <div>
          <h3>تفکیک خودکار پزشکان — ${esc(preview.period.label)}</h3>
          <div class="sub">ردیف‌های فایل HIS بر اساس نام پزشک جدا شدند و ردیف‌های بیمه به پزشک همان بیمار/روز تخصیص یافتند.</div>
        </div>
        <div class="spacer"></div>
        <span class="badge ${summary.mismatch_total ? 'red' : 'green'}">${fa(summary.mismatch_total || 0)} مغایرت کل</span>
      </div>
      <div class="card-body">
        ${splitPills(summary)}
        ${(preview.warnings || []).length ? `<div class="mt-16">
          ${preview.warnings.map((warning) => ui.alertBox(esc(warning), 'warn')).join('')}
        </div>` : ''}
        <div class="alert info mt-16">${icon('info', 18)}
          <div>برای هر پزشک یک پروندهٔ مستقل ساخته می‌شود. ردیف‌های بیمه‌ای که پزشکشان مشخص نیست در پروندهٔ «بیمه بدون پزشک» ثبت می‌شوند تا از دست نروند.</div>
        </div>
      </div>
    </div>

    <div class="card mt-16">
      <div class="card-head"><div><h3>پزشکان شناسایی‌شده در فایل</h3>
        <div class="sub">${fa(doctors.length)} پزشک/گروه · ${fa(runCount)} پرونده ساخته می‌شود</div></div></div>
      <div class="card-body">
        <div class="table-wrap">
          <table class="data">
            <thead><tr>
              <th>پزشک</th><th>وضعیت</th><th class="num">HIS</th><th class="num">بیمه</th>
              <th class="num">مطابق</th><th class="num">فقط HIS</th><th class="num">فقط بیمه</th><th class="num">مغایرت</th>
              <th class="num">زیان سهم سازمان (ریال)</th>
            </tr></thead>
            <tbody>${doctors.length ? splitDoctorRows(doctors)
              : `<tr><td colspan="9" class="table-empty">پزشکی در فایل HIS پیدا نشد</td></tr>`}</tbody>
          </table>
        </div>
        <div class="grid grid-2 mt-16">
          <label class="checkbox" style="padding-top:0">
            <input type="checkbox" data-split-option="auto_create_doctors" ${state.options.auto_create_doctors ? 'checked' : ''}>
            <span class="txt"><strong>ساخت خودکار پزشکان ناشناخته</strong>
              <span>پزشکانی که در سیستم نیستند با نام فایل ساخته می‌شوند.</span></span>
          </label>
          <label class="checkbox" style="padding-top:0">
            <input type="checkbox" data-split-option="auto_learn_services" ${state.options.auto_learn_services ? 'checked' : ''}>
            <span class="txt"><strong>یادگیری خودکار خدمات جدید</strong>
              <span>خدمات تشخیص‌داده‌شده به کاتالوگ اضافه می‌شوند.</span></span>
          </label>
        </div>
      </div>
    </div>

    ${learnedCard(preview.learned_services)}
    ${splitUnknownCard(preview.unknown_services)}

    <details class="card mt-16">
      <summary style="cursor:pointer;padding:16px 20px;font-weight:700">${icon('settings', 16)} مشاهده جزئیات فایل‌ها و نقشه ستون‌ها</summary>
      <div class="grid grid-2" style="padding:0 16px 16px">
        ${filePreviewCard('his', preview.his)}
        ${filePreviewCard('insurance', preview.insurance)}
      </div>
    </details>

    <div class="card mt-16">
      <div class="card-head"><div><h3>تنظیمات اعمال‌شده</h3></div></div>
      <div class="card-body">
        <div class="flex gap-6" style="flex-wrap:wrap">
          <span class="badge blue">شیوه تطبیق: ${MATCH_MODES.find((mode) => mode.value === preview.options.category_match_mode)?.label || '—'}</span>
          <span class="badge ${preview.options.exclude_services ? 'green' : 'gray'}">خدمات: ${preview.options.exclude_services ? 'جدا از مغایرت' : 'شامل مغایرت'}</span>
          <span class="badge ${preview.options.auto_learn_services ? 'green' : 'gray'}">یادگیری خدمات: ${preview.options.auto_learn_services ? 'فعال' : 'خاموش'}</span>
          <span class="badge ${preview.options.auto_create_doctors ? 'green' : 'gray'}">ساخت پزشک: ${preview.options.auto_create_doctors ? 'فعال' : 'خاموش'}</span>
          <span class="badge gray">حداکثر هر دسته در روز: ${fa(preview.options.max_per_category_per_day)}</span>
        </div>
      </div>
    </div>

    <div id="wizard-error" class="mt-10"></div>
    <div class="flex between items-center mt-16">
      <button class="btn btn-ghost" data-back>${icon('arrowRight', 16)} بازگشت به فایل‌ها</button>
      <button class="btn btn-primary btn-lg" data-confirm>${icon('check', 18)} ثبت و ساخت ${fa(runCount)} پرونده</button>
    </div>`;

  body.querySelectorAll('[data-toggle-map]').forEach((button) => {
    button.addEventListener('click', () => {
      const editor = body.querySelector(`[data-map-editor="${button.dataset.toggleMap}"]`);
      editor.classList.toggle('hidden');
    });
  });
  body.querySelector('[data-reanalyze]')?.addEventListener('click', () => reanalyze(body));

  body.querySelectorAll('[data-split-option]').forEach((input) => {
    input.addEventListener('change', () => {
      state.options[input.dataset.splitOption] = input.checked;
      refreshSplitPreview();
    });
  });

  body.querySelectorAll('[data-add-catalog]').forEach((button) => {
    button.addEventListener('click', async () => {
      const value = button.dataset.addCatalog;
      const select = button.parentElement.querySelector('[data-unknown-cat]');
      try {
        await api.post('/api/catalog', { name: value, category: select.value });
        toast(`«${value}» به کاتالوگ اضافه شد.`, 'success');
        await refreshSplitPreview();
      } catch (error) {
        toast(error.message, 'error');
      }
    });
  });

  body.querySelector('[data-back]').addEventListener('click', () => {
    setStep(2);
    renderStepTwo();
  });

  body.querySelector('[data-confirm]').addEventListener('click', async (event) => {
    const button = event.currentTarget;
    const errorBox = body.querySelector('#wizard-error');
    errorBox.innerHTML = '';
    ui.setLoading(button, true, 'در حال ساخت پرونده‌ها…');
    try {
      const result = await api.post('/api/recon/execute', {
        temp_id: state.tempId,
        options: state.options,
        split_doctors: true,
        his_override: state.mappings?.his || null,
        insurance_override: state.mappings?.insurance || null,
      });
      state.result = result;
      state.tempId = '';
      setStep(4);
      renderResult();
      toast(result.message || 'پرونده‌ها ذخیره شدند.', 'success');
    } catch (error) {
      errorBox.innerHTML = ui.alertBox(esc(error.message), 'danger');
      ui.setLoading(button, false);
    }
  });
}

/* -------------------------------------------------------------- result */
function renderResult() {
  const body = document.getElementById('wizard-body');
  const result = state.result;
  if (!result) {
    setStep(1);
    renderStepOne();
    return;
  }
  if (result.runs) {
    renderSplitResult();
    return;
  }
  const run = result.run;
  const summary = result.summary || run.stats || {};
  const mismatch = (summary.his_only || 0) + (summary.insurance_only || 0);

  body.innerHTML = `
    <div class="card">
      <div class="card-head" style="background:linear-gradient(135deg,var(--soft),#fff)">
        <span class="kpi-icon" style="width:44px;height:44px">${icon('checkCircle', 24)}</span>
        <div>
          <h3>پرونده مغایرت با موفقیت ذخیره شد</h3>
          <div class="sub">${esc(run.doctor_name)} · ${esc(run.period_label)} · شناسه #${fa(run.id)}</div>
        </div>
      </div>
      <div class="card-body">
        ${summaryPills(summary)}
        ${financialPills(summary)}
        ${(result.warnings || []).length ? `<div class="mt-16">
          ${result.warnings.map((warning) => ui.alertBox(esc(warning), 'warn')).join('')}
        </div>` : ''}
        <div class="flex gap-10 mt-24" style="flex-wrap:wrap">
          <a class="btn btn-primary" href="#/runs/${run.id}">${icon('list', 17)} مشاهده جزئیات پرونده</a>
          ${state.ctx.can('reports.export') ? `<button class="btn btn-soft" data-download>${icon('download', 17)} دانلود خروجی اکسل</button>` : ''}
          <button class="btn" data-restart>${icon('plus', 17)} مغایرت‌گیری جدید</button>
          <a class="btn btn-ghost" href="#/dashboard">بازگشت به داشبورد</a>
        </div>
        ${mismatch > 0 ? `<div class="mt-16">${ui.alertBox(
          `${fa(mismatch)} مغایرت بین HIS و بیمه ثبت شد. برای پیگیری، وضعیت هر مورد را در صفحه پرونده مشخص کنید.`,
          'warn')}</div>` : ''}
      </div>
    </div>`;

  body.querySelector('[data-download]')?.addEventListener('click', async (event) => {
    const button = event.currentTarget;
    ui.setLoading(button, true, 'در حال تهیه فایل…');
    try {
      await state.ctx.download(`/api/runs/${run.id}/export`, `moghayerat_${run.id}.xlsx`);
      toast('فایل اکسل دانلود شد.', 'success');
    } catch (error) {
      toast(error.message, 'error');
    } finally {
      ui.setLoading(button, false);
    }
  });

  body.querySelector('[data-restart]').addEventListener('click', () => {
    state.step = 1;
    state.hisFile = null;
    state.insuranceFile = null;
    state.preview = null;
    state.mappings = null;
    state.tempId = '';
    state.result = null;
    setStep(1);
    renderStepOne();
  });
}

function renderSplitResult() {
  const body = document.getElementById('wizard-body');
  const result = state.result;
  const runs = result.runs || [];
  const summary = result.summary || {};

  body.innerHTML = `
    <div class="card">
      <div class="card-head" style="background:linear-gradient(135deg,var(--soft),#fff)">
        <span class="kpi-icon" style="width:44px;height:44px">${icon('checkCircle', 24)}</span>
        <div>
          <h3>${fa(runs.length)} پرونده مغایرت ساخته شد</h3>
          <div class="sub">برای هر پزشک یک پروندهٔ مستقل ثبت شد؛ ${esc(result.message || '')}</div>
        </div>
      </div>
      <div class="card-body">
        ${summaryPills(summary)}
        ${financialPills(summary)}
        ${(result.warnings || []).length ? `<div class="mt-16">
          ${result.warnings.map((warning) => ui.alertBox(esc(warning), 'warn')).join('')}
        </div>` : ''}
      </div>
    </div>

    <div class="card mt-16">
      <div class="card-head"><div><h3>پرونده‌های ساخته‌شده</h3>
        <div class="sub">روی هر پرونده بزنید تا جزئیات و خروجی‌های اکسل را ببینید.</div></div></div>
      <div class="card-body">
        <div class="table-wrap">
          <table class="data">
            <thead><tr><th>پزشک</th><th class="num">HIS</th><th class="num">بیمه</th>
              <th class="num">فقط HIS</th><th class="num">فقط بیمه</th><th class="num">مغایرت</th><th></th></tr></thead>
            <tbody>
              ${runs.map((item) => {
                const stats = item.summary || {};
                return `<tr>
                  <td class="strong">${esc(item.run.doctor_name || '—')}</td>
                  <td class="num">${fa(item.his_rows || 0)}</td>
                  <td class="num">${fa(item.insurance_rows || 0)}</td>
                  <td class="num">${fa(stats.his_only || 0)}</td>
                  <td class="num">${fa(stats.insurance_only || 0)}</td>
                  <td class="num"><span class="badge ${(stats.mismatch_total || 0) ? 'red' : 'green'}">${fa(stats.mismatch_total || 0)}</span></td>
                  <td><a class="btn btn-sm" href="#/runs/${item.run.id}">${icon('arrowLeft', 14)} جزئیات</a></td>
                </tr>`;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>
    </div>

    ${(result.created_doctors || []).length ? `
      <div class="card mt-16"><div class="card-head"><div><h3>پزشکان ساخته‌شده</h3>
        <div class="sub">این پزشکان هنگام تفکیک فایل به سیستم اضافه شدند؛ می‌توانید اطلاعاتشان را در مدیریت پزشکان کامل کنید.</div></div></div>
        <div class="card-body"><div class="flex gap-6" style="flex-wrap:wrap">
          ${result.created_doctors.map((name) => `<span class="badge amber">${icon('stethoscope', 13)} ${esc(name)}</span>`).join('')}
        </div></div></div>` : ''}

    ${(result.learned_services || []).length ? `
      <div class="card mt-16"><div class="card-head"><div><h3>خدمات یاد گرفته‌شده</h3>
        <div class="sub">این خدمات خودکار به کاتالوگ اضافه شدند و در مغایرت‌گیری‌های بعدی استفاده می‌شوند.</div></div></div>
        <div class="card-body"><div class="flex gap-6" style="flex-wrap:wrap">
          ${result.learned_services.map((item) => `<span class="badge gray">${esc(item.name)}
            <span class="badge blue" style="font-size:10px">${esc(item.category_label)}</span></span>`).join('')}
        </div></div></div>` : ''}

    <div class="flex between items-center mt-16">
      <a class="btn btn-ghost" href="#/runs">${icon('list', 16)} همه پرونده‌ها</a>
      <div class="flex gap-6">
        <a class="btn" href="#/dashboard">بازگشت به داشبورد</a>
        <button class="btn btn-primary" data-restart>${icon('plus', 17)} مغایرت‌گیری جدید</button>
      </div>
    </div>`;

  body.querySelector('[data-restart]').addEventListener('click', () => {
    state.step = 1;
    state.hisFile = null;
    state.insuranceFile = null;
    state.preview = null;
    state.mappings = null;
    state.tempId = '';
    state.result = null;
    setStep(1);
    renderStepOne();
  });
}

export default { render };
