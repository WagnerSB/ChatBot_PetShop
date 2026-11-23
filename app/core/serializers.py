"""Serialização do catálogo em dicionários prontos para JSON.

As funções são compartilhadas pela API somente leitura (`api_views`) e pelas
ferramentas do agente (`catalog`), mantendo o mesmo formato nas duas pontas.
"""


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
