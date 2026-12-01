from django.conf import settings
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied


def is_demo_username(username):
    return username.casefold().startswith("_varzeshyar_demo_")


def require_secure_mobile_request(request):
    if not (request.is_secure() or (settings.DEBUG and settings.MOBILE_AUTH_ALLOW_HTTP)):
        raise PermissionDenied("برای استفاده از حساب API، اتصال HTTPS لازم است.", code="https_required")


class MobileTokenAuthentication(TokenAuthentication):
    def authenticate(self, request):
        require_secure_mobile_request(request)
        authenticated = super().authenticate(request)
        if authenticated and not settings.DEBUG and is_demo_username(authenticated[0].username):
            raise AuthenticationFailed("حساب نمونه در دسترس نیست.", code="invalid_token")
        return authenticated
