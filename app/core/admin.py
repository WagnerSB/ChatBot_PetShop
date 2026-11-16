from django.contrib import admin

from .models import (
    HotelRate,
    Product,
    ProductCategory,
    Service,
    ServiceAddOn,
    ServicePrice,
)


@admin.register(ProductCategory)
class ProductCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "brand",
        "price",
        "stock_quantity",
        "is_active",
    )
    list_filter = ("category", "is_active")
    search_fields = ("name", "brand")


class ServicePriceInline(admin.TabularInline):
    model = ServicePrice
    extra = 0


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("name", "service_type", "duration_minutes", "is_active")
    list_filter = ("service_type", "is_active")
    search_fields = ("name",)
    inlines = (ServicePriceInline,)


@admin.register(ServicePrice)
class ServicePriceAdmin(admin.ModelAdmin):
    list_display = (
        "service",
        "pet_size",
        "price",
        "is_active",
    )
    list_filter = ("service", "pet_size", "is_active")
    search_fields = ("service__name",)


@admin.register(ServiceAddOn)
class ServiceAddOnAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "duration_minutes", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)
    filter_horizontal = ("services",)


@admin.register(HotelRate)
class HotelRateAdmin(admin.ModelAdmin):
    list_display = ("pet_size", "daily_price", "is_active", "updated_at")
    list_filter = ("pet_size", "is_active")
