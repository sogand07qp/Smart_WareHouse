from django.shortcuts import render, redirect
from django.contrib import messages
from core.db_service import (
    get_expiring_batches,
    get_all_warehouses,
    get_all_products,
    transfer_stock,
)


def batch_list(request):
    days = int(request.GET.get('days', 30))
    batches = get_expiring_batches(days)
    return render(request, 'inventory/batch_list.html', {
        'batches': batches,
        'days': days,
    })


def transfer_view(request):
    warehouses = get_all_warehouses()
    products = get_all_products()

    if request.method == 'POST':
        try:
            source_id = int(request.POST.get('source_wh'))
            dest_id = int(request.POST.get('dest_wh'))
            product_id = int(request.POST.get('product_id'))
            qty = int(request.POST.get('qty'))

            if source_id == dest_id:
                messages.warning(request, 'انبار مبدا و مقصد نمی‌توانند یکسان باشند.')
            elif qty <= 0:
                messages.warning(request, 'تعداد انتقال باید بیشتر از صفر باشد.')
            else:
                transfer_stock(source_id, dest_id, product_id, qty)
                messages.success(request, f'انتقال {qty} عدد با موفقیت انجام شد (sp_TransferStockBetweenWarehouses).')
                return redirect('inventory:batches')
        except Exception as e:
            messages.error(request, f'خطا در انتقال موجودی: {e}')

    return render(request, 'inventory/transfer_form.html', {
        'warehouses': warehouses,
        'products': products,
    })

from django.http import JsonResponse


def api_batches(request):
    days = int(request.GET.get('days', 30))
    batches = get_expiring_batches(days)
    return JsonResponse(
        {'days': days, 'count': len(batches), 'batches': batches},
        safe=False,
        json_dumps_params={'ensure_ascii': False, 'default': str},
    )
