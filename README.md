# سیستم مدیریت انبار هوشمند (Smart Warehouse Management System)

یک رابط وب ماژولار مبتنی بر **Django** و **SQL Server (`SmartWarehouseDB`)** برای مدیریت موجودی، کنترل انقضا، پردازش سفارش‌ها با الگوریتم **FEFO**، بررسی **SLA** و حسابرسی (Audit).

## معماری پروژه (Modular Monolith)
پروژه از الگوی ماژولار با تفکیک مسئولیت‌ها استفاده می‌کند:
- **`core/db_service.py`**: لایه مرکزی ارتباط مستقیم با دیتابیس (اجرای Stored Procedureها، UDFها و Viewهای SQL Server).
- **`apps/dashboard`**: داشبورد مدیریتی با کارت‌های آماری (KPI)، نمودارهای `Chart.js` و خروجی JSON.
- **`apps/inventory`**: مدیریت موجودی، هشدار انقضای بچ‌ها (`fn_GetExpiringBatches`) و انتقال بین‌انباری (`sp_TransferStockBetweenWarehouses`) به همراه مدل‌های `managed=False` در پنل ادمین (فقط‌خواندنی).
- **`apps/orders`**: مدیریت سفارش‌ها و اجرای رویه‌های عملیاتی:
  - `sp_ReserveOrderStock_FEFO` (رزرو هوشمند)
  - `sp_DeliverOrder_CheckSLA` (ثبت تحویل و بررسی جریمه تاخیر)
  - `sp_CancelOrder_ReleaseStock` (لغو سفارش و آزادسازی موجودی)
- **`apps/audit`**: نمایش فقط‌خواندنی (Read-Only) از جداول `StockMovements`، `SLABreachLogs` و `RestockAlerts`.

## فناوری‌ها
- Python / Django 6.1.4
- SQL Server (`mssql-django`, `pyodbc`, `ODBC Driver 17`)
- Bootstrap 5 RTL + فونت Vazirmatn + Chart.js

## آدرس‌های اصلی سیستم
| بخش | آدرس وب (HTML) | آدرس API (JSON) |
|---|---|---|
| داشبورد مدیریت | `/` | `/api/summary/` |
| موجودی و انقضا | `/inventory/batches/` | `/inventory/api/batches/?days=30` |
| انتقال بین‌انباری | `/inventory/transfer/` | - |
| سفارش‌ها و FEFO | `/orders/` | `/orders/api/list/` |
| لاگ‌ها و هشدارها | `/audit/` | `/audit/api/logs/` |
| پنل ادمین جنگو | `/admin/` | - |

## راه‌اندازی
```powershell
.venv\Scripts\activate
python manage.py migrate
python manage.py runserver
