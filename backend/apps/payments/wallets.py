from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.accounts.permissions import is_platform_administrator

from .models import Wallet, WalletEntry

MAX_BALANCE = 2**63 - 1
MAX_MANUAL_AMOUNT = 100_000_000


def wallet_balance(user):
    return Wallet.objects.filter(user=user).values_list("balance", flat=True).first() or 0


def can_adjust_wallet(user):
    return is_platform_administrator(user) and user.has_perm("payments.adjust_wallet")


@transaction.atomic
def post_entry(user, *, kind, delta, reference, reservation=None, actor=None, reason=""):
    if not delta or abs(delta) > MAX_BALANCE:
        raise ValidationError("مبلغ تراکنش معتبر نیست.")
    wallet, _ = Wallet.objects.select_for_update().get_or_create(user=user)
    previous = wallet.entries.filter(reference=reference).first()
    if previous:
        if (previous.kind, previous.delta, previous.reservation_id, previous.actor_id, previous.reason) != (
            kind, delta, reservation.pk if reservation else None, actor.pk if actor else None, reason,
        ):
            raise ValidationError("این شناسه قبلاً برای تراکنش دیگری استفاده شده است.")
        return previous
    balance = wallet.balance + delta
    if balance < 0:
        raise ValidationError("موجودی کیف پول کافی نیست.")
    if balance > MAX_BALANCE:
        raise ValidationError("موجودی از سقف مجاز بیشتر می‌شود.")
    wallet.balance = balance
    wallet.save(update_fields=["balance"])
    return WalletEntry.objects.create(wallet=wallet, kind=kind, delta=delta, balance_after=balance,
                                      reference=reference, reservation=reservation, actor=actor, reason=reason)


def adjust_wallet(operator, user, amount, direction, reason, key):
    if not can_adjust_wallet(operator):
        raise PermissionDenied
    if not 0 < amount <= MAX_MANUAL_AMOUNT or direction not in {"credit", "debit"} or not 1 <= len(reason.strip()) <= 250:
        raise ValidationError("مبلغ یا دلیل اصلاح معتبر نیست.")
    delta = amount if direction == "credit" else -amount
    return post_entry(user, kind=WalletEntry.Kind.ADJUSTMENT, delta=delta, reference=f"adjust:{key}",
                      actor=operator, reason=reason.strip())


def charge_booking(booking):
    if booking.amount:
        post_entry(booking.customer, kind=WalletEntry.Kind.CHARGE, delta=-booking.amount,
                   reservation=booking, reference=f"booking:charge:{booking.pk}")


def refund_booking(booking, amount):
    if amount:
        post_entry(booking.customer, kind=WalletEntry.Kind.REFUND, delta=amount,
                   reservation=booking, reference=f"booking:refund:{booking.pk}")
