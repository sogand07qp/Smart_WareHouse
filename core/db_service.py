from django.db import connection


def fetch_all_dicts(query, params=None):
    """اجرای کوئری SELECT و برگرداندن خروجی به شکل لیست از دیکشنری‌ها"""
    with connection.cursor() as cursor:
        cursor.execute(query, params or [])
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def execute_sp(proc_name, params=None):
    """اجرای Stored Procedure با پارامترهای ورودی"""
    params = params or []
    placeholders = ', '.join(['%s'] * len(params))
    sql = f"EXEC {proc_name} {placeholders}" if params else f"EXEC {proc_name}"
    with connection.cursor() as cursor:
        cursor.execute(sql, params)


# ===========================
# ۱. ویوهای داشبورد و گزارش‌ها
# ===========================
def get_warehouse_stock_summary():
    return fetch_all_dicts(
        "SELECT * FROM dbo.vw_WarehouseStockSummary ORDER BY WarehouseCode, SKU"
    )


def get_courier_sla_performance():
    return fetch_all_dicts(
        "SELECT * FROM dbo.vw_CourierSLAPerformance ORDER BY TotalPenaltyAmount DESC"
    )


def get_order_status_overview():
    return fetch_all_dicts(
        "SELECT * FROM dbo.vw_OrderStatusOverview ORDER BY WarehouseName, CustomerType, OrderStatus"
    )


# ===========================
# ۲. توابع (UDF)
# ===========================
def get_available_stock(warehouse_id, product_id):
    rows = fetch_all_dicts(
        "SELECT dbo.fn_GetAvailableStock(%s, %s) AS AvailableQty",
        [warehouse_id, product_id],
    )
    return rows[0]['AvailableQty'] if rows else 0


def get_expiring_batches(days_ahead=30):
    return fetch_all_dicts(
        "SELECT * FROM dbo.fn_GetExpiringBatches(%s) ORDER BY DaysToExpiry ASC",
        [days_ahead],
    )


# ===========================
# ۳. رویه‌های ذخیره‌شده (SP)
# ===========================
def reserve_order_fefo(order_id):
    execute_sp("dbo.sp_ReserveOrderStock_FEFO", [order_id])


def deliver_order_check_sla(order_id):
    execute_sp("dbo.sp_DeliverOrder_CheckSLA", [order_id])


def transfer_stock(source_wh_id, dest_wh_id, product_id, qty):
    execute_sp(
        "dbo.sp_TransferStockBetweenWarehouses",
        [source_wh_id, dest_wh_id, product_id, qty],
    )


def cancel_order_release_stock(order_id):
    execute_sp("dbo.sp_CancelOrder_ReleaseStock", [order_id])

# ===========================
# ۴. لیست‌های کمکی برای فرم‌ها
# ===========================
def get_all_warehouses():
    return fetch_all_dicts(
        "SELECT WarehouseID, WarehouseCode, WarehouseName FROM dbo.Warehouses ORDER BY WarehouseCode"
    )


def get_all_products():
    return fetch_all_dicts(
        "SELECT ProductID, SKU, ProductName FROM dbo.Products ORDER BY SKU"
    )
