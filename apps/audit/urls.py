from django.urls import path
from . import views

app_name = 'audit'

urlpatterns = [
    path('', views.audit_dashboard, name='index'),
    path('api/logs/', views.api_audit, name='api_audit'),
]
