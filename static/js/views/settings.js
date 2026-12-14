/* تنظیمات برنامه */
import { api } from '../api.js';
import ui, { icon, esc, fa, toast } from '../ui.js';

const SECTIONS = [
  { key: 'general', label: 'تنظیمات کلی', icon: 'settings' },
  { key: 'themes', label: 'تم رنگی', icon: 'sparkle' },
  { key: 'comparison', label: 'مغایرت‌گیری', icon: 'compare' },
  { key: 'backup', label: 'پشتیبان‌گیری', icon: 'database' },
  { key: 'security', label: 'امنیت و نشست', icon: 'shield' },
  { key: 'about', label: 'درباره برنامه', icon: 'info' },
];

const MATCH_MODES = [
  { value: 'lenient', label: 'هوشمند (پیشنهادی)', hint: 'نوع نامشخص با هر دسته‌ای در همان روز تطبیق داده می‌شود' },
  { value: 'strict', label: 'سختگیرانه', hint: 'نوع خدمت باید دقیقاً یکسان باشد' },
  { value: 'ignore_category', label: 'بر اساس بیمار و روز', hint: 'نوع خدمت در تطبیق نادیده گرفته می‌شود' },
];

async function render(root, ctx) {
  const state = { data: null, section: 'general', draftTheme: null };

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>تنظیمات برنامه</h1>
        <p>نام بیمارستان، تم رنگی، قواعد مغایرت‌گیری، پشتیبان‌گیری و امنیت را اینجا مدیریت کنید.</p>
      </div>
    </div>
    <div class="settings-grid">
      <aside class="card settings-nav"><div class="card-body" style="padding:8px">
        ${SECTIONS.map((section) => `<button data-section="${section.key}" class="${section.key === 'general' ? 'active' : ''}">
          ${icon(section.icon, 17)} ${esc(section.label)}</button>`).join('')}
      </div></aside>
      <div data-content>${ui.spinnerBlock()}</div>
    </div>`;

  const content = root.querySelector('[data-content]');
  try {
    state.data = await api.get('/api/settings');
  } catch (error) {
    content.innerHTML = ui.alertBox(esc(error.message), 'danger');
    return;
  }

  root.querySelectorAll('[data-section]').forEach((button) => {
    button.addEventListener('click', () => {
      state.section = button.dataset.section;
      root.querySelectorAll('[data-section]').forEach((item) => item.classList.toggle('active', item === button));
      renderSection();
    });
  });

  function renderSection() {
    if (state.section === 'general') renderGeneral();
    else if (state.section === 'themes') renderThemes();
    else if (state.section === 'comparison') renderComparison();
    else if (state.section === 'backup') renderBackup();
    else if (state.section === 'security') renderSecurity();
    else renderAbout();
  }

  async function save(patch, button, message = 'تنظیمات ذخیره شد.') {
    ui.setLoading(button, true);
    try {
      const result = await api.put('/api/settings', patch);
      state.data.settings = result.settings;
      ctx.state.settings = result.settings;
      if (result.settings.general?.theme) ctx.applyTheme(result.settings.general.theme);
      toast(message, 'success');
      return true;
    } catch (error) {
      toast(error.message, 'error');
      return false;
    } finally {
      ui.setLoading(button, false);
    }
  }

  function renderGeneral() {
    const general = state.data.settings.general || {};
    content.innerHTML = `
      <div class="card">
        <div class="card-head"><div><h3>مشخصات بیمارستان</h3>
          <div class="sub">این اطلاعات در سربرگ گزارش‌ها و خروجی اکسل استفاده می‌شود.</div></div></div>
        <div class="card-body">
          <div class="form-row">
            <div class="field"><label>نام بیمارستان</label>
              <input class="input" data-f="hospital_name" value="${esc(general.hospital_name || '')}"></div>
            <div class="field"><label>واحد / سازمان</label>
              <input class="input" data-f="organization" value="${esc(general.organization || '')}"></div>
          </div>
          <div class="field"><label>نشانی</label>
            <input class="input" data-f="hospital_address" value="${esc(general.hospital_address || '')}"></div>
          <div class="field"><label>متن پاورقی گزارش‌ها</label>
            <textarea class="input" data-f="footer_note">${esc(general.footer_note || '')}</textarea></div>
          <div class="form-row">
            <div class="field"><label>اندازه فونت برنامه</label>
              <select class="select" data-f="font_scale">
                <option value="small" ${general.font_scale === 'small' ? 'selected' : ''}>کوچک</option>
                <option value="normal" ${general.font_scale === 'normal' ? 'selected' : ''}>معمولی</option>
                <option value="large" ${general.font_scale === 'large' ? 'selected' : ''}>بزرگ</option>
              </select></div>
            <div class="field"><label>نمایش راهنماها</label>
              <select class="select" data-f="show_tips">
                <option value="1" ${general.show_tips !== false ? 'selected' : ''}>فعال</option>
                <option value="0" ${general.show_tips === false ? 'selected' : ''}>غیرفعال</option>
              </select></div>
          </div>
          <div class="form-actions">
            <button class="btn btn-primary" data-save>${icon('check', 16)} ذخیره تنظیمات</button>
            <span class="tiny muted">تغییر نام بیمارستان فقط روی گزارش‌های جدید اثر دارد.</span>
          </div>
        </div>
      </div>`;

    content.querySelector('[data-save]').addEventListener('click', async (event) => {
      const value = (name) => content.querySelector(`[data-f="${name}"]`).value.trim();
      await save({
        general: {
          hospital_name: value('hospital_name'),
          organization: value('organization'),
          hospital_address: value('hospital_address'),
          footer_note: content.querySelector('[data-f="footer_note"]').value,
          font_scale: value('font_scale'),
          show_tips: value('show_tips') === '1',
        },
      }, event.currentTarget);
      applyFontScale(value('font_scale'));
    });
  }

  function renderThemes() {
    const activeTheme = state.draftTheme || state.data.settings.general?.theme || 'teal';
    content.innerHTML = `
      <div class="card">
        <div class="card-head"><div><h3>انتخاب تم رنگی</h3>
          <div class="sub">۱۰ پالت مناسب بیمارستان و حسابداری؛ پیش‌نمایش فوری و ذخیره برای همه کاربران.</div></div></div>
        <div class="card-body">
          <div class="theme-grid">
            ${state.data.themes.map((theme) => `
              <div class="theme-card ${theme.id === activeTheme ? 'active' : ''}" data-theme="${theme.id}">
                <span class="tick">${icon('check', 12)}</span>
                <div class="swatch" style="background:linear-gradient(135deg, ${esc(theme.primary)}, ${esc(theme.accent)})"></div>
                <div class="name">${esc(theme.name)}</div>
                <div class="desc">${esc(theme.description || '')}</div>
                <div class="palette-row">
                  ${(theme.charts || []).map((color) => `<i style="background:${esc(color)}"></i>`).join('')}
                </div>
              </div>`).join('')}
          </div>
          <div class="form-actions mt-16">
            <button class="btn btn-primary" data-save>${icon('check', 16)} ذخیره تم برای همه کاربران</button>
            <span class="tiny muted">تم فعلی: ${esc(state.data.themes.find((theme) => theme.id === activeTheme)?.name || '')}</span>
          </div>
        </div>
      </div>`;

    content.querySelectorAll('[data-theme]').forEach((card) => {
      card.addEventListener('click', () => {
        state.draftTheme = card.dataset.theme;
        ctx.applyTheme(state.draftTheme);
        content.querySelectorAll('[data-theme]').forEach((item) => item.classList.toggle('active', item === card));
      });
    });

    content.querySelector('[data-save]').addEventListener('click', async (event) => {
      const ok = await save({ general: { theme: state.draftTheme || activeTheme } }, event.currentTarget, 'تم رنگی ذخیره شد.');
      if (ok) state.draftTheme = null;
    });
  }

  function renderComparison() {
    const comparison = state.data.settings.comparison || {};
    content.innerHTML = `
      <div class="card">
        <div class="card-head"><div><h3>قواعد مغایرت‌گیری</h3>
          <div class="sub">این مقادیر به‌عنوان پیش‌فرض در همه‌ی پرونده‌های جدید استفاده می‌شوند.</div></div></div>
        <div class="card-body">
          <div class="field"><label>شیوه تطبیق نوع خدمت</label>
            <select class="select" data-f="category_match_mode">
              ${MATCH_MODES.map((mode) => `<option value="${mode.value}" ${comparison.category_match_mode === mode.value ? 'selected' : ''}>${esc(mode.label)}</option>`).join('')}
            </select>
            <div class="hint">${MATCH_MODES.map((mode) => `«${mode.label}»: ${mode.hint}`).join(' | ')}</div>
          </div>
          <div class="form-row">
            <div class="field"><label>تطبیق بیمار بر اساس</label>
              <select class="select" data-f="match_mode">
                <option value="code" ${comparison.match_mode === 'code' ? 'selected' : ''}>کد ملی</option>
                <option value="auto" ${comparison.match_mode === 'auto' ? 'selected' : ''}>کد ملی معتبر، در غیر این صورت نام</option>
                <option value="name" ${comparison.match_mode === 'name' ? 'selected' : ''}>نام و نام خانوادگی</option>
              </select></div>
            <div class="field"><label>ترتیب تاریخ دو بخشی فایل HIS</label>
              <select class="select" data-f="date_order">
                <option value="auto" ${comparison.date_order === 'auto' ? 'selected' : ''}>تشخیص خودکار از داده‌ها</option>
                <option value="day_month" ${comparison.date_order === 'day_month' ? 'selected' : ''}>روز/ماه</option>
                <option value="month_day" ${comparison.date_order === 'month_day' ? 'selected' : ''}>ماه/روز</option>
              </select></div>
          </div>
          <div class="field"><label>حداکثر مجاز هر دسته در یک روز</label>
            <input class="input" type="number" min="1" max="10" data-f="max_per_category_per_day"
              value="${Number(comparison.max_per_category_per_day || 1)}">
            <div class="hint">قاعده بیمارستان: بیمار در یک روز فقط یک ویزیت، یک دارو و یک پاراکلینیک می‌تواند داشته باشد؛ خدمات پزشکی جدا از این قاعده است.</div>
          </div>
          <label class="checkbox"><input type="checkbox" data-f="exclude_services" ${comparison.exclude_services !== false ? 'checked' : ''}>
            <span class="txt"><strong>خدمات پزشکی از مغایرت ویزیت جدا شود</strong>
              <span>خدمات HIS بدون معادل بیمه در شیت جداگانه می‌آیند و مغایرت محسوب نمی‌شوند.</span></span></label>
          <label class="checkbox"><input type="checkbox" data-f="count_duplicates_as_mismatch" ${comparison.count_duplicates_as_mismatch ? 'checked' : ''}>
            <span class="txt"><strong>موارد تکراری در شمارش کل مغایرت لحاظ شود</strong></span></label>
          <label class="checkbox"><input type="checkbox" data-f="include_other_doctors" ${comparison.include_other_doctors ? 'checked' : ''}>
            <span class="txt"><strong>ردیف‌های سایر پزشکان در فایل HIS هم بررسی شود</strong>
              <span>در حالت خاموش، فقط ردیف‌های پزشک انتخاب‌شده پردازش می‌شوند.</span></span></label>
          <label class="checkbox"><input type="checkbox" data-f="auto_learn_services" ${comparison.auto_learn_services !== false ? 'checked' : ''}>
            <span class="txt"><strong>یادگیری خودکار خدمات جدید</strong>
              <span>خدمات موجود در فایل که در کاتالوگ نیستند و دسته‌شان قابل تشخیص است، خودکار به کاتالوگ اضافه می‌شوند.</span></span></label>
          <label class="checkbox"><input type="checkbox" data-f="auto_create_doctors" ${comparison.auto_create_doctors !== false ? 'checked' : ''}>
            <span class="txt"><strong>ساخت خودکار پزشکان ناشناخته در تفکیک فایل چندپزشکی</strong>
              <span>اگر فایل چند پزشک داشته باشد و پزشکی در سیستم ثبت نشده باشد، با نام همان فایل ساخته می‌شود.</span></span></label>
          <label class="checkbox"><input type="checkbox" data-f="filter_period" ${comparison.filter_period !== false ? 'checked' : ''}>
            <span class="txt"><strong>فقط ردیف‌های ماه و سال انتخاب‌شده</strong></span></label>
          <div class="form-actions"><button class="btn btn-primary" data-save>${icon('check', 16)} ذخیره قواعد</button></div>
        </div>
      </div>`;

    content.querySelector('[data-save]').addEventListener('click', async (event) => {
      const payload = {
        category_match_mode: content.querySelector('[data-f="category_match_mode"]').value,
        match_mode: content.querySelector('[data-f="match_mode"]').value,
        date_order: content.querySelector('[data-f="date_order"]').value,
        max_per_category_per_day: Number(content.querySelector('[data-f="max_per_category_per_day"]').value) || 1,
        exclude_services: content.querySelector('[data-f="exclude_services"]').checked,
        count_duplicates_as_mismatch: content.querySelector('[data-f="count_duplicates_as_mismatch"]').checked,
        include_other_doctors: content.querySelector('[data-f="include_other_doctors"]').checked,
        auto_learn_services: content.querySelector('[data-f="auto_learn_services"]').checked,
        auto_create_doctors: content.querySelector('[data-f="auto_create_doctors"]').checked,
        filter_period: content.querySelector('[data-f="filter_period"]').checked,
      };
      await save({ comparison: payload }, event.currentTarget);
    });
  }

  function renderBackup() {
    const backup = state.data.settings.backup || {};
    content.innerHTML = `
      <div class="card">
        <div class="card-head"><div><h3>پشتیبان‌گیری خودکار</h3>
          <div class="sub">نسخه‌ی پشتیبان شامل پایگاه داده و فایل‌های بارگذاری‌شده است.</div></div></div>
        <div class="card-body">
          <label class="switch mb-16"><input type="checkbox" data-f="auto_enabled" ${backup.auto_enabled !== false ? 'checked' : ''}>
            <span class="track"></span> پشتیبان‌گیری خودکار فعال باشد</label>
          <div class="form-row">
            <div class="field"><label>فاصله پشتیبان‌گیری (ساعت)</label>
              <input class="input" type="number" min="1" max="720" data-f="interval_hours" value="${Number(backup.interval_hours || 24)}"></div>
            <div class="field"><label>تعداد نسخه‌های نگهداری‌شده</label>
              <input class="input" type="number" min="3" max="365" data-f="keep_count" value="${Number(backup.keep_count || 20)}"></div>
          </div>
          <div class="hint mb-16">آخرین پشتیبان: ${esc(backup.last_run || 'ثبت نشده')}</div>
          <div class="form-actions">
            <button class="btn btn-primary" data-save>${icon('check', 16)} ذخیره</button>
            <a class="btn" href="#/backups">${icon('database', 16)} مدیریت پشتیبان‌ها</a>
          </div>
        </div>
      </div>`;

    content.querySelector('[data-save]').addEventListener('click', async (event) => {
      await save({
        backup: {
          auto_enabled: content.querySelector('[data-f="auto_enabled"]').checked,
          interval_hours: Number(content.querySelector('[data-f="interval_hours"]').value) || 24,
          keep_count: Number(content.querySelector('[data-f="keep_count"]').value) || 20,
        },
      }, event.currentTarget);
    });
  }

  function renderSecurity() {
    const security = state.data.settings.security || {};
    content.innerHTML = `
      <div class="card">
        <div class="card-head"><div><h3>امنیت و نشست کاربران</h3>
          <div class="sub">قفل حساب پس از تلاش‌های ناموفق و مدت اعتبار نشست.</div></div></div>
        <div class="card-body">
          <div class="form-row">
            <div class="field"><label>مدت اعتبار نشست (ساعت)</label>
              <input class="input" type="number" min="1" max="720" data-f="session_hours" value="${Number(security.session_hours || 12)}"></div>
            <div class="field"><label>حداقل طول رمز عبور</label>
              <input class="input" type="number" min="4" max="32" data-f="password_min_length" value="${Number(security.password_min_length || 6)}"></div>
          </div>
          <div class="form-row">
            <div class="field"><label>حداکثر تلاش ناموفق ورود</label>
              <input class="input" type="number" min="1" max="20" data-f="max_login_attempts" value="${Number(security.max_login_attempts || 5)}"></div>
            <div class="field"><label>مدت قفل حساب (دقیقه)</label>
              <input class="input" type="number" min="1" max="240" data-f="lock_minutes" value="${Number(security.lock_minutes || 10)}"></div>
          </div>
          <div class="alert info">${icon('info', 18)}<div>تغییرات امنیتی از ورود بعدی کاربران اعمال می‌شود.</div></div>
          <div class="form-actions">
            <button class="btn btn-primary" data-save>${icon('check', 16)} ذخیره تنظیمات امنیتی</button>
            <button class="btn" data-change-pass>${icon('lock', 16)} تغییر رمز خودم</button>
          </div>
        </div>
      </div>`;

    content.querySelector('[data-save]').addEventListener('click', async (event) => {
      await save({
        security: {
          session_hours: Number(content.querySelector('[data-f="session_hours"]').value) || 12,
          password_min_length: Number(content.querySelector('[data-f="password_min_length"]').value) || 6,
          max_login_attempts: Number(content.querySelector('[data-f="max_login_attempts"]').value) || 5,
          lock_minutes: Number(content.querySelector('[data-f="lock_minutes"]').value) || 10,
        },
      }, event.currentTarget);
    });
    content.querySelector('[data-change-pass]').addEventListener('click', () => ctx.openChangePassword());
  }

  function renderAbout() {
    content.innerHTML = `
      <div class="card">
        <div class="card-head"><div><h3>درباره سامانه</h3></div></div>
        <div class="card-body">
          <div class="grid grid-2">
            <div>
              <div class="small muted">نام برنامه</div>
              <div class="strong mb-10">سامانه مغایرت‌گیری ویزیت پزشکان</div>
              <div class="small muted">نسخه</div>
              <div class="strong mb-10">${esc(ctx.meta.version)}</div>
              <div class="small muted">پایگاه داده</div>
              <div class="mono small mb-10">data/dif.db</div>
            </div>
            <div>
              <div class="small muted">مستندات API</div>
              <a class="btn btn-sm btn-soft mb-10" href="/api/docs" target="_blank">${icon('file', 14)} /api/docs</a>
              <div class="small muted mt-10">قالب فایل‌های ورودی</div>
              <div class="flex gap-6 mt-6">
                <a class="btn btn-sm" href="/api/templates/his">${icon('download', 14)} قالب HIS</a>
                <a class="btn btn-sm" href="/api/templates/insurance">${icon('download', 14)} قالب بیمه</a>
              </div>
            </div>
          </div>
          <div class="divider"></div>
          <div class="section-title">راهنمای سریع</div>
          <ol class="small" style="padding-inline-start:18px;line-height:2.2">
            <li>پزشکان را در بخش «پزشکان» ثبت کنید (یا از فایل اکسل وارد کنید).</li>
            <li>از «مغایرت‌گیری جدید» پزشک و ماه را انتخاب و دو فایل اکسل را بارگذاری کنید.</li>
            <li>پیش‌نمایش، تشخیص ستون‌ها و آمار را بررسی و پرونده را ثبت کنید.</li>
            <li>خروجی اکسل نهایی را از صفحه پرونده یا بخش گزارش‌ها دریافت کنید.</li>
            <li>برای پشتیبان‌گیری خودکار، در بخش پشتیبان‌گیری تنظیمات را فعال نگه دارید.</li>
          </ol>
        </div>
      </div>

      <div class="card mt-16">
        <div class="card-head"><div><h3>داده‌های نمونه</h3>
          <div class="sub">پرونده‌های نمایشی که در اولین اجرا ساخته شده‌اند.</div></div></div>
        <div class="card-body">
          ${ui.alertBox('حذف داده‌های نمونه فقط پرونده‌های با برچسب «نمونه» را حذف می‌کند؛ پزشکان نمونه باقی می‌مانند.', 'info')}
          <div class="form-actions">
            <button class="btn btn-danger" data-remove-demo>${icon('trash', 16)} حذف داده‌های نمونه</button>
          </div>
        </div>
      </div>

      <div class="card mt-16">
        <div class="card-head"><div><h3>امنیت حساب پیش‌فرض</h3></div></div>
        <div class="card-body">
          ${ui.alertBox('اگر رمز کاربر admin را تغییر نداده‌اید، همین حالا این کار را انجام دهید.', 'warn')}
          <div class="form-actions">
            <a class="btn" href="#/users">${icon('users', 16)} مدیریت کاربران</a>
            <button class="btn" data-change-pass>${icon('lock', 16)} تغییر رمز من</button>
          </div>
        </div>
      </div>`;

    content.querySelector('[data-change-pass]').addEventListener('click', () => ctx.openChangePassword());
    content.querySelector('[data-remove-demo]').addEventListener('click', async () => {
      const confirmed = await ui.confirmDialog({
        title: 'حذف داده‌های نمونه',
        message: 'همه پرونده‌های نمونه حذف می‌شوند. ادامه می‌دهید؟',
        confirmText: 'حذف داده‌های نمونه',
        danger: true,
      });
      if (!confirmed) return;
      try {
        const result = await api.del('/api/settings/demo-data');
        toast(result.message, 'success');
      } catch (error) {
        toast(error.message, 'error');
      }
    });
  }

  applyFontScale(state.data.settings.general?.font_scale || 'normal');
  renderSection();
}

export function applyFontScale(scale) {
  const value = scale === 'small' ? 0.94 : scale === 'large' ? 1.08 : 1;
  document.documentElement.style.setProperty('--font-scale', value);
}

export default { render };
