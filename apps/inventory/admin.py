from django.contrib import admin
from .models import Warehouse, Product


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Warehouse)
class WarehouseAdmin(ReadOnlyAdmin):
    list_display = ('warehouse_id', 'warehouse_code', 'warehouse_name')
    search_fields = ('warehouse_code', 'warehouse_name')


@admin.register(Product)
class ProductAdmin(ReadOnlyAdmin):
    list_display = ('product_id', 'sku', 'product_name')
    search_fields = ('sku', 'product_name')
