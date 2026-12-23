import os
import re
import sys
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.conf import settings
from django.db import connection
from django.test import Client
from django.urls import reverse
from django.contrib.auth.models import User

print("=" * 60)
print("۱. بررسی سلامت دیتابیس و جداول اصلی")
print("=" * 60)
try:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        assert cursor.fetchone()[0] == 1
    print("[OK] اتصال به دیتابیس سالم است (SELECT 1).")
except Exception as e:
    print(f"[FAIL] خطا در اتصال به دیتابیس: {e}")

print("\n" + "=" * 60)
print("۲. تست دسترسی‌ها (RBAC) و امنیت مسیرها (بدون لاگین)")
print("=" * 60)
client = Client()
protected_urls = [
    ("admin_panel", "/accounts/admin-panel/"),
    ("hq_panel", "/accounts/hq-panel/"),
    ("branch_panel", "/accounts/branch-panel/"),
    ("courier_panel", "/accounts/courier-panel/"),
    ("customer_panel", "/accounts/customer-panel/"),
]

for name, url in protected_urls:
    resp = client.get(url)
    if resp.status_code in (302, 403):
        print(f"[OK] {name} ({url}) محافظت‌شده است -> status {resp.status_code}")
    else:
        print(f"[WARN] {name} ({url}) بدون لاگین باز شد! -> status {resp.status_code}")

print("\n" + "=" * 60)
print("۳. اسکن استاتیک امنیت در کدهای پروژه (SQLi / Secrets / Debug)")
print("=" * 60)

# الف) بررسی تنظیمات settings.py
if getattr(settings, "DEBUG", False):
    print("[WARN] DEBUG=True است (در محیط پروداکشن باید False شود).")
else:
    print("[OK] DEBUG=False است.")

secret = getattr(settings, "SECRET_KEY", "")
if "django-insecure" in secret or len(secret) < 25:
    print("[WARN] SECRET_KEY ناامن یا پیش‌فرض است (به .env منتقل شود).")
else:
    print("[OK] SECRET_KEY طول مناسبی دارد.")

# ب) اسکن Raw SQL برای الگوهای خطرناک f-string در کوئری
db_service_path = os.path.join("core", "db_service.py")
if os.path.exists(db_service_path):
    with open(db_service_path, "r", encoding="utf-8") as f:
        code = f.read()
    # بررسی استفاده از f"..." همراه با SELECT/INSERT/UPDATE/DELETE
    risky_fstrings = re.findall(r'f["\'][^"\']*(?:SELECT|INSERT|UPDATE|DELETE)[^"\']*\{', code, re.IGNORECASE)
    if risky_fstrings:
        print(f"[WARN] در core/db_service.py تعداد {len(risky_fstrings)} کوئری با f-string پیدا شد:")
        for r in risky_fstrings:
            print(f"   -> {r[:70]}...")
    else:
        print("[OK] در core/db_service.py الگوی پرخطر SQL Injection با f-string پیدا نشد.")

# ج) بررسی CSRF Middleware
if "django.middleware.csrf.CsrfViewMiddleware" in settings.MIDDLEWARE:
    print("[OK] CsrfViewMiddleware فعال است.")
else:
    print("[FAIL] CsrfViewMiddleware غیرفعال است!")

print("\n" + "=" * 60)
print("۴. تست سریع لایه دیتابیس (core.db_service)")
print("=" * 60)
try:
    from core import db_service
    print(f"[OK] تعداد انبارها: {len(db_service.get_all_warehouses())}")
    print(f"[OK] تعداد کالاها: {len(db_service.get_all_products())}")
    print(f"[OK] تعداد سفارش‌ها: {len(db_service.get_all_orders())}")
    print(f"[OK] بچ‌های نزدیک انقضا (30 روز): {len(db_service.get_expiring_batches(30))}")
except Exception as e:
    print(f"[FAIL] خطا در اجرای توابع db_service: {e}")

print("\nپایان تست آنالیز و امنیت.")


