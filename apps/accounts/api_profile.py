import json
from django.http import JsonResponse
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.contrib.auth import get_user_model
from .models import CustomerAddress, CustomerOrder

User = get_user_model()


@login_required
@require_http_methods(["POST"])
def api_profile_update(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "فرمت اطلاعات نامعتبر است."}, status=400)

    first_name = (data.get("first_name") or "").strip()
    last_name = (data.get("last_name") or "").strip()
    email = (data.get("email") or "").strip().lower()

    if any(ch.isdigit() for ch in first_name) or any(ch.isdigit() for ch in last_name):
        return JsonResponse({"error": "نام و نام خانوادگی نباید شامل عدد باشند."}, status=400)

    if email and User.objects.filter(email=email).exclude(pk=request.user.pk).exists():
        return JsonResponse({"error": "این ایمیل قبلاً توسط کاربر دیگری ثبت شده است."}, status=400)

    request.user.first_name = first_name
    request.user.last_name = last_name
    if email:
        request.user.email = email
    request.user.save(update_fields=["first_name", "last_name", "email"])

    return JsonResponse({
        "ok": True,
        "message": "اطلاعات حساب با موفقیت ذخیره شد.",
        "user": {
            "first_name": request.user.first_name,
            "last_name": request.user.last_name,
            "email": request.user.email,
        },
    })


@login_required
@require_http_methods(["POST"])
def api_change_password(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "فرمت اطلاعات نامعتبر است."}, status=400)

    old_pw = data.get("old_password") or ""
    new_pw = data.get("new_password") or ""
    confirm_pw = data.get("confirm_password") or ""

    if not request.user.check_password(old_pw):
        return JsonResponse({"error": "رمز عبور فعلی اشتباه است."}, status=400)
    if len(new_pw) < 6:
        return JsonResponse({"error": "رمز عبور جدید باید حداقل ۶ کاراکتر باشد."}, status=400)
    if new_pw != confirm_pw:
        return JsonResponse({"error": "تکرار رمز عبور جدید مطابقت ندارد."}, status=400)

    request.user.set_password(new_pw)
    request.user.save(update_fields=["password"])
    update_session_auth_hash(request, request.user)  # جلوگیری از خروج خودکار کاربر

    return JsonResponse({"ok": True, "message": "رمز عبور با موفقیت تغییر کرد."})


@login_required
@require_http_methods(["GET"])
def api_my_orders(request):
    # هیچ فیلدی از انبار مبدأ (internal_warehouse_code) برگردانده نمی‌شود
    orders_qs = (
        CustomerOrder.objects.filter(user=request.user)
        .select_related("address")
        .prefetch_related("items")
        .order_by("-created_at")
    )
    status_labels = dict(CustomerOrder.STATUS_CHOICES)

    result = []
    for o in orders_qs:
        result.append({
            "id": o.id,
            "total_amount": int(o.total_amount),
            "status": o.status,
            "status_display": status_labels.get(o.status, o.status),
            "created_at": o.created_at.strftime("%Y/%m/%d %H:%M"),
            "address": f"{o.address.title} — {o.address.full_address}" if o.address else "نامشخص",
            "items": [
                {
                    "product_name": it.product_name,
                    "sku": it.sku,
                    "quantity": it.quantity,
                    "unit_price": int(it.unit_price),
                    "line_total": int(it.unit_price * it.quantity),
                }
                for it in o.items.all()
            ],
        })
    return JsonResponse({"orders": result})


@login_required
@require_http_methods(["DELETE"])
def api_delete_address(request, addr_id):
    deleted, _ = CustomerAddress.objects.filter(id=addr_id, user=request.user).delete()
    if not deleted:
        return JsonResponse({"error": "آدرس مورد نظر یافت نشد یا دسترسی ندارید."}, status=404)
    return JsonResponse({"ok": True})

