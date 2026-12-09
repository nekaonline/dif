/* حساب کاربری من */
import { api } from '../api.js';
import ui, { icon, esc, fa, toast } from '../ui.js';

const PERMISSION_LABELS = {
  'dashboard.view': 'مشاهده داشبورد',
  'recon.run': 'اجرای مغایرت‌گیری',
  'recon.view': 'مشاهده پرونده‌ها',
  'recon.delete': 'حذف پرونده‌ها',
  'discrepancy.update': 'تغییر وضعیت مغایرت‌ها',
  'reports.view': 'مشاهده گزارش‌ها',
  'reports.export': 'خروجی اکسل و چاپ',
  'doctors.manage': 'مدیریت پزشکان',
  'catalog.manage': 'مدیریت کاتالوگ',
  'users.manage': 'مدیریت کاربران',
  'settings.manage': 'تغییر تنظیمات',
  'backup.manage': 'پشتیبان‌گیری',
  'audit.view': 'مشاهده گزارش عملیات',
};

async function render(root, ctx) {
  const user = ctx.state.user;
  root.innerHTML = `
    <div class="page-head">
      <div><h1>حساب کاربری من</h1><p>مشخصات، دسترسی‌ها و امنیت حساب خود را مدیریت کنید.</p></div>
    </div>
    <div class="grid grid-side">
      <div>
        <div class="card">
          <div class="card-head"><div><h3>مشخصات کاربری</h3></div></div>
          <div class="card-body">
            <div class="form-row">
              <div class="field"><label>نام کاربری</label>
                <input class="input" value="${esc(user.username)}" disabled></div>
              <div class="field"><label>نقش</label>
                <input class="input" value="${esc(user.role_label)}" disabled></div>
            </div>
            <div class="form-row">
              <div class="field"><label>نام و نام خانوادگی</label>
                <input class="input" data-f="full_name" value="${esc(user.full_name)}"></div>
              <div class="field"><label>تلفن</label>
                <input class="input" data-f="phone" value="${esc(user.phone || '')}"></div>
            </div>
            <div class="form-actions">
              <button class="btn btn-primary" data-save>${icon('check', 16)} ذخیره مشخصات</button>
              <button class="btn" data-change-pass>${icon('lock', 16)} تغییر رمز عبور</button>
            </div>
          </div>
        </div>

        <div class="card mt-16">
          <div class="card-head"><div><h3>دسترسی‌های من</h3>
            <div class="sub">${esc(user.role_label)}</div></div></div>
          <div class="card-body">
            <div class="flex gap-6" style="flex-wrap:wrap">
              ${(ctx.state.permissions || []).map((permission) =>
                `<span class="badge green">${icon('check', 12)} ${esc(PERMISSION_LABELS[permission] || permission)}</span>`).join('') ||
                '<span class="muted small">دسترسی خاصی تعریف نشده است.</span>'}
            </div>
            <div class="hint mt-10">برای تغییر دسترسی‌ها با مدیر سیستم تماس بگیرید.</div>
          </div>
        </div>
      </div>

      <div>
        <div class="card">
          <div class="card-body">
            <div class="flex items-center gap-10 mb-16">
              <span class="avatar" style="width:52px;height:52px;font-size:18px">${esc(ui.initials(user.full_name || user.username))}</span>
              <div>
                <div class="strong">${esc(user.full_name || user.username)}</div>
                <div class="tiny muted">${esc(user.role_label)}</div>
              </div>
            </div>
            <div class="flex between small mb-10"><span class="muted">آخرین ورود</span><span>${esc(user.last_login_at || '—')}</span></div>
            <div class="flex between small mb-10"><span class="muted">تاریخ ساخت حساب</span><span>${esc(user.created_at || '—')}</span></div>
            <div class="flex between small"><span class="muted">وضعیت</span>
              ${user.is_active ? '<span class="badge green">فعال</span>' : '<span class="badge gray">غیرفعال</span>'}</div>
            ${user.must_change_password ? `<div class="mt-10">${ui.alertBox('رمز عبور شما پیش‌فرض است؛ لطفاً تغییر دهید.', 'warn')}</div>` : ''}
          </div>
        </div>

        <div class="card mt-16">
          <div class="card-body">
            <div class="section-title">امنیت</div>
            <p class="small muted">رمز عبور باید حداقل ۶ کاراکتر و متفاوت از رمز فعلی باشد. پس از تغییر رمز، نشست‌های قبلی معتبر می‌مانند.</p>
            <button class="btn btn-soft btn-block mt-10" data-change-pass>${icon('lock', 16)} تغییر رمز عبور</button>
            <div class="divider"></div>
            <button class="btn btn-ghost btn-block" data-logout>${icon('logout', 16)} خروج از سامانه</button>
          </div>
        </div>
      </div>
    </div>`;

  root.querySelectorAll('[data-change-pass]').forEach((button) => {
    button.addEventListener('click', () => ctx.openChangePassword());
  });

  root.querySelector('[data-logout]').addEventListener('click', async () => {
    await api.post('/api/auth/logout').catch(() => {});
    window.location.hash = '';
    window.location.reload();
  });

  root.querySelector('[data-save]').addEventListener('click', async (event) => {
    const button = event.currentTarget;
    const fullName = root.querySelector('[data-f="full_name"]').value.trim();
    const phone = root.querySelector('[data-f="phone"]').value.trim();
    if (!fullName) {
      toast('نام را وارد کنید.', 'error');
      return;
    }
    ui.setLoading(button, true);
    try {
      const result = await api.put('/api/auth/profile', { full_name: fullName, phone });
      ctx.state.user = { ...ctx.state.user, ...result.user };
      toast('مشخصات ذخیره شد.', 'success');
    } catch (error) {
      toast(error.message, 'error');
    } finally {
      ui.setLoading(button, false);
    }
  });
}

export default { render };
