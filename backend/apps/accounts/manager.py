from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from .permissions import is_complex_manager, managed_complexes, managed_facilities, visible_reservations


def manager_required(view):
    @login_required
    @never_cache
    @require_safe
    @wraps(view)
    def guarded(request, *args, **kwargs):
        if not is_complex_manager(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return guarded


@manager_required
def dashboard(request):
    complexes = managed_complexes(request.user)
    page = Paginator(visible_reservations(request.user).order_by("-created_at", "pk"), 15).get_page(
        request.GET.get("page")
    )
    return render(request, "manager/dashboard.html", {"complexes": complexes, "page": page})


@manager_required
def complex_detail(request, pk):
    complex_ = get_object_or_404(managed_complexes(request.user), pk=pk)
    return render(request, "manager/complex.html", {
        "complex": complex_,
        "facilities": managed_facilities(request.user).filter(complex=complex_),
    })


@manager_required
def facility_detail(request, complex_pk, pk):
    facility = get_object_or_404(
        managed_facilities(request.user).select_related("complex"),
        complex_id=complex_pk, pk=pk,
    )
    return render(request, "manager/facility.html", {"facility": facility})


@manager_required
def reservation_detail(request, pk):
    reservation = get_object_or_404(visible_reservations(request.user), pk=pk)
    return render(request, "accounts/reservation.html", {"reservation": reservation, "manager_view": True})
