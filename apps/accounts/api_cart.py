import json
from decimal import Decimal
from django.shortcuts import render
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.db import transaction
from .models import CustomerAddress, CustomerOrder, CustomerOrderItem


@login_required
def customer_cart(request):
    return render(request, "customer/cart.html")


@login_required
@require_http_methods(["GET", "POST"])
def api_customer_addresses(request):
    if request.method == "GET":
        addrs = list(
            CustomerAddress.objects.filter(user=request.user).values(
                "id", "title", "full_address", "city", "zone", "is_default"
            )
        )
        return JsonResponse({"addresses": addrs})

    data = json.loads(request.body.decode("utf-8"))
    title = (data.get("title") or "آدرس جدید").strip()
    full_address = (data.get("full_address") or "").strip()
    if not full_address:
        return JsonResponse({"error": "نشانی دقیق الزامی است."}, status=400)

    addr = CustomerAddress.objects.create(
        user=request.user,
        title=title,
        full_address=full_address,
        city=(data.get("city") or "").strip(),
        zone=(data.get("zone") or "").strip(),
    )
    return JsonResponse(
        {
            "address": {
                "id": addr.id,
                "title": addr.title,
                "full_address": addr.full_address,
                "city": addr.city,
                "zone": addr.zone,
                "is_default": addr.is_default,
            }
        },
        status=201,
    )


@login_required
@require_http_methods(["POST"])
def api_create_order(request):
    data = json.loads(request.body.decode("utf-8"))
    items = data.get("items") or []
    address_id = data.get("address_id")

    if not items:
        return JsonResponse({"error": "سبد خرید خالی است."}, status=400)

    addr = CustomerAddress.objects.filter(id=address_id, user=request.user).first()
    if not addr:
        return JsonResponse({"error": "آدرس انتخاب‌شده معتبر نیست."}, status=400)

    with transaction.atomic():
        order = CustomerOrder.objects.create(
            user=request.user,
            address=addr,
            status="paid",
            internal_warehouse_code="AUTO-ASSIGNED",
        )
        total = Decimal("0")
        for item in items:
            qty = int(item.get("qty") or 1)
            unit_price = Decimal(str(item.get("price") or 0))
            if qty <= 0 or unit_price < 0:
                continue
            CustomerOrderItem.objects.create(
                order=order,
                sku=str(item.get("sku") or ""),
                product_name=str(item.get("name") or ""),
                unit_price=unit_price,
                quantity=qty,
            )
            total += unit_price * qty

        order.total_amount = total
        order.save(update_fields=["total_amount"])

    return JsonResponse(
        {
            "ok": True,
            "order_id": order.id,
            "total_amount": int(order.total_amount),
            "status": order.status,
        },
        status=201,
    )


@login_required
def customer_profile(request):
    return render(request, "customer/profile.html")
