/* کاتالوگ خدمات و دسته‌بندی هوشمند */
import { api, query } from '../api.js';
import ui, { icon, esc, fa, toast, debounce } from '../ui.js';

const CATEGORIES = [
  { value: 'visit', label: 'ویزیت', tone: 'blue' },
  { value: 'drug', label: 'دارو', tone: 'green' },
  { value: 'paraclinic', label: 'پاراکلینیک', tone: 'violet' },
  { value: 'service', label: 'خدمات', tone: 'amber' },
  { value: 'unknown', label: 'نامشخص', tone: 'gray' },
];

function categoryOptions(selected) {
  return CATEGORIES.map((category) =>
    `<option value="${category.value}" ${category.value === selected ? 'selected' : ''}>${esc(category.label)}</option>`).join('');
}

async function render(root, ctx) {
  const state = { q: '', category: '', page: 1 };
  const canManage = ctx.can('catalog.manage');

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>کاتالوگ خدمات</h1>
        <p>برنامه خدمات را با کلیدواژه دسته‌بندی می‌کند؛ هر خدمتی که اینجا ثبت کنید، با همان دسته در همه مغایرت‌گیری‌ها استفاده می‌شود.</p>
      </div>
      <div class="actions">
        ${canManage ? `<button class="btn" data-bulk>${icon('upload', 16)} افزودن گروهی</button>
        <button class="btn btn-primary" data-add>${icon('plus', 17)} خدمت جدید</button>` : ''}
      </div>
    </div>

    <div class="grid grid-4 mb-16" data-stats>${ui.spinnerBlock()}</div>

    <div class="grid grid-side">
      <div class="card">
        <div class="table-tools">
          <div class="search">${icon('search', 16)}<input class="input" placeholder="جستجوی نام خدمت…" data-q></div>
          <select class="select" data-category style="width:170px">
            <option value="">همه دسته‌ها</option>
            ${CATEGORIES.map((category) => `<option value="${category.value}">${esc(category.label)}</option>`).join('')}
          </select>
          <div class="spacer"></div>
          <span class="small muted" data-total></span>
        </div>
        <div data-list>${ui.spinnerBlock()}</div>
      </div>

      <div class="card">
        <div class="card-head"><div><h3>آزمایش دسته‌بندی</h3><div class="sub">متن خدمت را وارد کنید</div></div></div>
        <div class="card-body">
          <div class="field">
            <label>متن خدمت / نوع نسخه</label>
            <input class="input" data-test-input placeholder="مثلاً: سونوگرافی شکم">
          </div>
          <button class="btn btn-soft btn-block" data-test>${icon('sparkle', 16)} تشخیص دسته</button>
          <div data-test-result class="mt-16"></div>
          <div class="divider"></div>
          <div class="section-title">راهنمای تشخیص خودکار</div>
          <ul class="small muted" style="padding-inline-start:16px;line-height:2">
            <li>کاتالوگ (دقیق یا تقریبی) بالاترین اولویت را دارد.</li>
            <li>سپس کلیدواژه‌های فارسی و انگلیسی بررسی می‌شوند.</li>
            <li>اگر نتیجه نامشخص بود، خدمت را به کاتالوگ اضافه کنید.</li>
          </ul>
        </div>
      </div>
    </div>`;

  const listHost = root.querySelector('[data-list]');
  const statsHost = root.querySelector('[data-stats]');
  const totalLabel = root.querySelector('[data-total]');

  async function load(page = 1) {
    state.page = page;
    listHost.innerHTML = `<div class="page-loading"><span class="spinner dark"></span> در حال بارگذاری…</div>`;
    try {
      const data = await api.get(`/api/catalog${query({
        q: state.q, category: state.category, page, page_size: 30,
      })}`);
      totalLabel.textContent = `${fa(data.total)} خدمت`;
      statsHost.innerHTML = (data.counts || []).map((item) => {
        const category = CATEGORIES.find((entry) => entry.value === item.key) || { tone: 'gray' };
        return `<div class="kpi" style="padding:14px 16px">
          <div class="kpi-top">
            <div class="kpi-icon" style="width:32px;height:32px">${icon('tags', 16)}</div>
            <div class="kpi-label">${esc(item.label)}</div>
          </div>
          <div class="kpi-value" style="font-size:20px;margin-top:6px">${fa(item.count)}</div>
          <div class="kpi-foot"><span class="badge ${category.tone}">${esc(item.label)}</span></div>
        </div>`;
      }).join('');
      renderTable(data);
    } catch (error) {
      listHost.innerHTML = `<div class="card-body">${ui.alertBox(esc(error.message), 'danger')}</div>`;
    }
  }

  function renderTable(data) {
    if (!data.items.length) {
      listHost.innerHTML = ui.emptyState('خدمتی با این مشخصات پیدا نشد.', 'tags');
      return;
    }
    listHost.innerHTML = `
      <div class="table-wrap">
        <table class="data">
          <thead><tr><th>نام خدمت</th><th>دسته</th><th>منبع</th><th>وضعیت</th>
            ${canManage ? '<th class="num">عملیات</th>' : ''}</tr></thead>
          <tbody>
            ${data.items.map((item) => `
              <tr>
                <td class="strong">${esc(item.name)}</td>
                <td>
                  ${canManage ? `<select class="status-select" data-cat-id="${item.id}" style="min-width:120px">
                    ${categoryOptions(item.category)}</select>` : `<span class="badge gray">${esc(item.category_label)}</span>`}
                </td>
                <td><span class="badge ${item.source === 'seed' ? 'gray' : item.source === 'learned' ? 'blue' : 'green'}">
                  ${item.source === 'seed' ? 'پیش‌فرض' : item.source === 'learned' ? 'یادگیری' : 'دستی'}</span></td>
                <td>${item.is_active ? '<span class="badge green">فعال</span>' : '<span class="badge gray">غیرفعال</span>'}</td>
                ${canManage ? `<td><div class="row-actions">
                  <button class="btn btn-sm btn-ghost" data-edit="${item.id}" title="ویرایش">${icon('edit', 15)}</button>
                  <button class="btn btn-sm btn-ghost" data-delete="${item.id}" title="حذف">${icon('trash', 15)}</button>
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

    listHost.querySelectorAll('[data-cat-id]').forEach((select) => {
      select.addEventListener('change', async () => {
        const item = data.items.find((entry) => entry.id === Number(select.dataset.catId));
        try {
          await api.put(`/api/catalog/${item.id}`, { name: item.name, category: select.value, is_active: item.is_active });
          toast('دسته خدمت به‌روزرسانی شد.', 'success');
          load(state.page);
        } catch (error) {
          toast(error.message, 'error');
          load(state.page);
        }
      });
    });

    listHost.querySelectorAll('[data-edit]').forEach((button) => {
      button.addEventListener('click', () => {
        const item = data.items.find((entry) => entry.id === Number(button.dataset.edit));
        openItemModal({ ...item, is_active: item.is_active }, () => load(state.page));
      });
    });

    listHost.querySelectorAll('[data-delete]').forEach((button) => {
      button.addEventListener('click', async () => {
        const item = data.items.find((entry) => entry.id === Number(button.dataset.delete));
        const confirmed = await ui.confirmDialog({
          title: 'حذف خدمت',
          message: `«${item.name}» از کاتالوگ حذف شود؟`,
          confirmText: 'حذف',
          danger: true,
        });
        if (!confirmed) return;
        try {
          await api.del(`/api/catalog/${item.id}`);
          toast('خدمت حذف شد.', 'success');
          load(state.page);
        } catch (error) {
          toast(error.message, 'error');
        }
      });
    });
  }

  function openItemModal(item, onSaved) {
    const isEdit = Boolean(item.id);
    ui.openModal({
      title: isEdit ? 'ویرایش خدمت' : 'افزودن خدمت به کاتالوگ',
      body: `
        <div class="field"><label>نام خدمت</label>
          <input class="input" data-name value="${esc(item.name || '')}" placeholder="مثلاً: سونوگرافی شکم"></div>
        <div class="field"><label>دسته خدمت</label>
          <select class="select" data-category>${categoryOptions(item.category || 'visit')}</select></div>
        <label class="checkbox"><input type="checkbox" data-active ${item.is_active !== false ? 'checked' : ''}>
          <span class="txt"><strong>فعال</strong><span>خدمات غیرفعال در دسته‌بندی استفاده نمی‌شوند.</span></span></label>
        <div data-error></div>`,
      footer: `<div class="spacer"></div><button class="btn" data-cancel>انصراف</button>
        <button class="btn btn-primary" data-save>ذخیره</button>`,
      onMount(root, close) {
        const errorBox = root.querySelector('[data-error]');
        root.querySelector('[data-cancel]').addEventListener('click', close);
        root.querySelector('[data-save]').addEventListener('click', async (event) => {
          const button = event.currentTarget;
          const name = root.querySelector('[data-name]').value.trim();
          const category = root.querySelector('[data-category]').value;
          const isActive = root.querySelector('[data-active]').checked;
          if (!name) {
            errorBox.innerHTML = ui.alertBox('نام خدمت را وارد کنید.', 'danger');
            return;
          }
          ui.setLoading(button, true);
          try {
            const payload = { name, category, is_active: isActive };
            if (isEdit) await api.put(`/api/catalog/${item.id}`, payload);
            else await api.post('/api/catalog', payload);
            toast('کاتالوگ ذخیره شد.', 'success');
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
  }

  root.querySelector('[data-q]').addEventListener('input', debounce((event) => {
    state.q = event.target.value.trim();
    load(1);
  }, 350));
  root.querySelector('[data-category]').addEventListener('change', (event) => {
    state.category = event.target.value;
    load(1);
  });
  root.querySelector('[data-add]')?.addEventListener('click', () => openItemModal({}, () => load(1)));

  root.querySelector('[data-bulk]')?.addEventListener('click', () => {
    ui.openModal({
      title: 'افزودن گروهی خدمات',
      size: 'lg',
      body: `
        ${ui.alertBox('هر خط یک خدمت است. دسته‌ی انتخاب‌شده برای همه‌ی خدمات اعمال می‌شود.', 'info')}
        <div class="field mt-16"><label>خدمات (هر خط یک مورد)</label>
          <textarea class="input" data-lines style="min-height:180px" placeholder="سونوگرافی شکم&#10;نوار قلب&#10;آزمایش قند خون"></textarea></div>
        <div class="field"><label>دسته برای همه</label>
          <select class="select" data-category>${categoryOptions('paraclinic')}</select></div>
        <label class="checkbox"><input type="checkbox" data-overwrite>
          <span class="txt"><strong>دسته موارد تکراری هم به‌روزرسانی شود</strong></span></label>
        <div data-error></div>`,
      footer: `<div class="spacer"></div><button class="btn" data-cancel>انصراف</button>
        <button class="btn btn-primary" data-save>افزودن</button>`,
      onMount(root, close) {
        const errorBox = root.querySelector('[data-error]');
        root.querySelector('[data-cancel]').addEventListener('click', close);
        root.querySelector('[data-save]').addEventListener('click', async (event) => {
          const button = event.currentTarget;
          const lines = root.querySelector('[data-lines]').value.split('\n').map((line) => line.trim()).filter(Boolean);
          if (!lines.length) {
            errorBox.innerHTML = ui.alertBox('حداقل یک خدمت وارد کنید.', 'danger');
            return;
          }
          const category = root.querySelector('[data-category]').value;
          ui.setLoading(button, true);
          try {
            const result = await api.post('/api/catalog/bulk', {
              items: lines.map((name) => ({ name, category, is_active: true })),
              overwrite: root.querySelector('[data-overwrite]').checked,
            });
            toast(result.message, 'success');
            close();
            load(1);
          } catch (error) {
            errorBox.innerHTML = ui.alertBox(esc(error.message), 'danger');
          } finally {
            ui.setLoading(button, false);
          }
        });
      },
    });
  });

  const testInput = root.querySelector('[data-test-input]');
  const testResult = root.querySelector('[data-test-result]');
  const runTest = async () => {
    const text = testInput.value.trim();
    if (!text) {
      testResult.innerHTML = '';
      return;
    }
    try {
      const result = await api.post('/api/catalog/classify', { text });
      const tone = { visit: 'blue', drug: 'green', paraclinic: 'violet', service: 'amber', unknown: 'gray' }[result.category] || 'gray';
      testResult.innerHTML = `
        <div class="alert ${result.category === 'unknown' ? 'warn' : 'ok'}">
          ${icon(result.category === 'unknown' ? 'alert' : 'checkCircle', 18)}
          <div>
            دسته: <b>${esc(result.label)}</b><br>
            <span class="tiny">اطمینان: ${fa(Math.round(result.confidence * 100))}٪ ·
            روش: ${result.reason === 'catalog' ? 'کاتالوگ' : result.reason === 'catalog_fuzzy' ? 'تطبیق تقریبی کاتالوگ' : result.reason === 'keyword' ? 'کلیدواژه' : 'بدون قاعده'} ·
            ${result.in_catalog ? 'در کاتالوگ موجود' : 'در کاتالوگ نیست'}</span>
          </div>
        </div>`;
    } catch (error) {
      testResult.innerHTML = ui.alertBox(esc(error.message), 'danger');
    }
  };
  testInput.addEventListener('input', debounce(runTest, 400));
  root.querySelector('[data-test]').addEventListener('click', runTest);

  load(1);
}

export default { render };
