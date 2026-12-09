/* مدیریت پزشکان */
import { api, query } from '../api.js';
import ui, { icon, esc, fa, toast, debounce } from '../ui.js';

const EMPTY = {
  id: null, full_name: '', specialty: '', department: '', medical_code: '',
  national_code: '', phone: '', aliases: '', notes: '', is_active: true,
};

function doctorForm(doctor) {
  return `
    <div class="form-row">
      <div class="field"><label>نام کامل پزشک <span style="color:var(--danger)">*</span></label>
        <input class="input" data-f="full_name" value="${esc(doctor.full_name)}" placeholder="مثلاً دکتر علیرضا محمدی"></div>
      <div class="field"><label>تخصص</label>
        <input class="input" data-f="specialty" value="${esc(doctor.specialty)}" placeholder="متخصص داخلی"></div>
    </div>
    <div class="form-row">
      <div class="field"><label>بخش / دپارتمان</label>
        <input class="input" data-f="department" value="${esc(doctor.department)}" placeholder="اورژانس"></div>
      <div class="field"><label>کد نظام پزشکی</label>
        <input class="input" data-f="medical_code" value="${esc(doctor.medical_code)}"></div>
    </div>
    <div class="form-row">
      <div class="field"><label>کد ملی</label>
        <input class="input" data-f="national_code" value="${esc(doctor.national_code)}"></div>
      <div class="field"><label>تلفن</label>
        <input class="input" data-f="phone" value="${esc(doctor.phone)}"></div>
    </div>
    <div class="field"><label>نام‌های جایگزین در فایل HIS</label>
      <input class="input" data-f="aliases" value="${esc(doctor.aliases)}" placeholder="با کاما جدا کنید؛ مثلاً: محمدی، دکتر محمدی">
      <div class="hint">اگر نام پزشک در فایل HIS با نام ثبت‌شده تفاوت دارد، اینجا وارد کنید تا ردیف‌های او درست شناسایی شوند.</div></div>
    <div class="field"><label>یادداشت</label>
      <textarea class="input" data-f="notes">${esc(doctor.notes)}</textarea></div>
    <label class="checkbox"><input type="checkbox" data-f="is_active" ${doctor.is_active ? 'checked' : ''}>
      <span class="txt"><strong>فعال</strong><span>پزشکان غیرفعال در انتخاب‌های مغایرت‌گیری نمایش داده نمی‌شوند.</span></span></label>`;
}

function readForm(root) {
  const data = {};
  root.querySelectorAll('[data-f]').forEach((input) => {
    data[input.dataset.f] = input.type === 'checkbox' ? input.checked : input.value.trim();
  });
  return data;
}

function openDoctorModal(doctor, onSaved) {
  const isEdit = Boolean(doctor.id);
  const modal = ui.openModal({
    title: isEdit ? 'ویرایش پزشک' : 'افزودن پزشک جدید',
    size: 'lg',
    body: `${doctorForm(doctor)}<div data-error></div>`,
    footer: `<div class="spacer"></div>
      <button class="btn" data-cancel>انصراف</button>
      <button class="btn btn-primary" data-save>${isEdit ? 'ذخیره تغییرات' : 'افزودن پزشک'}</button>`,
    onMount(root, close) {
      const errorBox = root.querySelector('[data-error]');
      root.querySelector('[data-cancel]').addEventListener('click', close);
      root.querySelector('[data-save]').addEventListener('click', async (event) => {
        const button = event.currentTarget;
        const payload = readForm(root);
        if (!payload.full_name) {
          errorBox.innerHTML = ui.alertBox('نام پزشک را وارد کنید.', 'danger');
          return;
        }
        ui.setLoading(button, true);
        try {
          if (isEdit) await api.put(`/api/doctors/${doctor.id}`, payload);
          else await api.post('/api/doctors', payload);
          toast(isEdit ? 'اطلاعات پزشک ذخیره شد.' : 'پزشک جدید اضافه شد.', 'success');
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
  const state = { q: '', page: 1, activeOnly: false };
  const canManage = ctx.can('doctors.manage');

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>مدیریت پزشکان</h1>
        <p>پزشکان پایه‌ی هر پرونده مغایرت هستند؛ نام پزشک در فایل HIS با این فهرست تطبیق داده می‌شود.</p>
      </div>
      <div class="actions">
        ${canManage ? `
          <button class="btn" data-import>${icon('upload', 16)} افزودن از اکسل</button>
          <button class="btn btn-primary" data-add>${icon('plus', 17)} پزشک جدید</button>` : ''}
      </div>
    </div>
    <div class="card">
      <div class="table-tools">
        <div class="search">${icon('search', 16)}<input class="input" placeholder="جستجوی نام، تخصص یا بخش…" data-q></div>
        <label class="switch"><input type="checkbox" data-active-only><span class="track"></span> فقط فعال‌ها</label>
        <div class="spacer"></div>
        <span class="small muted" data-total></span>
      </div>
      <div data-list>${ui.spinnerBlock()}</div>
    </div>`;

  const listHost = root.querySelector('[data-list]');
  const totalLabel = root.querySelector('[data-total]');

  async function load(page = 1) {
    state.page = page;
    listHost.innerHTML = `<div class="page-loading"><span class="spinner dark"></span> در حال بارگذاری…</div>`;
    try {
      const data = await api.get(`/api/doctors${query({
        q: state.q, page, page_size: 20, active_only: state.activeOnly,
      })}`);
      totalLabel.textContent = `${fa(data.total)} پزشک`;
      renderTable(data);
    } catch (error) {
      listHost.innerHTML = `<div class="card-body">${ui.alertBox(esc(error.message), 'danger')}</div>`;
    }
  }

  function renderTable(data) {
    if (!data.items.length) {
      listHost.innerHTML = ui.emptyState('پزشکی با این مشخصات پیدا نشد.', 'stethoscope');
      return;
    }
    listHost.innerHTML = `
      <div class="table-wrap">
        <table class="data">
          <thead><tr>
            <th>پزشک</th><th>تخصص</th><th>بخش</th><th>کد نظام پزشکی</th><th>تلفن</th>
            <th class="num">پرونده‌ها</th><th>وضعیت</th>${canManage ? '<th class="num">عملیات</th>' : ''}
          </tr></thead>
          <tbody>
            ${data.items.map((doctor) => `
              <tr>
                <td>
                  <div class="flex items-center gap-8">
                    <span class="avatar" style="width:30px;height:30px;font-size:11px">${esc(ui.initials(doctor.full_name))}</span>
                    <div>
                      <div class="strong">${esc(doctor.full_name)}</div>
                      ${doctor.aliases ? `<div class="tiny muted">نام جایگزین: ${esc(doctor.aliases)}</div>` : ''}
                    </div>
                  </div>
                </td>
                <td class="small">${esc(doctor.specialty || '—')}</td>
                <td class="small">${esc(doctor.department || '—')}</td>
                <td class="mono small">${esc(doctor.medical_code || '—')}</td>
                <td class="small">${esc(doctor.phone || '—')}</td>
                <td class="num"><span class="badge ${doctor.run_count ? 'blue' : 'gray'}">${fa(doctor.run_count)}</span></td>
                <td>${doctor.is_active ? '<span class="badge green dot">فعال</span>' : '<span class="badge gray dot">غیرفعال</span>'}</td>
                ${canManage ? `<td><div class="row-actions">
                  <button class="btn btn-sm btn-ghost" data-edit="${doctor.id}" title="ویرایش">${icon('edit', 15)}</button>
                  <button class="btn btn-sm btn-ghost" data-delete="${doctor.id}" title="حذف">${icon('trash', 15)}</button>
                </div></td>` : ''}
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
      <div class="table-foot">
        <span>صفحه ${fa(data.page)} از ${fa(Math.max(1, Math.ceil(data.total / data.page_size)))}</span>
        ${ui.pager({ page: data.page, pages: Math.max(1, Math.ceil(data.total / data.page_size)) })}
      </div>`;

    ui.bindPager(listHost, (page) => load(page));

    listHost.querySelectorAll('[data-edit]').forEach((button) => {
      button.addEventListener('click', () => {
        const doctor = data.items.find((item) => item.id === Number(button.dataset.edit));
        openDoctorModal({ ...doctor }, () => load(state.page));
      });
    });

    listHost.querySelectorAll('[data-delete]').forEach((button) => {
      button.addEventListener('click', async () => {
        const doctor = data.items.find((item) => item.id === Number(button.dataset.delete));
        const confirmed = await ui.confirmDialog({
          title: 'حذف پزشک',
          message: doctor.run_count
            ? `«${doctor.full_name}» دارای ${fa(doctor.run_count)} پرونده ثبت‌شده است و به‌جای حذف، غیرفعال می‌شود. ادامه می‌دهید؟`
            : `«${doctor.full_name}» حذف شود؟ این عمل قابل بازگشت نیست.`,
          confirmText: 'تأیید',
          danger: true,
        });
        if (!confirmed) return;
        try {
          const result = await api.del(`/api/doctors/${doctor.id}`);
          toast(result.message, 'success');
          load(state.page);
        } catch (error) {
          toast(error.message, 'error');
        }
      });
    });
  }

  root.querySelector('[data-q]').addEventListener('input', debounce((event) => {
    state.q = event.target.value.trim();
    load(1);
  }, 350));
  root.querySelector('[data-active-only]').addEventListener('change', (event) => {
    state.activeOnly = event.target.checked;
    load(1);
  });
  root.querySelector('[data-add]')?.addEventListener('click', () => openDoctorModal({ ...EMPTY }, () => load(1)));

  root.querySelector('[data-import]')?.addEventListener('click', () => {
    const modal = ui.openModal({
      title: 'افزودن گروهی پزشکان از فایل اکسل',
      body: `
        ${ui.alertBox('فایل باید یک ستون «نام پزشک» داشته باشد. ستون به‌صورت خودکار تشخیص داده می‌شود.', 'info')}
        <div class="dropzone mt-16" data-zone>
          <input type="file" accept=".xlsx,.xls" data-file>
          <div class="dz-icon">${icon('upload', 22)}</div>
          <strong>فایل اکسل پزشکان را انتخاب کنید</strong>
          <div class="dz-hint">xlsx یا xls</div>
        </div>
        <div data-result class="mt-16"></div>`,
      footer: `<div class="spacer"></div><button class="btn btn-primary" data-run>${icon('upload', 16)} افزودن به فهرست</button>`,
      onMount(root, close) {
        const input = root.querySelector('[data-file]');
        const zone = root.querySelector('[data-zone]');
        const result = root.querySelector('[data-result]');
        zone.addEventListener('click', () => input.click());
        let file = null;
        input.addEventListener('change', () => {
          file = input.files?.[0] || null;
          zone.classList.toggle('has-file', Boolean(file));
          zone.querySelector('strong').textContent = file ? file.name : 'فایل اکسل پزشکان را انتخاب کنید';
        });
        root.querySelector('[data-run]').addEventListener('click', async (event) => {
          if (!file) {
            result.innerHTML = ui.alertBox('ابتدا فایل را انتخاب کنید.', 'danger');
            return;
          }
          const button = event.currentTarget;
          ui.setLoading(button, true, 'در حال پردازش…');
          try {
            const form = new FormData();
            form.append('file', file);
            const data = await api.upload('/api/doctors/import', form);
            result.innerHTML = ui.alertBox(esc(data.message), 'ok') +
              (data.names?.length ? `<div class="mt-10 small muted">${data.names.map((name) => esc(name)).join('، ')}</div>` : '');
            toast(data.message, 'success');
            load(1);
          } catch (error) {
            result.innerHTML = ui.alertBox(esc(error.message), 'danger');
          } finally {
            ui.setLoading(button, false);
          }
        });
      },
    });
    return modal;
  });

  load(1);
}

export default { render };
