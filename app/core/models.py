from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class PetSpecies(models.TextChoices):
    DOG = "dog", "Cão"
    CAT = "cat", "Gato"
    OTHER = "other", "Outro"


class PetSize(models.TextChoices):
    SMALL = "small", "Pequeno"
    MEDIUM = "medium", "Médio"
    LARGE = "large", "Grande"


class HotelSize(models.TextChoices):
    SMALL = "small", "Pequeno"
    MEDIUM = "medium", "Médio"


class ProductCategory(models.Model):
    name = models.CharField("nome", max_length=100, unique=True)
    description = models.TextField("descrição", blank=True)
    is_active = models.BooleanField("ativa", default=True)

    class Meta:
        verbose_name = "categoria de produto"
        verbose_name_plural = "categorias de produto"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(
        ProductCategory,
        verbose_name="categoria",
        on_delete=models.PROTECT,
        related_name="products",
    )
    name = models.CharField("nome", max_length=150)
    brand = models.CharField("marca", max_length=100, blank=True)
    description = models.TextField("descrição", blank=True)
    size = models.CharField("tamanho", max_length=50, blank=True)
    weight_kg = models.DecimalField(
        "peso (kg)",
        max_digits=6,
        decimal_places=3,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    flavor = models.CharField("sabor", max_length=100, blank=True)
    indication = models.TextField("indicação", blank=True)
    price = models.DecimalField(
        "preço",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    stock_quantity = models.PositiveIntegerField("estoque", default=0)
    is_active = models.BooleanField("ativo", default=True)
    created_at = models.DateTimeField("criado em", auto_now_add=True)
    updated_at = models.DateTimeField("atualizado em", auto_now=True)

    class Meta:
        verbose_name = "produto"
        verbose_name_plural = "produtos"
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(price__gte=0),
                name="product_price_gte_0",
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def is_available(self):
        """Indica se o produto pode ser vendido (ativo e com estoque)."""
        return self.is_active and self.stock_quantity > 0


class Service(models.Model):
    class ServiceType(models.TextChoices):
        BATH = "bath", "Banho"
        GROOMING = "grooming", "Tosa"
        BATH_AND_GROOMING = "bath_and_grooming", "Banho e tosa"
        HOTEL = "hotel", "Hotel"
        OTHER = "other", "Outro"

    name = models.CharField("nome", max_length=100, unique=True)
    service_type = models.CharField(
        "tipo de serviço",
        max_length=20,
        choices=ServiceType.choices,
    )
    description = models.TextField("descrição", blank=True)
    duration_minutes = models.PositiveIntegerField(
        "duração (minutos)",
        null=True,
        blank=True,
        help_text="Duração média do serviço; não se aplica à hospedagem.",
    )
    is_active = models.BooleanField("ativo", default=True)
    created_at = models.DateTimeField("criado em", auto_now_add=True)
    updated_at = models.DateTimeField("atualizado em", auto_now=True)

    class Meta:
        verbose_name = "serviço"
        verbose_name_plural = "serviços"
        ordering = ["name"]

    def __str__(self):
        return self.name


class ServicePrice(models.Model):
    service = models.ForeignKey(
        Service,
        verbose_name="serviço",
        on_delete=models.CASCADE,
        related_name="prices",
    )
    species = models.CharField(
        "espécie",
        max_length=10,
        choices=PetSpecies.choices,
        default=PetSpecies.DOG,
    )
    pet_size = models.CharField(
        "porte",
        max_length=10,
        choices=PetSize.choices,
        blank=True,
        help_text="Deixe em branco quando o porte não alterar o preço.",
    )
    breed = models.CharField(
        "raça",
        max_length=100,
        blank=True,
        help_text="Deixe em branco para qualquer raça.",
    )
    coat_type = models.CharField(
        "tipo de pelagem",
        max_length=100,
        blank=True,
        help_text="Deixe em branco para qualquer pelagem.",
    )
    price = models.DecimalField(
        "preço",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    is_active = models.BooleanField("ativo", default=True)
    created_at = models.DateTimeField("criado em", auto_now_add=True)
    updated_at = models.DateTimeField("atualizado em", auto_now=True)

    class Meta:
        verbose_name = "preço de serviço"
        verbose_name_plural = "preços de serviço"
        ordering = ["service", "species", "pet_size", "breed", "coat_type"]
        constraints = [
            models.UniqueConstraint(
                fields=["service", "species", "pet_size", "breed", "coat_type"],
                name="unique_service_price",
            ),
            models.CheckConstraint(
                condition=Q(price__gte=0),
                name="service_price_gte_0",
            ),
        ]

    def __str__(self):
        return f"{self.service} — {self.get_species_display()} / {self.price}"


class ServiceAddOn(models.Model):
    name = models.CharField("nome", max_length=100, unique=True)
    description = models.TextField("descrição", blank=True)
    price = models.DecimalField(
        "preço",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    duration_minutes = models.PositiveIntegerField(
        "duração adicional (minutos)",
        null=True,
        blank=True,
    )
    services = models.ManyToManyField(
        Service,
        verbose_name="serviços disponíveis",
        related_name="add_ons",
        blank=True,
        help_text="Deixe vazio para oferecer o adicional em todos os serviços.",
    )
    is_active = models.BooleanField("ativo", default=True)
    created_at = models.DateTimeField("criado em", auto_now_add=True)
    updated_at = models.DateTimeField("atualizado em", auto_now=True)

    class Meta:
        verbose_name = "adicional de serviço"
        verbose_name_plural = "adicionais de serviço"
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(price__gte=0),
                name="service_addon_price_gte_0",
            ),
        ]

    def __str__(self):
        return self.name


class HotelRate(models.Model):
    pet_size = models.CharField("porte", max_length=10, choices=HotelSize.choices)
    daily_price = models.DecimalField(
        "valor da diária",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    is_active = models.BooleanField("ativo", default=True)
    created_at = models.DateTimeField("criado em", auto_now_add=True)
    updated_at = models.DateTimeField("atualizado em", auto_now=True)

    class Meta:
        verbose_name = "diária de hotel"
        verbose_name_plural = "diárias de hotel"
        ordering = ["pet_size"]
        constraints = [
            models.UniqueConstraint(
                fields=["pet_size"],
                condition=Q(is_active=True),
                name="unique_active_hotel_rate",
            ),
            models.CheckConstraint(
                condition=Q(pet_size__in=[HotelSize.SMALL, HotelSize.MEDIUM]),
                name="hotel_rate_allowed_size",
            ),
            models.CheckConstraint(
                condition=Q(daily_price__gte=0),
                name="hotel_rate_price_gte_0",
            ),
        ]

    def __str__(self):
        return f"Hotel — {self.get_pet_size_display()}: R$ {self.daily_price}/diária"
