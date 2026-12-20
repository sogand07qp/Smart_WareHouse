from django.urls import path
from . import views

app_name = 'inventory'

urlpatterns = [
    path('batches/', views.batch_list, name='batches'),
    path('transfer/', views.transfer_view, name='transfer'),
    path('api/batches/', views.api_batches, name='api_batches'),
]
