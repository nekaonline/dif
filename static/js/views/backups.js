/* پشتیبان‌گیری، دانلود و بازگردانی */
import { api } from '../api.js';
import ui, { icon, esc, fa, bytes, toast } from '../ui.js';

async function render(root, ctx) {
  let state = { data: null };

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>پشتیبان‌گیری و بازگردانی</h1>
        <p>نسخه پشتیبان شامل پایگاه داده، کاربران، پزشکان، پرونده‌ها و فایل‌های اکسل بارگذاری‌شده است.</p>
      </div>
      <div class="actions">
        <button class="btn btn-primary" data-create>${icon('database', 17)} پشتیبان‌گیری دستی</button>
      </div>
    </div>
    <div id="backup-content">${ui.spinnerBlock()}</div>`;

  const content = root.querySelector('#backup-content');

  async function load() {
    content.innerHTML = ui.spinnerBlock();
    try {
      state.data = await api.get('/api/backups');
      renderContent();
    } catch (error) {
      content.innerHTML = ui.alertBox(esc(error.message), 'danger');
    }
  }

  function renderContent() {
    const data = state.data;
    const settings = data.settings || {};
    content.innerHTML = `
      <div class="grid grid-3 mb-16">
        <div class="kpi">
          <div class="kpi-top"><div class="kpi-icon">${icon('database', 18)}</div><div class="kpi-label">تعداد نسخه‌ها</div></div>
          <div class="kpi-value">${fa(data.total)}</div>
          <div class="kpi-foot"><span>حجم کل: ${bytes(data.total_size)}</span></div>
        </div>
        <div class="kpi">
          <div class="kpi-top"><div class="kpi-icon">${icon('clock', 18)}</div><div class="kpi-label">آخرین پشتیبان</div></div>
          <div class="kpi-value" style="font-size:17px">${esc(data.items[0]?.created_at || '—')}</div>
          <div class="kpi-foot"><span>${esc(data.items[0]?.kind === 'auto' ? 'خودکار' : data.items[0] ? 'دستی' : '')}</span></div>
        </div>
        <div class="kpi">
          <div class="kpi-top"><div class="kpi-icon">${icon('refresh', 18)}</div><div class="kpi-label">پشتیبان خودکار</div></div>
          <div class="kpi-value" style="font-size:17px">${settings.auto_enabled ? 'فعال' : 'غیرفعال'}</div>
          <div class="kpi-foot"><span>هر ${fa(settings.interval_hours || 24)} ساعت · نگهداری ${fa(settings.keep_count || 20)} نسخه</span></div>
        </div>
      </div>

      <div class="card mb-16">
        <div class="card-head"><div><h3>تنظیمات پشتیبان‌گیری خودکار</h3></div></div>
        <div class="card-body">
          <div class="flex items-center gap-14" style="flex-wrap:wrap">
            <label class="switch"><input type="checkbox" data-auto ${settings.auto_enabled ? 'checked' : ''}>
              <span class="track"></span> فعال</label>
            <div class="field" style="margin:0;width:180px"><label>فاصله (ساعت)</label>
              <input class="input" type="number" min="1" max="720" data-interval value="${Number(settings.interval_hours || 24)}"></div>
            <div class="field" style="margin:0;width:180px"><label>تعداد نگهداری</label>
              <input class="input" type="number" min="3" max="365" data-keep value="${Number(settings.keep_count || 20)}"></div>
            <button class="btn" data-save-settings style="align-self:flex-end">${icon('check', 15)} ذخیره</button>
            <span class="tiny muted">پشتیبان قدیمی‌تر از تعداد نگهداری به‌صورت خودکار حذف می‌شود.</span>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <div><h3>نسخه‌های پشتیبان</h3><div class="sub">دانلود، بازگردانی یا حذف</div></div>
          <div class="spacer"></div>
          <label class="btn btn-sm btn-soft" style="cursor:pointer">
            ${icon('upload', 14)} بازگردانی از فایل
            <input type="file" accept=".zip" data-restore-file style="display:none">
          </label>
        </div>
        <div data-backup-list>${backupTable(data.items)}</div>
      </div>

      <div class="card mt-16">
        <div class="card-head"><div><h3>نکات مهم بازگردانی</h3></div></div>
        <div class="card-body">
          ${ui.alertBox('پیش از بازگردانی، برنامه به‌صورت خودکار از وضعیت فعلی یک نسخه پشتیبان می‌سازد. پس از بازگردانی، کاربران باید صفحه را بازخوانی کنند.', 'info')}
          <ul class="small muted mt-10" style="padding-inline-start:18px;line-height:2">
            <li>بازگردانی، اطلاعات کاربران، پزشکان، کاتالوگ، پرونده‌ها و مغایرت‌ها را جایگزین می‌کند.</li>
            <li>فایل پشتیبان باید zip ساخته‌شده توسط همین سامانه باشد.</li>
            <li>در حین بازگردانی، انجام عملیات توسط سایر کاربران را متوقف کنید.</li>
          </ul>
        </div>
      </div>`;

    bind();
  }

  function backupTable(items) {
    if (!items.length) return ui.emptyState('هنوز نسخه پشتیبانی ساخته نشده است.', 'database');
    return `
      <div class="table-wrap">
        <table class="data">
          <thead><tr><th>نام فایل</th><th>نوع</th><th class="num">حجم</th><th>تاریخ</th><th>یادداشت</th><th class="num">عملیات</th></tr></thead>
          <tbody>
            ${items.map((item) => `
              <tr>
                <td class="mono small">${esc(item.filename)}</td>
                <td><span class="badge ${item.kind === 'auto' ? 'blue' : item.kind === 'pre-restore' ? 'amber' : 'green'}">
                  ${item.kind === 'auto' ? 'خودکار' : item.kind === 'pre-restore' ? 'قبل از بازگردانی' : 'دستی'}</span></td>
                <td class="num">${bytes(item.size)}</td>
                <td class="tiny muted nowrap">${esc(item.created_at)}</td>
                <td class="small muted">${esc(item.note || '—')}</td>
                <td>
                  <div class="row-actions">
                    <button class="btn btn-sm btn-ghost" data-download="${item.id}" title="دانلود">${icon('download', 15)}</button>
                    <button class="btn btn-sm btn-ghost" data-restore="${item.id}" title="بازگردانی">${icon('refresh', 15)}</button>
                    <button class="btn btn-sm btn-ghost" data-delete="${item.id}" title="حذف">${icon('trash', 15)}</button>
                  </div>
                </td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>`;
  }

  function bind() {
    content.querySelector('[data-save-settings]').addEventListener('click', async (event) => {
      const button = event.currentTarget;
      ui.setLoading(button, true);
      try {
        await api.put('/api/backups/settings', {
          auto_enabled: content.querySelector('[data-auto]').checked,
          interval_hours: Number(content.querySelector('[data-interval]').value) || 24,
          keep_count: Number(content.querySelector('[data-keep]').value) || 20,
        });
        toast('تنظیمات پشتیبان‌گیری ذخیره شد.', 'success');
        load();
      } catch (error) {
        toast(error.message, 'error');
        ui.setLoading(button, false);
      }
    });

    content.querySelectorAll('[data-download]').forEach((button) => {
      button.addEventListener('click', async () => {
        ui.setLoading(button, true, '');
        try {
          await ctx.download(`/api/backups/${button.dataset.download}/download`, 'dif-backup.zip');
          toast('فایل پشتیبان دانلود شد.', 'success');
        } catch (error) {
          toast(error.message, 'error');
        } finally {
          ui.setLoading(button, false);
        }
      });
    });

    content.querySelectorAll('[data-restore]').forEach((button) => {
      button.addEventListener('click', async () => {
        const item = state.data.items.find((entry) => entry.id === Number(button.dataset.restore));
        const confirmed = await ui.confirmDialog({
          title: 'بازگردانی از پشتیبان',
          message: `همه داده‌های فعلی با محتوای «${esc(item.filename)}» (${esc(item.created_at)}) جایگزین می‌شود.
            پیش از بازگردانی یک نسخه پشتیبان خودکار از وضعیت فعلی ساخته می‌شود.
            برای تأیید، عبارت «بازگردانی» را وارد کنید.`,
          confirmText: 'بازگردانی داده‌ها',
          danger: true,
          requireText: 'بازگردانی',
        });
        if (!confirmed) return;
        ui.setLoading(button, true, 'بازگردانی…');
        try {
          const result = await api.post(`/api/backups/${item.id}/restore`, {});
          toast(result.message, 'success', 6000);
          setTimeout(() => window.location.reload(), 1200);
        } catch (error) {
          toast(error.message, 'error', 6000);
          ui.setLoading(button, false);
        }
      });
    });

    content.querySelectorAll('[data-delete]').forEach((button) => {
      button.addEventListener('click', async () => {
        const item = state.data.items.find((entry) => entry.id === Number(button.dataset.delete));
        const confirmed = await ui.confirmDialog({
          title: 'حذف نسخه پشتیبان',
          message: `فایل «${esc(item.filename)}» حذف شود؟`,
          confirmText: 'حذف',
          danger: true,
        });
        if (!confirmed) return;
        try {
          await api.del(`/api/backups/${item.id}`);
          toast('نسخه پشتیبان حذف شد.', 'success');
          load();
        } catch (error) {
          toast(error.message, 'error');
        }
      });
    });

    content.querySelector('[data-restore-file]')?.addEventListener('change', async (event) => {
      const file = event.target.files?.[0];
      if (!file) return;
      const confirmed = await ui.confirmDialog({
        title: 'بازگردانی از فایل',
        message: `داده‌های فعلی با فایل «${esc(file.name)}» جایگزین می‌شود. برای تأیید عبارت «بازگردانی» را وارد کنید.`,
        confirmText: 'بازگردانی',
        danger: true,
        requireText: 'بازگردانی',
      });
      event.target.value = '';
      if (!confirmed) return;
      const form = new FormData();
      form.append('file', file);
      try {
        const result = await api.upload('/api/backups/restore-upload', form);
        toast(result.message, 'success', 6000);
        setTimeout(() => window.location.reload(), 1200);
      } catch (error) {
        toast(error.message, 'error', 6000);
      }
    });
  }

  root.querySelector('[data-create]').addEventListener('click', async (event) => {
    const button = event.currentTarget;
    ui.setLoading(button, true, 'در حال پشتیبان‌گیری…');
    try {
      const result = await api.post('/api/backups', { note: 'پشتیبان دستی از پنل مدیریت' });
      toast(result.message, 'success');
      await load();
    } catch (error) {
      toast(error.message, 'error');
    } finally {
      ui.setLoading(button, false);
    }
  });

  load();
}

export default { render };
