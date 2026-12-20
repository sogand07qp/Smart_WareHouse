from django.shortcuts import render, redirect
from django.contrib import messages
from core.db_service import (
    get_all_orders,
    reserve_order_fefo,
    deliver_order_check_sla,
    cancel_order_release_stock,
)


def order_list(request):
    orders = get_all_orders()
    return render(request, 'orders/order_list.html', {'orders': orders})


def order_reserve(request, order_id):
    if request.method == 'POST':
        try:
            reserve_order_fefo(order_id)
            messages.success(request, f'سفارش شماره {order_id} با الگوریتم FEFO با موفقیت رزرو شد.')
        except Exception as e:
            messages.error(request, f'خطا در رزرو سفارش {order_id}: {e}')
    return redirect('orders:list')


def order_deliver(request, order_id):
    if request.method == 'POST':
        try:
            deliver_order_check_sla(order_id)
            messages.success(request, f'تحویل سفارش شماره {order_id} ثبت شد و SLA بررسی گردید.')
        except Exception as e:
            messages.error(request, f'خطا در ثبت تحویل سفارش {order_id}: {e}')
    return redirect('orders:list')


def order_cancel(request, order_id):
    if request.method == 'POST':
        try:
            cancel_order_release_stock(order_id)
            messages.warning(request, f'سفارش شماره {order_id} لغو شد و موجودی رزروشده آزاد گردید.')
        except Exception as e:
            messages.error(request, f'خطا در لغو سفارش {order_id}: {e}')
    return redirect('orders:list')

from django.http import JsonResponse


def api_orders(request):
    orders = get_all_orders()
    return JsonResponse(
        {'count': len(orders), 'orders': orders},
        safe=False,
        json_dumps_params={'ensure_ascii': False, 'default': str},
    )
