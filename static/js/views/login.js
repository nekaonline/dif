/* صفحه ورود */
import { api } from '../api.js';
import ui, { icon, esc, toast } from '../ui.js';

function render(host, ctx) {
  const meta = ctx.meta || {};
  const themes = meta.themes || [];
  const hospital = meta.hospital_name || 'بیمارستان';
  const today = meta.current_jalali?.label || '';

  host.innerHTML = `
  <div class="login-page">
    <section class="login-brand">
      <div class="lg-head">
        <div class="brand-mark">${icon('hospital', 26)}</div>
        <div>
          <strong style="font-size:16px">سامانه مغایرت‌گیری ویزیت</strong>
          <div style="font-size:11px;opacity:.8">HIS ↔ بیمه</div>
        </div>
      </div>

      <div>
        <h1>
          کنترل دقیق ویزیت‌ها،
          <span>مغایرت‌گیری هوشمند گزارش HIS و بیمه، در چند دقیقه.</span>
        </h1>
        <div class="login-features">
          <div class="login-feature"><span class="tick">${icon('check', 12)}</span>
            تشخیص خودکار ستون‌ها و تاریخ شمسی، حتی با جابه‌جایی ستون‌ها در فایل اکسل</div>
          <div class="login-feature"><span class="tick">${icon('check', 12)}</span>
            تفکیک هوشمند ویزیت، دارو، پاراکلینیک و خدمات پزشکی</div>
          <div class="login-feature"><span class="tick">${icon('check', 12)}</span>
            خروجی اکسل حرفه‌ای، سیزده گزارش تحلیلی و داشبورد مدیریتی</div>
          <div class="login-feature"><span class="tick">${icon('check', 12)}</span>
            مدیریت پزشکان، کاربران، سطوح دسترسی و پشتیبان‌گیری خودکار</div>
        </div>
      </div>

      <div class="lg-foot">
        ${esc(hospital)} — ${esc(today)}
      </div>
    </section>

    <section class="login-panel">
      <div class="login-card">
        <div class="card-head" style="padding:0">
          <div>
            <h2>ورود به سامانه</h2>
            <div class="sub-text">${esc(hospital)}</div>
          </div>
        </div>

        <form class="login-form" data-form autocomplete="on">
          <div data-error class="login-error"></div>
          <div class="field">
            <label for="username">نام کاربری</label>
            <div class="input-wrap">
              ${icon('user', 17)}
              <input class="input" id="username" name="username" autocomplete="username"
                placeholder="نام کاربری خود را وارد کنید" required>
            </div>
          </div>
          <div class="field">
            <label for="password">رمز عبور</label>
            <div class="input-wrap">
              ${icon('lock', 17)}
              <input class="input" id="password" name="password" type="password"
                autocomplete="current-password" placeholder="رمز عبور" required>
              <button type="button" class="toggle-pass" data-toggle-pass aria-label="نمایش رمز">
                ${icon('eye', 17)}
              </button>
            </div>
          </div>
          <div class="flex between items-center" style="margin-bottom:16px">
            <label class="checkbox" style="padding:0">
              <input type="checkbox" name="remember">
              <span class="txt"><strong>مرا به خاطر بسپار</strong></span>
            </label>
            <span class="tiny muted">نسخه ${esc(meta.version || '')}</span>
          </div>
          <button class="btn btn-primary btn-block btn-lg" type="submit" data-submit>
            ${icon('logout', 18)} ورود به سامانه
          </button>
        </form>

        <div class="login-note">
          دسترسی شما بر اساس نقشی است که مدیر سیستم تعیین کرده است.<br>
          در صورت فراموشی رمز، با مدیر سامانه تماس بگیرید.
        </div>

        ${themes.length ? `
        <div class="mt-24">
          <div class="tiny muted center mb-10">تم رنگی سامانه</div>
          <div class="flex gap-8" style="justify-content:center;flex-wrap:wrap">
            ${themes.map((theme) => `
              <button type="button" class="theme-dot" data-theme="${esc(theme.id)}"
                title="${esc(theme.name)}"
                style="background:linear-gradient(135deg, ${esc(theme.primary)}, ${esc(theme.accent)});width:22px;height:22px;border-color:rgba(255,255,255,.9);box-shadow:0 0 0 1px var(--line)">
              </button>`).join('')}
          </div>
        </div>` : ''}
      </div>
    </section>
  </div>`;

  const form = host.querySelector('[data-form]');
  const errorBox = host.querySelector('[data-error]');
  const submit = host.querySelector('[data-submit]');
  const passwordInput = host.querySelector('#password');
  const toggle = host.querySelector('[data-toggle-pass]');

  toggle?.addEventListener('click', () => {
    const isPassword = passwordInput.type === 'password';
    passwordInput.type = isPassword ? 'text' : 'password';
    toggle.innerHTML = icon(isPassword ? 'eyeOff' : 'eye', 17);
  });

  host.querySelectorAll('[data-theme]').forEach((dot) => {
    dot.addEventListener('click', () => {
      const theme = ctx.applyTheme(dot.dataset.theme);
      if (theme) {
        host.querySelectorAll('[data-theme]').forEach((item) => {
          item.style.boxShadow = item === dot
            ? '0 0 0 2px var(--primary)'
            : '0 0 0 1px var(--line)';
        });
      }
    });
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    errorBox.innerHTML = '';
    const data = new FormData(form);
    const username = String(data.get('username') || '').trim();
    const password = String(data.get('password') || '');
    if (!username || !password) {
      errorBox.innerHTML = ui.alertBox('نام کاربری و رمز عبور را وارد کنید.', 'danger');
      return;
    }
    ui.setLoading(submit, true, 'در حال ورود…');
    try {
      const session = await api.post('/api/auth/login', {
        username,
        password,
        remember: data.get('remember') === 'on',
      });
      toast(`خوش آمدید${session.user.full_name ? '، ' + session.user.full_name : ''}`, 'success');
      ctx.onSuccess(session);
    } catch (error) {
      errorBox.innerHTML = ui.alertBox(esc(error.message), 'danger');
      ui.setLoading(submit, false);
      passwordInput.focus();
      passwordInput.select();
    }
  });

  setTimeout(() => host.querySelector('#username')?.focus(), 120);
}

export default { render };
