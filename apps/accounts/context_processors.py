from .permissions import get_user_role

ROLE_LABELS = {
    'SuperAdmin': 'مدیر ارشد سیستم',
    'HQManager': 'مدیر کل انبارها',
    'BranchManager': 'مدیر انبار شعبه',
    'Courier': 'پیک و ناوگان',
    'Customer': 'مشتری (خرد / عمده)',
}


def role_context(request):
    role = get_user_role(request.user)
    return {
        'user_role': role,
        'user_role_label': ROLE_LABELS.get(role, 'کاربر مهمان'),
    }
