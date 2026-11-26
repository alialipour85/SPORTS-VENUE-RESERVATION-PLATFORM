import uuid

from django.conf import settings
from django.db import models


class PaymentAttempt(models.Model):
    class State(models.TextChoices):
        PENDING = "pending", "در انتظار"
        SUCCEEDED = "succeeded", "موفق"
        FAILED = "failed", "ناموفق"
        CANCELLED = "cancelled", "لغوشده"

    id = models.UUIDField("شناسه", primary_key=True, default=uuid.uuid4, editable=False)
    reservation = models.ForeignKey("bookings.Reservation", on_delete=models.PROTECT, related_name="payment_attempts", verbose_name="رزرو")
    state = models.CharField("وضعیت", max_length=10, choices=State.choices, default=State.PENDING)
    amount = models.PositiveBigIntegerField("مبلغ به تومان")
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)
    resolved_at = models.DateTimeField("زمان تعیین نتیجه", null=True, blank=True)

    class Meta:
        verbose_name = "تلاش پرداخت"
        verbose_name_plural = "تلاش‌های پرداخت"
        constraints = [
            models.UniqueConstraint(
                fields=("reservation",), condition=models.Q(state="succeeded"),
                name="payment_one_success_per_reservation",
            ),
        ]


class Refund(models.Model):
    attempt = models.OneToOneField(PaymentAttempt, on_delete=models.PROTECT, related_name="refund", verbose_name="تلاش پرداخت")
    amount = models.PositiveBigIntegerField("مبلغ به تومان")
    simulated = models.BooleanField("آزمایشی", default=True, editable=False)
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)

    class Meta:
        verbose_name = "بازپرداخت"
        verbose_name_plural = "بازپرداخت‌ها"


class VenueCollection(models.Model):
    reservation = models.OneToOneField("bookings.Reservation", on_delete=models.PROTECT, related_name="collection", verbose_name="رزرو")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="کاربر ثبت‌کننده")
    amount = models.PositiveBigIntegerField("مبلغ به تومان")
    collected_at = models.DateTimeField("زمان دریافت", auto_now_add=True)

    class Meta:
        verbose_name = "دریافت وجه در محل"
        verbose_name_plural = "دریافت‌های وجه در محل"
