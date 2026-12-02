"""Consultas de catálogo usadas pelas ferramentas do agente.

As funções filtram somente registros ativos e devolvem os mesmos dicionários
da API (`core.serializers`), para que o agente nunca invente preços, estoque ou
disponibilidade.
"""

import unicodedata

from .models import (
    HotelRate,
    HotelSize,
    Product,
    ProductCategory,
    Service,
    ServiceAddOn,
)
from .serializers import serialize_product, serialize_service


def normalize(text):
    """Remove acentos e caixa para comparações tolerantes a digitação."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    without_accents = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    return without_accents.casefold().strip()


def _contains(term, *values):
    return any(term in normalize(value) for value in values if value)


def search_products(query="", category="", *, only_available=False, limit=20):
    """Busca produtos ativos por nome, marca, categoria, sabor ou indicação."""
    term = normalize(query)
    category_term = normalize(category)

    products = Product.objects.select_related("category").filter(is_active=True)
    results = []
    for product in products:
        if only_available and not product.is_available:
            continue
        if category_term and not _contains(category_term, product.category.name):
            continue
        if term and not _contains(
            term,
            product.name,
            product.brand,
            product.category.name,
            product.flavor,
            product.indication,
            product.description,
        ):
            continue
        results.append(serialize_product(product))
        if len(results) >= limit:
            break

    return results


def list_categories():
    """Nomes das categorias ativas, para orientar a apresentação por categoria."""
    return list(
        ProductCategory.objects.filter(is_active=True)
        .order_by("name")
        .values_list("name", flat=True)
    )


def product_by_id(product_id):
    product = (
        Product.objects.select_related("category")
        .filter(pk=product_id, is_active=True)
        .first()
    )
    return serialize_product(product) if product else None


def product_by_name(name):
    """Produto ativo cujo nome coincide, ignorando acentos, caixa e espaços."""
    key = normalize(name).replace(" ", "")
    if not key:
        return None
    for product in Product.objects.select_related("category").filter(
        is_active=True
    ):
        if normalize(product.name).replace(" ", "") == key:
            return serialize_product(product)
    return None


def list_services():
    """Serviços ativos com preços por porte e adicionais aplicáveis."""
    add_ons = list(
        ServiceAddOn.objects.prefetch_related("services").filter(is_active=True)
    )
    services = Service.objects.prefetch_related("prices").filter(is_active=True)

    data = []
    for service in services:
        serialized = serialize_service(service, add_ons)
        serialized["prices"] = [
            price for price in serialized["prices"] if price["is_active"]
        ]
        data.append(serialized)
    return data


def hotel_info():
    """Diárias ativas do hotel e regras de porte aceitas."""
    rates = HotelRate.objects.filter(is_active=True)
    return {
        "diarias": [
            {
                "pet_size": rate.pet_size,
                "pet_size_display": rate.get_pet_size_display(),
                "daily_price": str(rate.daily_price),
            }
            for rate in rates
        ],
        "portes_aceitos": [HotelSize.SMALL.value, HotelSize.MEDIUM.value],
        "disponibilidade": "a confirmar com atendente",
        "observacao": (
            "O hotel aceita apenas cães de porte pequeno e médio; "
            "cães de porte grande não são aceitos. O hotel não abre aos "
            "domingos: a entrada e a saída devem ocorrer de segunda a sábado. "
            "O sistema não consulta a agenda: a disponibilidade de vagas deve "
            "ser confirmada por um atendente humano."
        ),
    }
