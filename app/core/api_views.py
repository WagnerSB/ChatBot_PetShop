from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET

from .models import HotelRate, Product, ProductCategory, Service, ServiceAddOn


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


def _decimal(value):
    return str(value) if value is not None else None


def serialize_category(category):
    return {
        "id": category.id,
        "name": category.name,
        "description": category.description,
        "is_active": category.is_active,
    }


def serialize_product(product):
    return {
        "id": product.id,
        "name": product.name,
        "category": {
            "id": product.category.id,
            "name": product.category.name,
        },
        "brand": product.brand,
        "description": product.description,
        "size": product.size,
        "weight_kg": _decimal(product.weight_kg),
        "flavor": product.flavor,
        "indication": product.indication,
        "price": _decimal(product.price),
        "stock_quantity": product.stock_quantity,
        "is_active": product.is_active,
        "is_available": product.is_available,
    }


def serialize_service_price(price):
    return {
        "id": price.id,
        "pet_size": price.pet_size,
        "pet_size_display": price.get_pet_size_display(),
        "price": _decimal(price.price),
        "is_active": price.is_active,
    }


def serialize_add_on(add_on):
    linked_services = list(add_on.services.all())
    return {
        "id": add_on.id,
        "name": add_on.name,
        "description": add_on.description,
        "price": _decimal(add_on.price),
        "duration_minutes": add_on.duration_minutes,
        "is_active": add_on.is_active,
        "applies_to_all_services": not linked_services,
        "services": [
            {"id": service.id, "name": service.name}
            for service in linked_services
        ],
    }


def serialize_service(service, add_ons):
    applicable_add_ons = []
    for add_on in add_ons:
        linked_services = list(add_on.services.all())
        if not linked_services or any(
            linked.id == service.id for linked in linked_services
        ):
            applicable_add_ons.append(serialize_add_on(add_on))

    return {
        "id": service.id,
        "name": service.name,
        "service_type": service.service_type,
        "service_type_display": service.get_service_type_display(),
        "description": service.description,
        "duration_minutes": service.duration_minutes,
        "is_active": service.is_active,
        "prices": [
            serialize_service_price(price)
            for price in service.prices.all()
        ],
        "add_ons": applicable_add_ons,
    }


def serialize_hotel_rate(rate):
    return {
        "id": rate.id,
        "pet_size": rate.pet_size,
        "pet_size_display": rate.get_pet_size_display(),
        "daily_price": _decimal(rate.daily_price),
        "is_active": rate.is_active,
    }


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
