import re
import csv
import json
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.sessions.models import Session
from django.db.models import Q
from django.http import JsonResponse, HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.csrf import csrf_exempt
from apps.accounts.models import RBACAuditLog, StaffWarehouseProfile

User = get_user_model()

STAFF_ROLES = ["SuperAdmin", "HQManager", "BranchManager", "Courier"]
CUSTOMER_ROLES = ["Customer", "RetailCustomer", "WholesaleCustomer"]

ROLE_LABELS = {
    "SuperAdmin": "ادمین کل",
    "HQManager": "مدیر کل (HQ)",
    "BranchManager": "مدیر شعبه",
    "Courier": "پیک",
    "Customer": "مشتری",
    "RetailCustomer": "مشتری عادی",
    "WholesaleCustomer": "مشتری عمده",
}

ROLE_REDIRECTS = {
    "SuperAdmin": "/accounts/admin-panel/",
    "HQManager": "/accounts/hq-panel/",
    "BranchManager": "/accounts/branch-panel/",
    "Courier": "/accounts/courier-panel/",
    "Customer": "/accounts/customer-panel/",
}

def _log_action(request, target_phone, target_name, action, details=""):
    actor = request.user if request.user.is_authenticated else None
    RBACAuditLog.objects.create(
        actor=actor,
        target_phone=target_phone,
        target_name=target_name,
        action=action,
        details=details,
    )

def _filter_users_qs(request):
    section = (request.GET.get("section") or "all").strip()
    role_filter = (request.GET.get("role") or "all").strip()
    status_filter = (request.GET.get("status") or "all").strip()
    search = (request.GET.get("q") or "").strip()

    qs = User.objects.all().prefetch_related("groups").select_related("staff_profile").order_by("id")

    if section == "staff":
        qs = qs.filter(Q(groups__name__in=STAFF_ROLES) | Q(is_superuser=True))
    elif section == "customers":
        qs = qs.filter(groups__name__in=CUSTOMER_ROLES).exclude(is_superuser=True)

    if role_filter != "all":
        qs = qs.filter(groups__name=role_filter)
    if status_filter == "active":
        qs = qs.filter(is_active=True)
    elif status_filter == "inactive":
        qs = qs.filter(is_active=False)
    if search:
        qs = qs.filter(
            Q(username__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(email__icontains=search)
            | Q(staff_profile__active_warehouse__icontains=search)
            | Q(staff_profile__department__icontains=search)
        )
    return qs.distinct()

@require_GET
def api_rbac_users(request):
    qs = _filter_users_qs(request)
    users_data = []
    for u in qs:
        group_names = list(u.groups.values_list("name", flat=True))
        primary_role = group_names[0] if group_names else ("SuperAdmin" if u.is_superuser else "Customer")
        full_name = f"{u.first_name} {u.last_name}".strip() or u.username
        sp = getattr(u, "staff_profile", None)

        users_data.append({
            "id": u.id,
            "code": f"{u.id:06d}",
            "full_name": full_name,
            "phone": u.username,
            "email": u.email or "—",
            "role_key": primary_role,
            "role_label": ROLE_LABELS.get(primary_role, primary_role),
            "is_staff_section": primary_role in STAFF_ROLES or u.is_superuser,
            "is_active": u.is_active,
            "is_owner": u.is_superuser,
            "panel_url": ROLE_REDIRECTS.get(primary_role, "/accounts/customer-panel/"),
            "active_warehouse": sp.active_warehouse if sp else "—",
            "department": sp.department if sp else "—",
            "accessible_warehouses": sp.accessible_warehouses if sp else "—",
        })

    role_counts = {
        "all": User.objects.count(),
        "staff": User.objects.filter(Q(groups__name__in=STAFF_ROLES) | Q(is_superuser=True)).distinct().count(),
        "customers": User.objects.filter(groups__name__in=CUSTOMER_ROLES).exclude(is_superuser=True).distinct().count(),
    }
    for g_name in ROLE_LABELS.keys():
        role_counts[g_name] = User.objects.filter(groups__name=g_name).count()

    return JsonResponse({
        "ok": True,
        "count": len(users_data),
        "role_counts": role_counts,
        "users": users_data,
    })

@require_GET
def api_rbac_export_csv(request):
    qs = _filter_users_qs(request)
    response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    response["Content-Disposition"] = 'attachment; filename="anbarino_users.csv"'
    writer = csv.writer(response)
    writer.writerow(["کد", "نام", "شماره تماس", "نقش", "انبار فعال", "بخش", "انبارهای مجاز", "ایمیل", "وضعیت"])

    for u in qs:
        group_names = list(u.groups.values_list("name", flat=True))
        primary_role = group_names[0] if group_names else ("SuperAdmin" if u.is_superuser else "Customer")
        full_name = f"{u.first_name} {u.last_name}".strip() or u.username
        sp = getattr(u, "staff_profile", None)
        writer.writerow([
            f"{u.id:06d}",
            full_name,
            u.username,
            ROLE_LABELS.get(primary_role, primary_role),
            sp.active_warehouse if sp else "-",
            sp.department if sp else "-",
            sp.accessible_warehouses if sp else "-",
            u.email or "-",
            "فعال" if u.is_active else "غیرفعال",
        ])
    return response

@csrf_exempt
@require_POST
def api_rbac_create_user(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "فرمت اطلاعات نامعتبر است."}, status=400)

    full_name = (data.get("full_name") or "").strip()
    phone = (data.get("phone") or "").strip()
    password = data.get("password") or "Pass@1234"
    email = (data.get("email") or "").strip()
    role_key = (data.get("role_key") or "Customer").strip()
    is_active = bool(data.get("is_active", True))
    active_wh = (data.get("active_warehouse") or "انبار مرکزی").strip()
    dept = (data.get("department") or "عملیات").strip()
    acc_wh = (data.get("accessible_warehouses") or active_wh).strip()

    if not full_name:
        return JsonResponse({"error": "نام و نام خانوادگی الزامی است."}, status=400)
    if not re.match(r"^09\d{9}$", phone):
        return JsonResponse({"error": "شماره تماس باید با 09 شروع شود و ۱۱ رقم عددی باشد."}, status=400)
    if len(password) < 6:
        return JsonResponse({"error": "رمز عبور باید حداقل ۶ کاراکتر باشد."}, status=400)
    if User.objects.filter(username=phone).exists():
        return JsonResponse({"error": "این شماره موبایل قبلاً ثبت شده است."}, status=409)

    parts = full_name.split(" ", 1)
    user = User.objects.create_user(
        username=phone,
        password=password,
        email=email,
        first_name=parts[0],
        last_name=parts[1] if len(parts) > 1 else "",
        is_active=is_active,
        is_staff=role_key in ("SuperAdmin", "HQManager", "BranchManager"),
        is_superuser=(role_key == "SuperAdmin"),
    )

    grp, _ = Group.objects.get_or_create(name=role_key)
    user.groups.add(grp)
    if role_key in ("RetailCustomer", "WholesaleCustomer"):
        cust_grp, _ = Group.objects.get_or_create(name="Customer")
        user.groups.add(cust_grp)

    if role_key in STAFF_ROLES:
        StaffWarehouseProfile.objects.update_or_create(
            user=user,
            defaults={
                "active_warehouse": active_wh,
                "department": dept,
                "accessible_warehouses": acc_wh,
            }
        )

    _log_action(request, phone, full_name, "CREATE", f"نقش: {ROLE_LABELS.get(role_key, role_key)} | انبار: {active_wh}")
    return JsonResponse({"ok": True, "id": user.id, "message": "کاربر جدید در دیتابیس ثبت شد."})

@csrf_exempt
@require_POST
def api_rbac_update_user(request, user_id):
    user = User.objects.filter(id=user_id).first()
    if not user:
        return JsonResponse({"error": "کاربر یافت نشد."}, status=404)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "فرمت اطلاعات نامعتبر است."}, status=400)

    changes = []
    full_name = (data.get("full_name") or "").strip()
    if full_name:
        parts = full_name.split(" ", 1)
        user.first_name = parts[0]
        user.last_name = parts[1] if len(parts) > 1 else ""
        changes.append("بروزرسانی نام")

    new_phone = (data.get("phone") or "").strip()
    if new_phone and new_phone != user.username:
        if re.match(r"^09\d{9}$", new_phone) and not User.objects.filter(username=new_phone).exclude(id=user.id).exists():
            user.username = new_phone
            changes.append("بروزرسانی شماره موبایل")

    if "email" in data:
        user.email = (data.get("email") or "").strip()
    if "is_active" in data and not user.is_superuser:
        new_active = bool(data["is_active"])
        if user.is_active != new_active:
            user.is_active = new_active
            changes.append("فعال‌سازی" if new_active else "غیرفعال‌سازی")
    if data.get("password") and len(data["password"]) >= 6:
        user.set_password(data["password"])
        changes.append("تغییر رمز عبور")

    role_key = (data.get("role_key") or "").strip()
    if role_key and role_key in ROLE_LABELS and not user.is_superuser:
        user.groups.clear()
        grp, _ = Group.objects.get_or_create(name=role_key)
        user.groups.add(grp)
        if role_key in ("RetailCustomer", "WholesaleCustomer"):
            cust_grp, _ = Group.objects.get_or_create(name="Customer")
            user.groups.add(cust_grp)
        user.is_staff = role_key in ("SuperAdmin", "HQManager", "BranchManager")
        changes.append(f"نقش: {ROLE_LABELS.get(role_key, role_key)}")

    user.save()

    # بروزرسانی اطلاعات انبار و بخش پرسنل در دیتابیس
    if role_key in STAFF_ROLES or user.is_superuser:
        StaffWarehouseProfile.objects.update_or_create(
            user=user,
            defaults={
                "active_warehouse": (data.get("active_warehouse") or "انبار مرکزی").strip(),
                "department": (data.get("department") or "عملیات").strip(),
                "accessible_warehouses": (data.get("accessible_warehouses") or "انبار مرکزی").strip(),
            }
        )
        changes.append("بروزرسانی انبار و دسترسی")

    _log_action(request, user.username, full_name or user.username, "UPDATE", " | ".join(changes) or "ویرایش اطلاعات")
    return JsonResponse({"ok": True, "message": "تغییرات در دیتابیس ذخیره شد."})

@csrf_exempt
@require_POST
def api_rbac_delete_user(request, user_id):
    user = User.objects.filter(id=user_id).first()
    if not user:
        return JsonResponse({"error": "کاربر یافت نشد."}, status=404)
    if user.is_superuser:
        return JsonResponse({"error": "حذف حساب مالک (سوپریوزر) مجاز نیست."}, status=403)
    phone = user.username
    full_name = f"{user.first_name} {user.last_name}".strip() or phone
    user.delete()
    _log_action(request, phone, full_name, "DELETE", "حذف کامل از دیتابیس")
    return JsonResponse({"ok": True, "message": "کاربر از دیتابیس حذف شد."})

@csrf_exempt
@require_POST
def api_rbac_force_logout(request, user_id):
    user = User.objects.filter(id=user_id).first()
    if not user:
        return JsonResponse({"error": "کاربر یافت نشد."}, status=404)
    count = 0
    for s in Session.objects.filter(expire_date__gte=timezone.now()):
        try:
            data = s.get_decoded()
            if str(data.get("_auth_user_id")) == str(user.id):
                s.delete()
                count += 1
        except Exception:
            pass
    full_name = f"{user.first_name} {user.last_name}".strip() or user.username
    _log_action(request, user.username, full_name, "FORCE_LOGOUT", f"باطل‌سازی {count} نشست فعال")
    return JsonResponse({"ok": True, "message": f"{count} نشست فعال کاربر بسته شد."})

@require_GET
def api_rbac_audit_logs(request):
    logs = RBACAuditLog.objects.select_related("actor").all()[:50]
    data = []
    for l in logs:
        actor_name = (f"{l.actor.first_name} {l.actor.last_name}".strip() or l.actor.username) if l.actor else "سیستم"
        data.append({
            "id": l.id,
            "actor": actor_name,
            "target_phone": l.target_phone,
            "target_name": l.target_name,
            "action": l.action,
            "action_label": l.get_action_display(),
            "details": l.details,
            "created_at": l.created_at.strftime("%Y-%m-%d %H:%M"),
        })
    return JsonResponse({"ok": True, "logs": data})


@require_GET
def api_warehouses_active_tree(request):
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute("""
            SELECT WarehouseID, WarehouseCode, WarehouseName, WarehouseType,
                   ParentWarehouseID, City, Region, SupervisorPhone, IsActive
            FROM dbo.Warehouses
            WHERE IsActive = 1
            ORDER BY WarehouseID
        """)
        rows = cur.fetchall()

    all_wh = []
    for r in rows:
        all_wh.append({
            "id": r[0],
            "code": r[1],
            "name": r[2],
            "type": r[3],
            "parent_id": r[4],
            "city": r[5],
            "region": r[6],
            "phone": r[7],
            "is_active": bool(r[8]),
        })

    # انبارهای مرکزی: یا ParentWarehouseID ندارند یا نوعشان Central است
    centrals_list = [w for w in all_wh if w["parent_id"] is None or (w["type"] or "").lower() == "central"]
    branches_list = [w for w in all_wh if w not in centrals_list]

    centrals = []
    for c in centrals_list:
        connected = [
            {
                "id": b["id"],
                "code": b["code"],
                "name": b["name"],
                "type": b["type"],
                "city": b["city"],
                "status": "فعال",
                "parent": c["name"],
            }
            for b in branches_list if b["parent_id"] == c["id"]
        ]
        centrals.append({
            "id": c["id"],
            "code": c["code"],
            "name": c["name"],
            "type": c["type"],
            "city": c["city"],
            "status": "فعال",
            "branches_count": len(connected),
            "branches": connected,
        })

    return JsonResponse({
        "ok": True,
        "central_count": len(centrals),
        "branch_count": len(branches_list),
        "total_warehouses": len(all_wh),
        "centrals": centrals,
    })

@require_GET
def api_warehouse_detail(request, warehouse_id):
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute("""
            SELECT WarehouseID, WarehouseCode, WarehouseName, WarehouseType,
                   ParentWarehouseID, City, Region, SupervisorPhone, IsActive
            FROM dbo.Warehouses
            WHERE WarehouseID = %s
        """, [warehouse_id])
        r = cur.fetchone()

    if not r:
        return JsonResponse({"error": "انبار یافت نشد."}, status=404)

    # محاسبه تعداد کالا/بچ و ورودی/خروجی از جداول واقعی (با مدیریت خطای امن)
    total_items = 0
    inbound_qty = 0
    outbound_qty = 0
    with connection.cursor() as cur:
        try:
            cur.execute("SELECT COUNT(*), ISNULL(SUM(PhysicalQty), 0) FROM dbo.InventoryBatches WHERE WarehouseID = %s", [warehouse_id])
            b_row = cur.fetchone()
            if b_row:
                total_items = int(b_row[1] or 0)
        except Exception:
            pass

        try:
            cur.execute("SELECT ISNULL(SUM(Qty), 0) FROM dbo.StockMovements WHERE ToWarehouseID = %s", [warehouse_id])
            in_row = cur.fetchone()
            inbound_qty = int(in_row[0] or 0) if in_row else 0

            cur.execute("SELECT ISNULL(SUM(Qty), 0) FROM dbo.StockMovements WHERE FromWarehouseID = %s", [warehouse_id])
            out_row = cur.fetchone()
            outbound_qty = int(out_row[0] or 0) if out_row else 0
        except Exception:
            pass

    return JsonResponse({
        "ok": True,
        "warehouse": {
            "id": r[0],
            "code": r[1] or "",
            "name": r[2] or "",
            "type": r[3] or "",
            "parent_id": r[4],
            "city": r[5] or "",
            "region": r[6] or "",
            "phone": r[7] or "",
            "is_active": bool(r[8]),
            "total_items": total_items,
            "inbound_qty": inbound_qty,
            "outbound_qty": outbound_qty,
        }
    })


@csrf_exempt
@require_POST
def api_warehouse_update(request, warehouse_id):
    from django.db import connection
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "فرمت اطلاعات نامعتبر است."}, status=400)

    name = (data.get("name") or "").strip()
    city = (data.get("city") or "").strip()
    region = (data.get("region") or "").strip()
    phone = (data.get("phone") or "").strip()
    wtype = (data.get("type") or "").strip()
    is_active = 1 if data.get("is_active", True) else 0

    if not name:
        return JsonResponse({"error": "نام انبار الزامی است."}, status=400)

    with connection.cursor() as cur:
        cur.execute("""
            UPDATE dbo.Warehouses
            SET WarehouseName = %s,
                WarehouseType = %s,
                City = %s,
                Region = %s,
                SupervisorPhone = %s,
                IsActive = %s
            WHERE WarehouseID = %s
        """, [name, wtype, city, region, phone, is_active, warehouse_id])

    return JsonResponse({"ok": True, "message": "اطلاعات انبار با موفقیت در دیتابیس ذخیره شد."})

@require_GET
def api_hq_analytics(request):
    from django.db import connection

    wh_id = (request.GET.get("warehouse_id") or "all").strip()
    cat_filter = (request.GET.get("category") or "all").strip()
    exp_filter = (request.GET.get("expiry") or "all").strip()

    with connection.cursor() as cur:
        cur.execute("SELECT WarehouseID, WarehouseCode, WarehouseName FROM dbo.Warehouses WHERE IsActive = 1 ORDER BY WarehouseID")
        warehouses = [{"id": r[0], "code": r[1], "name": r[2]} for r in cur.fetchall()]

        cur.execute("SELECT DISTINCT Category FROM dbo.Products WHERE Category IS NOT NULL AND Category <> ''")
        categories = [r[0] for r in cur.fetchall()]

        # ۱. محاسبه ورودی و خروجی واقعی با اعمال فیلتر انبار
        in_out = []
        for w in warehouses:
            if wh_id != "all" and str(w["id"]) != str(wh_id):
                continue

            cur.execute("SELECT ISNULL(SUM(Qty), 0) FROM dbo.StockMovements WHERE ToWarehouseID = %s", [w["id"]])
            in_qty = int(cur.fetchone()[0] or 0)

            cur.execute("SELECT ISNULL(SUM(Qty), 0) FROM dbo.StockMovements WHERE FromWarehouseID = %s", [w["id"]])
            out_qty = int(cur.fetchone()[0] or 0)

            in_out.append({
                "warehouse": w["name"],
                "code": w["code"],
                "inbound": in_qty,
                "outbound": out_qty
            })

        # ۲. محاسبه موجودی و انقضا با اعمال دقیق فیلترهای انبار، دسته‌بندی و تاریخ انقضا
        sql = """
            SELECT
                b.WarehouseID,
                w.WarehouseName,
                ISNULL(p.ProductName, N'کالا'),
                ISNULL(p.Category, N'عمومی'),
                ISNULL(b.PhysicalQty, 0),
                ISNULL(DATEDIFF(day, GETDATE(), b.ExpiryDate), 90)
            FROM dbo.InventoryBatches b
            LEFT JOIN dbo.Warehouses w ON b.WarehouseID = w.WarehouseID
            LEFT JOIN dbo.Products p ON b.ProductID = p.ProductID
            WHERE b.PhysicalQty > 0
        """
        params = []
        if wh_id != "all":
            sql += " AND b.WarehouseID = %s"
            params.append(int(wh_id))
        if cat_filter != "all":
            sql += " AND p.Category = %s"
            params.append(cat_filter)

        cur.execute(sql, params)
        expiry_points = []
        for r in cur.fetchall():
            days_left = int(r[5])
            if exp_filter == "urgent" and days_left > 30:
                continue
            if exp_filter == "soon" and not (30 < days_left <= 90):
                continue
            if exp_filter == "safe" and days_left <= 90:
                continue
            expiry_points.append({
                "warehouse_id": r[0],
                "warehouse": r[1] or "انبار",
                "product": r[2],
                "category": r[3],
                "quantity": int(r[4]),
                "days_left": days_left,
            })

    total_in = sum(x["inbound"] for x in in_out)
    total_out = sum(x["outbound"] for x in in_out)
    urgent_count = sum(1 for x in expiry_points if x["days_left"] <= 30)

    return JsonResponse({
        "ok": True,
        "warehouses": warehouses,
        "categories": categories,
        "kpi": {
            "total_in": total_in,
            "total_out": total_out,
            "urgent_expiry": urgent_count,
            "active_warehouses": len(in_out),
        },
        "in_out": in_out,
        "expiry_points": expiry_points,
    })




@require_GET
def api_hq_operations(request):
    from django.db import connection
    import json

    with connection.cursor() as cur:
        # 1) لیست بچ‌های انقضا (FEFO)
        cur.execute("""
            SELECT
                b.BatchID,
                b.BatchNumber,
                w.WarehouseID,
                w.WarehouseName,
                p.ProductID,
                p.ProductName,
                ISNULL(p.Category, N'عمومی'),
                ISNULL(b.PhysicalQty, 0),
                CONVERT(varchar(10), b.ExpiryDate, 23),
                ISNULL(DATEDIFF(day, GETDATE(), b.ExpiryDate), 90)
            FROM dbo.InventoryBatches b
            LEFT JOIN dbo.Warehouses w ON b.WarehouseID = w.WarehouseID
            LEFT JOIN dbo.Products p ON b.ProductID = p.ProductID
            WHERE b.PhysicalQty > 0
            ORDER BY DATEDIFF(day, GETDATE(), b.ExpiryDate) ASC
        """)
        expiry_list = []
        for r in cur.fetchall():
            days = int(r[9])
            status = "urgent" if days <= 30 else ("soon" if days <= 90 else "safe")
            expiry_list.append({
                "batch_id": r[0],
                "batch_number": r[1] or f"B-{r[0]}",
                "warehouse_id": r[2],
                "warehouse": r[3] or "نامشخص",
                "product_id": r[4],
                "product": r[5] or "کالا",
                "category": r[6],
                "qty": int(r[7]),
                "expiry_date": r[8] or "-",
                "days_left": days,
                "status": status,
            })

        # 2) لیست کالاهای نیازمند تامین مجدد (مقایسه موجودی با MinReorderLevel)
        cur.execute("""
            SELECT
                p.ProductID,
                p.SKU,
                p.ProductName,
                ISNULL(p.Category, N'عمومی'),
                ISNULL(p.MinReorderLevel, 20),
                ISNULL(SUM(b.PhysicalQty), 0) AS TotalQty
            FROM dbo.Products p
            LEFT JOIN dbo.InventoryBatches b ON p.ProductID = b.ProductID
            GROUP BY p.ProductID, p.SKU, p.ProductName, p.Category, p.MinReorderLevel
            ORDER BY (ISNULL(SUM(b.PhysicalQty), 0) - ISNULL(p.MinReorderLevel, 20)) ASC
        """)
        restock_list = []
        for r in cur.fetchall():
            min_lvl = max(int(r[4] or 20), 1)
            total_qty = int(r[5] or 0)
            pct = min(100, int((total_qty / min_lvl) * 100))
            needs_restock = total_qty <= min_lvl
            restock_list.append({
                "product_id": r[0],
                "sku": r[1] or f"SKU-{r[0]}",
                "product": r[2],
                "category": r[3],
                "min_level": min_lvl,
                "current_qty": total_qty,
                "fill_pct": pct,
                "needs_restock": needs_restock,
            })

        # 3) عملکرد شعب (موجودی، ورودی، خروجی، بچ بحرانی و امتیاز سلامت)
        cur.execute("""
            SELECT WarehouseID, WarehouseCode, WarehouseName, ISNULL(City, N'-')
            FROM dbo.Warehouses
            WHERE IsActive = 1
            ORDER BY WarehouseID
        """)
        branches = []
        for w_id, w_code, w_name, w_city in cur.fetchall():
            cur.execute("""
                SELECT
                    ISNULL(SUM(PhysicalQty), 0),
                    COUNT(*),
                    SUM(CASE WHEN DATEDIFF(day, GETDATE(), ExpiryDate) <= 30 THEN 1 ELSE 0 END)
                FROM dbo.InventoryBatches
                WHERE WarehouseID = %s AND PhysicalQty > 0
            """, [w_id])
            b_row = cur.fetchone()
            stock_qty = int(b_row[0] or 0)
            total_batches = int(b_row[1] or 0)
            urgent_batches = int(b_row[2] or 0)

            cur.execute("SELECT ISNULL(SUM(Qty), 0) FROM dbo.StockMovements WHERE ToWarehouseID = %s", [w_id])
            in_qty = int(cur.fetchone()[0] or 0)
            cur.execute("SELECT ISNULL(SUM(Qty), 0) FROM dbo.StockMovements WHERE FromWarehouseID = %s", [w_id])
            out_qty = int(cur.fetchone()[0] or 0)

            health = 100 if total_batches == 0 else max(0, round(((total_batches - urgent_batches) / total_batches) * 100))
            branches.append({
                "id": w_id,
                "code": w_code,
                "name": w_name,
                "city": w_city,
                "stock_qty": stock_qty,
                "inbound": in_qty,
                "outbound": out_qty,
                "total_batches": total_batches,
                "urgent_batches": urgent_batches,
                "health_score": health,
            })

        # 4) پایش SLA ناوگان (خواندن مستقیم از جداول سفارش/پیک یا سرویس پروژه)
        sla_summary = {"total_orders": 0, "delivered": 0, "pending": 0, "total_penalty": 0, "on_time_rate": 100}
        fleet_list = []
        try:
            from core.db_service import get_order_status_overview
            ov = get_order_status_overview() or {}
            sla_summary["total_orders"] = int(ov.get("total_orders", 0) or 0)
            sla_summary["delivered"] = int(ov.get("delivered", 0) or 0)
            sla_summary["pending"] = int(ov.get("pending", 0) or 0)
        except Exception:
            pass

        # خواندن آمار پیک‌ها و جریمه‌های SLA به‌صورت ایمن
        try:
            cur.execute("""
                SELECT
                    c.CourierName,
                    COUNT(s.ShipmentID) AS TotalTrips,
                    SUM(CASE WHEN ISNULL(s.SLAPenalty, 0) = 0 THEN 1 ELSE 0 END) AS OnTimeTrips,
                    SUM(CASE WHEN ISNULL(s.SLAPenalty, 0) > 0 THEN 1 ELSE 0 END) AS DelayedTrips,
                    ISNULL(SUM(s.SLAPenalty), 0) AS TotalPenalty
                FROM dbo.Couriers c
                LEFT JOIN dbo.Shipments s ON c.CourierID = s.CourierID
                GROUP BY c.CourierName
                ORDER BY TotalPenalty DESC
            """)
            for r in cur.fetchall():
                trips = int(r[1] or 0)
                on_time = int(r[2] or 0)
                delayed = int(r[3] or 0)
                penalty = int(r[4] or 0)
                rate = 100 if trips == 0 else round((on_time / trips) * 100)
                fleet_list.append({
                    "courier": r[0],
                    "trips": trips,
                    "on_time": on_time,
                    "delayed": delayed,
                    "penalty": penalty,
                    "sla_rate": rate,
                })
        except Exception:
            # fallback اگر نام جدول Shipments/Couriers متفاوت باشد
            try:
                cur.execute("""
                    SELECT
                        ISNULL(CourierName, N'ناوگان عمومی'),
                        COUNT(*),
                        SUM(CASE WHEN ISNULL(PenaltyAmount, 0) = 0 THEN 1 ELSE 0 END),
                        SUM(CASE WHEN ISNULL(PenaltyAmount, 0) > 0 THEN 1 ELSE 0 END),
                        ISNULL(SUM(PenaltyAmount), 0)
                    FROM dbo.Deliveries
                    GROUP BY CourierName
                """)
                for r in cur.fetchall():
                    trips = int(r[1] or 0)
                    on_time = int(r[2] or 0)
                    delayed = int(r[3] or 0)
                    penalty = int(r[4] or 0)
                    rate = 100 if trips == 0 else round((on_time / trips) * 100)
                    fleet_list.append({
                        "courier": r[0],
                        "trips": trips,
                        "on_time": on_time,
                        "delayed": delayed,
                        "penalty": penalty,
                        "sla_rate": rate,
                    })
            except Exception:
                pass

        if fleet_list:
            sla_summary["total_penalty"] = sum(f["penalty"] for f in fleet_list)
            total_t = sum(f["trips"] for f in fleet_list)
            on_t = sum(f["on_time"] for f in fleet_list)
            if total_t > 0:
                sla_summary["on_time_rate"] = round((on_t / total_t) * 100)

    return JsonResponse({
        "ok": True,
        "expiry_list": expiry_list,
        "restock_list": restock_list,
        "branches": branches,
        "sla_summary": sla_summary,
        "fleet": fleet_list,
    })


@csrf_exempt
@require_POST
def api_hq_restock(request):
    from django.db import connection
    import json

    try:
        body = json.loads(request.body.decode("utf-8"))
        product_id = int(body.get("product_id"))
        qty = int(body.get("qty", 50))
        warehouse_id = body.get("warehouse_id")
        if qty <= 0:
            return JsonResponse({"ok": False, "error": "تعداد باید بزرگ‌تر از صفر باشد."}, status=400)
    except Exception:
        return JsonResponse({"ok": False, "error": "ورودی نامعتبر است."}, status=400)

    with connection.cursor() as cur:
        if not warehouse_id:
            cur.execute("SELECT TOP 1 WarehouseID FROM dbo.Warehouses WHERE IsActive = 1 ORDER BY WarehouseID")
            row = cur.fetchone()
            if not row:
                return JsonResponse({"ok": False, "error": "انبار فعالی یافت نشد."}, status=400)
            warehouse_id = int(row[0])

        # بررسی وجود بچ فعال برای این کالا در این انبار
        cur.execute("""
            SELECT TOP 1 BatchID FROM dbo.InventoryBatches
            WHERE ProductID = %s AND WarehouseID = %s
            ORDER BY ExpiryDate DESC
        """, [product_id, warehouse_id])
        b_row = cur.fetchone()
        if b_row:
            batch_id = int(b_row[0])
            cur.execute("UPDATE dbo.InventoryBatches SET PhysicalQty = ISNULL(PhysicalQty, 0) + %s WHERE BatchID = %s", [qty, batch_id])
        else:
            cur.execute("""
                INSERT INTO dbo.InventoryBatches (WarehouseID, ProductID, BatchNumber, PhysicalQty, ReservedQty, ExpiryDate, ReceivedAt)
                OUTPUT INSERTED.BatchID
                VALUES (%s, %s, CONCAT('RST-', %s, '-', FORMAT(GETDATE(), 'MMdd')), %s, 0, DATEADD(day, 180, GETDATE()), GETDATE())
            """, [warehouse_id, product_id, product_id, qty])
            batch_id = int(cur.fetchone()[0])

        # ثبت حرکت ورودی (Inbound) در StockMovements
        try:
            cur.execute("""
                INSERT INTO dbo.StockMovements (BatchID, FromWarehouseID, ToWarehouseID, MovementType, Qty, MovementDate)
                VALUES (%s, NULL, %s, 'INBOUND', %s, GETDATE())
            """, [batch_id, warehouse_id, qty])
        except Exception:
            pass

    return JsonResponse({"ok": True, "message": f"تعداد {qty} عدد با موفقیت تامین و در انبار ثبت شد."})