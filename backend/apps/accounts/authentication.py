from django.conf import settings
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import PermissionDenied


def require_secure_mobile_request(request):
    if not (request.is_secure() or (settings.DEBUG and settings.MOBILE_AUTH_ALLOW_HTTP)):
        raise PermissionDenied("برای استفاده از حساب API، اتصال HTTPS لازم است.", code="https_required")


class MobileTokenAuthentication(TokenAuthentication):
    def authenticate(self, request):
        require_secure_mobile_request(request)
        return super().authenticate(request)
