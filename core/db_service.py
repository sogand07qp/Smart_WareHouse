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

# ===========================
# ۵. لیست سفارش‌ها
# ===========================
def get_all_orders():
    return fetch_all_dicts("""
        SELECT
            o.OrderID,
            o.CustomerName,
            o.DestinationCity,
            w.WarehouseName,
            c.CourierName,
            o.CustomerType,
            o.OrderStatus,
            o.RequiredDeliveryDate,
            o.DeliveredAt
        FROM dbo.Orders o
        LEFT JOIN dbo.Warehouses w ON o.SourceWarehouseID = w.WarehouseID
        LEFT JOIN dbo.Couriers c ON o.CourierID = c.CourierID
        ORDER BY o.OrderID DESC
    """)

# ===========================
# ۶. لاگ‌ها و هشدارهای حسابرسی (Audit - Read Only)
# ===========================
def get_stock_movements(limit=100):
    return fetch_all_dicts(f"""
        SELECT TOP {int(limit)}
            m.MovementID,
            m.BatchID,
            fw.WarehouseName AS FromWarehouse,
            tw.WarehouseName AS ToWarehouse,
            m.MovementType,
            m.Qty,
            m.RelatedOrderID,
            m.MovementDate
        FROM dbo.StockMovements m
        LEFT JOIN dbo.Warehouses fw ON m.FromWarehouseID = fw.WarehouseID
        LEFT JOIN dbo.Warehouses tw ON m.ToWarehouseID = tw.WarehouseID
        ORDER BY m.MovementID DESC
    """)


def get_sla_breach_logs(limit=100):
    return fetch_all_dicts(f"""
        SELECT TOP {int(limit)}
            l.BreachID,
            l.OrderID,
            c.CourierName,
            l.DelayHours,
            l.PenaltyAmount,
            l.Severity,
            l.LoggedAt
        FROM dbo.SLABreachLogs l
        LEFT JOIN dbo.Couriers c ON l.CourierID = c.CourierID
        ORDER BY l.BreachID DESC
    """)


def get_restock_alerts(limit=100):
    return fetch_all_dicts(f"""
        SELECT TOP {int(limit)} *
        FROM dbo.RestockAlerts
        ORDER BY 1 DESC
    """)

# ===========================
# ۷. عملیات پیشرفته و هوشمند (پیشنهاد انتقال، کاتالوگ، ضایعات، ثبت سفارش)
# ===========================
def add_product(sku, product_name):
    """افزودن کالای جدید به کاتالوگ مرکزی (پنل HQ)."""
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO dbo.Products (SKU, ProductName) VALUES (%s, %s)",
            [sku.strip(), product_name.strip()],
        )


def create_customer_order(customer_name, dest_city, warehouse_id, qty, is_wholesale_role=False):
    """
    ثبت سفارش جدید در dbo.Orders با تشخیص هوشمند نوع سفارش (خرد / عمده):
    - اگر کاربر عمده‌فروش باشد یا تعداد اقلام >= 10 باشد -> Wholesale
    - در غیر این صورت -> Retail
    """
    customer_type = 'Wholesale' if (is_wholesale_role or int(qty) >= 10) else 'Retail'
    with connection.cursor() as cursor:
        cursor.execute("""
            INSERT INTO dbo.Orders
                (CustomerName, DestinationCity, SourceWarehouseID, CustomerType, OrderStatus, RequiredDeliveryDate)
            VALUES
                (%s, %s, %s, %s, 'Pending', DATEADD(HOUR, 24, GETDATE()));
            SELECT SCOPE_IDENTITY();
        """, [customer_name, dest_city, int(warehouse_id), customer_type])
        row = cursor.fetchone()
        new_id = int(row[0]) if row and row[0] is not None else None
    return new_id, customer_type


def mark_batch_expired_waste(batch_id):
    """ثبت ضایعات برای بچ منقضی‌شده و ثبت ردپای آن در StockMovements."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT WarehouseID, AvailableQty FROM dbo.ProductBatches WHERE BatchID = %s",
            [int(batch_id)],
        )
        row = cursor.fetchone()
        if not row:
            raise ValueError("بچ موردنظر در دیتابیس پیدا نشد.")
        wh_id, avail_qty = row[0], int(row[1] or 0)
        if avail_qty <= 0:
            raise ValueError("موجودی آزاد این بچ قبلاً صفر شده است.")

        cursor.execute(
            "UPDATE dbo.ProductBatches SET AvailableQty = 0, PhysicalQty = PhysicalQty - %s WHERE BatchID = %s",
            [avail_qty, int(batch_id)],
        )
        cursor.execute("""
            INSERT INTO dbo.StockMovements
                (BatchID, FromWarehouseID, ToWarehouseID, MovementType, Qty, MovementDate)
            VALUES
                (%s, %s, NULL, 'Waste', %s, GETDATE())
        """, [int(batch_id), wh_id, avail_qty])
    return avail_qty


def get_proactive_transfer_suggestions(days_ahead=30):
    """
    پیشنهاد هوشمند انتقال پیشگیرانه:
    بچ‌های نزدیک به انقضا را با انبارهایی که کمترین موجودی را دارند جفت می‌کند.
    """
    expiring = get_expiring_batches(days_ahead)
    warehouses = get_all_warehouses()
    suggestions = []
    for b in expiring[:10]:
        src_name = (b.get('WarehouseName') or '').strip()
        target = next((w for w in warehouses if (w.get('WarehouseName') or '').strip() != src_name), None)
        if target:
            suggestions.append({
                'BatchID': b.get('BatchID'),
                'ProductName': b.get('ProductName'),
                'FromWarehouse': src_name,
                'ToWarehouse': target.get('WarehouseName'),
                'DaysToExpiry': b.get('DaysToExpiry'),
                'Qty': b.get('AvailableQty', 0),
            })
    return suggestions

# ===========================
# ۸. دریافت اطلاعات کامل محصولات برای ویترین فروشگاه (متصل به دیتابیس + FEFO)
# ===========================
def get_storefront_products():
    """
    خواندن خودکار اطلاعات محصولات برای ویترین فروشگاه:
    نام واقعی جدول بچ‌ها (در صورت وجود) را از INFORMATION_SCHEMA پیدا می‌کند
    تا هیچ‌گاه خطای Invalid object name رخ ندهد.
    """
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT TABLE_NAME, COLUMN_NAME
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = 'dbo'
        """)
        tables = {}
        for tbl, col in cursor.fetchall():
            tables.setdefault(tbl, {})[col.lower()] = col

        p_cols = tables.get('Products', {})
        if not p_cols:
            return []

        def pick(col_map, *candidates):
            for c in candidates:
                if c.lower() in col_map:
                    return col_map[c.lower()]
            return None

        price_col = pick(p_cols, 'UnitPrice', 'Price', 'SalePrice', 'RetailPrice')
        maker_col = pick(p_cols, 'Manufacturer', 'Brand', 'SupplierName', 'CompanyName')

        price_expr = f"p.[{price_col}]" if price_col else "NULL"
        maker_expr = f"p.[{maker_col}]" if maker_col else "NULL"

        # پیدا کردن خودکار جدول بچ‌ها (هر جدولی غیر از Products که ProductID و تاریخ انقضا داشته باشد)
        batch_table = None
        prod_date_col = None
        exp_date_col = None
        avail_col = None
        batch_id_col = None

        for tbl_name, col_map in tables.items():
            if tbl_name.lower() == 'products':
                continue
            if 'productid' in col_map:
                exp_c = pick(col_map, 'ExpirationDate', 'ExpiryDate', 'ExpDate')
                if exp_c:
                    batch_table = tbl_name
                    exp_date_col = exp_c
                    prod_date_col = pick(col_map, 'ProductionDate', 'ManufactureDate', 'ProdDate', 'CreatedAt')
                    avail_col = pick(col_map, 'AvailableQty', 'Qty', 'Quantity', 'StockQty')
                    batch_id_col = pick(col_map, 'BatchID', 'ID')
                    break

        if batch_table:
            prod_expr = f"b.[{prod_date_col}]" if prod_date_col else "NULL"
            exp_expr = f"b.[{exp_date_col}]" if exp_date_col else "NULL"
            avail_expr = f"b.[{avail_col}]" if avail_col else "0"
            order_col = exp_date_col or batch_id_col or 'ProductID'

            query = f"""
                SELECT
                    p.ProductID,
                    p.SKU,
                    p.ProductName,
                    {price_expr} AS UnitPrice,
                    {maker_expr} AS Manufacturer,
                    {prod_expr} AS ProductionDate,
                    {exp_expr} AS ExpirationDate,
                    {avail_expr} AS AvailableQty
                FROM dbo.Products p
                OUTER APPLY (
                    SELECT TOP 1 *
                    FROM dbo.[{batch_table}] b
                    WHERE b.ProductID = p.ProductID
                    ORDER BY b.[{order_col}] ASC
                ) b
                ORDER BY p.ProductID ASC
            """
        else:
            # اگر جدول بچ مجزایی نبود، مستقیم از خود Products می‌خواند
            query = f"""
                SELECT
                    p.ProductID,
                    p.SKU,
                    p.ProductName,
                    {price_expr} AS UnitPrice,
                    {maker_expr} AS Manufacturer,
                    NULL AS ProductionDate,
                    NULL AS ExpirationDate,
                    0 AS AvailableQty
                FROM dbo.Products p
                ORDER BY p.ProductID ASC
            """

        cursor.execute(query)
        columns = [c[0] for c in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]
