import json
from django.shortcuts import render
from core.db_service import (
    get_warehouse_stock_summary,
    get_courier_sla_performance,
    get_order_status_overview,
    get_expiring_batches,
)


def index(request):
    stock_summary = get_warehouse_stock_summary()
    courier_sla = get_courier_sla_performance()
    order_overview = get_order_status_overview()
    expiring_batches = get_expiring_batches(30)

    # محاسبه شاخص‌های کلیدی (KPI)
    total_physical = sum(row.get('HealthyPhysicalQty') or 0 for row in stock_summary)
    total_available = sum(row.get('AvailableQty') or 0 for row in stock_summary)
    total_penalty = sum(float(row.get('TotalPenaltyAmount') or 0) for row in courier_sla)
    total_orders = sum(row.get('OrderCount') or 0 for row in order_overview)

    # داده‌های نمودار عملکرد پیک‌ها (SLA)
    courier_labels = [row.get('CourierName', '') for row in courier_sla]
    courier_penalties = [float(row.get('TotalPenaltyAmount') or 0) for row in courier_sla]

    # داده‌های نمودار وضعیت سفارش‌ها
    status_counts = {}
    for row in order_overview:
        status = row.get('OrderStatus', 'نامشخص')
        status_counts[status] = status_counts.get(status, 0) + (row.get('OrderCount') or 0)

    context = {
        'total_physical': total_physical,
        'total_available': total_available,
        'total_penalty': total_penalty,
        'total_orders': total_orders,
        'expiring_count': len(expiring_batches),
        'stock_summary': stock_summary,
        'courier_sla': courier_sla,
        'order_overview': order_overview,
        'expiring_batches': expiring_batches[:10],
        'courier_labels_json': json.dumps(courier_labels, ensure_ascii=False),
        'courier_penalties_json': json.dumps(courier_penalties),
        'status_labels_json': json.dumps(list(status_counts.keys()), ensure_ascii=False),
        'status_values_json': json.dumps(list(status_counts.values())),
    }
    return render(request, 'dashboard/index.html', context)

from django.http import JsonResponse


def api_summary(request):
    """خروجی JSON برای داشبورد مدیریتی (مناسب تست API و مصرف فرانت‌اند)"""
    stock_summary = get_warehouse_stock_summary()
    courier_sla = get_courier_sla_performance()
    order_overview = get_order_status_overview()
    expiring_batches = get_expiring_batches(30)

    data = {
        'kpis': {
            'total_physical': sum(r.get('HealthyPhysicalQty') or 0 for r in stock_summary),
            'total_available': sum(r.get('AvailableQty') or 0 for r in stock_summary),
            'total_orders': sum(r.get('OrderCount') or 0 for r in order_overview),
            'expiring_batches_30d': len(expiring_batches),
            'total_sla_penalty': sum(float(r.get('TotalPenaltyAmount') or 0) for r in courier_sla),
        },
        'stock_summary': stock_summary,
        'courier_sla': courier_sla,
        'order_overview': order_overview,
    }
    return JsonResponse(data, safe=False, json_dumps_params={'ensure_ascii': False, 'default': str})
