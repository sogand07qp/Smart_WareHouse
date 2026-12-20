from django.shortcuts import render
from core.db_service import (
    get_stock_movements,
    get_sla_breach_logs,
    get_restock_alerts,
)


def audit_dashboard(request):
    movements = get_stock_movements(100)
    sla_logs = get_sla_breach_logs(100)
    restock_alerts = get_restock_alerts(100)

    context = {
        'movements': movements,
        'sla_logs': sla_logs,
        'restock_alerts': restock_alerts,
    }
    return render(request, 'audit/index.html', context)
