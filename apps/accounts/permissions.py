from functools import wraps
from django.contrib import messages
from django.contrib.auth.models import Group
from django.shortcuts import redirect

ROLE_SUPER_ADMIN = 'SuperAdmin'
ROLE_HQ_MANAGER = 'HQManager'
ROLE_BRANCH_MANAGER = 'BranchManager'
ROLE_COURIER = 'Courier'
ROLE_RETAIL_CUSTOMER = 'RetailCustomer'
ROLE_WHOLESALE_CUSTOMER = 'WholesaleCustomer'

ALL_ROLES = [
    ROLE_SUPER_ADMIN,
    ROLE_HQ_MANAGER,
    ROLE_BRANCH_MANAGER,
    ROLE_COURIER,
    ROLE_RETAIL_CUSTOMER,
    ROLE_WHOLESALE_CUSTOMER,
]

ROLE_LABELS = {
    ROLE_SUPER_ADMIN: 'ادمین کل',
    ROLE_HQ_MANAGER: 'مدیر کل / ستاد',
    ROLE_BRANCH_MANAGER: 'مدیر شعبه',
    ROLE_COURIER: 'پیک',
    ROLE_RETAIL_CUSTOMER: 'مشتری عادی',
    ROLE_WHOLESALE_CUSTOMER: 'مشتری عمده',
}


def ensure_default_groups():
    """اطمینان از وجود تمام گروه‌های استاندارد سیستم در دیتابیس."""
    for role_name in ALL_ROLES:
        Group.objects.get_or_create(name=role_name)


def get_user_role(user):
    """استخراج نقش اصلی کاربر بر اساس superuser یا عضویت در گروه‌های جنگو."""
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return ROLE_SUPER_ADMIN

    user_groups = set(user.groups.values_list('name', flat=True))
    for role in ALL_ROLES:
        if role in user_groups:
            return role
    return None


def role_required(*allowed_roles):
    """دکوراتور کنترل دسترسی مبتنی بر نقش (RBAC)."""
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                messages.warning(request, 'لطفاً ابتدا وارد حساب کاربری خود شوید.')
                return redirect('accounts:login')

            user_role = get_user_role(request.user)
            if request.user.is_superuser or user_role in allowed_roles:
                return view_func(request, *args, **kwargs)

            messages.error(request, 'شما دسترسی لازم برای مشاهده این بخش را ندارید.')
            return redirect('accounts:role_redirect')

        return _wrapped_view
    return decorator
