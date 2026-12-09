/* مدیریت کاربران و سطوح دسترسی */
import { api } from '../api.js';
import ui, { icon, esc, fa, toast } from '../ui.js';

let catalog = { permissions: [], roles: [] };

function permissionGroups(permissions) {
  const groups = {
    'عملیات مغایرت‌گیری': ['dashboard.view', 'recon.run', 'recon.view', 'recon.delete', 'discrepancy.update'],
    'گزارش‌ها': ['reports.view', 'reports.export'],
    'داده‌های پایه': ['doctors.manage', 'catalog.manage'],
    'سیستم': ['users.manage', 'settings.manage', 'backup.manage', 'audit.view'],
  };
  return Object.entries(groups).map(([title, keys]) => `
    <div class="mb-10">
      <div class="tiny strong muted mb-6">${esc(title)}</div>
      ${keys.filter((key) => permissions.some((permission) => permission.key === key)).map((key) => {
        const permission = permissions.find((item) => item.key === key);
        return `<label class="checkbox" style="padding:4px 0">
          <input type="checkbox" data-perm="${permission.key}">
          <span class="txt"><strong>${esc(permission.label)}</strong></span>
        </label>`;
      }).join('')}
    </div>`).join('');
}

function userModal(user, isEdit, onSaved) {
  const modal = ui.openModal({
    title: isEdit ? 'ویرایش کاربر' : 'افزودن کاربر جدید',
    size: 'lg',
    body: `
      <div class="form-row">
        <div class="field"><label>نام کاربری <span style="color:var(--danger)">*</span></label>
          <input class="input" data-f="username" value="${esc(user.username || '')}" ${isEdit ? 'disabled' : ''} autocomplete="off"></div>
        <div class="field"><label>نام و نام خانوادگی</label>
          <input class="input" data-f="full_name" value="${esc(user.full_name || '')}"></div>
      </div>
      <div class="form-row">
        <div class="field"><label>نقش</label>
          <select class="select" data-role>
            ${catalog.roles.map((role) => `<option value="${role.key}" ${role.key === (user.role || 'viewer') ? 'selected' : ''}>${esc(role.label)}</option>`).join('')}
          </select></div>
        <div class="field"><label>تلفن</label>
          <input class="input" data-f="phone" value="${esc(user.phone || '')}"></div>
      </div>
      ${!isEdit ? `<div class="field"><label>رمز عبور اولیه <span style="color:var(--danger)">*</span></label>
        <input class="input" type="text" data-f="password" value="" placeholder="حداقل ۶ کاراکتر" autocomplete="new-password">
        <div class="hint">کاربر در اولین ورود باید رمز را تغییر دهد.</div></div>` : ''}
      <div class="field"><label>یادداشت</label>
        <input class="input" data-f="note" value="${esc(user.note || '')}"></div>
      <label class="checkbox"><input type="checkbox" data-active ${user.is_active !== false ? 'checked' : ''}>
        <span class="txt"><strong>حساب فعال باشد</strong></span></label>

      <div class="divider"></div>
      <div class="flex between items-center mb-10">
        <div class="section-title" style="margin:0">سطوح دسترسی</div>
        <button class="btn btn-sm btn-ghost" data-default-perms>${icon('refresh', 14)} بازگردانی به پیش‌فرض نقش</button>
      </div>
      <div class="grid grid-2" data-perms>${permissionGroups(catalog.permissions)}</div>
      <div data-error></div>`,
    footer: `<div class="spacer"></div><button class="btn" data-cancel>انصراف</button>
      <button class="btn btn-primary" data-save>${isEdit ? 'ذخیره تغییرات' : 'ایجاد کاربر'}</button>`,
    onMount(root, close) {
      const selected = new Set(user.permissions || []);
      if (!selected.size) {
        const defaultRole = catalog.roles.find((role) => role.key === (user.role || 'viewer'));
        (defaultRole?.permissions || []).forEach((permission) => selected.add(permission));
      }
      root.querySelectorAll('[data-perm]').forEach((checkbox) => {
        checkbox.checked = selected.has(checkbox.dataset.perm);
        checkbox.addEventListener('change', () => {
          if (checkbox.checked) selected.add(checkbox.dataset.perm);
          else selected.delete(checkbox.dataset.perm);
        });
      });

      const roleSelect = root.querySelector('[data-role]');
      const applyRoleDefaults = () => {
        const role = catalog.roles.find((item) => item.key === roleSelect.value);
        const defaults = new Set(role?.permissions || []);
        selected.clear();
        defaults.forEach((permission) => selected.add(permission));
        root.querySelectorAll('[data-perm]').forEach((checkbox) => {
          checkbox.checked = defaults.has(checkbox.dataset.perm);
        });
      };
      roleSelect.addEventListener('change', applyRoleDefaults);
      root.querySelector('[data-default-perms]').addEventListener('click', applyRoleDefaults);

      const errorBox = root.querySelector('[data-error]');
      root.querySelector('[data-cancel]').addEventListener('click', close);
      root.querySelector('[data-save]').addEventListener('click', async (event) => {
        const button = event.currentTarget;
        const get = (name) => root.querySelector(`[data-f="${name}"]`)?.value.trim() || '';
        const payload = {
          full_name: get('full_name'),
          role: roleSelect.value,
          permissions: [...selected],
          is_active: root.querySelector('[data-active]').checked,
          phone: get('phone'),
          note: get('note'),
        };
        if (payload.role === 'admin') {
          payload.permissions = catalog.permissions.map((permission) => permission.key);
        }
        errorBox.innerHTML = '';
        if (!isEdit) {
          payload.username = get('username');
          payload.password = get('password');
          if (!payload.username || payload.password.length < 6) {
            errorBox.innerHTML = ui.alertBox('نام کاربری و رمز عبور (حداقل ۶ کاراکتر) را وارد کنید.', 'danger');
            return;
          }
        }
        ui.setLoading(button, true);
        try {
          if (isEdit) await api.put(`/api/users/${user.id}`, payload);
          else await api.post('/api/users', payload);
          toast(isEdit ? 'کاربر به‌روزرسانی شد.' : 'کاربر ایجاد شد.', 'success');
          close();
          onSaved();
        } catch (error) {
          errorBox.innerHTML = ui.alertBox(esc(error.message), 'danger');
        } finally {
          ui.setLoading(button, false);
        }
      });
    },
  });
  return modal;
}

async function render(root, ctx) {
  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>کاربران و دسترسی‌ها</h1>
        <p>هر کاربر می‌تواند نقش آماده داشته باشد یا دسترسی‌های اختصاصی بگیرد. تغییرات بلافاصله اعمال می‌شود.</p>
      </div>
      <div class="actions">
        <button class="btn btn-primary" data-add>${icon('plus', 17)} کاربر جدید</button>
      </div>
    </div>
    <div class="card"><div data-list>${ui.spinnerBlock()}</div></div>`;

  const listHost = root.querySelector('[data-list]');

  async function load() {
    listHost.innerHTML = `<div class="page-loading"><span class="spinner dark"></span> در حال بارگذاری…</div>`;
    try {
      const data = await api.get('/api/users');
      catalog = { permissions: data.permissions_catalog, roles: data.roles };
      renderTable(data.items);
    } catch (error) {
      listHost.innerHTML = `<div class="card-body">${ui.alertBox(esc(error.message), 'danger')}</div>`;
    }
  }

  function renderTable(items) {
    if (!items.length) {
      listHost.innerHTML = ui.emptyState('کاربری ثبت نشده است.', 'users');
      return;
    }
    listHost.innerHTML = `
      <div class="table-wrap">
        <table class="data">
          <thead><tr>
            <th>کاربر</th><th>نقش</th><th class="num">دسترسی‌ها</th><th>آخرین ورود</th><th>وضعیت</th><th class="num">عملیات</th>
          </tr></thead>
          <tbody>
            ${items.map((user) => `
              <tr>
                <td>
                  <div class="flex items-center gap-8">
                    <span class="avatar" style="width:30px;height:30px;font-size:11px">${esc(ui.initials(user.full_name || user.username))}</span>
                    <div>
                      <div class="strong">${esc(user.full_name || user.username)}</div>
                      <div class="tiny muted">${esc(user.username)}${user.phone ? ' · ' + esc(user.phone) : ''}</div>
                    </div>
                  </div>
                  ${user.must_change_password ? '<span class="badge amber" style="margin-top:4px">در انتظار تغییر رمز</span>' : ''}
                </td>
                <td><span class="badge ${user.role === 'admin' ? 'violet' : 'blue'}">${esc(user.role_label)}</span></td>
                <td class="num">${fa((user.permissions || []).length)}</td>
                <td class="tiny muted nowrap">${esc(user.last_login_at || '—')}</td>
                <td>${user.is_active ? '<span class="badge green dot">فعال</span>' : '<span class="badge gray dot">غیرفعال</span>'}</td>
                <td>
                  <div class="row-actions">
                    <button class="btn btn-sm btn-ghost" data-edit="${user.id}" title="ویرایش">${icon('edit', 15)}</button>
                    <button class="btn btn-sm btn-ghost" data-reset="${user.id}" title="بازنشانی رمز">${icon('lock', 15)}</button>
                    ${user.id !== ctx.state.user.id ? `<button class="btn btn-sm btn-ghost" data-toggle="${user.id}" title="${user.is_active ? 'غیرفعال‌سازی' : 'فعال‌سازی'}">
                      ${icon(user.is_active ? 'x' : 'check', 15)}</button>` : ''}
                  </div>
                </td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
      <div class="table-foot"><span>${fa(items.length)} کاربر</span>
        <span class="tiny muted" style="margin-inline-start:auto">برای تغییر دسترسی‌ها روی ویرایش کلیک کنید.</span></div>`;

    listHost.querySelectorAll('[data-edit]').forEach((button) => {
      button.addEventListener('click', () => {
        const user = items.find((item) => item.id === Number(button.dataset.edit));
        userModal({ ...user }, true, load);
      });
    });

    listHost.querySelectorAll('[data-reset]').forEach((button) => {
      button.addEventListener('click', () => {
        const user = items.find((item) => item.id === Number(button.dataset.reset));
        ui.openModal({
          title: `بازنشانی رمز — ${user.username}`,
          body: `<div class="field"><label>رمز عبور جدید</label>
            <input class="input" type="text" data-password placeholder="حداقل ۶ کاراکتر"></div>
            <label class="checkbox"><input type="checkbox" data-must checked>
              <span class="txt"><strong>کاربر در ورود بعدی رمز را تغییر دهد</strong></span></label>
            <div data-error></div>`,
          footer: `<div class="spacer"></div><button class="btn" data-cancel>انصراف</button>
            <button class="btn btn-primary" data-save>بازنشانی</button>`,
          onMount(root, close) {
            const errorBox = root.querySelector('[data-error]');
            root.querySelector('[data-cancel]').addEventListener('click', close);
            root.querySelector('[data-save]').addEventListener('click', async (event) => {
              const password = root.querySelector('[data-password]').value;
              if (password.length < 6) {
                errorBox.innerHTML = ui.alertBox('رمز باید حداقل ۶ کاراکتر باشد.', 'danger');
                return;
              }
              ui.setLoading(event.currentTarget, true);
              try {
                await api.post(`/api/users/${user.id}/reset-password`, {
                  new_password: password,
                  must_change: root.querySelector('[data-must]').checked,
                });
                toast('رمز عبور بازنشانی شد.', 'success');
                close();
              } catch (error) {
                errorBox.innerHTML = ui.alertBox(esc(error.message), 'danger');
                ui.setLoading(event.currentTarget, false);
              }
            });
          },
        });
      });
    });

    listHost.querySelectorAll('[data-toggle]').forEach((button) => {
      button.addEventListener('click', async () => {
        const user = items.find((item) => item.id === Number(button.dataset.toggle));
        const activate = !user.is_active;
        const confirmed = await ui.confirmDialog({
          title: activate ? 'فعال‌سازی کاربر' : 'غیرفعال‌سازی کاربر',
          message: activate ? `حساب «${user.username}» دوباره فعال شود؟` :
            `حساب «${user.username}» غیرفعال شود؟ سابقه او در سیستم باقی می‌ماند.`,
          confirmText: activate ? 'فعال‌سازی' : 'غیرفعال‌سازی',
          danger: !activate,
        });
        if (!confirmed) return;
        try {
          if (activate) await api.put(`/api/users/${user.id}`, { is_active: true });
          else await api.del(`/api/users/${user.id}`);
          toast('وضعیت کاربر تغییر کرد.', 'success');
          load();
        } catch (error) {
          toast(error.message, 'error');
        }
      });
    });
  }

  root.querySelector('[data-add]').addEventListener('click', () => {
    userModal({ role: 'viewer', is_active: true }, false, load);
  });

  load();
}

export default { render };
