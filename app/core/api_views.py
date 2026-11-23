from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET

from .models import HotelRate, Product, ProductCategory, Service, ServiceAddOn
from .serializers import (
    serialize_add_on,
    serialize_category,
    serialize_hotel_rate,
    serialize_product,
    serialize_service,
)


def read_only(view):
    """Aceita somente GET e dispensa CSRF, pois a view não altera dados."""
    return csrf_exempt(require_GET(view))


def _json_response(data, *, safe=True, status=200):
    return JsonResponse(
        data,
        safe=safe,
        status=status,
        json_dumps_params={"ensure_ascii": False},
    )


def _add_ons_with_services():
    return list(ServiceAddOn.objects.prefetch_related("services").all())


def _services_with_prices():
    return Service.objects.prefetch_related("prices").all()


@read_only
def catalog(request):
    add_ons = _add_ons_with_services()
    return _json_response(
        {
            "categories": [
                serialize_category(category)
                for category in ProductCategory.objects.all()
            ],
            "products": [
                serialize_product(product)
                for product in Product.objects.select_related("category").all()
            ],
            "services": [
                serialize_service(service, add_ons)
                for service in _services_with_prices()
            ],
            "add_ons": [serialize_add_on(add_on) for add_on in add_ons],
            "hotel_rates": [
                serialize_hotel_rate(rate) for rate in HotelRate.objects.all()
            ],
        }
    )


@read_only
def category_list(request):
    categories = ProductCategory.objects.all()
    return _json_response(
        [serialize_category(category) for category in categories],
        safe=False,
    )


@read_only
def product_list(request):
    products = Product.objects.select_related("category").all()
    return _json_response(
        [serialize_product(product) for product in products],
        safe=False,
    )


@read_only
def product_detail(request, pk):
    product = Product.objects.select_related("category").filter(pk=pk).first()
    if product is None:
        return _json_response({"detail": "Product not found."}, status=404)
    return _json_response(serialize_product(product))


@read_only
def service_list(request):
    add_ons = _add_ons_with_services()
    return _json_response(
        [
            serialize_service(service, add_ons)
            for service in _services_with_prices()
        ],
        safe=False,
    )


@read_only
def service_detail(request, pk):
    service = Service.objects.prefetch_related("prices").filter(pk=pk).first()
    if service is None:
        return _json_response({"detail": "Service not found."}, status=404)

    return _json_response(serialize_service(service, _add_ons_with_services()))


@read_only
def add_on_list(request):
    add_ons = _add_ons_with_services()
    return _json_response(
        [serialize_add_on(add_on) for add_on in add_ons],
        safe=False,
    )


@read_only
def hotel_rate_list(request):
    rates = HotelRate.objects.all()
    return _json_response(
        [serialize_hotel_rate(rate) for rate in rates],
        safe=False,
    )
