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


class Wallet(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="wallet")
    balance = models.PositiveBigIntegerField("موجودی (تومان)", default=0)

    class Meta:
        verbose_name = "کیف پول"
        verbose_name_plural = "کیف پول‌ها"
        permissions = [("adjust_wallet", "Can adjust user wallet balances")]


class WalletEntry(models.Model):
    class Kind(models.TextChoices):
        DEMO_TOPUP = "demo_topup", "شارژ آزمایشی"
        ADJUSTMENT = "adjustment", "اصلاح ادمین"
        CHARGE = "charge", "پرداخت رزرو"
        REFUND = "refund", "بازپرداخت رزرو"

    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name="entries")
    kind = models.CharField("نوع", max_length=16, choices=Kind.choices)
    delta = models.BigIntegerField("تغییر موجودی (تومان)")
    balance_after = models.PositiveBigIntegerField("موجودی پس از تراکنش")
    reference = models.CharField(max_length=90)
    reservation = models.ForeignKey("bookings.Reservation", on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="wallet_entries")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    reason = models.CharField("دلیل", max_length=250, blank=True)
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)

    class Meta:
        verbose_name = "تراکنش کیف پول"
        verbose_name_plural = "تراکنش‌های کیف پول"
        ordering = ("-created_at", "-pk")
        constraints = [
            models.UniqueConstraint(fields=("wallet", "reference"), name="wallet_entry_unique_reference"),
            models.CheckConstraint(condition=~models.Q(delta=0), name="wallet_entry_nonzero"),
        ]
