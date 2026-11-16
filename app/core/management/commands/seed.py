"""Popula o banco com dados de demonstração.

Os produtos, marcas, preços e estoques abaixo são fictícios e servem apenas para
desenvolvimento e testes. Ajuste os valores pelo Django Admin antes de usar o
sistema com dados reais.

O comando é idempotente: registros existentes não são duplicados nem alterados.
"""

from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import (
    HotelRate,
    HotelSize,
    PetSize,
    PetSpecies,
    Product,
    ProductCategory,
    Service,
    ServiceAddOn,
    ServicePrice,
)

PRODUCT_CATEGORIES = [
    "Rações e alimentos",
    "Petiscos",
    "Brinquedos",
    "Roupas e acessórios",
    "Produtos de higiene",
    "Outros",
]

SERVICES = [
    ("Banho", Service.ServiceType.BATH, 60),
    ("Tosa", Service.ServiceType.GROOMING, 60),
    ("Banho e tosa", Service.ServiceType.BATH_AND_GROOMING, 90),
    ("Hotel", Service.ServiceType.HOTEL, None),
]

SERVICE_PRICES = [
    ("Banho", PetSpecies.DOG, PetSize.SMALL, "", "", Decimal("50.00")),
    ("Banho", PetSpecies.DOG, PetSize.MEDIUM, "", "", Decimal("70.00")),
    ("Banho", PetSpecies.DOG, PetSize.LARGE, "", "", Decimal("90.00")),
    ("Banho", PetSpecies.CAT, "", "", "", Decimal("70.00")),
    ("Tosa", PetSpecies.DOG, PetSize.SMALL, "", "", Decimal("60.00")),
    ("Tosa", PetSpecies.DOG, PetSize.MEDIUM, "", "", Decimal("80.00")),
    ("Tosa", PetSpecies.DOG, PetSize.LARGE, "", "", Decimal("100.00")),
    ("Tosa", PetSpecies.CAT, "", "", "", Decimal("80.00")),
    ("Banho e tosa", PetSpecies.DOG, PetSize.SMALL, "", "", Decimal("100.00")),
    ("Banho e tosa", PetSpecies.DOG, PetSize.MEDIUM, "", "", Decimal("130.00")),
    ("Banho e tosa", PetSpecies.DOG, PetSize.LARGE, "", "", Decimal("160.00")),
    ("Banho e tosa", PetSpecies.CAT, "", "", "", Decimal("120.00")),
]

ADD_ONS = [
    {
        "name": "Hidratação",
        "description": "Hidratação da pelagem após o banho.",
        "price": Decimal("30.00"),
        "duration_minutes": 15,
        "services": ["Banho", "Banho e tosa"],
    },
    {
        "name": "Corte de unhas",
        "description": "Corte de unhas das patas.",
        "price": Decimal("20.00"),
        "duration_minutes": 10,
        "services": ["Banho", "Tosa", "Banho e tosa"],
    },
]

PRODUCTS = [
    {
        "category": "Rações e alimentos",
        "name": "Ração Premium Frango 15 kg",
        "brand": "NutriPet",
        "description": "Ração seca para cães adultos.",
        "size": "15 kg",
        "weight_kg": Decimal("15.000"),
        "flavor": "Frango",
        "indication": "Cães adultos",
        "price": Decimal("189.90"),
        "stock_quantity": 10,
    },
    {
        "category": "Rações e alimentos",
        "name": "Ração Gatos Castrados 3 kg",
        "brand": "NutriPet",
        "description": "Ração seca para gatos castrados.",
        "size": "3 kg",
        "weight_kg": Decimal("3.000"),
        "flavor": "Salmão",
        "indication": "Gatos castrados",
        "price": Decimal("99.90"),
        "stock_quantity": 8,
    },
    {
        "category": "Petiscos",
        "name": "Petisco Osso Sabor Frango",
        "brand": "PetSabor",
        "description": "Petisco mastigável para cães.",
        "flavor": "Frango",
        "price": Decimal("19.90"),
        "stock_quantity": 30,
    },
    {
        "category": "Brinquedos",
        "name": "Brinquedo Bola Mordedor",
        "brand": "PetPlay",
        "description": "Bola de borracha resistente para cães.",
        "size": "M",
        "price": Decimal("29.90"),
        "stock_quantity": 20,
    },
    {
        "category": "Roupas e acessórios",
        "name": "Coleira Ajustável",
        "brand": "PetStyle",
        "description": "Coleira ajustável para cães de porte médio.",
        "size": "M",
        "price": Decimal("49.90"),
        "stock_quantity": 12,
    },
    {
        "category": "Produtos de higiene",
        "name": "Shampoo Neutro 500 ml",
        "brand": "PetClean",
        "description": "Shampoo neutro para cães e gatos.",
        "size": "500 ml",
        "price": Decimal("34.90"),
        "stock_quantity": 15,
    },
    {
        "category": "Outros",
        "name": "Areia Sanitária 4 kg",
        "brand": "PetClean",
        "description": "Areia sanitária para gatos.",
        "size": "4 kg",
        "weight_kg": Decimal("4.000"),
        "price": Decimal("24.90"),
        "stock_quantity": 10,
    },
]

HOTEL_RATES = [
    (HotelSize.SMALL, Decimal("90.00")),
    (HotelSize.MEDIUM, Decimal("120.00")),
]


class Command(BaseCommand):
    help = "Popula o banco com dados de demonstração (idempotente)."

    @transaction.atomic
    def handle(self, *args, **options):
        created = {
            "categories": 0,
            "services": 0,
            "service_prices": 0,
            "add_ons": 0,
            "products": 0,
            "hotel_rates": 0,
        }

        categories = {}
        for name in PRODUCT_CATEGORIES:
            category, was_created = ProductCategory.objects.get_or_create(name=name)
            categories[name] = category
            if was_created:
                created["categories"] += 1

        services = {}
        for name, service_type, duration_minutes in SERVICES:
            service, was_created = Service.objects.get_or_create(
                name=name,
                defaults={
                    "service_type": service_type,
                    "duration_minutes": duration_minutes,
                },
            )
            services[name] = service
            if was_created:
                created["services"] += 1

        for service_name, species, pet_size, breed, coat_type, price in SERVICE_PRICES:
            _, was_created = ServicePrice.objects.get_or_create(
                service=services[service_name],
                species=species,
                pet_size=pet_size,
                breed=breed,
                coat_type=coat_type,
                defaults={"price": price},
            )
            if was_created:
                created["service_prices"] += 1

        for add_on_data in ADD_ONS:
            service_names = add_on_data["services"]
            defaults = {
                key: value
                for key, value in add_on_data.items()
                if key not in {"name", "services"}
            }
            add_on, was_created = ServiceAddOn.objects.get_or_create(
                name=add_on_data["name"],
                defaults=defaults,
            )
            if was_created:
                add_on.services.set(services[name] for name in service_names)
                created["add_ons"] += 1

        for product_data in PRODUCTS:
            category = categories[product_data["category"]]
            defaults = {
                key: value
                for key, value in product_data.items()
                if key not in {"category", "name"}
            }
            _, was_created = Product.objects.get_or_create(
                category=category,
                name=product_data["name"],
                defaults=defaults,
            )
            if was_created:
                created["products"] += 1

        for pet_size, daily_price in HOTEL_RATES:
            _, was_created = HotelRate.objects.get_or_create(
                pet_size=pet_size,
                is_active=True,
                defaults={"daily_price": daily_price},
            )
            if was_created:
                created["hotel_rates"] += 1

        self.stdout.write("Dados de demonstração aplicados:")
        self.stdout.write(f"  Categorias: {created['categories']} criada(s)")
        self.stdout.write(f"  Serviços: {created['services']} criado(s)")
        self.stdout.write(f"  Preços de serviço: {created['service_prices']} criado(s)")
        self.stdout.write(f"  Adicionais: {created['add_ons']} criado(s)")
        self.stdout.write(f"  Produtos: {created['products']} criado(s)")
        self.stdout.write(f"  Diárias de hotel: {created['hotel_rates']} criada(s)")
        self.stdout.write(
            self.style.SUCCESS(
                "Seed concluída. Os valores são fictícios; ajuste-os no admin."
            )
        )
