import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.test import Client
from django.contrib.auth.models import User, Group

print("=" * 60)
print("۱. تست دسترسی متقابل نقش‌ها (RBAC Cross-Role Test)")
print("=" * 60)

# نقش‌ها و پنل‌های مجاز هرکدام
role_matrix = [
    ("HQManager", "/accounts/hq-panel/", ["/accounts/admin-panel/", "/accounts/branch/", "/accounts/courier/"]),
    ("BranchManager", "/accounts/branch/", ["/accounts/admin-panel/", "/accounts/hq-panel/", "/accounts/courier/"]),
    ("Courier", "/accounts/courier/", ["/accounts/admin-panel/", "/accounts/hq-panel/", "/accounts/branch/"]),
    ("RetailCustomer", "/accounts/customer-panel/", ["/accounts/admin-panel/", "/accounts/hq-panel/", "/accounts/branch/", "/accounts/courier/"]),
]

for role_name, allowed_url, forbidden_urls in role_matrix:
    user = User.objects.filter(groups__name=role_name, is_superuser=False).first()
    if not user:
        print(f"[SKIP] کاربری با نقش {role_name} پیدا نشد.")
        continue

    c = Client()
    c.force_login(user)

    # تست پنل مجاز
    ok_resp = c.get(allowed_url)
    if ok_resp.status_code == 200:
        print(f"[OK] {role_name} ({user.username}) به پنل خودش {allowed_url} دسترسی دارد -> 200")
    else:
        print(f"[WARN] {role_name} ({user.username}) نتوانست پنل خودش {allowed_url} را باز کند -> {ok_resp.status_code}")

    # تست پنل‌های غیرمجاز
    for bad_url in forbidden_urls:
        bad_resp = c.get(bad_url)
        if bad_resp.status_code in (302, 403):
            print(f"   [OK] دسترسی {role_name} به {bad_url} مسدود است -> {bad_resp.status_code}")
        else:
            print(f"   [FAIL] حفره امنیتی! {role_name} به {bad_url} دسترسی گرفت -> {bad_resp.status_code}")

print("\n" + "=" * 60)
print("۲. تست محافظت CSRF روی درخواست‌های POST حساس")
print("=" * 60)
csrf_client = Client(enforce_csrf_checks=True)
admin_user = User.objects.filter(is_superuser=True).first()
if admin_user:
    csrf_client.force_login(admin_user)
    resp = csrf_client.post("/accounts/admin-panel/", {"action": "change_role", "user_id": 1, "new_role": "Courier"})
    if resp.status_code == 403:
        print("[OK] درخواست POST بدون توکن CSRF روی admin_panel مسدود شد -> 403")
    else:
        print(f"[FAIL] هشدار CSRF! درخواست بدون توکن مسدود نشد -> {resp.status_code}")
else:
    print("[SKIP] کاربر superuser برای تست CSRF پیدا نشد.")

print("\n" + "=" * 60)
print("۳. تست دسترسی غیرمجاز به تغییر نقش (Privilege Escalation)")
print("=" * 60)
low_user = User.objects.filter(is_superuser=False).first()
if low_user:
    c = Client()
    c.force_login(low_user)
    resp = c.post("/accounts/admin-panel/", {"action": "change_role", "user_id": low_user.id, "new_role": "SuperAdmin"})
    if resp.status_code in (302, 403):
        print(f"[OK] کاربر عادی ({low_user.username}) نتوانست نقش خودش را ارتقا دهد -> {resp.status_code}")
    else:
        print(f"[FAIL] حفره امنیتی ارتقای سطح دسترسی! -> {resp.status_code}")
else:
    print("[SKIP] کاربر عادی برای تست ارتقای سطح دسترسی پیدا نشد.")

print("\nپایان تست امنیت عمیق.")
