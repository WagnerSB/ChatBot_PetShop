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
