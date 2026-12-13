from django.urls import path
from . import views
urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('collect/', views.collect_now, name='collect'),
    path('products/new/', views.product_edit, name='product_new'),
    path('products/<int:pk>/', views.product_detail, name='product_detail'),
    path('products/<int:pk>/edit/', views.product_edit, name='product_edit'),
    path('products/<int:product_pk>/offers/new/', views.offer_edit, name='offer_new'),
    path('products/<int:product_pk>/offers/<int:pk>/', views.offer_edit, name='offer_edit'),
    path('history/', views.history, name='history'),
    path('schedule/', views.schedule_edit, name='schedule'),
]
