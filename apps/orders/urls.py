from django.urls import path
from . import views

app_name = 'orders'

urlpatterns = [
    path('', views.order_list, name='list'),
    path('<int:order_id>/reserve/', views.order_reserve, name='reserve'),
    path('<int:order_id>/deliver/', views.order_deliver, name='deliver'),
    path('<int:order_id>/cancel/', views.order_cancel, name='cancel'),
    path('api/list/', views.api_orders, name='api_orders'),
]
