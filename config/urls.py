from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('apps.accounts.urls')),
    path('', include('apps.dashboard.urls')),
    path('inventory/', include('apps.inventory.urls')),
    path('orders/', include('apps.orders.urls')),
    path('audit/', include('apps.audit.urls')),
]


from apps.accounts import api_cart
urlpatterns += [
    path("accounts/cart/", api_cart.customer_cart, name="customer_cart"),
    path("accounts/api/addresses/", api_cart.api_customer_addresses, name="api_customer_addresses"),
    path("accounts/api/orders/create/", api_cart.api_create_order, name="api_create_order"),
]

urlpatterns += [path('accounts/profile/', api_cart.customer_profile, name='customer_profile')]



from apps.accounts import api_profile
urlpatterns += [
    path("accounts/api/profile/update/", api_profile.api_profile_update, name="api_profile_update"),
    path("accounts/api/profile/password/", api_profile.api_change_password, name="api_change_password"),
    path("accounts/api/orders/", api_profile.api_my_orders, name="api_my_orders"),
    path("accounts/api/addresses/<int:addr_id>/", api_profile.api_delete_address, name="api_delete_address"),
]


from apps.accounts import api_auth_quick
urlpatterns += [
    path("accounts/quick-login/<str:role_key>/", api_auth_quick.quick_demo_login, name="quick_demo_login"),
    path("accounts/api/phone-login/", api_auth_quick.phone_login_api, name="phone_login_api"),
]

urlpatterns += [path('accounts/api/phone-register/', api_auth_quick.phone_register_api, name='phone_register_api')]


urlpatterns += [path('accounts/api/send-otp/', api_auth_quick.send_otp_api, name='send_otp_api')]


from apps.accounts import api_rbac
urlpatterns += [
    path("accounts/api/rbac/users/", api_rbac.api_rbac_users, name="api_rbac_users"),
]

urlpatterns += [
    path("accounts/api/rbac/users/create/", api_rbac.api_rbac_create_user, name="api_rbac_create_user"),
    path("accounts/api/rbac/users/<int:user_id>/update/", api_rbac.api_rbac_update_user, name="api_rbac_update_user"),
    path("accounts/api/rbac/users/<int:user_id>/delete/", api_rbac.api_rbac_delete_user, name="api_rbac_delete_user"),
]

urlpatterns += [
    path("accounts/api/rbac/users/export/", api_rbac.api_rbac_export_csv, name="api_rbac_export_csv"),
    path("accounts/api/rbac/users/<int:user_id>/force-logout/", api_rbac.api_rbac_force_logout, name="api_rbac_force_logout"),
    path("accounts/api/rbac/audit-logs/", api_rbac.api_rbac_audit_logs, name="api_rbac_audit_logs"),
]

urlpatterns += [
    path("accounts/api/warehouses/active-tree/", api_rbac.api_warehouses_active_tree, name="api_warehouses_active_tree"),
]

urlpatterns += [
    path("accounts/api/warehouses/<int:warehouse_id>/detail/", api_rbac.api_warehouse_detail, name="api_warehouse_detail"),
    path("accounts/api/warehouses/<int:warehouse_id>/update/", api_rbac.api_warehouse_update, name="api_warehouse_update"),
]

urlpatterns += [
    path("accounts/api/hq/analytics/", api_rbac.api_hq_analytics, name="api_hq_analytics"),
]

urlpatterns += [
    path("accounts/api/hq/operations/", api_rbac.api_hq_operations, name="api_hq_operations"),
    path("accounts/api/hq/restock/", api_rbac.api_hq_restock, name="api_hq_restock"),
]