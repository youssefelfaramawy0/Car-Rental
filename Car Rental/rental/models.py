from django.db import models
from django.conf import settings


class Office(models.Model):
    office_id = models.AutoField(primary_key=True)
    office_name = models.CharField(max_length=100)
    city = models.CharField(max_length=100)
    address = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=11, unique=True)

    class Meta:
        db_table = "offices"
        managed = False

    def __str__(self):
        return self.office_name


class CarCategory(models.Model):
    category_id = models.AutoField(primary_key=True)
    category_name = models.CharField(max_length=50, unique=True)
    description = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = "car_categories"
        managed = False

    def __str__(self):
        return self.category_name


class Car(models.Model):
    STATUS_CHOICES = [
        ("Active", "Active"),
        ("Out Of Service", "Out Of Service"),
        ("Maintenance", "Maintenance"),
    ]

    car_id = models.AutoField(primary_key=True)
    brand = models.CharField(max_length=50)
    model = models.CharField(max_length=50)
    year = models.PositiveSmallIntegerField()
    color = models.CharField(max_length=30)
    plate_number = models.CharField(max_length=20, unique=True)
    daily_rate = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Active")

    category = models.ForeignKey(
        CarCategory, db_column="category_id", on_delete=models.PROTECT
    )

    office = models.ForeignKey(Office, db_column="office_id", on_delete=models.PROTECT)

    class Meta:
        db_table = "cars"
        managed = False

    def __str__(self):
        return f"{self.brand} {self.model}"


class Reservation(models.Model):
    STATUS_CHOICES = [
        ("Pending", "Pending"),
        ("Confirmed", "Confirmed"),
        ("Cancelled", "Cancelled"),
        ("In Progress", "In Progress"),
        ("Completed", "Completed"),
    ]

    reservation_id = models.AutoField(primary_key=True)

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        db_column="customer_id",
        on_delete=models.PROTECT,
        related_name="reservations",
    )

    car = models.ForeignKey(Car, db_column="car_id", on_delete=models.PROTECT)

    pickup_office = models.ForeignKey(
        Office,
        db_column="pickup_office_id",
        on_delete=models.PROTECT,
        related_name="pickup_reservations",
    )

    return_office = models.ForeignKey(
        Office,
        db_column="return_office_id",
        on_delete=models.PROTECT,
        related_name="return_reservations",
    )

    reservation_date = models.DateTimeField(auto_now_add=True)
    pickup_date = models.DateTimeField()
    return_date = models.DateTimeField()

    total_cost = models.DecimalField(max_digits=10, decimal_places=2)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Pending")

    class Meta:
        db_table = "reservations"
        managed = False

    def __str__(self):
        return f"Reservation #{self.reservation_id}"


class Payment(models.Model):
    PAYMENT_METHOD_CHOICES = [
        ("Cash", "Cash"),
        ("Card", "Card"),
        ("Online", "Online"),
    ]

    PAYMENT_STATUS_CHOICES = [
        ("Pending", "Pending"),
        ("Completed", "Completed"),
        ("Failed", "Failed"),
        ("Refunded", "Refunded"),
    ]

    payment_id = models.AutoField(primary_key=True)

    reservation = models.ForeignKey(
        Reservation,
        db_column="reservation_id",
        on_delete=models.PROTECT,
        related_name="payments",
    )

    amount = models.DecimalField(max_digits=10, decimal_places=2)

    payment_date = models.DateTimeField(auto_now_add=True)

    payment_method = models.CharField(max_length=10, choices=PAYMENT_METHOD_CHOICES)

    payment_status = models.CharField(max_length=10, choices=PAYMENT_STATUS_CHOICES)

    class Meta:
        db_table = "payments"
        managed = False

    def __str__(self):
        return f"Payment #{self.payment_id}"


class Rental(models.Model):
    rental_id = models.AutoField(primary_key=True)

    reservation = models.OneToOneField(
        Reservation,
        db_column="reservation_id",
        on_delete=models.PROTECT,
        related_name="rental",
    )

    actual_pickup_date = models.DateTimeField(null=True, blank=True)
    actual_return_date = models.DateTimeField(null=True, blank=True)

    pickup_employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        db_column="pickup_employee_id",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pickup_rentals",
    )

    return_employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        db_column="return_employee_id",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="return_rentals",
    )

    return_condition = models.CharField(max_length=200, null=True, blank=True)

    additional_charges = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    class Meta:
        db_table = "rental"
        managed = False

    def __str__(self):
        return f"Rental #{self.rental_id}"
