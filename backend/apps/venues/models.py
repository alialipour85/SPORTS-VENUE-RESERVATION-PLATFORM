import uuid

from django.conf import settings
from django.db import models


class SportType(models.Model):
    name = models.CharField("نام", max_length=80, unique=True)

    class Meta:
        verbose_name = "رشتهٔ ورزشی"
        verbose_name_plural = "رشته‌های ورزشی"

    def __str__(self):
        return self.name


class Amenity(models.Model):
    name = models.CharField("نام", max_length=80, unique=True)

    class Meta:
        verbose_name = "امکان رفاهی"
        verbose_name_plural = "امکانات رفاهی"

    def __str__(self):
        return self.name


class ComplexQuerySet(models.QuerySet):
    def public(self):
        return self.filter(status=Complex.Status.APPROVED, active=True)


class Complex(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "در انتظار بررسی"
        APPROVED = "approved", "تأییدشده"
        REJECTED = "rejected", "ردشده"
        SUSPENDED = "suspended", "تعلیق‌شده"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="complexes",
        verbose_name="مالک",
    )
    name = models.CharField("نام", max_length=160)
    city = models.CharField("شهر", max_length=80, db_index=True)
    area = models.CharField("محله", max_length=80, blank=True)
    address = models.CharField("نشانی", max_length=250)
    phone = models.CharField("تلفن مجموعه", max_length=24, blank=True)
    description = models.TextField("توضیحات", blank=True)
    status = models.CharField("وضعیت بررسی", max_length=12, choices=Status.choices, default=Status.PENDING)
    active = models.BooleanField("فعال", default=True)
    rules = models.TextField("مقررات مجموعه", blank=True)
    moderation_reason = models.TextField("دلیل آخرین تصمیم", blank=True, editable=False)
    objects = ComplexQuerySet.as_manager()

    class Meta:
        verbose_name = "مجموعهٔ ورزشی"
        verbose_name_plural = "مجموعه‌های ورزشی"
        ordering = ("name", "pk")

    def __str__(self):
        return self.name


class ComplexImage(models.Model):
    complex = models.ForeignKey(Complex, on_delete=models.CASCADE, related_name="images", verbose_name="مجموعهٔ ورزشی")
    image = models.ImageField("تصویر", upload_to="complexes/%Y/%m/")
    alt_text = models.CharField("متن جایگزین", max_length=160, blank=True)

    class Meta:
        verbose_name = "تصویر مجموعه"
        verbose_name_plural = "تصاویر مجموعه"
        ordering = ("pk",)


class FacilityQuerySet(models.QuerySet):
    def public(self):
        return self.filter(active=True, complex__in=Complex.objects.public())


class Facility(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    complex = models.ForeignKey(Complex, on_delete=models.PROTECT, related_name="facilities", verbose_name="مجموعهٔ ورزشی")
    name = models.CharField("نام", max_length=160)
    description = models.TextField("توضیحات", blank=True)
    sports = models.ManyToManyField(SportType, related_name="facilities", verbose_name="رشته‌های ورزشی")
    amenities = models.ManyToManyField(Amenity, blank=True, related_name="facilities", verbose_name="امکانات رفاهی")
    capacity = models.PositiveIntegerField("گنجایش نفرات")
    active = models.BooleanField("فعال", default=True)
    objects = FacilityQuerySet.as_manager()

    class Meta:
        verbose_name = "فضای ورزشی"
        verbose_name_plural = "فضاهای ورزشی"
        ordering = ("name", "pk")
        constraints = [
            models.UniqueConstraint(fields=("complex", "name"), name="facility_unique_name_in_complex"),
            models.CheckConstraint(condition=models.Q(capacity__gt=0), name="facility_capacity_positive"),
        ]

    def __str__(self):
        return self.name


class FacilityImage(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.CASCADE, related_name="images", verbose_name="فضای ورزشی")
    image = models.ImageField("تصویر", upload_to="facilities/%Y/%m/")
    alt_text = models.CharField("متن جایگزین", max_length=160, blank=True)

    class Meta:
        verbose_name = "تصویر فضای ورزشی"
        verbose_name_plural = "تصاویر فضاهای ورزشی"
        ordering = ("pk",)
