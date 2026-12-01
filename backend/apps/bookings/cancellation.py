from datetime import timedelta

from .models import CancellationPolicy


def current_policy():
    policy = CancellationPolicy.objects.filter(pk=1).first() or CancellationPolicy()
    return [
        {"hours": policy.full_hours, "percent": policy.full_percent},
        {"hours": policy.middle_hours, "percent": policy.middle_percent},
        {"hours": policy.last_hours, "percent": policy.last_percent},
    ]


def refund_percent(booking, now):
    if not booking.cancellation_policy:
        return 100 if now < booking.cancellation_cutoff_at else None
    for tier in booking.cancellation_policy:
        if now <= booking.starts_at - timedelta(hours=tier["hours"]):
            return tier["percent"]
    return None


def refund_amount(amount, percent):
    return amount * percent // 100
