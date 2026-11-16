from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase

from .models import (
    HotelRate,
    HotelSize,
    Product,
    ProductCategory,
    Service,
    ServiceAddOn,
    ServicePrice,
)


class HelloWorldViewTests(SimpleTestCase):
    def test_returns_hello_world(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'Hello, World!')


class ProductModelTests(TestCase):
    def setUp(self):
        self.category = ProductCategory.objects.create(name="Rações e alimentos")

    def test_product_is_available_only_when_active_and_in_stock(self):
        product = Product.objects.create(
            category=self.category,
            name="Ração",
            price=Decimal("10.00"),
            stock_quantity=2,
        )

        self.assertTrue(product.is_available)

        product.stock_quantity = 0
        self.assertFalse(product.is_available)

        product.stock_quantity = 1
        product.is_active = False
        self.assertFalse(product.is_available)

    def test_negative_price_is_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Product.objects.create(
                category=self.category,
                name="Ração",
                price=Decimal("-0.01"),
            )


class ServicePriceModelTests(TestCase):
    def setUp(self):
        self.service = Service.objects.create(
            name="Banho",
            service_type=Service.ServiceType.BATH,
            duration_minutes=60,
        )

    def test_duplicate_price_combination_is_rejected(self):
        price_data = {
            "service": self.service,
            "pet_size": "small",
        }
        ServicePrice.objects.create(price=Decimal("50.00"), **price_data)

        with self.assertRaises(IntegrityError), transaction.atomic():
            ServicePrice.objects.create(price=Decimal("55.00"), **price_data)


class ServiceAddOnModelTests(TestCase):
    def test_add_on_can_be_restricted_to_a_service(self):
        bath = Service.objects.create(
            name="Banho",
            service_type=Service.ServiceType.BATH,
        )
        add_on = ServiceAddOn.objects.create(
            name="Hidratação",
            price=Decimal("20.00"),
        )
        add_on.services.add(bath)

        self.assertIn(add_on, bath.add_ons.all())


class HotelRateModelTests(TestCase):
    def test_accepts_small_and_medium_sizes(self):
        HotelRate.objects.create(
            pet_size=HotelSize.SMALL,
            daily_price=Decimal("60.00"),
        )
        HotelRate.objects.create(
            pet_size=HotelSize.MEDIUM,
            daily_price=Decimal("80.00"),
        )

        self.assertEqual(HotelRate.objects.count(), 2)

    def test_rejects_large_size(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            HotelRate.objects.create(
                pet_size="large",
                daily_price=Decimal("100.00"),
            )

    def test_rejects_duplicate_active_rate_for_size(self):
        HotelRate.objects.create(
            pet_size=HotelSize.SMALL,
            daily_price=Decimal("60.00"),
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            HotelRate.objects.create(
                pet_size=HotelSize.SMALL,
                daily_price=Decimal("70.00"),
            )


class SeedCommandTests(TestCase):
    def test_seed_populates_catalog_idempotently(self):
        call_command("seed", stdout=StringIO())

        self.assertEqual(ProductCategory.objects.count(), 6)
        self.assertEqual(Service.objects.count(), 4)
        self.assertEqual(ServicePrice.objects.count(), 9)
        self.assertEqual(ServiceAddOn.objects.count(), 2)
        self.assertEqual(Product.objects.count(), 7)
        self.assertEqual(HotelRate.objects.count(), 2)
        self.assertFalse(ServicePrice.objects.filter(pet_size="").exists())

        product = Product.objects.get(name="Ração Premium Frango 15 kg")
        self.assertTrue(product.is_available)

        add_on = ServiceAddOn.objects.get(name="Hidratação")
        self.assertEqual(add_on.services.count(), 2)

        self.assertEqual(
            HotelRate.objects.get(pet_size=HotelSize.SMALL).daily_price,
            Decimal("120.00"),
        )
        self.assertEqual(
            HotelRate.objects.get(pet_size=HotelSize.MEDIUM).daily_price,
            Decimal("150.00"),
        )

        call_command("seed", stdout=StringIO())

        self.assertEqual(ProductCategory.objects.count(), 6)
        self.assertEqual(Service.objects.count(), 4)
        self.assertEqual(ServicePrice.objects.count(), 9)
        self.assertEqual(ServiceAddOn.objects.count(), 2)
        self.assertEqual(Product.objects.count(), 7)
        self.assertEqual(HotelRate.objects.count(), 2)


class ReadOnlyApiTests(TestCase):
    def setUp(self):
        call_command("seed", stdout=StringIO())

    def test_catalog_returns_all_catalog_sections(self):
        response = self.client.get("/api/v1/catalog/")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(
            set(data),
            {"categories", "products", "services", "add_ons", "hotel_rates"},
        )
        self.assertEqual(len(data["categories"]), 6)
        self.assertEqual(len(data["products"]), 7)
        self.assertEqual(len(data["services"]), 4)
        self.assertEqual(len(data["add_ons"]), 2)
        self.assertEqual(len(data["hotel_rates"]), 2)
        self.assertEqual(
            {
                rate["pet_size"]: rate["daily_price"]
                for rate in data["hotel_rates"]
            },
            {"small": "120.00", "medium": "150.00"},
        )

    def test_product_list_and_detail(self):
        response = self.client.get("/api/v1/products/")

        self.assertEqual(response.status_code, 200)
        products = response.json()
        self.assertEqual(len(products), 7)
        self.assertIsInstance(products[0]["price"], str)

        detail = self.client.get(f"/api/v1/products/{products[0]['id']}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["name"], products[0]["name"])

        missing = self.client.get("/api/v1/products/9999/")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json(), {"detail": "Product not found."})

    def test_services_include_prices_and_add_ons(self):
        response = self.client.get("/api/v1/services/")

        self.assertEqual(response.status_code, 200)
        services = {service["name"]: service for service in response.json()}
        bath = services["Banho"]

        self.assertEqual(len(bath["prices"]), 3)
        self.assertEqual(
            {price["pet_size"] for price in bath["prices"]},
            {"small", "medium", "large"},
        )
        self.assertEqual(
            {add_on["name"] for add_on in bath["add_ons"]},
            {"Hidratação", "Corte de unhas"},
        )

    def test_categories_add_ons_and_hotel_rates(self):
        categories = self.client.get("/api/v1/categories/")
        add_ons = self.client.get("/api/v1/add-ons/")
        hotel_rates = self.client.get("/api/v1/hotel-rates/")

        self.assertEqual(len(categories.json()), 6)
        self.assertEqual(len(add_ons.json()), 2)
        self.assertEqual(len(hotel_rates.json()), 2)

    def test_write_methods_are_not_allowed(self):
        for url in (
            "/api/v1/catalog/",
            "/api/v1/categories/",
            "/api/v1/products/",
            "/api/v1/services/",
            "/api/v1/add-ons/",
            "/api/v1/hotel-rates/",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 405)

    def test_service_detail_returns_not_found(self):
        response = self.client.get("/api/v1/services/9999/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Service not found."})
