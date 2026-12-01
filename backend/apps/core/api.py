from rest_framework.exceptions import AuthenticationFailed
from rest_framework.views import exception_handler as default_exception_handler


def exception_handler(exc, context):
    response = default_exception_handler(exc, context)
    if response is None:
        return None
    status_codes = {
        400: ("invalid_request", "درخواست نامعتبر است."),
        401: ("authentication_required", "ابتدا وارد حساب شوید."),
        403: ("forbidden", "دسترسی به این بخش مجاز نیست."),
        404: ("not_found", "مورد موردنظر پیدا نشد."),
        409: ("booking_conflict", "عملیات با وضعیت فعلی رزرو سازگار نیست."),
        405: ("method_not_allowed", "این روش درخواست پشتیبانی نمی‌شود."),
        406: ("not_acceptable", "قالب پاسخ درخواستی پشتیبانی نمی‌شود."),
        415: ("unsupported_media_type", "قالب درخواست پشتیبانی نمی‌شود."),
        429: ("throttled", "کمی صبر کنید و دوباره تلاش کنید."),
    }
    code, message = status_codes.get(response.status_code, ("request_error", "درخواست انجام نشد."))
    detail = getattr(exc, "detail", None)
    custom_code = getattr(detail, "code", None)
    if custom_code in {"invalid_credentials", "https_required", "booking_conflict"}:
        code, message = custom_code, str(detail)
    elif isinstance(exc, AuthenticationFailed):
        code, message = "invalid_token", "توکن نامعتبر است. دوباره وارد حساب شوید."
    fields = response.data if isinstance(response.data, dict) and "detail" not in response.data else {}
    response.data = {"code": code, "message": message, "fields": fields}
    return response
