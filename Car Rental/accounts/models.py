from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager


# User Manager
class UserManager(BaseUserManager):

    def create_user(self, email, password=None, **extra_fields):

        if not email:
            raise ValueError("Email is required")

        if not password:
            raise ValueError("Password is required")

        email = self.normalize_email(email)

        user = self.model(
            email=email,
            **extra_fields
        )

        user.set_password(password)
        user.save(using=self._db)

        return user


# Custom User Model
class User(AbstractBaseUser):

    ROLE_CHOICES = [
        ('Admin', 'Admin'),
        ('Employee', 'Employee'),
        ('Customer', 'Customer'),
    ]

    user_id = models.AutoField(primary_key=True)

    full_name = models.CharField(max_length=100)

    email = models.EmailField(
        max_length=100,
        unique=True
    )

    phone_number = models.CharField(
        max_length=11,
        unique=True
    )

    address = models.CharField(
        max_length=255,
        null=True,
        blank=True
    )

    role = models.CharField(
        max_length=10,
        choices=ROLE_CHOICES,
        default='Customer'
    )

    # Account status
    is_active = models.BooleanField(default=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'

    REQUIRED_FIELDS = [
        'full_name',
        'phone_number'
    ]

    # Django Admin access is not used in our project.
    @property
    def is_staff(self):
        return False

    @property
    def is_superuser(self):
        return False

    # Custom permission handling
    def has_perm(self, perm, obj=None):
        return False

    def has_module_perms(self, app_label):
        return False

    # Role checking
    def is_admin(self):
        return self.role == 'Admin'

    def is_employee(self):
        return self.role == 'Employee'

    def is_customer(self):
        return self.role == 'Customer'

    class Meta:
        db_table = 'users'
        managed = False

    def __str__(self):
        return self.full_name