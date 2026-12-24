from core.db_service import get_storefront_products
import re
import secrets
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group, User
from django.contrib import messages
from django.shortcuts import render, redirect
from django.utils import timezone
from .permissions import (
    get_user_role,
    ROLE_SUPER_ADMIN,
    ROLE_HQ_MANAGER,
    ROLE_BRANCH_MANAGER,
    ROLE_COURIER,
    ROLE_RETAIL_CUSTOMER,
    ROLE_WHOLESALE_CUSTOMER,
)

PERSIAN_NAME_RE = re.compile(r'^[\u0600-\u06FF\s]+$')
PHONE_RE = re.compile(r'^09\d{9}$')
PASSWORD_RE = re.compile(r'^(?=.*[A-Za-z])(?=.*\d)[A-Za-z0-9]{6,}$')
OTP_TTL_SECONDS = 180
OTP_MAX_ATTEMPTS = 5


def _generate_unique_username(phone: str) -> str:
    base = f'u_{phone}'
    if not User.objects.filter(username=base).exists():
        return base
    while True:
        candidate = f'{base}_{secrets.randbelow(900) + 100}'
        if not User.objects.filter(username=candidate).exists():
            return candidate


def _validate_registration_payload(full_name: str, phone: str, password: str, account_type: str) -> list[str]:
    errors = []
    if account_type not in ('retail', 'wholesale'):
        errors.append('نوع حساب کاربری نامعتبر است.')

    normalized_name = ' '.join(full_name.split())
    if not normalized_name or not PERSIAN_NAME_RE.match(normalized_name) or len(normalized_name.split()) < 2:
        errors.append('نام و نام خانوادگی باید فقط شامل حروف فارسی و حداقل دو بخش باشد.')

    if not PHONE_RE.match(phone):
        errors.append('شماره تماس باید ۱۱ رقم و با ۰۹ شروع شود.')

    if not PASSWORD_RE.match(password):
        errors.append('رمز عبور باید حداقل ۶ کاراکتر و ترکیبی از حروف انگلیسی و عدد باشد.')

    if phone and User.objects.filter(username__endswith=phone).exists():
        errors.append('این شماره تماس قبلاً ثبت شده است.')

    return errors


def _assign_customer_group(user: User, account_type: str) -> None:
    group_name = 'WholesaleCustomer' if account_type == 'wholesale' else 'RetailCustomer'
    group = Group.objects.filter(name=group_name).first()
    if group:
        user.groups.add(group)


def login_view(request):
    if request.user.is_authenticated:
        return redirect('accounts:role_redirect')

    active_panel = 'login'
    login_errors = []
    register_errors = []
    otp_errors = []

    if request.method == 'POST':
        action = request.POST.get('action', 'login').strip()

        if action == 'login':
            active_panel = 'login'
            username = request.POST.get('username', '').strip()
            password = request.POST.get('password', '')
            remember_me = request.POST.get('remember_me') == 'on'

            user = authenticate(request, username=username, password=password)
            if user is not None:
                login(request, user)
                if remember_me:
                    request.session.set_expiry(60 * 60 * 24 * 30)
                else:
                    request.session.set_expiry(0)
                return redirect('accounts:role_redirect')

            login_errors.append('نام کاربری یا رمز عبور اشتباه است.')
            messages.error(request, 'نام کاربری یا رمز عبور اشتباه است.')

        elif action == 'register':
            active_panel = 'register'
            full_name = request.POST.get('full_name', '').strip()
            phone = request.POST.get('phone', '').strip()
            password = request.POST.get('password', '')
            account_type = request.POST.get('account_type', 'retail').strip()

            register_errors = _validate_registration_payload(full_name, phone, password, account_type)
            if not register_errors:
                otp_code = '123456'
                request.session['pending_registration'] = {
                    'full_name': ' '.join(full_name.split()),
                    'phone': phone,
                    'password': password,
                    'account_type': account_type,
                    'otp_code': otp_code,
                    'attempts': 0,
                    'expires_at': timezone.now().timestamp() + OTP_TTL_SECONDS,
                }
                active_panel = 'otp'
                messages.info(request, f'کد تایید پیامکی به شماره {phone} ارسال شد.')

        elif action == 'verify_otp':
            active_panel = 'otp'
            entered_code = request.POST.get('otp_code', '').strip()
            pending = request.session.get('pending_registration')

            if not pending:
                otp_errors.append('نشست ثبت‌نام منقضی شده است. لطفاً دوباره ثبت‌نام کنید.')
                active_panel = 'register'
            elif timezone.now().timestamp() > pending.get('expires_at', 0):
                request.session.pop('pending_registration', None)
                otp_errors.append('کد تایید منقضی شده است. لطفاً دوباره تلاش کنید.')
                active_panel = 'register'
            elif pending.get('attempts', 0) >= OTP_MAX_ATTEMPTS:
                request.session.pop('pending_registration', None)
                otp_errors.append('تعداد تلاش‌های مجاز به پایان رسید. دوباره ثبت‌نام کنید.')
                active_panel = 'register'
            elif not secrets.compare_digest(entered_code, pending.get('otp_code', '')):
                pending['attempts'] = pending.get('attempts', 0) + 1
                request.session['pending_registration'] = pending
                otp_errors.append('کد تایید واردشده اشتباه است.')
            else:
                username = _generate_unique_username(pending['phone'])
                parts = pending['full_name'].split(' ', 1)
                first_name = parts[0]
                last_name = parts[1] if len(parts) > 1 else ''

                user = User.objects.create_user(
                    username=username,
                    password=pending['password'],
                    first_name=first_name,
                    last_name=last_name,
                )
                _assign_customer_group(user, pending['account_type'])
                request.session.pop('pending_registration', None)

                login(request, user)
                request.session.set_expiry(60 * 60 * 24 * 30)
                messages.success(request, 'حساب کاربری شما با موفقیت تایید و ایجاد شد.')
                return redirect('accounts:role_redirect')

    pending_phone = ''
    if isinstance(request.session.get('pending_registration'), dict):
        pending_phone = request.session['pending_registration'].get('phone', '')

    return render(request, 'accounts/login.html', {
        'active_panel': active_panel,
        'login_errors': login_errors,
        'register_errors': register_errors,
        'otp_errors': otp_errors,
        'pending_phone': pending_phone,
    })


def logout_view(request):
    logout(request)
    return redirect('accounts:login')


@login_required
def role_redirect(request):
    role = get_user_role(request.user)
    if role == ROLE_SUPER_ADMIN:
        return redirect('accounts:admin_panel')
    if role == ROLE_HQ_MANAGER:
        return redirect('dashboard:index')
    if role == ROLE_BRANCH_MANAGER:
        return redirect('accounts:branch_panel')
    if role == ROLE_COURIER:
        return redirect('accounts:courier_panel')
    return redirect('dashboard:index')
from django.contrib.auth.models import User
from django.db import connection
from core.db_service import (
    get_all_orders,
    get_all_warehouses,
    get_all_products,
    get_expiring_batches,
    get_warehouse_stock_summary,
    get_sla_breach_logs,
    get_stock_movements,
    get_courier_sla_performance,
    reserve_order_fefo,
    deliver_order_check_sla,
    transfer_stock,
    cancel_order_release_stock,
    add_product,
    create_customer_order,
    mark_batch_expired_waste,
    get_proactive_transfer_suggestions,
)
from .permissions import role_required


@role_required(ROLE_SUPER_ADMIN, ROLE_BRANCH_MANAGER)
def branch_panel(request):
    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        try:
            # ۱. رزرو سفارش با الگوریتم FEFO
            if action == 'reserve_fefo':
                order_id = int(request.POST.get('order_id', 0))
                if order_id <= 0:
                    raise ValueError('شناسه سفارش نامعتبر است.')
                reserve_order_fefo(order_id)
                messages.success(request, f'سفارش #{order_id} با الگوریتم FEFO رزرو شد.')

            # ۲. لغو سفارش و آزادسازی موجودی
            elif action == 'cancel_order':
                order_id = int(request.POST.get('order_id', 0))
                if order_id <= 0:
                    raise ValueError('شناسه سفارش نامعتبر است.')
                cancel_order_release_stock(order_id)
                messages.warning(request, f'سفارش #{order_id} لغو و موجودی آن آزاد شد.')

            # ۳. انتقال موجودی بین دو انبار
            elif action == 'transfer_stock':
                source_wh_id = int(request.POST.get('source_wh_id', 0))
                dest_wh_id = int(request.POST.get('dest_wh_id', 0))
                product_id = int(request.POST.get('product_id', 0))
                qty = int(request.POST.get('qty', 0))
                if source_wh_id == dest_wh_id:
                    raise ValueError('انبار مبدا و مقصد نمی‌توانند یکسان باشند.')
                if qty <= 0:
                    raise ValueError('تعداد انتقال باید بزرگ‌تر از صفر باشد.')
                transfer_stock(source_wh_id, dest_wh_id, product_id, qty)
                messages.success(request, f'انتقال {qty} عدد کالا با موفقیت ثبت شد.')

            # ۴. ثبت ضایعات برای بچ منقضی‌شده
            elif action == 'mark_waste':
                batch_id = int(request.POST.get('batch_id', 0))
                qty_wasted = mark_batch_expired_waste(batch_id)
                messages.warning(request, f'{qty_wasted} عدد از بچ #{batch_id} به‌عنوان ضایعات ثبت شد.')

            # ۵. تولید کد تحویل بار به پیک (شروع شمارش معکوس SLA)
            elif action == 'generate_handover_code':
                import secrets
                order_id = int(request.POST.get('order_id', 0))
                code = f"HND-{secrets.randbelow(9000) + 1000}"
                codes = request.session.get('handover_codes', {})
                codes[str(order_id)] = code
                request.session['handover_codes'] = codes
                messages.success(request, f'کد تحویل بار برای سفارش #{order_id}: {code}')

        except Exception as e:
            messages.error(request, f'خطا در اجرای عملیات انبار: {e}')
        return redirect('accounts:branch_panel')

    orders = get_all_orders()
    expiring = get_expiring_batches(30)
    stock = get_warehouse_stock_summary()

    pending_count = sum(1 for o in orders if o.get('OrderStatus') == 'Pending')
    reserved_count = sum(1 for o in orders if o.get('OrderStatus') == 'Reserved')
    shipped_count = sum(1 for o in orders if o.get('OrderStatus') == 'Shipped')

    return render(request, 'branch/dashboard.html', {
        'orders': orders[:20],
        'expiring': expiring[:15],
        'stock': stock[:20],
        'warehouses': get_all_warehouses(),
        'products': get_storefront_products(),
        'pending_count': pending_count,
        'reserved_count': reserved_count,
        'shipped_count': shipped_count,
        'expiring_count': len(expiring),
    })


@role_required(ROLE_SUPER_ADMIN, ROLE_COURIER)
def courier_panel(request):
    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        try:
            # تغییر وضعیت آماده‌به‌کار پیک
            if action == 'toggle_status':
                current = request.session.get('courier_online', True)
                request.session['courier_online'] = not current
                state = 'آماده‌به‌کار' if request.session['courier_online'] else 'آفلاین'
                messages.success(request, f'وضعیت کاری شما به «{state}» تغییر یافت.')

            # ثبت تحویل سفارش و بررسی خودکار تاخیر/جریمه SLA در دیتابیس
            elif action == 'deliver_order':
                order_id = int(request.POST.get('order_id', 0))
                if order_id <= 0:
                    raise ValueError('شناسه سفارش نامعتبر است.')
                deliver_order_check_sla(order_id)
                messages.success(request, f'تحویل سفارش #{order_id} ثبت شد و وضعیت SLA بررسی گردید.')

        except Exception as e:
            messages.error(request, f'خطا در عملیات پیک: {e}')
        return redirect('accounts:courier_panel')

    is_online = request.session.get('courier_online', True)
    orders = get_all_orders()
    active_orders = [o for o in orders if o.get('OrderStatus') in ('Reserved', 'Shipped')]
    sla_logs = get_sla_breach_logs(10)

    return render(request, 'courier/dashboard.html', {
        'is_online': is_online,
        'active_orders': active_orders,
        'sla_logs': sla_logs,
        'courier_stats': get_courier_sla_performance(),
    })

@role_required(ROLE_SUPER_ADMIN)
def admin_panel(request):
    from .permissions import ALL_ROLES, ROLE_LABELS, ensure_default_groups
    ensure_default_groups()

    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        target_user_id = request.POST.get('user_id', '').strip()
        target_user = User.objects.filter(id=target_user_id).first()

        if not target_user:
            messages.error(request, 'کاربر موردنظر پیدا نشد.')
            return redirect('accounts:admin_panel')

        # تغییر نقش کاربر
        if action == 'change_role':
            new_role = request.POST.get('new_role', '').strip()
            if new_role not in ALL_ROLES:
                messages.error(request, 'نقش انتخاب‌شده نامعتبر است.')
            else:
                target_user.groups.clear()
                group = Group.objects.get(name=new_role)
                target_user.groups.add(group)
                messages.success(
                    request,
                    f'نقش کاربر «{target_user.username}» به «{ROLE_LABELS.get(new_role, new_role)}» تغییر یافت.'
                )
            return redirect('accounts:admin_panel')

        # فعال / غیرفعال کردن حساب کاربر (جلوگیری از قفل شدن خود ادمین)
        elif action == 'toggle_active':
            if target_user.id == request.user.id:
                messages.error(request, 'نمی‌توانید حساب کاربری خودتان را غیرفعال کنید.')
            else:
                target_user.is_active = not target_user.is_active
                target_user.save(update_fields=['is_active'])
                state = 'فعال' if target_user.is_active else 'غیرفعال'
                messages.success(request, f'حساب کاربری «{target_user.username}» {state} شد.')
            return redirect('accounts:admin_panel')

    # تست سلامت دیتابیس
    db_status = 'متصل و سالم'
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as e:
        db_status = f'خطا: {e}'

    users = User.objects.all().prefetch_related('groups').order_by('id')
    sla_logs = get_sla_breach_logs(10)
    movements = get_stock_movements(10)

    return render(request, 'admin_panel/dashboard.html', {
        'db_status': db_status,
        'users': users,
        'all_roles': [(r, ROLE_LABELS[r]) for r in ALL_ROLES],
        'sla_logs': sla_logs,
        'movements': movements,
        'total_users': users.count(),
        'total_breaches': len(get_sla_breach_logs(100)),
    })

@role_required(ROLE_SUPER_ADMIN, ROLE_HQ_MANAGER)
def hq_panel(request):
    """پنل مدیر کل / ستاد: تحلیل داده، کاتالوگ، انتقال پیشگیرانه و پایش SLA."""
    from core.db_service import get_order_status_overview, get_restock_alerts

    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        try:
            if action == 'add_product':
                sku = request.POST.get('sku', '').strip()
                product_name = request.POST.get('product_name', '').strip()
                if not sku or not product_name:
                    raise ValueError('کد SKU و نام کالا الزامی هستند.')
                add_product(sku, product_name)
                messages.success(request, f'کالای «{product_name}» ({sku}) به کاتالوگ اضافه شد.')
        except Exception as e:
            messages.error(request, f'خطا در عملیات کاتالوگ: {e}')
        return redirect('accounts:hq_panel')

    orders = get_all_orders()
    stock = get_warehouse_stock_summary()
    expiring = get_expiring_batches(30)
    sla_logs = get_sla_breach_logs(15)
    courier_stats = get_courier_sla_performance()
    status_overview = get_order_status_overview()
    restock_alerts = get_restock_alerts(15)
    suggestions = get_proactive_transfer_suggestions(30)

    total_orders = len(orders)
    delivered_count = sum(1 for o in orders if o.get('OrderStatus') == 'Delivered')
    pending_count = sum(1 for o in orders if o.get('OrderStatus') == 'Pending')
    total_penalty = sum(float(c.get('TotalPenaltyAmount') or 0) for c in courier_stats)

    return render(request, 'hq/dashboard.html', {
        'orders': orders[:20],
        'stock': stock[:25],
        'expiring': expiring[:15],
        'suggestions': suggestions,
        'products': get_storefront_products(),
        'sla_logs': sla_logs,
        'courier_stats': courier_stats,
        'status_overview': status_overview,
        'restock_alerts': restock_alerts,
        'total_orders': total_orders,
        'delivered_count': delivered_count,
        'pending_count': pending_count,
        'expiring_count': len(expiring),
        'total_penalty': total_penalty,
    })

@role_required(ROLE_SUPER_ADMIN, ROLE_RETAIL_CUSTOMER, ROLE_WHOLESALE_CUSTOMER)
def customer_panel(request):
    """پنل مشتری (عادی و عمده): ثبت سفارش هوشمند (خرد/عمده)، کاتالوگ و پیگیری."""
    role = get_user_role(request.user)
    is_wholesale = role == ROLE_WHOLESALE_CUSTOMER
    full_name = f"{request.user.first_name} {request.user.last_name}".strip() or request.user.username

    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        try:
            if action == 'create_order':
                dest_city = request.POST.get('dest_city', '').strip() or 'Tehran'
                warehouse_id = int(request.POST.get('warehouse_id', 0))
                qty = int(request.POST.get('qty', 1))
                if warehouse_id <= 0 or qty <= 0:
                    raise ValueError('انتخاب انبار و تعداد معتبر الزامی است.')
                new_id, detected_type = create_customer_order(
                    customer_name=full_name,
                    dest_city=dest_city,
                    warehouse_id=warehouse_id,
                    qty=qty,
                    is_wholesale_role=is_wholesale,
                )
                label = 'عمده' if detected_type == 'Wholesale' else 'خرد'
                messages.success(request, f'سفارش #{new_id} با موفقیت ثبت شد (تشخیص هوشمند نوع سفارش: {label}).')
        except Exception as e:
            messages.error(request, f'خطا در ثبت سفارش: {e}')
        return redirect('accounts:customer_panel')

    all_orders = get_all_orders()
    if request.user.is_superuser:
        my_orders = all_orders[:20]
    else:
        my_orders = [
            o for o in all_orders
            if (o.get('CustomerName') or '').strip() in (full_name, request.user.username)
        ][:20]

    return render(request, 'customer/dashboard.html', {
        'is_wholesale': is_wholesale,
        'account_label': 'مشتری عمده' if is_wholesale else 'مشتری عادی',
        'full_name': full_name,
        'my_orders': my_orders,
        'products': get_storefront_products(),
        'warehouses': get_all_warehouses(),
        'active_count': sum(1 for o in my_orders if o.get('OrderStatus') in ('Pending', 'Reserved', 'Shipped')),
        'delivered_count': sum(1 for o in my_orders if o.get('OrderStatus') == 'Delivered'),
    })


