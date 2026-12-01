import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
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
        WALLET = "wallet", "پرداخت از کیف پول"

    id = models.UUIDField("شناسه", primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reservations", verbose_name="مشتری")
    slot = models.ForeignKey("schedules.TimeSlot", on_delete=models.PROTECT, related_name="reservations", verbose_name="بازهٔ زمانی")
    state = models.CharField("وضعیت", max_length=12, choices=State.choices)
    payment_method = models.CharField("روش پرداخت", max_length=12, choices=PaymentMethod.choices)
    notes = models.CharField("یادداشت رزرو", max_length=250, blank=True)
    idempotency_key = models.CharField("کلید تکرار درخواست", max_length=128)
    checkout_fingerprint = models.CharField("اثر انگشت درخواست", max_length=64)
    complex_id_snapshot = models.UUIDField("شناسهٔ مجموعه هنگام رزرو")
    complex_name = models.CharField("نام مجموعه هنگام رزرو", max_length=160)
    facility_id_snapshot = models.UUIDField("شناسهٔ فضا هنگام رزرو")
    facility_name = models.CharField("نام فضا هنگام رزرو", max_length=160)
    address = models.CharField("نشانی هنگام رزرو", max_length=250)
    contact_name = models.CharField("نام تماس هنگام رزرو", max_length=301, blank=True)
    contact_phone = models.CharField("شماره تماس هنگام رزرو", max_length=24, blank=True)
    sport_name = models.CharField("رشته هنگام رزرو", max_length=80, blank=True)
    starts_at = models.DateTimeField("زمان شروع")
    ends_at = models.DateTimeField("زمان پایان")
    amount = models.PositiveBigIntegerField("مبلغ به تومان")
    currency = models.CharField("واحد پول", max_length=5, default="TOMAN", editable=False)
    cancellation_policy = models.JSONField("سیاست لغو هنگام رزرو", default=list, blank=True, editable=False)
    cancellation_cutoff_at = models.DateTimeField("مهلت لغو")
    hold_expires_at = models.DateTimeField("پایان مهلت پرداخت", null=True, blank=True)
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)

    class Meta:
        verbose_name = "رزرو"
        verbose_name_plural = "رزروها"
        ordering = ("-created_at",)
        permissions = [("view_platform_report", "Can view platform reports")]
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


class CancellationPolicy(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    full_hours = models.PositiveSmallIntegerField("ساعت تا نوبت · ردهٔ اول", default=48, validators=[MinValueValidator(1)])
    full_percent = models.PositiveSmallIntegerField("درصد بازپرداخت · ردهٔ اول", default=100, validators=[MaxValueValidator(100)])
    middle_hours = models.PositiveSmallIntegerField("ساعت تا نوبت · ردهٔ دوم", default=24, validators=[MinValueValidator(1)])
    middle_percent = models.PositiveSmallIntegerField("درصد بازپرداخت · ردهٔ دوم", default=80, validators=[MaxValueValidator(100)])
    last_hours = models.PositiveSmallIntegerField("ساعت تا نوبت · ردهٔ سوم", default=12, validators=[MinValueValidator(1)])
    last_percent = models.PositiveSmallIntegerField("درصد بازپرداخت · ردهٔ سوم", default=50, validators=[MaxValueValidator(100)])

    class Meta:
        verbose_name = "سیاست لغو رزرو"
        verbose_name_plural = "سیاست لغو رزرو"
        constraints = [
            models.CheckConstraint(condition=models.Q(pk=1, last_hours__gt=0, middle_hours__gt=models.F("last_hours"),
                                                       full_hours__gt=models.F("middle_hours")),
                                   name="policy_singleton_with_ordered_hours"),
            models.CheckConstraint(condition=models.Q(full_percent__lte=100, middle_percent__lte=models.F("full_percent"),
                                                       last_percent__lte=models.F("middle_percent")),
                                   name="policy_ordered_refund_percentages"),
        ]

    def clean(self):
        super().clean()
        hours = (self.full_hours, self.middle_hours, self.last_hours)
        rates = (self.full_percent, self.middle_percent, self.last_percent)
        if None not in hours and not hours[0] > hours[1] > hours[2] > 0:
            raise ValidationError("ساعت‌های سه رده باید از بیشترین به کمترین و بیشتر از صفر باشند.")
        if None not in rates and not 100 >= rates[0] >= rates[1] >= rates[2] >= 0:
            raise ValidationError("درصدها باید بین صفر و صد و به‌ترتیب نزولی باشند.")

    def __str__(self):
        return "سیاست جاری لغو رزرو"
