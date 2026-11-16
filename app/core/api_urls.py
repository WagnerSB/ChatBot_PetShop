from django.urls import path

from . import api_views

urlpatterns = [
    path("catalog/", api_views.catalog, name="api-catalog"),
    path("categories/", api_views.category_list, name="api-category-list"),
    path("products/", api_views.product_list, name="api-product-list"),
    path("products/<int:pk>/", api_views.product_detail, name="api-product-detail"),
    path("services/", api_views.service_list, name="api-service-list"),
    path("services/<int:pk>/", api_views.service_detail, name="api-service-detail"),
    path("add-ons/", api_views.add_on_list, name="api-add-on-list"),
    path("hotel-rates/", api_views.hotel_rate_list, name="api-hotel-rate-list"),
]
