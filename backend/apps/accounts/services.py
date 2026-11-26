from ipaddress import ip_address
from math import ceil

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.debug import sensitive_variables
from rest_framework.authtoken.models import Token

from .models import AuthRateLimit, User

RATE_LIMIT_MESSAGE = "تعداد درخواست‌ها زیاد است. کمی صبر کنید و دوباره تلاش کنید."


@transaction.atomic
def auth_retry_after(request, action):
    limit, seconds = settings.ACCOUNT_RATE_LIMITS[action]
    try:
        address = ip_address(request.META.get("REMOTE_ADDR", ""))
        address = getattr(address, "ipv4_mapped", None) or address
    except ValueError:
        address = "unknown"
    key = salted_hmac("accounts.rate-limit", f"{action}:{address}", algorithm="sha256").hexdigest()
    bucket, _ = AuthRateLimit.objects.select_for_update().get_or_create(key=key, defaults={"started_at": timezone.now})
    now = timezone.now()
    elapsed = (now - bucket.started_at).total_seconds()
    if elapsed >= seconds:
        bucket.started_at = now
        bucket.attempts = 0
    if bucket.attempts >= limit:
        return max(1, ceil(seconds - elapsed))
    bucket.attempts += 1
    bucket.save(update_fields=["started_at", "attempts"])
    return 0


@transaction.atomic
@sensitive_variables()
def issue_mobile_token(user):
    current = User.objects.select_for_update().filter(pk=user.pk, is_active=True).first()
    if current is None or current.password != user.password:
        return None
    return Token.objects.get_or_create(user=current)[0]


@transaction.atomic
@sensitive_variables()
def revoke_mobile_token(user, token=None):
    current = User.objects.select_for_update().filter(pk=user.pk).first()
    if current is None:
        return
    tokens = Token.objects.filter(user=current)
    if token is not None:
        tokens = tokens.filter(pk=token.pk)
    tokens.delete()


@sensitive_variables()
def token_is_current(user, token):
    return user.is_active and Token.objects.filter(user=user, pk=token.pk).exists()
