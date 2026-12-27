# ترتيب التنفيذ حسب المجال

بدأت المرحلة الأولى بمسار قراءة الفرع في Django. راجع STATUS.md لمعرفة المنجز وحدوده. رتّبتها بحسب الخطة، وتُراجع المتطلبات مع صاحب المشروع قبل اعتماد سياسة جديدة. اقرأ [بطاقة تنفيذ القسم](feature-template.md) عند البدء.

**أول مسار مقترح** — إنشاء منشأتين وفرعين ببيانات تجريبية، ثم إثبات صلاحيات موظف داخل فرعه ورفض الفرع الآخر وتسجيل الحدث. بالتوازي مع ذلك تُراجع مخاطر الطباعة والصوت وإعادة الاتصال على الأجهزة.

## 1 — الأساس وتجارب الأجهزة

| الوحدة | الواجهات | اختبار القبول |
|---|---|---|
| [المنشآت والفروع](../backend/core/src/modules/tenancy/README.md) | [إدارة الويب](../frontend/admin/src/features/tenancy/README.md) | عزل فروع منشأتين حتى عند تشابه الأسماء |
| [الحسابات والصلاحيات](../backend/core/src/modules/identity/README.md) | [منيو العميل](../frontend/menu/src/features/identity/README.md) · [إدارة الويب](../frontend/admin/src/features/identity/README.md) | منع عضوية ملغاة وجلسة من منشأة أخرى وإخفاء الهاتف والرموز |
| [سجل التدقيق](../backend/core/src/modules/audit/README.md) | [إدارة الويب](../frontend/admin/src/features/audit/README.md) | منع ظهور أسرار أو ملاحظات أو هاتف في السجل |
| [الطباعة والأجهزة](../backend/core/src/modules/printing/README.md) | [إدارة الويب](../frontend/admin/src/features/printing/README.md) · [ديسكتوب الفرع](../desktop/pos/src/features/printing/README.md) | مراجعة العربية على ٥٨ و٨٠ مم دون أثر مالي جديد |

## 2 — إعداد الفرع ونشر المنيو والكود

| الوحدة | الواجهات | اختبار القبول |
|---|---|---|
| [المنيو والتخصيص](../backend/core/src/modules/catalog/README.md) | [منيو العميل](../frontend/menu/src/features/catalog/README.md) · [إدارة الويب](../frontend/admin/src/features/catalog/README.md) | اختلاف التوفر بين فرعين وسلامة عرض المنتج في اتصال ضعيف |
| [صور المنتجات](../backend/core/src/modules/media/README.md) | [إدارة الويب](../frontend/admin/src/features/media/README.md) | عدم قص المنتج أو كشف أصل الرفع الخاص في أي معاينة عامة |
| [الطاولات والزيارات](../backend/core/src/modules/floor/README.md) | [منيو العميل](../frontend/menu/src/features/floor/README.md) · [إدارة الويب](../frontend/admin/src/features/floor/README.md) · [ديسكتوب الفرع](../desktop/pos/src/features/floor/README.md) | الكود الخاص ثابت والعام يعرض المتاح فقط. تعارض أول طلبين لا يفتح زيارتين. الإتاحة بعد الإقفال الناجح فقط |
| [التسعير](../backend/core/src/modules/pricing/README.md) | [منيو العميل](../frontend/menu/src/features/pricing/README.md) | حساب دقيق بوحدات صغرى واختبار التغيير قبل تأكيد البيع |

## 3 — الطلب والتجهيز والخدمة

| الوحدة | الواجهات | اختبار القبول |
|---|---|---|
| [السلة والطلبات](../backend/core/src/modules/orders/README.md) | [منيو العميل](../frontend/menu/src/features/orders/README.md) · [ديسكتوب الفرع](../desktop/pos/src/features/orders/README.md) | لا تكرار بعد قطع الاتصال ولا كشف طلبات زائر آخر بنفس الطاولة |
| [محطات التحضير](../backend/core/src/modules/preparation/README.md) | [ديسكتوب الفرع](../desktop/pos/src/features/preparation/README.md) | إظهار الملاحظة الصحيحة لكل نسخة وعدم تكرار التذكرة |
| [خدمة الصالة](../backend/core/src/modules/service/README.md) | [منيو العميل](../frontend/menu/src/features/service/README.md) · [إدارة الويب](../frontend/admin/src/features/service/README.md) | منع الطلب بعد انتهاء الزيارة ومنع تكرار النداء |
| [الإشعارات](../backend/core/src/modules/notifications/README.md) | عامل خلفي | إعادة المحاولة دون تكرار الرسالة أو تسجيل بيانات شخصية |

## 4 — التسوية والتقارير

| الوحدة | الواجهات | اختبار القبول |
|---|---|---|
| [الحسابات والتحصيل](../backend/core/src/modules/billing/README.md) | [ديسكتوب الفرع](../desktop/pos/src/features/billing/README.md) | التصحيح بحركة عكسية وعدم تكرار التحصيل أو تحرير الطاولة بمجرد الدفع |
| [الورديات والخزنة](../backend/core/src/modules/shifts/README.md) | [ديسكتوب الفرع](../desktop/pos/src/features/shifts/README.md) | رفض حركة بعد الإقفال ومطابقة العجز والزيادة |
| [التقارير](../backend/core/src/modules/reporting/README.md) | [إدارة الويب](../frontend/admin/src/features/reporting/README.md) | مطابقة الفترة بتوقيت الفرع دون جمع البيع والتحصيل مرتين |
| [الولاء](../backend/core/src/modules/loyalty/README.md) | [منيو العميل](../frontend/menu/src/features/loyalty/README.md) · [إدارة الويب](../frontend/admin/src/features/loyalty/README.md) | لا قيد مكرر واختبار أثر الاسترداد |

## 5 — التجربة المحدودة

مراجعة فعلية لفرع واحد تشمل مطابقة التشغيل والاستعادة والتدريب وفق [الخطة](../PLAN.md).

## 6 — تشغيل المنصة والتوسع

| الوحدة | الواجهات | اختبار القبول |
|---|---|---|
| [إدارة المنصة](../backend/core/src/modules/platform/README.md) | [إدارة الويب](../frontend/admin/src/features/platform/README.md) | لا وصول تلقائي لبيانات العملاء. ينتهي الوصول المحدد بانتهاء الموافقة |
