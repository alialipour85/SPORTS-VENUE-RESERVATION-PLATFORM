from apps.payments.models import PaymentAttempt, VenueCollection

from .models import Reservation

SESSION_KEY = "booking_payment_feedback"


def record_feedback(request, booking, action, attempt_id):
    if action == "success" and booking.state == Reservation.State.CONFIRMED:
        outcome = "demo_success"
    elif action == "wallet":
        outcome = "wallet_success"
    elif action == "failure" and booking.state == Reservation.State.HELD and booking.payment_attempts.filter(
        pk=attempt_id, state=PaymentAttempt.State.FAILED,
    ).exists():
        outcome = "failed"
    elif action == "collect" and VenueCollection.objects.filter(reservation=booking).exists():
        outcome = "collected"
    else:
        return
    queue_verified_feedback(request, booking, outcome)


def queue_verified_feedback(request, booking, outcome):
    """Queue UI feedback after the caller verifies and records the payment outcome."""
    if outcome not in {"online_success", "demo_success", "wallet_success", "failed", "collected"}:
        raise ValueError("Unsupported payment feedback outcome.")
    request.session[SESSION_KEY] = {"booking": str(booking.pk), "outcome": outcome}


def consume_feedback(request, booking, *, manager=False):
    feedback = request.session.get(SESSION_KEY, {})
    if feedback.get("booking") != str(booking.pk):
        return None
    outcome = feedback["outcome"]
    if manager != (outcome == "collected"):
        return None
    request.session.pop(SESSION_KEY)
    return outcome
