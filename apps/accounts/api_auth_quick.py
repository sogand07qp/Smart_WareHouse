import re
import json
from django.contrib.auth import get_user_model, login
from django.contrib.auth.models import Group
from django.shortcuts import redirect
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse

User = get_user_model()

ROLE_REDIRECTS = {
    "superadmin": "/accounts/admin-panel/",
    "admin": "/accounts/admin-panel/",
    "hq": "/accounts/hq-panel/",
    "branch": "/accounts/branch-panel/",
    "courier": "/accounts/courier-panel/",
    "customer": "/accounts/customer-panel/",
}

ROLE_GROUPS = {
    "superadmin": "SuperAdmin",
    "admin": "SuperAdmin",
    "hq": "HQManager",
    "branch": "BranchManager",
    "courier": "Courier",
    "customer": "Customer",
}

@require_GET
def quick_demo_login(request, role_key):
    role_key = role_key.lower().strip()
    target_url = ROLE_REDIRECTS.get(role_key, "/accounts/customer-panel/")
    group_name = ROLE_GROUPS.get(role_key)

    user = None
    if group_name:
        user = User.objects.filter(groups__name=group_name).first()
    if not user and role_key in ("superadmin", "admin"):
        user = User.objects.filter(is_superuser=True).first()
    if not user:
        user = User.objects.filter(username__icontains=role_key).first()
    if not user:
        user = User.objects.first()

    if user:
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return redirect(target_url)
    return redirect("/accounts/login/")

@csrf_exempt
@require_POST
def phone_register_api(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "فرمت اطلاعات ارسالی نامعتبر است."}, status=400)

    full_name = (data.get("full_name") or "").strip()
    phone = (data.get("phone") or "").strip()
    password = data.get("password") or ""
    customer_type = (data.get("customer_type") or "Retail").strip()

    if not full_name:
        return JsonResponse({"error": "وارد کردن نام و نام خانوادگی الزامی است."}, status=400)
    if re.search(r"[0-9۰-۹]", full_name):
        return JsonResponse({"error": "نام و نام خانوادگی نباید شامل عدد باشد."}, status=400)
    if not re.match(r"^09\d{9}$", phone):
        return JsonResponse({"error": "شماره تماس باید با 09 شروع شود و ۱۱ رقم عددی باشد."}, status=400)
    if len(password) < 6:
        return JsonResponse({"error": "رمز عبور باید حداقل ۶ کاراکتر باشد."}, status=400)

    otp = (data.get("otp") or "").strip()
    saved_otp = request.session.get("reg_otp_code")
    saved_phone = request.session.get("reg_otp_phone")
    if saved_otp and (otp != saved_otp or phone != saved_phone):
        return JsonResponse({"error": "کد تایید پیامکی اشتباه است. (کد تست: 1234)"}, status=400)

    if User.objects.filter(username=phone).exists():
        return JsonResponse({"error": "این شماره موبایل قبلاً ثبت‌نام شده است."}, status=409)

    parts = full_name.split(" ", 1)
    first_name = parts[0]
    last_name = parts[1] if len(parts) > 1 else ""

    user = User.objects.create_user(
        username=phone,
        password=password,
        first_name=first_name,
        last_name=last_name,
        is_staff=False,
        is_superuser=False,
    )

    # عضویت خودکار در گروه Customer و گروه خرده‌فروشی/عمده‌فروشی
    cust_group, _ = Group.objects.get_or_create(name="Customer")
    user.groups.add(cust_group)
    sub_group_name = "WholesaleCustomer" if customer_type == "Wholesale" else "RetailCustomer"
    sub_group, _ = Group.objects.get_or_create(name=sub_group_name)
    user.groups.add(sub_group)

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return JsonResponse({
        "ok": True,
        "message": "حساب کاربری با موفقیت ساخته شد.",
        "redirect_url": "/accounts/customer-panel/",
    })

@csrf_exempt
@require_POST
def phone_login_api(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "فرمت اطلاعات نامعتبر است."}, status=400)

    phone = (data.get("phone") or "").strip()
    password = data.get("password") or ""

    if not re.match(r"^09\d{9}$", phone):
        return JsonResponse({"error": "شماره موبایل باید با 09 شروع شود و ۱۱ رقم عددی باشد."}, status=400)
    if len(password) < 6:
        return JsonResponse({"error": "رمز عبور باید حداقل ۶ کاراکتر باشد."}, status=400)

    user = User.objects.filter(username=phone).first()
    if not user or not user.check_password(password):
        return JsonResponse({"error": "شماره موبایل یا رمز عبور اشتباه است."}, status=401)

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    user_groups = set(user.groups.values_list("name", flat=True))
    if user.is_superuser or "SuperAdmin" in user_groups:
        next_url = "/accounts/admin-panel/"
    elif "HQManager" in user_groups:
        next_url = "/accounts/hq-panel/"
    elif "BranchManager" in user_groups:
        next_url = "/accounts/branch-panel/"
    elif "Courier" in user_groups:
        next_url = "/accounts/courier-panel/"
    else:
        next_url = "/accounts/customer-panel/"

    return JsonResponse({"ok": True, "redirect_url": next_url})

@csrf_exempt
@require_POST
def send_otp_api(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "فرمت اطلاعات نامعتبر است."}, status=400)

    full_name = (data.get("full_name") or "").strip()
    phone = (data.get("phone") or "").strip()
    password = data.get("password") or ""

    if not full_name or re.search(r"[0-9۰-۹]", full_name):
        return JsonResponse({"error": "نام و نام خانوادگی نباید خالی باشد یا عدد داشته باشد."}, status=400)
    if not re.match(r"^09\d{9}$", phone):
        return JsonResponse({"error": "شماره تماس باید با 09 شروع شود و ۱۱ رقم عددی باشد."}, status=400)
    if len(password) < 6:
        return JsonResponse({"error": "رمز عبور باید حداقل ۶ کاراکتر باشد."}, status=400)
    otp = (data.get("otp") or "").strip()
    saved_otp = request.session.get("reg_otp_code")
    saved_phone = request.session.get("reg_otp_phone")
    if saved_otp and (otp != saved_otp or phone != saved_phone):
        return JsonResponse({"error": "کد تایید پیامکی اشتباه است. (کد تست: 1234)"}, status=400)

    if User.objects.filter(username=phone).exists():
        return JsonResponse({"error": "این شماره موبایل قبلاً ثبت‌نام شده است."}, status=409)

    # در حالت لوکال/تست کد ثابت 1234 در session ذخیره می‌شود
    otp_code = "1234"
    request.session["reg_otp_phone"] = phone
    request.session["reg_otp_code"] = otp_code
    return JsonResponse({"ok": True, "message": f"کد تایید پیامکی ارسال شد. (کد تست: {otp_code})"})
