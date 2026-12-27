# cafe-sys | دليل المشروع

اختر بيئة التنفيذ أولًا، ثم مجلد الميزة داخلها. المستودع يضم ١٠ مساحات عمل و١٧ وحدة أعمال. البنية جاهزة للبناء والفحص، ولم تُنفذ بعد شاشات التطبيق أو خدمات التشغيل.

| القسم | أين تبدأ | أمر البناء من الجذر |
|---|---|---|
| [frontend](frontend/README.md) | [منيو العميل](frontend/menu/README.md) و[إدارة الويب](frontend/admin/README.md) | pnpm build:frontend |
| [backend](backend/README.md) | [API](backend/api/README.md) و[العامل](backend/worker/README.md) و[قواعد الأعمال](backend/core/src/modules) | pnpm build:backend |
| [desktop](desktop/README.md) | [محطة الفرع](desktop/pos/README.md) و[الأجهزة](desktop/devices/README.md) | pnpm build:desktop |
| [shared](shared/README.md) | العقود وخصائص الهوية وإعدادات البناء | pnpm build:shared |

## ابدأ من هنا

1. اقرأ [تعليمات المشروع](AGENTS.md) و[آخر حالة](STATUS.md)، ثم [الخطة](PLAN.md) و[التصميم](DESIGN.md) و[الهندسة](ENGINEERING.md).
2. اختر وحدة من [قائمة التنفيذ](docs/roadmap.md). تجد في مجلدها السيناريو واختبار القبول، وفي كل واجهة روابط إطاراتها.
3. راجع [حدود الطبقات](docs/architecture.md) و[قالب تسليم القسم](docs/feature-template.md).
4. استخدم Node.js 24.21.0 وpnpm 10.15.0. من جذر المشروع نفّذ الأوامر التالية.

```sh
pnpm install --frozen-lockfile --ignore-scripts
pnpm check
```

## مثال — الطاولات

1. يختار المدير نوع الكود في [إدارة الويب](frontend/admin/src/features/floor/README.md).
2. يمسح العميل الكود في [المنيو](frontend/menu/src/features/floor/README.md).
3. يتابع الموظف الإشغال ويقفل الزيارة من [الديسكتوب](desktop/pos/src/features/floor/README.md).
4. يتحقق [الخادم](backend/core/src/modules/floor/README.md) من النطاق والتوافر والإقفال عبر [العقود المشتركة](shared/contracts/src/floor/README.md).

## للمطورين والموديلات

ابحث في [خريطة الشاشات](docs/design/screens.json) بمعرّف Figma. الحقل `path` لمجلد الواجهة و`source` لملف التصميم و`module` لمالك المنطق. [فهرس التسليم](CafeSys-Handoff/index.html) للمعاينة المحلية. النسخ المتكررة لأرقام الطاولات تستخدم نفس الميزة البرمجية. احتفظ بملفات JSON المصدّرة مع المستودع لأن اختبارات التصميم تقرؤها. أرشيفات ZIP وملفات FIG وPDF الكبيرة مستثناة من Git وتبقى محليًا.

راجع [قرار التقسيم](docs/adr/0002-runtime-boundaries.md) قبل إضافة تطبيق جديد.


[الاختبارات](tests/README.md) · [البنية التحتية](infra/README.md) · [أدوات الفحص](tools)
