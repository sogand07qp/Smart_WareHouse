from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('redirect/', views.role_redirect, name='role_redirect'),
    path('branch/', views.branch_panel, name='branch_panel'),
    path('courier/', views.courier_panel, name='courier_panel'),
    path('admin-panel/', views.admin_panel, name='admin_panel'),
    path('hq-panel/', views.hq_panel, name='hq_panel'),
    path('customer-panel/', views.customer_panel, name='customer_panel'),
]
