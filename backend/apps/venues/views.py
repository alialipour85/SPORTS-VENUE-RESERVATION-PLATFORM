from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from apps.schedules.services import available_slots

from .catalog import discovery_filters, public_complexes, public_facilities
from .models import Complex


def home(request):
    return render(request, "home.html", {"complexes": public_complexes()[:3]})


def directory(request):
    query = request.GET.get("q", "").strip()
    city = request.GET.get("city", "").strip()
    page = Paginator(public_complexes(**discovery_filters(request.GET)), 9).get_page(request.GET.get("page"))
    cities = Complex.objects.public().order_by("city").values_list("city", flat=True).distinct()
    return render(request, "venues/directory.html", {
        "page": page, "query": query, "city": city, "cities": cities,
    })


def complex_detail(request, pk):
    complex_ = get_object_or_404(public_complexes(), pk=pk)
    return render(request, "venues/complex.html", {"complex": complex_})


def facility_detail(request, pk):
    facility = get_object_or_404(public_facilities(), pk=pk)
    return render(request, "venues/facility.html", {
        "facility": facility,
        "slots": available_slots(facility)[:20],
    })
