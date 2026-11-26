import uuid

from django.conf import settings
from django.db import models


class Reservation(models.Model):
    class State(models.TextChoices):
        HELD = "held", "در انتظار پرداخت"
        CONFIRMED = "confirmed", "تأییدشده"
        EXPIRED = "expired", "منقضی‌شده"
        CANCELLED = "cancelled", "لغوشده"
        COMPLETED = "completed", "انجام‌شده"
        NO_SHOW = "no_show", "عدم حضور"

    class PaymentMethod(models.TextChoices):
        AT_VENUE = "at_venue", "پرداخت در محل"
        DEMO = "demo", "پرداخت آزمایشی"

    id = models.UUIDField("شناسه", primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reservations", verbose_name="مشتری")
    slot = models.ForeignKey("schedules.TimeSlot", on_delete=models.PROTECT, related_name="reservations", verbose_name="بازهٔ زمانی")
    state = models.CharField("وضعیت", max_length=12, choices=State.choices)
    payment_method = models.CharField("روش پرداخت", max_length=12, choices=PaymentMethod.choices)
    idempotency_key = models.CharField("کلید تکرار درخواست", max_length=128)
    checkout_fingerprint = models.CharField("اثر انگشت درخواست", max_length=64)
    complex_id_snapshot = models.UUIDField("شناسهٔ مجموعه هنگام رزرو")
    complex_name = models.CharField("نام مجموعه هنگام رزرو", max_length=160)
    facility_id_snapshot = models.UUIDField("شناسهٔ فضا هنگام رزرو")
    facility_name = models.CharField("نام فضا هنگام رزرو", max_length=160)
    address = models.CharField("نشانی هنگام رزرو", max_length=250)
    sport_name = models.CharField("رشته هنگام رزرو", max_length=80, blank=True)
    starts_at = models.DateTimeField("زمان شروع")
    ends_at = models.DateTimeField("زمان پایان")
    amount = models.PositiveBigIntegerField("مبلغ به تومان")
    currency = models.CharField("واحد پول", max_length=5, default="TOMAN", editable=False)
    cancellation_cutoff_at = models.DateTimeField("مهلت لغو")
    hold_expires_at = models.DateTimeField("پایان مهلت پرداخت", null=True, blank=True)
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)

    class Meta:
        verbose_name = "رزرو"
        verbose_name_plural = "رزروها"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=("customer", "idempotency_key"), name="reservation_unique_customer_key"),
            models.CheckConstraint(condition=models.Q(ends_at__gt=models.F("starts_at")), name="reservation_positive_interval"),
            models.CheckConstraint(condition=models.Q(currency="TOMAN"), name="reservation_currency_toman"),
            models.CheckConstraint(
                condition=~models.Q(state="held") | models.Q(hold_expires_at__isnull=False),
                name="reservation_held_requires_expiry",
            ),
        ]


class BookingClaim(models.Model):
    slot = models.OneToOneField("schedules.TimeSlot", on_delete=models.PROTECT, related_name="claim", verbose_name="بازهٔ زمانی")
    reservation = models.OneToOneField(Reservation, on_delete=models.PROTECT, related_name="claim", verbose_name="رزرو")
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)

    class Meta:
        verbose_name = "اشغال بازه"
        verbose_name_plural = "بازه‌های اشغال‌شده"


class ReservationTransition(models.Model):
    reservation = models.ForeignKey(Reservation, on_delete=models.PROTECT, related_name="transitions", verbose_name="رزرو")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, verbose_name="کاربر انجام‌دهنده")
    from_state = models.CharField("وضعیت قبلی", max_length=12, choices=Reservation.State.choices, blank=True)
    to_state = models.CharField("وضعیت جدید", max_length=12, choices=Reservation.State.choices)
    reason = models.CharField("دلیل", max_length=250, blank=True)
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)

    class Meta:
        verbose_name = "تغییر وضعیت رزرو"
        verbose_name_plural = "تغییرهای وضعیت رزرو"
        ordering = ("created_at", "pk")
