from django.http import JsonResponse
from django.views.decorators.http import require_safe


@require_safe
def health(request):
    return JsonResponse({"status": "ok"}, headers={"Cache-Control": "no-store"})


def container_health(get_response):
    def middleware(request):
        # Container readiness probes address the pod IP as Host.
        if request.path_info == "/health/" and request.method in {"GET", "HEAD"}:
            return health(request)
        return get_response(request)

    return middleware
