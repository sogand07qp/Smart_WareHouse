from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group, User


class Command(BaseCommand):
    help = 'ایجاد ۵ نقش کاربری اصلی و حساب‌های دمو برای سامانه انبار هوشمند'

    def handle(self, *args, **options):
        roles = ['SuperAdmin', 'HQManager', 'BranchManager', 'Courier', 'Customer']
        for role in roles:
            Group.objects.get_or_create(name=role)

        demo_users = [
            ('superadmin', 'SuperAdmin', 'مدیر ارشد سیستم', True),
            ('hqmanager', 'HQManager', 'مدیر کل انبارها', False),
            ('branchmgr', 'BranchManager', 'مدیر انبار شعبه', False),
            ('courier1', 'Courier', 'پیک ناوگان', False),
            ('customer1', 'Customer', 'فروشگاه زنجیره‌ای نمونه', False),
        ]

        for username, role_name, first_name, is_super in demo_users:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={'first_name': first_name, 'is_staff': is_super, 'is_superuser': is_super},
            )
            if created:
                user.set_password('Pass@1234')
                user.save()
            group = Group.objects.get(name=role_name)
            user.groups.add(group)
            self.stdout.write(self.style.SUCCESS(f'کاربر {username} ({role_name}) آماده است'))
