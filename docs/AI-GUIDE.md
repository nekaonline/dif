# راهنمای پروژه برای دستیار هوش مصنوعی

این سند برای هر دستیار هوش مصنوعی (یا توسعه‌دهنده‌ی جدید) نوشته شده که می‌خواهد روی این پروژه کار کند. هدف: درک سریع معماری، قواعد تغییرناپذیر، الگوریتم‌ها، محل تست‌ها و دام‌های شناخته‌شده، بدون خواندن کل کد.

---

## ۱. محصول در یک نگاه

سامانه‌ای **آفلاین و تک‌دستوری** برای بیمارستان که:

1. دو فایل اکسل می‌گیرد: HIS (پزشک، نام بیمار، کد ملی، تاریخ، نوع خدمت، مبلغ تعرفه، سهم بیمار، سهم سازمان) و بیمه (پزشک اختیاری، نام بیمار، کد ملی، تاریخ شمسی، نوع خدمت، کد رهگیری).
2. برای «یک پزشک در یک ماه شمسی» خروجی می‌سازد: HIS بدون بیمه، بیمه بدون HIS، مطابق، تکراری، خدمات جداگانه و حسابرسی مالی.
3. داشبورد، سیزده گزارش تحلیلی (شامل سه گزارش مالی)، مدیریت پزشکان/کاتالوگ/کاربران، پشتیبان‌گیری و بازگردانی دارد.

- بک‌اند: FastAPI + SQLAlchemy + SQLite + openpyxl/xlrd
- فرانت‌اند: SPA خالص (ES Modules، بدون build step) + Chart.js و فونت وزیرمتن که به‌صورت لوکال در `static/` قرار دارند
- همه متن‌های UI فارسی و RTL؛ همه تاریخ‌های نمایشی شمسی

## ۲. قواعد تغییرناپذیر (نباید نقض شوند)

| قاعده | جزئیات |
|---|---|
| بدون اینترنت | هیچ CDN، فونت آنلاین، npm یا fetch خارجی. همه دارایی‌ها در `static/` |
| بدون build step | جاوااسکریپت با `<script type="module">` مستقیم اجرا می‌شود؛ نام فایل‌ها و مسیر import را تغییر ندهید مگر همه importها را به‌روز کنید |
| RTL و فارسی | هر متن جدید UI فارسی؛ اعداد با `fa()`؛ تاریخ با توابع `jalali.py` |
| داده‌ی اجرایی در `data/` | دیتابیس `dif.db`، آپلودها، پشتیبان‌ها، لاگ‌ها؛ این پوشه در `.gitignore` است |
| کلید مقایسه | `(patient_key, date, category)`؛ `patient_key` = کد ملی معتبر، وگرنه نام نرمال‌شده |
| قاعده بسته ویزیت | ویزیت/دارو/پاراکلینیک: حداکثر `max_per_category_per_day` (پیش‌فرض ۱) در روز؛ مازاد «تکراری» |
| خدمات | دسته `service` از قاعده بالا مستثناست؛ با `exclude_services=true` وارد مغایرت ویزیت نمی‌شود و در شیت/تب جدا گزارش می‌شود |
| تنظیمات هر پرونده | `Run.options` در زمان اجرا ذخیره می‌شود؛ تغییر تنظیمات، پرونده‌های قبلی را عوض نمی‌کند |
| سازگاری اکسل | خروجی‌ها باید با openpyxl قابل بازخوانی باشند و سربرگ RTL داشته باشند |

## ۳. جریان بک‌اند

```
POST /api/recon/preview
  → save_upload (data/tmp)
  → read_excel_rows (انتخاب شیت)
  → detect_columns (ردیف عنوان + نقشه ستون + ترتیب تاریخ)
  → parse_records (نرمال‌سازی، تاریخ، دسته‌بندی، فیلتر پزشک/ماه)
  → reconcile (تطبیق و تکراری)
  → پاسخ پیش‌نمایش + temp_id

POST /api/recon/execute {temp_id, options}
  → همان تحلیل (یا کش نتیجه در temp)
  → persist_run: Run + Discrepancy + RunRecord + RunRecordHIS/Insurance
  → انتقال فایل‌ها از tmp به data/uploads
  → پاسخ {run, summary, warnings}
```

فایل‌های موقت در `data/tmp/` توسط زمان‌بند پس‌زمینه (`main.py`) پاک می‌شوند؛ `410` روی `temp_id` قدیمی رفتار درست است.

## ۴. نقشه ماژول‌ها

| ماژول | مسئولیت |
|---|---|
| `app/jalali.py` | تبدیل شمسی/میلادی، تجزیه تاریخ (اعداد فارسی، اسلش/خط تیره، سریال اکسل، «۲۵ اسفند»)، تشخیص ترتیب روز/ماه |
| `app/normalize.py` | یکسان‌سازی حروف عربی/فارسی، اعداد فارسی، حذف فاصله‌های اضافی، کد ملی ۱۰ رقمی با بازسازی صفر، `name_key` (حذف عنوان دکتر و فاصله‌ها) |
| `app/classifier.py` | کلاسیفایر سه‌سطحی: کاتالوگ دقیق → کاتالوگ فازی → کلیدواژه. کش داخلی و کش سراسری شباهت |
| `app/columns.py` | تشخیص ردیف عنوان، نقشه ستون‌ها با امتیاز محتوا+عنوان، تشخیص فایل بدون عنوان، `preview_rows`، `ParseError` |
| `app/excel_reader.py` | انتخاب شیت داده، خواندن xlsx (openpyxl) و xls (xlrd)، نرمال‌سازی سلول‌ها |
| `app/parsers.py` | تبدیل ردیف به `ParsedRecord`، فیلتر بازه/پزشک، آمار و هشدارها |
| `app/reconcile.py` | تطبیق روزبه‌روز، تکراری‌ها، خدمات، آمار و ماتریس دسته‌ها |
| `app/recon_service.py` | `analyze_files` (با `split_doctors`)، `persist_run` (با `doctor_name_override`)، ذخیره آپلود، `MONTH_NAMES` |
| `app/doctor_split.py` | `plan_split`: گروه‌بندی ردیف‌های HIS بر اساس پزشک، تطبیق با `Doctor.alias_set()`، تخصیص بیمه بر اساس نام پزشک یا بیمار/روز/دسته، ساخت پزشک ناشناخته در اجرا |
| `app/learning.py` | `collect_service_candidates` / `apply_service_candidates`: یادگیری خدمات جدید با جلوگیری از تکرار کلید نرمال‌شده |
| `app/analytics.py` | `dashboard_data` و سیزده گزارش (شامل `financial_loss`, `financial_monthly`, `financial_details`)؛ `reports_catalog()` |
| `app/xlsx_writer.py` | خروجی کامل و تک‌شیتی مغایرت (`write_recon_workbook` / `write_part_workbook`)، شیت و فایل `financial`، خروجی گزارش‌ها |
| `app/backups.py` | ساخت ZIP، بازگردانی، پشتیبان خودکار، پاک‌سازی قدیمی‌ها |
| `app/security.py` | PBKDF2-SHA256، توکن نشست، فهرست دسترسی‌ها و نقش‌ها |
| `app/db.py` | engine با WAL، `init_db`، تنظیمات پیش‌فرض، بذر دمو |
| `app/demo.py` | ساخت ۷ پرونده نمونه با فایل اکسل واقعی در اولین اجرا |
| `app/routers/*` | لایه API؛ هر روتر با `require("permission")` محافظت می‌شود |
| `static/js/app.js` | مسیرها، پوسته، نشست، تم، مودال تغییر رمز |
| `static/js/api.js` | `api.get/post/put/patch/del/upload/raw/download` |
| `static/js/ui.js` | توست، مودال، جدول، صفحه‌بندی، نشان‌ها |
| `static/js/charts.js` | پیکربندی Chart.js راست‌به‌چپ + پلاگین برچسب مقدار |
| `static/js/views/*` | یک فایل برای هر صفحه؛ همه `export default { render(root, ctx) }` |

### API — خلاصه

```
POST /api/auth/login | logout، GET /api/auth/me، POST change-password، PUT profile
GET/POST/PUT/DELETE /api/users (+ /{id}/reset-password)
GET/POST/PUT/DELETE /api/doctors (+ /import)
GET/POST/PUT/DELETE /api/catalog (+ /bulk، /classify، /categories)
GET/PUT /api/settings (+ DELETE /demo-data)
POST /api/recon/preview | execute
GET /api/runs (+ /facets)، /{id}، /{id}/discrepancies، /{id}/records، /{id}/export[?part=...]، /{id}/files/{his|insurance}
PATCH /api/discrepancies/{id}، POST /api/discrepancies/bulk-status
GET /api/reports، /{key}، /{key}/export
GET /api/dashboard?year=
GET/POST/DELETE /api/backups (+ /settings، /{id}/download، /{id}/restore، /restore-upload)
GET /api/audit
GET /api/meta (عمومی)
```

## ۵. مدل داده

| جدول | نکات کلیدی |
|---|---|
| `users` | `password_hash`, `role`, `permissions` (JSON رشته)، `is_active`, `failed_attempts`, `locked_until`, `must_change_password` |
| `doctors` | `full_name`, `aliases`, `is_active`, `run_count`؛ پزشک استفاده‌شده غیرفعال می‌شود |
| `catalog_items` | `name`, `normalized`, `category`, `is_active` |
| `runs` | یک ردیف = یک پزشک + یک ماه؛ `year`, `month`, `stats` (JSON), `options` (JSON), `his_mapping`, `insurance_mapping`, `warnings` |
| `discrepancies` | هر ردیف خروجی؛ `type` در `his_only|insurance_only|matched|duplicate|service_only|insurance_service_only`، `category`, `status` (`open|reviewed|resolved`), `his_*` و `insurance_*` |
| `run_records` | همه ردیف‌های خام هر سمت در پرونده (`source=his|insurance`)، برای تب «رکوردهای خام» |
| `settings` | یک ردیف JSON با کلید `app` |
| `backups` | `kind` (`manual|auto`), `filename`, `size`, `note`, `counts` |
| `audit_logs` | کاربر، عملیات، موجودیت، جزئیات، IP، زمان |

## ۶. الگوریتم‌های کلیدی

### تشخیص ستون (`columns.detect_columns`)
- تا ۱۵ ردیف اول به‌عنوان کاندید عنوان بررسی می‌شوند.
- امتیاز هر سلول = ترکیب امتیاز عنوان (مترادف‌ها، فازی) و امتیاز محتوا (تاریخ، کد ملی، نام، خدمت، نام پزشک).
- اگر ردیف برنده، خودش داده باشد (۳ فیلد قوی یا تاریخ+کد ملی)، فایل «بدون عنوان» در نظر گرفته می‌شود (`header_row=None`).
- **مهم:** ردیف خالی از `rows` حذف نمی‌شود تا ایندکس `header_row` با فایل اصلی یکی بماند؛ پارسر از همان ایندکس + ۱ شروع می‌کند.

### تاریخ (`jalali.parse_jalali_date`)
- ورودی‌های پشتیبانی‌شده: `1404/09/15`، `15/09` (+`default_year`)، `14040915`، سریال اکسل، `datetime`، «۲۵ اسفند».
- برای تاریخ دو بخشی، `two_part_order` از `detect_two_part_order` می‌آید؛ اگر مبهم باشد «روز/ماه» انتخاب می‌شود.
- تاریخ‌های نامعتبر (مثل `31/12`) رد و شمارش می‌شوند؛ در هشدارها می‌آیند.

### کلاسیفایر (`classifier.ServiceClassifier`)
- کش `self._cache` بر اساس متن نرمال‌شده؛ `_similarity` سراسری با `lru_cache` (بدون این کش، تحلیل یک فایل چند ثانیه طول می‌کشد).
- ترتیب: کاتالوگ دقیق → فازی (`threshold=0.9`) → کلیدواژه وزنی → `unknown`.
- `key.isdigit()` سریعاً `unknown` می‌شود.

### مغایرت‌گیری (`reconcile.reconcile`)
- گروه‌بندی بر اساس `(patient_key, date, category)`.
- برای هر گروه، رکوردهای مجاز (`max_per_category_per_day`) نگه داشته و مازاد «تکراری» می‌شود؛ برای `service` محدودیت بی‌نهایت است.
- روزهای مشترک: ابتدا تطبیق دقیق دسته‌به‌دسته، سپس (در حالت `lenient`) جبران با دسته `unknown`، سپس باقی‌مانده‌ها `his_only`/`insurance_only`.
- خدمات (اگر جدا شده باشند) همه در `service_only` می‌آیند.
- آمار: `matched`, `his_only`, `insurance_only`, `duplicate`, `service_only`, `mismatch_total`, `match_rate = matched/(matched+his_only+insurance_only)`، `categories`، `duplicate_by_side`.

### تفکیک چند پزشک (`doctor_split.plan_split`)
- ردیف‌های HIS با `name_key(doctor_name)` گروه می‌شوند (نام نمایشی بدون «دکتر» ذخیره می‌شود).
- تطبیق گروه با پزشک: ابتدا تطابق دقیق با `full_name`/`aliases`، سپس تطبیق زیررشته‌ای با حداقل ۵ کاراکتر.
- تطبیق ناموفق = پزشک جدید؛ هنگام اجرا اگر `auto_create_doctors` روشن باشد پزشک با نام فایل و `aliases=raw_name` ساخته می‌شود.
- بیمه با کلید `(patient_key, date, category)` به گروه تخصیص می‌یابد؛ اگر پیدا نشد با `(patient_key, date)`. بیش از یک کاندید = مبهم.
- ردیف‌های بی‌پزشک/مبهم در پروندهٔ «بیمه بدون پزشک» (`doctor=None`, `doctor_name_override`) ذخیره می‌شوند.
- هر گروه با `dataclasses.replace` روی `ParsedFile` و `reconcile` مستقل محاسبه می‌شود؛ فایل‌های خام برای هر پرونده کپی می‌شوند.

### مالی (`parsers`, `reconcile`, `xlsx_writer`, `analytics`)
- ستون‌های HIS: `tariff_amount`, `patient_share`, `organization_share`؛ ستون بیمه: `tracking_code` (همه اختیاری).
- `ParsedRecord` مبالغ را به‌صورت float نگه می‌دارد؛ `to_number` اعداد فارسی/جداکننده‌دار را تبدیل می‌کند.
- `_row_base` مبالغ هر ردیف مغایرت را می‌آورد؛ `_pair_row` برای ردیف مطابق از HIS و کد رهگیری را از بیمه می‌گیرد.
- تعریف: `lost_organization_share = his_only + duplicate(HIS) + service_only` (سهم سازمان). `matched_organization_share` مبلغ بازیافت‌شده است.
- مبالغ در `run.stats.financial` و همچنین کلیدهای `lost_amount`, `his_amount_total`, `paid_amount`, `recovery_rate` ذخیره می‌شوند تا گزارش‌ها و داشبورد بدون بازخوانی ردیف‌ها جمع بزنند.
- فایل بیمه در قالب فعلی مبلغ ندارد؛ برای ردیف `insurance_only` سهم سازمان صفر است.

### یادگیری خدمات (`learning.py`)
- فقط خدماتی که `classifier.classify` برایشان دستهٔ غیر `UNKNOWN` و دلیل غیر `catalog_fuzzy` می‌دهد کاندید می‌شوند.
- پیش‌نمایش فقط کاندیدها را نشان می‌دهد و **نباید** بنویسد؛ `_learn_services(..., apply=False)`.
- اجرا با `apply_service_candidates` و `source="auto"` اضافه می‌کند؛ یگانگی با `catalog_items.normalized`.
- متن‌های کاملاً ناشناخته در UI با انتخاب دسته و دکمهٔ «+» به کاتالوگ اضافه می‌شوند.

## ۷. افزودن قابلیت

### گزارش جدید
1. در `analytics.py` تابع `report_<key>(session, year, month, doctor_id)` بنویسید که `{"key","title","description","columns","rows","chart","series",...}` برگرداند.
2. در `REPORT_META` (کلید، عنوان، توضیح، گروه، آیکون) و `REPORT_BUILDERS` ثبت کنید.
3. در `static/js/views/reports.js` اگر نوع نمودار جدید است، به `drawChartIn` اضافه کنید؛ آیکون را در `REPORT_ICONS` بگذارید.
4. تست: `GET /api/reports/<key>` و `.../export` باید ۲۰۰ بدهند و خروجی با openpyxl باز شود.

### دسترسی جدید
1. در `security.PERMISSIONS` اضافه کنید و به `DEFAULT_ROLE_PERMISSIONS` بدهید.
2. در روتر مربوطه `Depends(require("permission"))`.
3. در `static/js/app.js` مسیر/منو و در `views/profile.js` برچسب فارسی اضافه کنید.

### فیلد جدید در خروجی
`models.Discrepancy` + `serializers.discrepancy_dict` + `xlsx_writer` + ستون‌های UI (`run-detail.js`) + مهاجرت سبک (SQLite `ALTER TABLE` در `init_db` اگر لازم بود).

## ۸. تست و اعتبارسنجی

```bash
python -m pytest tests -q          # ۱۲ تست هسته و API
python -m compileall -q app        # بررسی سینتکس
node --check static/js/app.js      # (اختیاری) سینتکس ماژول‌ها
```

`tests/conftest.py` قبل از import برنامه، `DIF_DATA_DIR` را به پوشه موقت و `DIF_SEED_DEMO=0` تنظیم می‌کند؛ تست‌ها به داده واقعی دست نمی‌زنند.

تست‌های API شامل: ورود/خروج، دسترسی‌ها، پیش‌نمایش با نقشه دستی، تفکیک چند پزشکی، ستون‌های مالی، اجرا، خروجی اکسل (شامل `financial`)، سیزده گزارش + خروجی، پشتیبان + بازگردانی، و بررسی معتبر بودن نشست پس از بازگردانی.

برای آزمون رابط کاربری بدون مرورگر، می‌توان با `jsdom` (نصب از npm) پوسته SPA را اجرا کرد: `Chart` را استاب کنید، `fetch` را به سرور واقعی وصل و کوکی‌ها را دستی مدیریت کنید. مسیرهای `#/dashboard`, `#/runs/:id` (همه تب‌ها), سیزده گزارش، `#/settings` (بخش تم‌ها), `#/recon/new` تا گام ۲ و `#/profile` باید بدون خطای کنسول رندر شوند.

## ۹. دام‌های شناخته‌شده

| دام | توضیح/راه‌حل |
|---|---|
| صفر ابتدای کد ملی | اکسل آن را حذف می‌کند؛ `normalize_national_code` بازسازی می‌کند. هرگز کد ملی را int ذخیره نکنید |
| ردیف‌های خالی و ایندکس عنوان | فیلتر کردن `rows` باعث جابه‌جایی ایندکس `header_row` و حذف ردیف‌های اشتباه می‌شود |
| «ویزیت» در عنوان «تاریخ ویزیت» | تطبیق زیررشته‌ای در `_header_score` باید نسبت طول را کنترل کند |
| تاریخ دو بخشی در ماه ثابت | با `month=9` و روزهای ۱..۳۰، ترتیب قابل تشخیص نیست؛ پیش‌فرض روز/ماه و امکان تنظیم دستی |
| کش کلاسیفایر | اگر `add()` کاتالوگ را تغییر دهد، `_cache` پاک می‌شود؛ فراموش نکنید |
| SQLite و DETACH | در WAL، `DETACH` پیش از COMMIT خطای «database is locked» می‌دهد؛ در `backups._restore_tables` از commit + close استفاده می‌شود |
| بازگردانی و engine | پس از بازگردانی باید `engine.dispose()` شود و نشست جدید ساخته شود |
| Chart.js | در هر تغییر مسیر `destroyAllCharts()` لازم است؛ وگرنه canvasهای قدیمی نشت می‌کنند |
| hashchange دوبار | روتر با `scheduleRoute` دیبانس شده است تا رندر هم‌زمان و درخواست تکراری رخ ندهد |
| آیتم‌های گرید `.shell` | `.sidebar-backdrop` باید در دسکتاپ `display:none` باشد؛ وگرنه سومین آیتم گرید می‌شود و `.main` به ردیف دوم می‌رود |
| جداکننده هزارگان سال | `Intl.NumberFormat('fa-IR')` سال ۱۴۰۴ را «۱٬۴۰۴» نشان می‌دهد؛ برای سال از `faYear()` (با `useGrouping:false`) استفاده کنید |
| localStorage | در iframeهای سندباکس ممکن است throw کند؛ همه‌جا در try/catch |
| fetch نسبی | `api.js` مسیر نسبی می‌فرستد؛ در تست‌های Node باید به مبدأ سرور تبدیل شود |
| تاریخ در `Run` | `Run` هم `period` رشته‌ای دارد و هم `year/month`؛ گزارش‌ها به `year/month` تکیه می‌کنند |
| داده نمونه | با `DIF_SEED_DEMO=0` یا `python run.py --no-demo` غیرفعال می‌شود؛ حذف از UI هم ممکن است |
| یادگیری در پیش‌نمایش | `apply_service_candidates` در پیش‌نمایش commit نمی‌شود ولی flush می‌کند؛ برای پیش‌نمایش همیشه `apply=False` بدهید تا نوشتن رخ ندهد |
| ساخت پزشک در اجرای تفکیک | `persist_run` هر پرونده را commit می‌کند؛ Batch تفکیک اتمیک نیست. پیش از `persist_run` همهٔ خطاهای ممکن را بررسی کنید |
| نام پزشک تکراری | پزشک ساخته‌شده باید `aliases=raw_name` بگیرد تا اجرای بعدی همان گروه را دقیق تطبیق دهد |
| حق بیمه بدون پزشک | ردیف‌های تخصیص‌نیافته نباید حذف شوند؛ پروندهٔ «بیمه بدون پزشک» با `doctor_id=NULL` ساخته می‌شود و در فیلتر پزشکان نمی‌آید |
| مهاجرت ستون‌های مالی | `create_all` ستون جدید را به جدول موجود اضافه نمی‌کند؛ `db.migrate_schema()` با `PRAGMA table_info` و `ALTER TABLE` در `init_db` اجرا می‌شود. هر ستون جدید را در `MIGRATION_COLUMNS` هم اضافه کنید |
| ستون‌های مبلغ در تشخیص خودکار | بدون عنوان، سه ستون مبلغ از هم قابل تفکیک نیستند؛ امتیاز محتوای آن‌ها پایین است و باید عنوان («مبلغ تعرفه»، «سهم بیمار»، «سهم سازمان») وجود داشته باشد |
| تخصیص بیمه با نام پزشک | اگر فایل بیمه ستون نام پزشک داشته باشد، اول با نام پزشک تخصیص می‌یابد؛ در نبود آن بیمار/روز/دسته ملاک است. تغییر این ترتیب باعث جابه‌جایی پرونده‌ها می‌شود |
| مبلغ در ردیف تکراری | ردیف تکراری HIS هم سهم سازمان دارد و در زیان مالی محاسبه می‌شود؛ آن را از `financial` حذف نکنید |

## ۱۰. عملکرد

- کش کلاسیفایر + کش شباهت: بذر دمو از ~۱۷ ثانیه به ~۴.۶ ثانیه رسید.
- `detect_columns` گران‌ترین بخش هر فایل است؛ از فراخوانی مکرر آن برای یک فایل خودداری کنید (پیش‌نمایش از `temp_id` استفاده می‌کند).
- صفحه‌بندی همه لیست‌ها سمت سرور است (`page_size` محدود).
- خروجی‌ها با `openpyxl` در حافظه ساخته و به‌صورت `StreamingResponse` برگردانده می‌شوند.

## ۱۱. چک‌لیست تغییر ایمن

1. `python -m pytest tests -q` سبز باشد.
2. `python -m compileall -q app` بدون خطا.
3. مسیرهای API جدید با `require(...)` محافظت شده باشند و در `audit` ثبت شوند.
4. متن‌های UI فارسی و اعداد با `fa()`.
5. خروجی اکسل جدید با openpyxl باز و سربرگ‌هایش بررسی شود.
6. اگر مدل تغییر کرد، `init_db` روی دیتابیس موجود هم بدون خطا اجرا شود.
7. هیچ فایل بزرگی (دیتابیس، نمونه، پشتیبان) به Git اضافه نشود.
