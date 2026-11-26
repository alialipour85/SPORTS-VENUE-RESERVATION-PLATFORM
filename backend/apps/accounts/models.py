from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class PlatformUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", self.model.Role.ADMINISTRATOR)
        if extra_fields["role"] != self.model.Role.ADMINISTRATOR:
            raise ValueError("A superuser must have the platform administrator role.")
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        CUSTOMER = "customer", "مشتری"
        MANAGER = "manager", "مدیر مجموعه"
        ADMINISTRATOR = "administrator", "مدیر سامانه"

    role = models.CharField("نقش", max_length=16, choices=Role.choices, default=Role.CUSTOMER)
    phone = models.CharField("شماره تماس", max_length=24, blank=True)
    objects = PlatformUserManager()

    class Meta(AbstractUser.Meta):
        verbose_name = "کاربر"
        verbose_name_plural = "کاربران"
        permissions = [
            ("access_customer_area", "Can access the customer area"),
            ("access_manager_dashboard", "Can access the complex manager dashboard"),
        ]


class AuthRateLimit(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    started_at = models.DateTimeField(db_index=True)
    attempts = models.PositiveIntegerField(default=0)
