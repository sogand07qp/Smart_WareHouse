# ۱. حذف فایل موقت تست دیتابیس (اگر هنوز وجود دارد) تا وارد ریپازیتوری نشود
if (Test - Path "check_db.py") {Remove-Item "check_db.py" -Force}

# ۲. بررسی وضعیت فایل‌های تغییریافته
git
status

# ۳. اضافه کردن همه‌ی تغییرات، ثبت کامیت و پوش به گیت‌هاب
git
add.
git
commit - m
"feat: add HQ PipeNet-style analytics, operations tabs (expiry/restock, branches, SLA) and admin warehouse edit modal"
git
push
from django.conf import settings
from django.db import models

# Create your models here.


class CustomerAddress(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="customer_addresses",
    )
    title = models.CharField(max_length=100, verbose_name="عنوان آدرس")
    full_address = models.TextField(verbose_name="نشانی دقیق")
    city = models.CharField(max_length=80, blank=True, default="")
    zone = models.CharField(max_length=80, blank=True, default="")
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_default", "-created_at"]

    def __str__(self):
        return f"{self.title} - {self.user}"


class CustomerOrder(models.Model):
    STATUS_CHOICES = [
        ("pending", "در انتظار پرداخت"),
        ("paid", "پرداخت‌شده"),
        ("processing", "در حال آماده‌سازی"),
        ("shipped", "ارسال‌شده"),
        ("delivered", "تحویل‌شده"),
        ("cancelled", "لغو‌شده"),
    ]
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="customer_orders",
    )
    address = models.ForeignKey(
        CustomerAddress,
        on_delete=models.SET_NULL,
        null=True,
        related_name="orders",
    )
    internal_warehouse_code = models.CharField(max_length=64, blank=True, default="")
    total_amount = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="paid")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order #{self.id} - {self.user} ({self.total_amount})"


class CustomerOrderItem(models.Model):
    order = models.ForeignKey(
        CustomerOrder,
        on_delete=models.CASCADE,
        related_name="items",
    )
    sku = models.CharField(max_length=50)
    product_name = models.CharField(max_length=200)
    unit_price = models.DecimalField(max_digits=12, decimal_places=0)
    quantity = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f"{self.product_name} × {self.quantity}"


class RBACAuditLog(models.Model):
    ACTION_CHOICES = [
        ("CREATE", "ایجاد کاربر"),
        ("UPDATE", "ویرایش / تغییر نقش"),
        ("DELETE", "حذف کاربر"),
        ("FORCE_LOGOUT", "خروج اجباری"),
    ]
    actor = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rbac_actions_done",
        verbose_name="مدیر انجام‌دهنده",
    )
    target_phone = models.CharField(max_length=50, verbose_name="شماره / نام کاربری هدف")
    target_name = models.CharField(max_length=150, blank=True, default="", verbose_name="نام کاربر هدف")
    action = models.CharField(max_length=20, choices=ACTION_CHOICES, verbose_name="نوع عملیات")
    details = models.TextField(blank=True, default="", verbose_name="جزئیات تغییر")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "لاگ تغییرات دسترسی"
        verbose_name_plural = "لاگ‌های تغییرات دسترسی"

    def __str__(self):
        return f"{self.get_action_display()} - {self.target_phone}"


class StaffWarehouseProfile(models.Model):
    user = models.OneToOneField(
        "auth.User",
        on_delete=models.CASCADE,
        related_name="staff_profile",
        verbose_name="کاربر پرسنل",
    )
    active_warehouse = models.CharField(
        max_length=120,
        blank=True,
        default="انبار مرکزی",
        verbose_name="انبار فعال",
    )
    department = models.CharField(
        max_length=120,
        blank=True,
        default="عملیات و توزیع",
        verbose_name="بخش / دپارتمان",
    )
    accessible_warehouses = models.TextField(
        blank=True,
        default="انبار مرکزی",
        verbose_name="انبارهای دارای دسترسی (جداشده با کاما)",
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} - {self.active_warehouse}"
