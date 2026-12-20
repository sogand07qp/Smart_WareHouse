from django.db import models


class Warehouse(models.Model):
    warehouse_id = models.IntegerField(primary_key=True, db_column='WarehouseID')
    warehouse_code = models.CharField(max_length=50, db_column='WarehouseCode')
    warehouse_name = models.CharField(max_length=200, db_column='WarehouseName')

    class Meta:
        managed = False
        db_table = 'Warehouses'
        verbose_name = 'انبار'
        verbose_name_plural = 'انبارها'

    def __str__(self):
        return f"{self.warehouse_code} - {self.warehouse_name}"


class Product(models.Model):
    product_id = models.IntegerField(primary_key=True, db_column='ProductID')
    sku = models.CharField(max_length=50, db_column='SKU')
    product_name = models.CharField(max_length=200, db_column='ProductName')

    class Meta:
        managed = False
        db_table = 'Products'
        verbose_name = 'کالا'
        verbose_name_plural = 'کالاها'

    def __str__(self):
        return f"{self.sku} - {self.product_name}"
